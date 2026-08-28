import { useEffect, useId, useMemo, useRef, useState, type KeyboardEvent as ReactKeyboardEvent } from 'react';
import maplibregl, { type ExpressionSpecification, type Map as MLMap } from 'maplibre-gl';
import type { MapFeatureValue } from '../../api/types';
import {
  binningModeForScale,
  buildColorStops,
  buildHatchPattern,
  buildNoPopulationPattern,
  buildRankCensoredPattern,
  computeDisplayValue,
  computeWeekTotal,
  DEFAULT_OUTLINE,
  HOVER_OUTLINE,
  NO_DATA_COLOR,
  NO_POPULATION_COLOR,
  NOT_REPORTED_COLOR,
  OUTLINE_HALO,
  RANK_CENSORED_COLOR,
  SELECTED_OUTLINE,
  ZERO_COLOR,
  type ScaleMode,
} from '../../utils/color';
import { MAP_INITIAL_CENTER, MAP_INITIAL_ZOOM, MAP_MAX_BOUNDS } from '../../config';
import { PROVISIONAL_PARENT_MAP, type MinimalGeoJson } from '../../utils/geojoin';
import { resolveRatePer100k } from '../../utils/population';
import { cn } from '../ui/cn';

export type MapStyleMode = 'heatmap' | 'pins';

/** Rendering-level status: the API's four value_status states, plus three
 * client-side-only states that must never be confused with them:
 *  - 'no_data': no API row joined to this polygon at all.
 *  - 'out_of_scope': the active source has a single-province (or similar)
 *    mandate and this district simply isn't in it — never a fault, never
 *    hatched, rendered as neutral background (see jurisdictionProvinces).
 *  - 'no_population': 'rate' scale mode only — the district DID report,
 *    but no census population exists to compute a rate from.
 */
export type RenderStatus = MapFeatureValue['value_status'] | 'no_data' | 'out_of_scope' | 'no_population';

export interface HoverInfo {
  x: number;
  y: number;
  district: string;
  province: string;
  category: string;
  /** The real reported count — never scaled, never fabricated for a missing state. */
  value: number | null;
  /** Same value, in the active scale mode's units (count, % of week total, or /100k). */
  displayValue: number | null;
  scaleMode: ScaleMode;
  status: RenderStatus;
  upperBound?: number | null;
  viaKeyboard: boolean;
  isLayback?: boolean;
  laybackNote?: string | null;
  isCumulative?: boolean;
  cumulativeStartWeek?: number | null;
  cumulativeEndWeek?: number | null;
}

interface Props {
  geojson: MinimalGeoJson | null;
  joinProperty: string;
  features: MapFeatureValue[];
  categoryLabel: string;
  scaleMode: ScaleMode;
  styleMode: MapStyleMode;
  provinceFilter: string | null;
  selectedPcode: string | null;
  onSelectDistrict: (pcode: string) => void;
  onHoverChange?: (info: HoverInfo | null) => void;
  /** Provinces the active data source has a reporting mandate for (e.g.
   * ["Punjab"] for PITB-DSS/DHIS), or null/undefined for "All sources"/a
   * national source. When set, districts outside it are rendered as
   * neutral background (RenderStatus 'out_of_scope') rather than whatever
   * value_status the backend happened to return for them (typically
   * 'not_reported', which would otherwise wrongly hatch a district that
   * was never in scope to begin with — see docs task "Jurisdiction
   * masking"), and the map auto-fits to their combined bounds. */
  jurisdictionProvinces?: string[] | null;
}

const SOURCE_ID = 'districts';
const CENTROID_SOURCE_ID = 'district-centroids';
const LAYER_FILL = 'district-fill';
const LAYER_PATTERN = 'district-fill-nr';
const LAYER_PATTERN_RC = 'district-fill-rc';
const LAYER_PATTERN_NP = 'district-fill-np';
const LAYER_CIRCLE = 'district-pins';
const LAYER_DIM = 'district-dim';
const LAYER_OUTLINE = 'district-outline';
const LAYER_HALO = 'district-outline-halo';
const LAYER_HIGHLIGHT = 'district-outline-highlight';
const NR_PATTERN_IMAGE = 'chip-nr-hatch';
const RC_PATTERN_IMAGE = 'chip-rc-crosshatch';
const NP_PATTERN_IMAGE = 'chip-np-dots';

/** Cheap bounding-box centroid — good enough to anchor a pin/tooltip inside
 * a district polygon without pulling in a geometry library. Not an
 * area-weighted centroid (a crescent-shaped district could place it
 * outside the shape), which is an acceptable trade for a UI marker. */
