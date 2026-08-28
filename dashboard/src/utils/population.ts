// Client-side population lookup — fallback ONLY for when /api/map omits
// `population`/`rate_per_100k` on a feature (see api/types.ts's
// MapFeatureValue doc). The backend field always wins when present; this
// module never overrides a real backend value, and it never coerces a
// genuinely unknown population to 0 — null propagates as null so the
// "Rate / 100k" colour mode can render an honest "no population data"
// state instead of a fabricated low rate.
//
// Source file: public/geo/population.json, written by
// scripts/sync-population.mjs from ../geo/district_gazetteer.csv (keyed by
// the same `pcode` join key used everywhere else in the dashboard).
import { useEffect, useState } from 'react';
import { POPULATION_URL } from '../config';

export interface PopulationEntry {
  population: number | null;
  census_year: number | null;
  source: string | null;
}

type PopulationTable = Record<string, PopulationEntry>;

let cache: PopulationTable | null = null;
let loadingPromise: Promise<PopulationTable> | null = null;
let warnedLoadFailure = false;

/** Fetches (once, memoized) and caches public/geo/population.json. Safe to
 * call repeatedly — subsequent calls return the same cached table/promise.
 * Resolves to an empty table (never throws) if the file is missing or
 * unparsable, since this is a fallback path — its own failure must not
 * break the primary backend-driven rendering. */
export async function loadPopulationTable(): Promise<PopulationTable> {
  if (cache) return cache;
  if (loadingPromise) return loadingPromise;
  loadingPromise = fetch(POPULATION_URL)
    .then((res) => {
      if (!res.ok) throw new Error(`${res.status} ${res.statusText}`);
      return res.json() as Promise<PopulationTable>;
    })
    .then((data) => {
      cache = data;
      return data;
    })
    .catch((err) => {
      if (!warnedLoadFailure) {
        // eslint-disable-next-line no-console
        console.warn(
          `[CHIP population] Could not load ${POPULATION_URL} (${err instanceof Error ? err.message : String(err)}) — ` +
            'Rate/100k will rely solely on the backend\'s population field, which may be null for more districts than usual.',
        );
        warnedLoadFailure = true;
      }
      cache = {};
      return cache;
    });
  return loadingPromise;
}

/** Synchronous lookup against whatever is currently cached — returns null
 * (not "loading", not 0) both before the table has loaded and for a pcode
 * genuinely absent from the gazetteer. Callers that need to know whether
 * the table has finished loading should use usePopulationTableLoaded(). */
export function getPopulationEntrySync(pcode: string): PopulationEntry | null {
  if (!cache) return null;
  return cache[pcode] ?? null;
}

/** Resolves a district's population: the backend's `population` field
 * always wins when it's a real number. Only when the backend omits the
 * field entirely (undefined) does this fall back to the client-side
 * gazetteer lookup. A backend `population: null` (genuinely no census
 * figure — e.g. a provisional post-2022 split district) is a real,
 * authoritative answer and is respected as null, NOT overridden by a
 * client-side guess. */
export function resolvePopulation(pcode: string, backendPopulation: number | null | undefined): number | null {
  if (backendPopulation === null) return null;
  if (typeof backendPopulation === 'number') return backendPopulation;
  return getPopulationEntrySync(pcode)?.population ?? null;
}

/** Resolves a district's cases-per-100k rate for the given value: the
 * backend's `rate_per_100k` always wins when present (even when null — a
 * backend-declared null means population is known to be absent, which is
 * authoritative). Only computes a client-side rate when the backend
 * omitted the field entirely, and only for reported/zero rows with a real,
 * positive resolved population. Never returns 0 as a stand-in for
 * "unknown" — returns null in every case where the true rate can't be
 * computed honestly. */
export function resolveRatePer100k(
  pcode: string,
  value: number | null,
  valueStatus: string,
  backendPopulation: number | null | undefined,
  backendRate: number | null | undefined,
): number | null {
  if (backendRate !== undefined) return backendRate;
  if (valueStatus !== 'reported' && valueStatus !== 'zero') return null;
  if (value === null) return null;
  const pop = resolvePopulation(pcode, backendPopulation);
  if (pop === null || pop <= 0) return null;
  return (value / pop) * 100000;
}

/** React hook: triggers the (memoized) load once on mount and re-renders
 * when it settles, so a component using the sync lookup above can know
 * when it's safe to expect fallback data to be present. Returns true
 * immediately if the table is already cached from a prior mount. */
export function usePopulationTableLoaded(): boolean {
  const [loaded, setLoaded] = useState(cache !== null);
  useEffect(() => {
    if (cache !== null) {
      setLoaded(true);
      return;
    }
    let cancelled = false;
    loadPopulationTable().then(() => {
      if (!cancelled) setLoaded(true);
    });
    return () => {
      cancelled = true;
    };
  }, []);
  return loaded;
}
