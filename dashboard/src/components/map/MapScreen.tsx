import { useEffect, useMemo, useState } from 'react';
import { useMap, useMeta, useQuality, useTop } from '../../api/queries';
import { GEOJSON_URL } from '../../config';
import { computeJoin, logJoinMismatch, resolveJoinProperty, type MinimalGeoJson } from '../../utils/geojoin';
import { formatEpiWeekLabel, formatEpiWeekShort } from '../../utils/epiweek';
import { computeMaxDisplayValue, type ScaleMode } from '../../utils/color';
import { ALL_SOURCES_ID, buildSourceDefs, gapTooltip, resolveCoverageGaps, type SourceDef } from '../../utils/sources';
import MapView, { type HoverInfo, type MapStyleMode } from './MapView';
import Legend from './Legend';
import DataTableView from './DataTableView';
import DistrictPanel from '../district/DistrictPanel';
import { Button, Select, MultiSelect, SegmentedControl, Skeleton } from '../ui';
import { cn } from '../ui/cn';

const SCALE_MODE_OPTIONS: Array<{ value: ScaleMode; label: string }> = [
  { value: 'count', label: 'Cases' },
  { value: 'share', label: '% of week total' },
  { value: 'rate', label: 'Rate / 100k' },
];

const STYLE_MODE_OPTIONS: Array<{ value: MapStyleMode; label: string }> = [
  { value: 'heatmap', label: 'Heatmap' },
  { value: 'pins', label: 'Pins' },
];

const VIEW_MODE_OPTIONS = [
  { value: 'map', label: 'Map' },
  { value: 'table', label: 'Table' },
] as const;