function bboxCentroid(geometry: unknown): [number, number] | null {
  if (!geometry || typeof geometry !== 'object' || !('coordinates' in geometry)) return null;
  let minX = Infinity;
  let minY = Infinity;
  let maxX = -Infinity;
  let maxY = -Infinity;
  const visit = (coords: unknown): void => {
    if (typeof (coords as number[])[0] === 'number') {
      const [x, y] = coords as [number, number];
      if (Number.isFinite(x) && Number.isFinite(y)) {
        if (x < minX) minX = x;
        if (x > maxX) maxX = x;
        if (y < minY) minY = y;
        if (y > maxY) maxY = y;
      }
      return;
    }
    for (const c of coords as unknown[]) visit(c);
  };
  visit((geometry as { coordinates: unknown }).coordinates);
  if (!Number.isFinite(minX) || !Number.isFinite(minY)) return null;
  return [(minX + maxX) / 2, (minY + maxY) / 2];
}

function fourStateColorExpr(stops: Array<number | string>): ExpressionSpecification {
  return [
    'let',
    'st',
    ['coalesce', ['feature-state', 'status'], 'no_data'],
    [
      'case',
      ['==', ['var', 'st'], 'no_data'], NO_DATA_COLOR,
      ['==', ['var', 'st'], 'out_of_scope'], NO_DATA_COLOR, // neutral background, never hatched — not a fault
      ['==', ['var', 'st'], 'not_reported'], 'rgba(0,0,0,0)', // hatch layer draws this state
      ['==', ['var', 'st'], 'rank_censored'], 'rgba(0,0,0,0)', // crosshatch layer draws this state
      ['==', ['var', 'st'], 'no_population'], 'rgba(0,0,0,0)', // dot-pattern layer draws this state
      ['==', ['var', 'st'], 'zero'], ZERO_COLOR,
      ['interpolate', ['linear'], ['coalesce', ['feature-state', 'displayValue'], 0], ...stops],
    ],
  ] as unknown as ExpressionSpecification;
}

function circleColorExpr(stops: Array<number | string>): ExpressionSpecification {
  return [
    'let',
    'st',
    ['coalesce', ['feature-state', 'status'], 'no_data'],
    [
      'case',
      ['==', ['var', 'st'], 'no_data'], NO_DATA_COLOR,
      ['==', ['var', 'st'], 'out_of_scope'], NO_DATA_COLOR,
      ['==', ['var', 'st'], 'not_reported'], NOT_REPORTED_COLOR,
      ['==', ['var', 'st'], 'rank_censored'], RANK_CENSORED_COLOR,
      ['==', ['var', 'st'], 'no_population'], NO_POPULATION_COLOR,
      ['==', ['var', 'st'], 'zero'], ZERO_COLOR,
      ['interpolate', ['linear'], ['coalesce', ['feature-state', 'displayValue'], 0], ...stops],
    ],
  ] as unknown as ExpressionSpecification;
}

function circleRadiusExpr(sqrtMax: number): ExpressionSpecification {
  return [
    'let',
    'st',
    ['coalesce', ['feature-state', 'status'], 'no_data'],
    [
      'case',
      ['==', ['var', 'st'], 'reported'],
      [
        'interpolate',
        ['linear'],
        ['sqrt', ['max', ['coalesce', ['feature-state', 'displayValue'], 0], 0]],
        0, 4,
        Math.max(sqrtMax, 1), 20,
      ],
      ['==', ['var', 'st'], 'zero'], 5,
      ['==', ['var', 'st'], 'not_reported'], 4,
      ['==', ['var', 'st'], 'rank_censored'], 4,
      ['==', ['var', 'st'], 'no_population'], 4,
      ['==', ['var', 'st'], 'out_of_scope'], 0,
      0,
    ],
  ] as unknown as ExpressionSpecification;
}

