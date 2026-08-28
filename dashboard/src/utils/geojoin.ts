import type { MapFeatureValue } from '../api/types';
import { GEOJSON_JOIN_PROPERTY_DEFAULT, GEOJSON_JOIN_PROPERTY_OVERRIDE } from '../config';

export interface GeoSyncMeta {
  source: string;
  joinProperty: string;
  syncedAt: string;
}

export interface MinimalGeoJson {
  type: 'FeatureCollection';
  features: Array<{ type: 'Feature'; properties: Record<string, unknown>; geometry: unknown; id?: unknown }>;
}

/** Resolves which GeoJSON feature property to join on: an explicit env
 * override wins, otherwise we trust what scripts/sync-geo.mjs detected
 * about the file it copied (public/geo/meta.json), otherwise the built-in
 * default. */
export async function resolveJoinProperty(): Promise<string> {
  if (GEOJSON_JOIN_PROPERTY_OVERRIDE) return GEOJSON_JOIN_PROPERTY_OVERRIDE;
  try {
    const res = await fetch('/geo/meta.json');
    if (res.ok) {
      const meta: GeoSyncMeta = await res.json();
      if (meta.joinProperty) return meta.joinProperty;
    }
  } catch {
    // ignore — fall through to default
  }
  return GEOJSON_JOIN_PROPERTY_DEFAULT;
}

function normalizeKey(v: unknown): string {
  return String(v ?? '')
    .trim()
    .toLowerCase()
    .replace(/\s+/g, ' ');
}

export const PROVISIONAL_PARENT_MAP: Record<string, { parentPcode: string; parentName: string; note: string }> = {
  PK217A: { parentPcode: 'PK217', parentName: 'Lasbela', note: 'Split from Lasbela (post-2022)' },
  PK213A: { parentPcode: 'PK213', parentName: 'Khuzdar', note: 'Split from Khuzdar (post-2022)' },
  PK530A: { parentPcode: 'PK530', parentName: 'South Waziristan', note: 'Upper split of South Waziristan (post-2022)' },
  PK530B: { parentPcode: 'PK530', parentName: 'South Waziristan', note: 'Lower split of South Waziristan (post-2022)' },
};

export interface JoinResult {
  /** pcode (or join-key value) -> feature */
  matchedFeatureKeys: Set<string>;
  /** data rows whose key had no matching polygon and is NOT a known provisional district */
  unmatchedDataRows: MapFeatureValue[];
  /** provisional district rows (Hub, Surab, SW Upper/Lower) that have active reported data this week */
  provisionalActiveRows: MapFeatureValue[];
  /** polygons whose key had no matching data row */
  unmatchedGeoFeatureNames: string[];
}

/** Computes the join between API map features and GeoJSON polygons on a
 * given property, without mutating either. Matching is done on the raw key
 * first, falling back to a normalized (trimmed/lowercased) comparison so
 * minor casing/whitespace differences between sources don't produce noisy
 * false mismatches — a real spelling difference will still show up. */
export function computeJoin(geojson: MinimalGeoJson, joinProperty: string, features: MapFeatureValue[]): JoinResult {
  const geoKeys = new Map<string, string>(); // normalized -> raw
  const geoKeysRaw = new Set<string>();
  for (const f of geojson.features) {
    const raw = String(f.properties[joinProperty] ?? '');
    geoKeysRaw.add(raw);
    geoKeys.set(normalizeKey(raw), raw);
  }

  const dataKeyField: keyof MapFeatureValue = joinProperty === 'pcode' ? 'pcode' : 'district';

  const matchedFeatureKeys = new Set<string>();
  const unmatchedDataRows: MapFeatureValue[] = [];
  const provisionalActiveRows: MapFeatureValue[] = [];

  for (const row of features) {
    const key = String(row[dataKeyField]);
    if (geoKeysRaw.has(key)) {
      matchedFeatureKeys.add(key);
    } else if (geoKeys.has(normalizeKey(key))) {
      matchedFeatureKeys.add(geoKeys.get(normalizeKey(key))!);
    } else {
      const isProvisional = Boolean(PROVISIONAL_PARENT_MAP[key]);
      if (isProvisional) {
        // Only count as active provisional if it has reported or zero data (not not_reported in historical weeks)
        if (row.value_status === 'reported' || row.value_status === 'zero') {
          provisionalActiveRows.push(row);
        }
      } else {
        unmatchedDataRows.push(row);
      }
    }
  }

  const dataKeysRaw = new Set(features.map((r) => String(r[dataKeyField])));
  const dataKeysNorm = new Set(features.map((r) => normalizeKey(r[dataKeyField])));
  const unmatchedGeoFeatureNames: string[] = [];
  for (const raw of geoKeysRaw) {
    if (!dataKeysRaw.has(raw) && !dataKeysNorm.has(normalizeKey(raw))) {
      unmatchedGeoFeatureNames.push(raw);
    }
  }

  return { matchedFeatureKeys, unmatchedDataRows, provisionalActiveRows, unmatchedGeoFeatureNames };
}

/** Logs a clear, actionable console warning about join mismatches. Safe to
 * call every time data changes — it no-ops quietly when everything matches. */
export function logJoinMismatch(result: JoinResult, joinProperty: string): void {
  const { unmatchedDataRows, unmatchedGeoFeatureNames, provisionalActiveRows } = result;
  if (unmatchedDataRows.length === 0 && unmatchedGeoFeatureNames.length === 0 && provisionalActiveRows.length === 0) return;
  // eslint-disable-next-line no-console
  console.info(
    `[CHIP map] Join details for property "${joinProperty}":\n` +
      (provisionalActiveRows.length > 0
        ? `  ${provisionalActiveRows.length} provisional district(s) active this week: ` +
          `${provisionalActiveRows.map((r) => `${r.pcode}/${r.district} (${r.value} cases)`).join(', ')}\n`
        : '') +
      (unmatchedDataRows.length > 0
        ? `  ${unmatchedDataRows.length} genuine unmapped data row(s): ` +
          `${unmatchedDataRows.map((r) => `${r.pcode}/${r.district}`).join(', ')}\n`
        : ''),
  );
}