export default function MapScreen() {
  const metaQ = useMeta();
  const qualityQ = useQuality();

  const [selectedCategories, setSelectedCategories] = useState<string[]>([]);
  const [weekIndex, setWeekIndex] = useState(0);
  const [province, setProvince] = useState<string | null>(null);
  const [scaleMode, setScaleMode] = useState<ScaleMode>('count');
  const [sourceId, setSourceId] = useState<string>(ALL_SOURCES_ID);
  const [styleMode, setStyleMode] = useState<MapStyleMode>('heatmap');
  const [viewMode, setViewMode] = useState<'map' | 'table'>('map');
  const [selectedPcode, setSelectedPcode] = useState<string | null>(null);
  const [playing, setPlaying] = useState(false);
  const [mismatchDismissed, setMismatchDismissed] = useState(false);
  const [lastHover, setLastHover] = useState<HoverInfo | null>(null);

  const [geojson, setGeojson] = useState<MinimalGeoJson | null>(null);
  const [joinProperty, setJoinProperty] = useState<string>('pcode');
  const [geoError, setGeoError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const [jp, res] = await Promise.all([resolveJoinProperty(), fetch(GEOJSON_URL)]);
        if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
        const data = (await res.json()) as MinimalGeoJson;
        if (!cancelled) {
          setJoinProperty(jp);
          setGeojson(data);
        }
      } catch (err) {
        if (!cancelled) setGeoError(err instanceof Error ? err.message : String(err));
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  const weeks = metaQ.data?.weeks ?? [];
  const epiweek = weeks[weekIndex];

  // Data-source selector (Issue C): "All sources" plus NIH-IDSR / PITB-DSS
  // / DHIS-2 / AJK, each labelled with its real scope + date range (see
  // utils/sources.ts's three-tier fallback for the bounds themselves).
  const sourceDefs = useMemo(() => buildSourceDefs(metaQ.data, qualityQ.data), [metaQ.data, qualityQ.data]);
  const activeSourceDef: SourceDef | null = useMemo(
    () => sourceDefs.find((s) => s.id === sourceId) ?? null,
    [sourceDefs, sourceId],
  );
  const apiSource = sourceId === ALL_SOURCES_ID ? undefined : sourceId;

  // Slider bounds clamp to the active source's real reporting window —
  // dragging (or Play) cannot move past a source's own min/max week, and
  // selecting a source jumps straight to its coverage-aware default week.
  const sliderMinIndex = useMemo(() => {
    if (!activeSourceDef) return 0;
    const idx = weeks.indexOf(activeSourceDef.minEpiweek);
    return idx >= 0 ? idx : 0;
  }, [activeSourceDef, weeks]);
  const sliderMaxIndex = useMemo(() => {
    if (!activeSourceDef) return Math.max(weeks.length - 1, 0);
    const idx = weeks.indexOf(activeSourceDef.maxEpiweek);
    return idx >= 0 ? idx : Math.max(weeks.length - 1, 0);
  }, [activeSourceDef, weeks]);

  const handleSourceChange = (id: string) => {
    setSourceId(id);
    const def = sourceDefs.find((s) => s.id === id);
    if (!def || !weeks.length) return;
    const idx = weeks.indexOf(def.defaultEpiweek);
    if (idx >= 0) setWeekIndex(idx);
    else {
      const maxIdx = weeks.indexOf(def.maxEpiweek);
      setWeekIndex(maxIdx >= 0 ? maxIdx : weeks.length - 1);
    }
  };

  // Reporting gaps (backend-authoritative when live — see resolveCoverageGaps),
  // rendered on the slider track so it never implies a 25-week hole is
  // continuous data.
  const coverageGaps = useMemo(() => resolveCoverageGaps(metaQ.data, weeks, sourceDefs), [metaQ.data, weeks, sourceDefs]);
  const activeGap = useMemo(
    () => coverageGaps.find((g) => weekIndex >= g.startIndex && weekIndex <= g.endIndex) ?? null,
    [coverageGaps, weekIndex],
  );

  // default category once meta loads
  useEffect(() => {
    if (selectedCategories.length === 0 && metaQ.data?.categories.length) {
      setSelectedCategories([metaQ.data.categories[0].id]);
    }
  }, [metaQ.data, selectedCategories.length]);
  useEffect(() => {
    if (metaQ.data?.weeks.length && weekIndex >= metaQ.data.weeks.length) {
      setWeekIndex(metaQ.data.weeks.length - 1);
    }
  }, [metaQ.data, weekIndex]);
  useEffect(() => {
    if (metaQ.data?.weeks.length && weekIndex === 0) {
      const preferred = metaQ.data.default_epiweek;
      const idx = preferred ? metaQ.data.weeks.indexOf(preferred) : -1;
      setWeekIndex(idx >= 0 ? idx : metaQ.data.weeks.length - 1);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [metaQ.data]);
  // Keep the slider inside the active source's clamped window (handles the
  // source-selection jump itself via handleSourceChange, plus any race
  // where weekIndex was set before sourceDefs/weeks were both ready).
  useEffect(() => {
    if (weekIndex < sliderMinIndex) setWeekIndex(sliderMinIndex);
    else if (weekIndex > sliderMaxIndex) setWeekIndex(sliderMaxIndex);
  }, [weekIndex, sliderMinIndex, sliderMaxIndex]);

  const categoryParam = selectedCategories.length > 0 ? selectedCategories.join(',') : undefined;
  const mapQ = useMap(categoryParam, epiweek, apiSource);
  const topQ = useTop(epiweek, categoryParam, 10, apiSource);

  // play/animate — stays inside the active source's clamped range rather
  // than running to the end of the full national week list.
  useEffect(() => {
    if (!playing || !weeks.length) return;
    const id = setInterval(() => {
      setWeekIndex((i) => {
        if (i >= sliderMaxIndex) {
          setPlaying(false);
          return i;
        }
        return i + 1;
      });
    }, 900);
    return () => clearInterval(id);
  }, [playing, weeks.length, sliderMaxIndex]);

  const features = useMemo(() => mapQ.data?.features ?? [], [mapQ.data]);
  const maxDisplayValue = useMemo(() => computeMaxDisplayValue(features, scaleMode), [features, scaleMode]);

  const joinResult = useMemo(() => {
    if (!geojson || !features.length) return null;
    return computeJoin(geojson, joinProperty, features);
  }, [geojson, joinProperty, features]);

  useEffect(() => {
    if (joinResult) logJoinMismatch(joinResult, joinProperty);
  }, [joinResult, joinProperty]);

  useEffect(() => {
    setMismatchDismissed(false);
  }, [categoryParam, epiweek]);

  const categoryLabel = useMemo(() => {
    if (!selectedCategories.length) return '';
    if (metaQ.data?.categories.length && selectedCategories.length === metaQ.data.categories.length) {
      return 'All Diseases';
    }
    if (selectedCategories.length === 1) {
      return metaQ.data?.categories.find((c) => c.id === selectedCategories[0])?.label ?? selectedCategories[0];
    }
    return `${selectedCategories.length} Diseases Selected`;
  }, [selectedCategories, metaQ.data]);

  const unmatchedDataPcodes = useMemo(
    () => new Set((joinResult?.unmatchedDataRows ?? []).map((r) => r.pcode)),
    [joinResult],
  );
  const unmatchedCount = joinResult?.unmatchedDataRows.length ?? 0;
  const activeProvisional = joinResult?.provisionalActiveRows ?? [];
  const scaleModeLabel = SCALE_MODE_OPTIONS.find((o) => o.value === scaleMode)?.label ?? '';

  const provinceOptions = useMemo(
    () => [{ value: '', label: 'All provinces' }, ...(metaQ.data?.provinces ?? []).map((p) => ({ value: p.name, label: p.name }))],
    [metaQ.data],
  );
  const categoryOptions = useMemo(
    () => (metaQ.data?.categories ?? []).map((c) => ({ value: c.id, label: c.label })),
    [metaQ.data],
  );
  const sourceOptions = useMemo(() => sourceDefs.map((s) => ({ value: s.id, label: s.label })), [sourceDefs]);

  // Jurisdiction masking (Issue 6): a province-scoped source's out-of-
  // mandate districts are rendered as neutral background by MapView, and
  // excluded from the sparse-week count below (they were never expected
  // to report — that's not "sparse", it's out of scope).
  const jurisdictionProvinces = activeSourceDef?.provinces ?? null;
  const relevantFeatures = useMemo(
    () => (jurisdictionProvinces ? features.filter((f) => jurisdictionProvinces.includes(f.province)) : features),
    [features, jurisdictionProvinces],
  );
  const reportedThisWeekCount = useMemo(
    () => relevantFeatures.filter((f) => f.value_status === 'reported' || f.value_status === 'zero').length,
    [relevantFeatures],
  );
  const totalRelevantCount = relevantFeatures.length;
  const cumulativeCount = useMemo(() => relevantFeatures.filter((f) => f.is_cumulative).length, [relevantFeatures]);

  // Provenance banner (Issue 5): "[Source] · [Scope] · [Epiweek] · [Note]".
  const provenanceSourceName =
    sourceId === ALL_SOURCES_ID ? 'All sources' : (activeSourceDef?.label.split(' (')[0] ?? sourceId);
  const provenanceScope = activeSourceDef?.scopeLabel ?? 'National (all sources)';
  const provenanceNote = categoryLabel ? `Focusing ${categoryLabel}` : 'Loading category…';

  if (metaQ.isLoading) {
    return (
      <div data-chip-root className="flex h-[calc(100vh-3rem)] flex-col gap-3 p-4">
        <Skeleton className="h-10 w-72" />
        <Skeleton className="h-14 w-full" />
        <Skeleton className="min-h-0 flex-1 w-full" />
      </div>
    );
  }
  if (metaQ.isError) {
    return (
      <div data-chip-root className="p-4">
        <div className="rounded-md border border-risk-high/30 bg-risk-high-wash p-4 text-body text-risk-high">
          Failed to load metadata: {String(metaQ.error)}
        </div>
      </div>
    );
  }

  return (
    <div data-chip-root className="relative flex h-[calc(100vh-3rem)] min-h-0 flex-col gap-3 overflow-hidden p-4 text-ink">
      {/* ---- header: identity + view/style toggles ---------------------- */}
      <header className="flex flex-none flex-wrap items-start justify-between gap-3">
        <div>
          <p className="text-small font-black uppercase tracking-[0.08em] text-accent-ink">National risk landscape</p>
          {/* h2, not h1 — TopBar already renders the page's one real h1
              ("Map"); this stays as a more specific subtitle, not a
              second top-level heading (duplicate-heading bug fixed
              2026-09-14 — see TrendsScreen/ForecastScreen/etc. for the
              same fix where the screen's own title text was simply
              redundant with TopBar's instead of more specific). */}
          <h2 className="text-h1 text-ink">District-wise disease intensity</h2>
          <p className="text-body text-ink-muted">
            <span className="font-semibold text-ink-2">{provenanceSourceName}</span> · {provenanceScope} ·{' '}
            {epiweek ? formatEpiWeekLabel(epiweek) : '—'} · {provenanceNote}
          </p>
          {cumulativeCount > 0 && (
            <p className="mt-0.5 text-small text-accent-ink">
              ℹ️ {cumulativeCount} district{cumulativeCount === 1 ? '' : 's'} show a{' '}
              <strong>cumulative year-to-date total</strong> this week, not a single-week count — see hover/tooltip
              for each district&apos;s exact week range.
            </p>
          )}
        </div>
        <div className="flex flex-wrap items-center gap-2">
          {viewMode === 'map' && (
            <SegmentedControl
              aria-label="Map display mode"
              value={styleMode}
              onChange={setStyleMode}
              options={STYLE_MODE_OPTIONS}
            />
          )}
          <SegmentedControl aria-label="View" value={viewMode} onChange={setViewMode} options={[...VIEW_MODE_OPTIONS]} />
        </div>
      </header>

      {/* ---- filter toolbar ---------------------------------------------- */}
      <div className="flex flex-none flex-wrap items-end gap-3 rounded-md border border-border/10 bg-surface-sunk p-3">
        <MultiSelect
          label="Disease / syndrome"
          selectedValues={selectedCategories}
          onChange={setSelectedCategories}
          options={categoryOptions}
          className="min-w-[18rem]"
        />
        <Select
          label="Data source"
          value={sourceId}
          onChange={(e) => handleSourceChange(e.target.value)}
          options={sourceOptions}
          className="max-w-[16rem]"
        />
        <Select
          label="Province"
          value={province ?? ''}
          onChange={(e) => setProvince(e.target.value || null)}
          options={provinceOptions}
          className="max-w-[12rem]"
        />
        <div className="flex flex-col gap-1">
          <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">Colour scale</span>
          <SegmentedControl aria-label="Colour scale mode" value={scaleMode} onChange={setScaleMode} options={SCALE_MODE_OPTIONS} />
        </div>
        <div className="flex min-w-[16rem] flex-1 flex-col gap-1">
          <span className="text-small font-bold uppercase tracking-[0.08em] text-muted">
            {epiweek ? formatEpiWeekLabel(epiweek) : 'Epi week'}
          </span>
          <div className="flex items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              aria-label={playing ? 'Pause week animation' : 'Play week animation'}
              onClick={() => setPlaying((p) => !p)}
            >
              {playing ? '❚❚' : '▶'}
            </Button>
            <div className="relative h-4 flex-1">
              {/* Reporting-gap overlay (Issue 3): hatched/dimmed segments drawn
                  under the slider track so a 25-week hole never looks like
                  continuous coverage. Positions are relative to the *active
                  source's* clamped [sliderMinIndex, sliderMaxIndex] window,
                  same domain the range input itself uses. */}
              <div className="pointer-events-none absolute inset-x-0 top-1/2 z-10 h-2.5 -translate-y-1/2 overflow-hidden rounded-full">
                {coverageGaps.map((gap) => {
                  const start = Math.max(gap.startIndex, sliderMinIndex);
                  const end = Math.min(gap.endIndex, sliderMaxIndex);
                  if (start > end) return null;
                  const span = Math.max(sliderMaxIndex - sliderMinIndex, 1);
                  const left = ((start - sliderMinIndex) / span) * 100;
                  const width = Math.max(((end - start + 1) / span) * 100, 0.6);
                  return (
                    <div
                      key={gap.startWeek}
                      className="pointer-events-auto absolute top-0 h-full cursor-help"
                      style={{
                        left: `${left}%`,
                        width: `${width}%`,
                        background:
                          'repeating-linear-gradient(45deg, rgba(154,165,177,0.85) 0 3px, rgba(255,255,255,0.9) 3px 6px)',
                      }}
                      title={gapTooltip(gap)}
                    />
                  );
                })}
              </div>
              <input
                type="range"
                aria-label="Epi week"
                min={sliderMinIndex}
                max={sliderMaxIndex}
                step={1}
                value={weekIndex}
                onChange={(e) => setWeekIndex(Number(e.target.value))}
                style={{ accentColor: 'rgb(var(--color-accent-ink))' }}
                className="relative h-2 w-full"
              />
            </div>
            <span className="w-12 flex-none text-small text-ink-muted">{epiweek ? formatEpiWeekShort(epiweek) : ''}</span>
          </div>
          {activeGap && (
            <p className="text-small font-semibold text-risk-med">
              ⚠ This week falls inside a reporting gap — {gapTooltip(activeGap)}.
            </p>
          )}
        </div>
        <div className="flex flex-none flex-col items-end gap-1 text-small">
          {mapQ.isFetching ? (
            <span className="flex items-center gap-1.5 font-semibold text-accent-ink">
              <span className="inline-block h-3 w-3 animate-spin rounded-full border-2 border-accent-ink border-t-transparent" />
              Loading district data…
            </span>
          ) : (
            <span className={cn('text-ink-muted', reportedThisWeekCount < totalRelevantCount * 0.5 && 'font-semibold text-risk-med')}>
              {reportedThisWeekCount} of {totalRelevantCount} district{totalRelevantCount === 1 ? '' : 's'} reported this week
            </span>
          )}
        </div>
      </div>

      {/* ---- legend (always visible, explains all four states in words) - */}
      <Legend categoryLabel={categoryLabel} scaleMode={scaleMode} maxValue={maxDisplayValue} className="flex-none" />

      {!geoError && unmatchedCount > 0 && !mismatchDismissed && (
        <div className="flex flex-none items-center justify-between gap-3 rounded-md border border-risk-high/30 bg-risk-high-wash px-3 py-2 text-small text-risk-high">
          <span>
            {unmatchedCount} district row{unmatchedCount === 1 ? '' : 's'} could not be mapped to map geometry.
            See Table view for unmapped records.
          </span>
          <button
            type="button"
            onClick={() => setMismatchDismissed(true)}
            className="flex-none rounded px-2 py-1 font-semibold hover:bg-risk-high/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          >
            Dismiss
          </button>
        </div>
      )}

      {!geoError && activeProvisional.length > 0 && !mismatchDismissed && (
        <div className="flex flex-none items-center justify-between gap-3 rounded-md border border-accent/30 bg-accent-wash px-3 py-2 text-small text-accent-ink">
          <span>
            <strong>Provisional district data active:</strong> {activeProvisional.map((r) => `${r.district} (${r.value?.toLocaleString() ?? 0} cases)`).join(', ')} (post-2022 splits). Visualized on parent territory boundaries; individual district rows available in Table view.
          </span>
          <button
            type="button"
            onClick={() => setMismatchDismissed(true)}
            className="flex-none rounded px-2 py-1 font-semibold hover:bg-accent/10 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus"
          >
            Dismiss
          </button>
        </div>
      )}
      {geoError && (
        <div className="flex-none rounded-md border border-risk-high/30 bg-risk-high-wash px-3 py-2 text-small text-risk-high">
          Geometry failed to load: {geoError}
        </div>
      )}

      {/* ---- main content: only this region scrolls (table/ranked list) - */}
      <div className="flex min-h-0 flex-1 gap-3">
        {viewMode === 'map' && (
          <>
            <div className="relative min-h-0 flex-[3] overflow-hidden rounded-md border border-border/10 bg-surface">
              <MapView
                geojson={geojson}
                joinProperty={joinProperty}
                features={features}
                categoryLabel={categoryLabel}
                scaleMode={scaleMode}
                styleMode={styleMode}
                provinceFilter={province}
                selectedPcode={selectedPcode}
                onSelectDistrict={setSelectedPcode}
                onHoverChange={setLastHover}
                jurisdictionProvinces={jurisdictionProvinces}
              />
            </div>
            <RankedList
              categoryLabel={categoryLabel}
              epiweekLabel={epiweek ? formatEpiWeekLabel(epiweek) : ''}
              items={topQ.data?.items ?? []}
              loading={topQ.isFetching}
              onSelectDistrict={setSelectedPcode}
              lastHover={lastHover}
            />
          </>
        )}
        {viewMode === 'table' && (
          <DataTableView
            features={features}
            categoryLabel={categoryLabel}
            epiweekLabel={epiweek ? formatEpiWeekLabel(epiweek) : ''}
            scaleModeLabel={scaleModeLabel}
            unmatchedPcodes={unmatchedDataPcodes}
            onSelectDistrict={setSelectedPcode}
          />
        )}
      </div>

      {selectedPcode && selectedCategories.length > 0 && (
        <DistrictPanel
          pcode={selectedPcode}
          category={selectedCategories[0]}
          categoryLabel={categoryLabel}
          source={apiSource}
          onClose={() => setSelectedPcode(null)}
        />
      )}
    </div>
  );
}

function RankedList({
  categoryLabel,
  epiweekLabel,
  items,
  loading,
  onSelectDistrict,
  lastHover,
}: {
  categoryLabel: string;
  epiweekLabel: string;
  items: Array<{ pcode: string; district: string; value: number }>;
  loading: boolean;
  onSelectDistrict: (pcode: string) => void;
  lastHover: HoverInfo | null;
}) {
  return (
    <aside className="flex min-h-0 w-72 flex-none flex-col gap-2 overflow-y-auto rounded-md border border-border/10 bg-surface p-3">
      <div>
        <h2 className="text-h3 text-ink">Highest risk</h2>
        <p className="text-small text-ink-muted">
          {categoryLabel} · {epiweekLabel} · reported cases only (not-reported / rank-censored districts are never
          ranked as if they were zero)
        </p>
      </div>
      {loading && (
        <div className="flex flex-col gap-2">
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
          <Skeleton className="h-8 w-full" />
        </div>
      )}
      {!loading && items.length === 0 && (
        <p className="text-body text-ink-muted">No district reported a case count for this category this week.</p>
      )}
      {!loading && items.length > 0 && (
        <ol className="flex flex-col gap-1">
          {items.map((item, i) => {
            const isHovered = lastHover?.district === item.district;
            return (
              <li key={item.pcode}>
                <button
                  type="button"
                  onClick={() => onSelectDistrict(item.pcode)}
                  className={cn(
                    'flex w-full items-center justify-between gap-2 rounded px-2 py-1.5 text-left text-body',
                    'hover:bg-accent-wash focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-focus',
                    isHovered && 'bg-accent-wash',
                  )}
                >
                  <span className="flex items-center gap-2 truncate">
                    <span className="flex-none text-small font-black text-muted">{i + 1}</span>
                    <span className="truncate font-semibold text-ink-2">{item.district}</span>
                  </span>
                  <span className="flex-none font-bold tabular-nums text-ink">{item.value.toLocaleString()}</span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
      {!loading && items.length > 0 && (
        <p className="mt-auto pt-2 text-small text-muted">
          Source: <code className="rounded bg-surface-sunk px-1">/api/top</code> — excludes not-reported and
          rank-censored districts by contract.
        </p>
      )}
    </aside>
  );
}