export default function MapView({
  geojson,
  joinProperty,
  features,
  categoryLabel,
  scaleMode,
  styleMode,
  provinceFilter,
  selectedPcode,
  onSelectDistrict,
  onHoverChange,
  jurisdictionProvinces,
}: Props) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const mapRef = useRef<MLMap | null>(null);
  const loadedRef = useRef(false);
  const hoveredIdRef = useRef<string | null>(null);
  const selectedIdRef = useRef<string | null>(null);
  const validIdsRef = useRef<Set<string>>(new Set());
  const centroidsRef = useRef<Map<string, [number, number]>>(new Map());
  const sortedIdsRef = useRef<string[]>([]);
  const keyboardIndexRef = useRef<number>(-1);
  // fit the country once; re-fitting on every data change would fight the user's pan/zoom
  const didFitRef = useRef(false);
  // last jurisdiction-fit key, so we only re-fit when the active source's
  // province mandate actually changes, not on every re-render
  const lastJurisdictionFitRef = useRef<string | null>(null);
  const [hover, setHoverState] = useState<HoverInfo | null>(null);
  const instructionsId = useId();

  const setHover = (info: HoverInfo | null) => {
    setHoverState(info);
    onHoverChange?.(info);
  };

  // Keep latest props available inside stable map event listeners without
  // re-registering them (avoids the "re-set the source on every change"
  // stutter the spec calls out).
  const categoryLabelRef = useRef(categoryLabel);
  categoryLabelRef.current = categoryLabel;
  const scaleModeRef = useRef(scaleMode);
  scaleModeRef.current = scaleMode;
  const onSelectDistrictRef = useRef(onSelectDistrict);
  onSelectDistrictRef.current = onSelectDistrict;

  const weekTotal = useMemo(() => computeWeekTotal(features), [features]);

  /** For 'rate' mode: resolvedRate per feature (backend-first, gazetteer
   * fallback — see utils/population.ts). null = genuinely no population.
   * Computed once per features/scaleMode change and reused for both the
   * ramp domain below and the feature-state push effect. */
  const resolvedRates = useMemo(() => {
    if (scaleMode !== 'rate') return null;
    const m = new Map<string, number | null>();
    for (const f of features) {
      m.set(f.pcode, resolveRatePer100k(f.pcode, f.value, f.value_status, f.population, f.rate_per_100k));
    }
    return m;
  }, [features, scaleMode]);

  const displayValues = useMemo(() => {
    const vals: Array<number | null> = [];
    for (const f of features) {
      if (scaleMode === 'rate') {
        vals.push(f.value_status === 'reported' || f.value_status === 'zero' ? (resolvedRates?.get(f.pcode) ?? null) : null);
      } else {
        vals.push(computeDisplayValue(f, scaleMode, weekTotal));
      }
    }
    return vals;
  }, [features, scaleMode, weekTotal, resolvedRates]);

  const maxDisplayValue = useMemo(() => {
    let max = 1;
    for (const d of displayValues) {
      if (d !== null && d > max) max = d;
    }
    return max;
  }, [displayValues]);

  // Init map once.
  useEffect(() => {
    if (!containerRef.current || mapRef.current) return;

    const map = new maplibregl.Map({
      container: containerRef.current,
      style: {
        version: 8,
        sources: {},
        layers: [
          {
            id: 'background',
            type: 'background',
            paint: { 'background-color': '#e8edf2' },
          },
        ],
      },
      center: MAP_INITIAL_CENTER,
      zoom: MAP_INITIAL_ZOOM,
      minZoom: 3.5,
      maxZoom: 10,
      maxBounds: MAP_MAX_BOUNDS,
      attributionControl: false,
      // Disable MapLibre's own arrow-key pan/zoom handler — this component
      // implements its own arrow-key district-to-district navigation on
      // the container div instead (see onKeyDown below), and the two would
      // otherwise fight over the same keys.
      keyboard: false,
    });
    mapRef.current = map;
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right');

    map.on('load', () => {
      const hatch = buildHatchPattern(12);
      map.addImage(NR_PATTERN_IMAGE, hatch, { pixelRatio: 2 });
      const crosshatch = buildRankCensoredPattern(12);
      map.addImage(RC_PATTERN_IMAGE, crosshatch, { pixelRatio: 2 });
      const dots = buildNoPopulationPattern(12);
      map.addImage(NP_PATTERN_IMAGE, dots, { pixelRatio: 2 });
      loadedRef.current = true;
    });

    return () => {
      map.remove();
      mapRef.current = null;
      loadedRef.current = false;
    };
  }, []);

  // Add sources/layers once geojson is available (and map is ready).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !geojson) return;

    const setup = () => {
      if (map.getSource(SOURCE_ID)) return;

      validIdsRef.current = new Set(
        geojson.features.map((f) => String(f.properties[joinProperty])).filter(Boolean),
      );

      map.addSource(SOURCE_ID, {
        type: 'geojson',
        data: geojson as GeoJSON.FeatureCollection,
        promoteId: joinProperty,
      });

      // Centroid point source powering "Pins" mode circle markers — computed
      // once from the same geometry, keyed by the same join id so
      // feature-state pushes can mirror to both sources together.
      const centroidFeatures: GeoJSON.Feature<GeoJSON.Point>[] = [];
      centroidsRef.current = new Map();
      for (const f of geojson.features) {
        const id = String(f.properties[joinProperty] ?? '');
        if (!id) continue;
        const c = bboxCentroid(f.geometry);
        if (!c) continue;
        centroidsRef.current.set(id, c);
        centroidFeatures.push({
          type: 'Feature',
          properties: { [joinProperty]: id },
          geometry: { type: 'Point', coordinates: c },
        });
      }
      map.addSource(CENTROID_SOURCE_ID, {
        type: 'geojson',
        data: { type: 'FeatureCollection', features: centroidFeatures },
        promoteId: joinProperty,
      });

      sortedIdsRef.current = geojson.features
        .map((f) => ({
          id: String(f.properties[joinProperty] ?? ''),
          name: String(f.properties.district_en ?? f.properties.shapeName ?? ''),
        }))
        .filter((x) => x.id)
        .sort((a, b) => a.name.localeCompare(b.name))
        .map((x) => x.id);

      // Frame the country from its real geometry rather than a hardcoded
      // center/zoom — padding reserves room for the control/legend overlays.
      if (!didFitRef.current) {
        let minX = 180, minY = 90, maxX = -180, maxY = -90;
        const visit = (coords: unknown): void => {
          if (typeof (coords as number[])[0] === 'number') {
            const [x, y] = coords as [number, number];
            if (Number.isFinite(x) && Number.isFinite(y)) {
              if (x < minX) minX = x;
              if (x > maxX) maxX = x;
              if (y < minY) minY = y;
              if (y > maxY) maxY = y;
            }
            return;
          }
          for (const c of coords as unknown[]) visit(c);
        };
        for (const f of geojson.features) {
          const geom = f.geometry as { coordinates?: unknown } | null | undefined;
          if (geom && 'coordinates' in geom) visit(geom.coordinates);
        }
        if (minX < maxX && minY < maxY) {
          map.fitBounds(
            [
              [minX, minY],
              [maxX, maxY],
            ],
            { padding: { top: 40, bottom: 40, left: 40, right: 40 }, duration: 0 },
          );
          didFitRef.current = true;
        }
      }

      const stops = buildColorStops(Math.max(maxDisplayValue, 1), binningModeForScale(scaleMode), displayValues);
      const sqrtMax = Math.sqrt(Math.max(maxDisplayValue, 1));

      map.addLayer({
        id: LAYER_FILL,
        type: 'fill',
        source: SOURCE_ID,
        paint: { 'fill-color': fourStateColorExpr(stops), 'fill-opacity': styleMode === 'pins' ? 0.22 : 0.88 },
      });

      map.addLayer({
        id: LAYER_PATTERN,
        type: 'fill',
        source: SOURCE_ID,
        paint: {
          'fill-pattern': NR_PATTERN_IMAGE,
          'fill-opacity': [
            'case',
            ['==', ['coalesce', ['feature-state', 'status'], ''], 'not_reported'],
            1,
            0,
          ] as unknown as ExpressionSpecification,
        },
      });

      map.addLayer({
        id: LAYER_PATTERN_RC,
        type: 'fill',
        source: SOURCE_ID,
        paint: {
          'fill-pattern': RC_PATTERN_IMAGE,
          'fill-opacity': [
            'case',
            ['==', ['coalesce', ['feature-state', 'status'], ''], 'rank_censored'],
            1,
            0,
          ] as unknown as ExpressionSpecification,
        },
      });

      map.addLayer({
        id: LAYER_PATTERN_NP,
        type: 'fill',
        source: SOURCE_ID,
        paint: {
          'fill-pattern': NP_PATTERN_IMAGE,
          'fill-opacity': [
            'case',
            ['==', ['coalesce', ['feature-state', 'status'], ''], 'no_population'],
            1,
            0,
          ] as unknown as ExpressionSpecification,
        },
      });

      map.addLayer({
        id: LAYER_CIRCLE,
        type: 'circle',
        source: CENTROID_SOURCE_ID,
        paint: {
          'circle-color': circleColorExpr(stops),
          'circle-radius': circleRadiusExpr(sqrtMax),
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 1.25,
          'circle-opacity': styleMode === 'pins' ? 0.92 : 0,
          'circle-stroke-opacity': styleMode === 'pins' ? 0.92 : 0,
        },
      });

      map.addLayer({
        id: LAYER_DIM,
        type: 'fill',
        source: SOURCE_ID,
        paint: { 'fill-color': '#0b1c2c', 'fill-opacity': 0 },
      });

      // Base border: always visible, thin, neutral — gives every district a
      // shape even with no data. The hover/selection stroke is layered on
      // top of this, never replacing it.
      map.addLayer({
        id: LAYER_OUTLINE,
        type: 'line',
        source: SOURCE_ID,
        paint: { 'line-color': DEFAULT_OUTLINE, 'line-width': 0.5, 'line-opacity': 0.6 },
      });

      // White halo, one layer, so the coloured highlight above it reads
      // clearly no matter which fill (pale ramp top, near-black ramp
      // bottom, grey hatch, amber crosshatch) sits underneath — the
      // "visible over dark AND light fills" requirement, solved with a
      // technique instead of a theme-specific colour.
      map.addLayer({
        id: LAYER_HALO,
        type: 'line',
        source: SOURCE_ID,
        paint: {
          'line-color': OUTLINE_HALO,
          'line-width': [
            'case',
            ['boolean', ['feature-state', 'selected'], false], 6,
            ['boolean', ['feature-state', 'hover'], false], 5,
            0,
          ] as unknown as ExpressionSpecification,
        },
      });

      map.addLayer({
        id: LAYER_HIGHLIGHT,
        type: 'line',
        source: SOURCE_ID,
        paint: {
          'line-color': [
            'case',
            ['boolean', ['feature-state', 'selected'], false], SELECTED_OUTLINE,
            ['boolean', ['feature-state', 'hover'], false], HOVER_OUTLINE,
            'rgba(0,0,0,0)',
          ] as unknown as ExpressionSpecification,
          'line-width': [
            'case',
            ['boolean', ['feature-state', 'selected'], false], 3.5,
            ['boolean', ['feature-state', 'hover'], false], 2.5,
            0,
          ] as unknown as ExpressionSpecification,
        },
      });

      // --- interaction: hover (feature-state only, no setData) ----------
      const setHoverToId = (id: string | null, screenXY: [number, number] | null, viaKeyboard: boolean) => {
        if (hoveredIdRef.current !== id) {
          if (hoveredIdRef.current !== null) {
            map.setFeatureState({ source: SOURCE_ID, id: hoveredIdRef.current }, { hover: false });
            if (map.getSource(CENTROID_SOURCE_ID)) {
              map.setFeatureState({ source: CENTROID_SOURCE_ID, id: hoveredIdRef.current }, { hover: false });
            }
          }
          if (id !== null) {
            map.setFeatureState({ source: SOURCE_ID, id }, { hover: true });
            if (map.getSource(CENTROID_SOURCE_ID)) {
              map.setFeatureState({ source: CENTROID_SOURCE_ID, id }, { hover: true });
            }
          }
          hoveredIdRef.current = id;
        }
        if (id === null || !screenXY) {
          setHover(null);
          return;
        }
        const state = (map.getFeatureState({ source: SOURCE_ID, id }) ?? {}) as Record<string, unknown>;
        setHover({
          x: screenXY[0],
          y: screenXY[1],
          district: (state.district as string) ?? id,
          province: (state.province as string) ?? '',
          category: categoryLabelRef.current,
          value: (state.value as number | null) ?? null,
          displayValue: (state.displayValue as number | null) ?? null,
          scaleMode: scaleModeRef.current,
          status: (state.status as HoverInfo['status']) ?? 'no_data',
          upperBound: (state.upperBound as number | null) ?? null,
          viaKeyboard,
          isLayback: Boolean(state.isLayback),
          laybackNote: (state.laybackNote as string | null) ?? null,
          isCumulative: Boolean(state.isCumulative),
          cumulativeStartWeek: (state.cumulativeStartWeek as number | null) ?? null,
          cumulativeEndWeek: (state.cumulativeEndWeek as number | null) ?? null,
        });
      };
      // Expose for the React keydown handler below (registered outside this
      // closure, on the container div's onKeyDown prop).
      (map as unknown as { chipSetHoverToId?: typeof setHoverToId }).chipSetHoverToId = setHoverToId;

      const onMove = (e: maplibregl.MapLayerMouseEvent) => {
        const f = e.features?.[0];
        if (!f || f.id === undefined) return;
        keyboardIndexRef.current = -1;
        setHoverToId(String(f.id), [e.originalEvent.clientX, e.originalEvent.clientY], false);
      };
      const onLeave = () => setHoverToId(null, null, false);
      const onClick = (e: maplibregl.MapLayerMouseEvent) => {
        const f = e.features?.[0];
        if (!f || f.id === undefined) return;
        onSelectDistrictRef.current(String(f.id));
      };
      const onEnter = () => {
        map.getCanvas().style.cursor = 'pointer';
      };
      const onLeaveCursor = () => {
        map.getCanvas().style.cursor = '';
      };

      for (const layerId of [LAYER_FILL, LAYER_CIRCLE]) {
        map.on('mousemove', layerId, onMove);
        map.on('mouseleave', layerId, onLeave);
        map.on('click', layerId, onClick);
        map.on('mouseenter', layerId, onEnter);
        map.on('mouseleave', layerId, onLeaveCursor);
      }
    };

    if (loadedRef.current) setup();
    else map.once('load', setup);
    // maxDisplayValue/styleMode intentionally excluded: initial paint uses
    // whatever the values are at setup time, later changes are applied via
    // setPaintProperty in the effects below (setup only runs once per map).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [geojson, joinProperty]);

  // Push new attribute data via feature-state only (no source.setData!) so
  // switching week/category/scale-mode stays smooth — the spec's explicit
  // "do not re-set the GeoJSON source per mousemove/data change" rule.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getSource(SOURCE_ID)) return;
    const dataKeyField: keyof MapFeatureValue = joinProperty === 'pcode' ? 'pcode' : 'district';
    const total = computeWeekTotal(features);

    interface FeatureInternalState {
      value: number | null;
      displayValue: number | null;
      status: RenderStatus;
      district: string;
      province: string;
      upperBound: number | null;
      isLayback?: boolean;
      laybackNote?: string | null;
      isCumulative?: boolean;
      cumulativeStartWeek?: number | null;
      cumulativeEndWeek?: number | null;
    }

    const jurisdiction = jurisdictionProvinces && jurisdictionProvinces.length > 0 ? jurisdictionProvinces : null;

    const statesMap = new Map<string, FeatureInternalState>();
    const laybackCandidates = new Map<string, { value: number; displayValue: number; status: RenderStatus; childName: string; note: string }>();

    for (const row of features) {
      const key = String(row[dataKeyField]);
      const outOfScope = jurisdiction !== null && !jurisdiction.includes(row.province);
      let status: RenderStatus = row.value_status;
      let displayValue: number | null;
      if (scaleMode === 'rate') {
        const rate = resolveRatePer100k(row.pcode, row.value, row.value_status, row.population, row.rate_per_100k);
        displayValue = rate;
        if ((row.value_status === 'reported' || row.value_status === 'zero') && rate === null) {
          status = 'no_population';
        }
      } else {
        displayValue = computeDisplayValue(row, scaleMode, total);
      }
      if (outOfScope) status = 'out_of_scope';

      const state: FeatureInternalState = {
        value: row.value,
        displayValue,
        status,
        district: row.district,
        province: row.province,
        upperBound: row.upper_bound ?? null,
        isLayback: false,
        laybackNote: null,
        isCumulative: row.is_cumulative ?? false,
        cumulativeStartWeek: row.cumulative_start_week ?? null,
        cumulativeEndWeek: row.cumulative_end_week ?? null,
      };

      if (validIdsRef.current.has(key)) {
        statesMap.set(key, state);
      } else if (joinProperty === 'pcode' && PROVISIONAL_PARENT_MAP[key]) {
        const prov = PROVISIONAL_PARENT_MAP[key];
        if (row.value_status === 'reported' || row.value_status === 'zero') {
          // Reuse the status/displayValue already resolved above (rate mode's
          // resolveRatePer100k + no_population override, jurisdiction masking)
          // rather than recomputing — computeDisplayValue(row, 'rate', ...)
          // would silently return null (row has no `resolvedRate` field) and
          // fall back to a fabricated 0, which is exactly the "reads as a
          // real, known rate" bug this data-integrity rule forbids. This
          // path matters for real districts: Surab (PK213A) is one of the 5
          // provisional districts with no census population, and lays back
          // onto its parent polygon (Kalat) — it must show "no population
          // data" in Rate/100k mode too, not a fabricated low rate.
          laybackCandidates.set(prov.parentPcode, {
            value: row.value ?? 0,
            displayValue: displayValue ?? 0,
            status,
            childName: row.district,
            note: prov.note,
          });
        }
      }
    }

    // Layback fallback: if parent polygon exists and has no direct reported data, attribute child's report
    for (const [parentKey, layback] of laybackCandidates.entries()) {
      const parentState = statesMap.get(parentKey);
      if (parentState && (parentState.status === 'not_reported' || parentState.value === null)) {
        parentState.value = layback.value;
        parentState.displayValue = layback.displayValue;
        parentState.status = layback.status;
        parentState.isLayback = true;
        parentState.laybackNote = `Data reported for ${layback.childName} (${layback.note})`;
      }
    }

    for (const [key, state] of statesMap.entries()) {
      map.setFeatureState({ source: SOURCE_ID, id: key }, state as unknown as Record<string, unknown>);
      if (map.getSource(CENTROID_SOURCE_ID)) {
        map.setFeatureState({ source: CENTROID_SOURCE_ID, id: key }, state as unknown as Record<string, unknown>);
      }
    }
  }, [features, joinProperty, scaleMode, jurisdictionProvinces]);

  // Update colour/radius scale domain when the data or scale mode changes.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getLayer(LAYER_FILL)) return;
    const stops = buildColorStops(Math.max(maxDisplayValue, 1), binningModeForScale(scaleMode), displayValues);
    const sqrtMax = Math.sqrt(Math.max(maxDisplayValue, 1));
    map.setPaintProperty(LAYER_FILL, 'fill-color', fourStateColorExpr(stops));
    if (map.getLayer(LAYER_CIRCLE)) {
      map.setPaintProperty(LAYER_CIRCLE, 'circle-color', circleColorExpr(stops));
      map.setPaintProperty(LAYER_CIRCLE, 'circle-radius', circleRadiusExpr(sqrtMax));
    }
  }, [maxDisplayValue, scaleMode, displayValues]);

  // Heatmap <-> Pins style toggle. NR/RC patterns stay at full visibility
  // in both modes (their state doesn't depend on a numeric value, so pins
  // mode has nothing honest to draw for them beyond the pattern already
  // showing through the polygon layer).
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getLayer(LAYER_FILL)) return;
    map.setPaintProperty(LAYER_FILL, 'fill-opacity', styleMode === 'pins' ? 0.22 : 0.88);
    if (map.getLayer(LAYER_CIRCLE)) {
      map.setPaintProperty(LAYER_CIRCLE, 'circle-opacity', styleMode === 'pins' ? 0.92 : 0);
      map.setPaintProperty(LAYER_CIRCLE, 'circle-stroke-opacity', styleMode === 'pins' ? 0.92 : 0);
    }
  }, [styleMode]);

  // Province dim overlay.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !map.getLayer(LAYER_DIM)) return;
    if (!provinceFilter) {
      map.setPaintProperty(LAYER_DIM, 'fill-opacity', 0);
      return;
    }
    map.setPaintProperty(LAYER_DIM, 'fill-opacity', [
      'case',
      ['==', ['coalesce', ['feature-state', 'province'], ''], provinceFilter],
      0,
      0.6,
    ] as unknown as ExpressionSpecification);
  }, [provinceFilter]);

  // Jurisdiction auto-fit: when the active source has a province-scoped
  // mandate (e.g. PITB-DSS/DHIS -> Punjab, AJK -> Azad Kashmir), fly to the
  // bounds of just those provinces' districts instead of leaving the user
  // looking at a full-country view where 80%+ of the map is neutral
  // background. Fits once per distinct jurisdiction (not on every render,
  // and not fighting a manual pan/zoom afterwards); a null/multi-province
  // jurisdiction (All sources, NIH) leaves the current view alone.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current || !geojson) return;
    const key = jurisdictionProvinces && jurisdictionProvinces.length > 0 ? [...jurisdictionProvinces].sort().join('|') : null;
    if (key === lastJurisdictionFitRef.current) return;
    lastJurisdictionFitRef.current = key;
    if (!key) return; // reverting to "All sources" doesn't force a re-fit back out

    const provinceSet = new Set(jurisdictionProvinces);
    let minX = 180,
      minY = 90,
      maxX = -180,
      maxY = -90;
    const visit = (coords: unknown): void => {
      if (typeof (coords as number[])[0] === 'number') {
        const [x, y] = coords as [number, number];
        if (Number.isFinite(x) && Number.isFinite(y)) {
          if (x < minX) minX = x;
          if (x > maxX) maxX = x;
          if (y < minY) minY = y;
          if (y > maxY) maxY = y;
        }
        return;
      }
      for (const c of coords as unknown[]) visit(c);
    };
    for (const f of geojson.features) {
      const provinceName = String(f.properties.province_en ?? f.properties.province ?? '');
      if (!provinceSet.has(provinceName)) continue;
      const geom = f.geometry as { coordinates?: unknown } | null | undefined;
      if (geom && 'coordinates' in geom) visit(geom.coordinates);
    }
    if (minX < maxX && minY < maxY) {
      map.fitBounds(
        [
          [minX, minY],
          [maxX, maxY],
        ],
        { padding: { top: 40, bottom: 40, left: 40, right: 40 }, duration: 600 },
      );
    }
  }, [jurisdictionProvinces, geojson]);

  // Selection outline.
  useEffect(() => {
    const map = mapRef.current;
    if (!map || !loadedRef.current) return;
    if (selectedIdRef.current !== null) {
      map.setFeatureState({ source: SOURCE_ID, id: selectedIdRef.current }, { selected: false });
    }
    if (selectedPcode && validIdsRef.current.has(selectedPcode)) {
      map.setFeatureState({ source: SOURCE_ID, id: selectedPcode }, { selected: true });
      selectedIdRef.current = selectedPcode;
    } else {
      selectedIdRef.current = null;
    }
  }, [selectedPcode]);

  // --- keyboard navigation: Tab into the map, arrow keys move between
  // districts (alphabetical order), Enter/Space selects, Escape clears.
  // Reuses the exact same hover feature-state + tooltip the mouse path
  // uses, so "reachable by keyboard, not hover-only" is not a parallel
  // implementation that can drift from the mouse one. ---------------------
  const moveKeyboardFocus = (delta: number) => {
    const map = mapRef.current;
    const ids = sortedIdsRef.current;
    if (!map || ids.length === 0) return;
    const setHoverToId = (map as unknown as { chipSetHoverToId?: (id: string | null, xy: [number, number] | null, kb: boolean) => void })
      .chipSetHoverToId;
    if (!setHoverToId) return;
    let next = keyboardIndexRef.current + delta;
    if (next < 0) next = ids.length - 1;
    if (next >= ids.length) next = 0;
    keyboardIndexRef.current = next;
    const id = ids[next];
    const centroid = centroidsRef.current.get(id);
    const rect = containerRef.current?.getBoundingClientRect();
    if (centroid && rect) {
      const pt = map.project(centroid);
      setHoverToId(id, [rect.left + pt.x, rect.top + pt.y], true);
    } else {
      setHoverToId(id, [rect ? rect.left + rect.width / 2 : 0, rect ? rect.top + rect.height / 2 : 0], true);
    }
  };

  const handleKeyDown = (e: ReactKeyboardEvent<HTMLDivElement>) => {
    switch (e.key) {
      case 'ArrowRight':
      case 'ArrowDown':
        e.preventDefault();
        moveKeyboardFocus(1);
        break;
      case 'ArrowLeft':
      case 'ArrowUp':
        e.preventDefault();
        moveKeyboardFocus(-1);
        break;
      case 'Home':
        e.preventDefault();
        keyboardIndexRef.current = -1;
        moveKeyboardFocus(1);
        break;
      case 'End':
        e.preventDefault();
        keyboardIndexRef.current = 0;
        moveKeyboardFocus(-1);
        break;
      case 'Enter':
      case ' ': {
        e.preventDefault();
        const id = sortedIdsRef.current[keyboardIndexRef.current];
        if (id) onSelectDistrictRef.current(id);
        break;
      }
      case 'Escape': {
        e.preventDefault();
        const map = mapRef.current;
        const setHoverToId = (map as unknown as { chipSetHoverToId?: (id: string | null, xy: null, kb: boolean) => void } | null)
          ?.chipSetHoverToId;
        keyboardIndexRef.current = -1;
        setHoverToId?.(null, null, true);
        break;
      }
      default:
        break;
    }
  };

  const handleFocus = () => {
    if (keyboardIndexRef.current === -1 && sortedIdsRef.current.length > 0) {
      moveKeyboardFocus(1); // lands on index 0
    }
  };

  return (
    <div className="relative h-full w-full">
      <div
        ref={containerRef}
        tabIndex={0}
        role="group"
        aria-label={`District map of Pakistan — ${categoryLabel}`}
        aria-describedby={instructionsId}
        onKeyDown={handleKeyDown}
        onFocus={handleFocus}
        className={cn(
          'absolute inset-0 rounded outline-none',
          'focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-[-2px] focus-visible:outline-focus',
        )}
      />
      <p id={instructionsId} className="sr-only">
        Choropleth map of Pakistan&apos;s districts. Arrow keys move between districts; Enter or Space
        selects the focused district; Escape clears the highlight.
      </p>
      {hover && (
        <div
          role="status"
          aria-live="polite"
          className={cn(
            'pointer-events-none fixed z-50 w-64 rounded-md border border-border/10 bg-surface p-3 text-body text-ink shadow-lg',
          )}
          style={{ left: Math.min(hover.x + 16, window.innerWidth - 280), top: Math.max(hover.y + 16, 8) }}
        >
          <strong className="text-h3">{hover.district}</strong>
          <div className="mt-1 flex items-center justify-between gap-2 text-small text-ink-muted">
            <span>Province</span>
            <span className="font-semibold text-ink-2">{hover.province}</span>
          </div>
          <div className="mt-1 flex items-center justify-between gap-2 text-small text-ink-muted">
            <span>{hover.category}</span>
            <span className="font-semibold text-ink-2">
              {hover.status === 'not_reported'
                ? 'Not reported this week'
                : hover.status === 'rank_censored'
                  ? `Reported, but outside this table's top 10 — true value is 0–${(hover.upperBound ?? 0).toLocaleString()}`
                  : hover.status === 'no_data'
                    ? 'No data joined to this district'
                    : hover.status === 'out_of_scope'
                      ? "Outside this source's reporting jurisdiction"
                      : hover.status === 'no_population'
                        ? `${(hover.value ?? 0).toLocaleString()} cases — no population data (rate unavailable)`
                        : hover.isCumulative
                          ? `Cumulative total (weeks ${hover.cumulativeStartWeek ?? 1}–${hover.cumulativeEndWeek ?? '?'}): ${(hover.value ?? 0).toLocaleString()} cases`
                          : hover.scaleMode === 'share'
                            ? `${(hover.value ?? 0).toLocaleString()} (${(hover.displayValue ?? 0).toFixed(1)}% of week total)`
                            : hover.scaleMode === 'rate'
                              ? `${(hover.value ?? 0).toLocaleString()} cases (${(hover.displayValue ?? 0).toFixed(1)}/100k)`
                              : (hover.value ?? 0).toLocaleString()}
            </span>
          </div>
          <div className="mt-1 flex items-center justify-between gap-2 text-small text-ink-muted">
            <span>Status</span>
            <span className="font-semibold capitalize text-ink-2">
              {hover.isLayback
                ? 'Provisional Layback'
                : hover.status === 'out_of_scope'
                  ? 'Out of scope'
                  : hover.status === 'no_population'
                    ? 'No population data'
                    : hover.status.replace('_', ' ')}
            </span>
          </div>
          {hover.isCumulative && hover.status !== 'not_reported' && hover.status !== 'no_data' && hover.status !== 'out_of_scope' && (
            <div className="mt-1.5 rounded border border-accent/20 bg-accent/10 p-1.5 text-xs text-accent-ink">
              ℹ️ Cumulative year-to-date total, not a single-week count — never compare directly against a
              single-week value from another source.
            </div>
          )}
          {hover.isLayback && hover.laybackNote && (
            <div className="mt-1.5 rounded border border-accent/20 bg-accent/10 p-1.5 text-xs text-accent-ink">
              ℹ️ {hover.laybackNote}
            </div>
          )}
          {hover.viaKeyboard && <div className="mt-1 text-small text-muted">(keyboard focus)</div>}
        </div>
      )}
    </div>
  );
}
