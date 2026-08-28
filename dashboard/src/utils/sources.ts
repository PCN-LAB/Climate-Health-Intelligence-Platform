// Data-source selector support (spec Issue C): PITB-DSS (Punjab 2015-2018),
// NIH-IDSR (national 2021-2026), DHIS-2 (Punjab), AJK, plus "All sources".
//
// Three-tier fallback for the real per-source date bounds, from most to
// least authoritative:
//   1. `/api/meta.sources` (SourceMeta[]) — NOW LIVE (verified 2026-08-28).
//      Real field names are `min_week`/`max_week` (not `min_epiweek`/
//      `max_epiweek`), plus a server-computed `scope_label` and
//      `provinces[]` that are preferred over the client's KNOWN_SOURCES
//      guess below. Live values: NIH 2021-W25..2026-W12 (National, default
//      2026-W12), PITB-DSS 2015-W12..2018-W26 (Punjab, default 2018-W26),
//      DHIS 2021-W27..2024-W27 (Punjab), AJK 2026-W18..2026-W20 (Azad
//      Kashmir).
//   2. `/api/quality.epiweek_coverage_by_source` — ALREADY LIVE today
//      (backend/app/modules/quality/service.py's real `coverage` query).
//      Used whenever (1) is absent.
//   3. A static table mirroring those same measured values, used only if
//      both API calls fail outright (e.g. /api/quality errors) — logged
//      once via console.warn since that indicates something is actually
//      broken, not just "backend hasn't shipped the new field yet".
import type { MetaResponse, QualityResponse } from '../api/types';

export interface SourceDef {
  /** 'ALL' for the synthetic "All sources" option, otherwise the raw
   * backend `source` value (e.g. "NIH", "PITB-DSS", "DHIS"). */
  id: string;
  label: string;
  scopeLabel: string;
  minEpiweek: string;
  maxEpiweek: string;
  defaultEpiweek: string;
  /** Province names (matching /api/meta provinces[].name) this source has a
   * reporting mandate for, or null for national/no restriction. */
  provinces: string[] | null;
  /** True when bounds came from the tier-3 static fallback rather than a
   * live API response — surfaced so the UI can note it if useful. */
  isFallbackBounds: boolean;
}

interface KnownSource {
  friendlyName: string;
  scopeLabel: string;
  provinces: string[] | null;
}

const KNOWN_SOURCES: Record<string, KnownSource> = {
  NIH: { friendlyName: 'NIH-IDSR', scopeLabel: 'National', provinces: null },
  'PITB-DSS': { friendlyName: 'PITB-DSS', scopeLabel: 'Punjab Province', provinces: ['Punjab'] },
  DHIS: { friendlyName: 'DHIS-2', scopeLabel: 'Punjab Province', provinces: ['Punjab'] },
  AJK: { friendlyName: 'AJK', scopeLabel: 'Azad Kashmir Province', provinces: ['Azad Kashmir'] },
};

/** The 4 required selector entries, in display order (All sources + these
 * 4 real sources). */
const SELECTOR_SOURCE_IDS = ['NIH', 'PITB-DSS', 'DHIS', 'AJK'];

/** Tier-3 static fallback — same values measured live from the running
 * backend's /api/quality on 2026-08-28. Only used if both /api/meta.sources
 * and /api/quality are unavailable. */
const STATIC_FALLBACK_BOUNDS: Record<string, { min: string; max: string }> = {
  NIH: { min: '2021-W25', max: '2026-W12' },
  'PITB-DSS': { min: '2015-W03', max: '2018-W26' },
  DHIS: { min: '2021-W27', max: '2024-W27' },
  AJK: { min: '2026-W18', max: '2026-W20' },
};

let warnedFallback = false;

function weekYear(w: string): string {
  const m = /^(\d{4})-W\d{2}$/.exec(w);
  return m ? m[1] : w;
}

function friendlyLabel(id: string, min: string, max: string, liveScopeLabel?: string): string {
  const known = KNOWN_SOURCES[id];
  const name = known?.friendlyName ?? id;
  const scope = liveScopeLabel ?? known?.scopeLabel ?? 'Unknown scope';
  const yMin = weekYear(min);
  const yMax = weekYear(max);
  const years = yMin === yMax ? yMin : `${yMin}–${yMax}`;
  return `${name} (${scope} ${years})`;
}

export const ALL_SOURCES_ID = 'ALL';

/**
 * Builds the ordered selector list: All sources, then the 3 real sources
 * with the best bounds available (see module doc for the fallback tiers).
 */
export function buildSourceDefs(meta: MetaResponse | undefined, quality: QualityResponse | undefined): SourceDef[] {
  const weeks = meta?.weeks ?? [];
  const boundsById = new Map<
    string,
    { min: string; max: string; defaultWeek?: string | null; scopeLabel?: string; provinces?: string[] }
  >();

  if (meta?.sources && meta.sources.length > 0) {
    for (const s of meta.sources) {
      boundsById.set(s.id, {
        min: s.min_week,
        max: s.max_week,
        defaultWeek: s.default_epiweek,
        scopeLabel: s.scope_label,
        provinces: s.provinces?.map((p) => p.province),
      });
    }
  } else if (quality?.epiweek_coverage_by_source && quality.epiweek_coverage_by_source.length > 0) {
    for (const s of quality.epiweek_coverage_by_source) {
      boundsById.set(s.source, { min: s.min_week, max: s.max_week });
    }
  } else {
    if (!warnedFallback) {
      // eslint-disable-next-line no-console
      console.warn(
        '[CHIP sources] Neither /api/meta.sources nor /api/quality.epiweek_coverage_by_source is available — ' +
          'falling back to a static, possibly-stale source date range table. Source clamping/labels may not ' +
          'reflect the live dataset.',
      );
      warnedFallback = true;
    }
  }

  const defs: SourceDef[] = [];

  const allMin = weeks[0];
  const allMax = weeks[weeks.length - 1];
  if (allMin && allMax) {
    defs.push({
      id: ALL_SOURCES_ID,
      label: 'All sources',
      scopeLabel: 'National (all sources)',
      minEpiweek: allMin,
      maxEpiweek: allMax,
      defaultEpiweek: meta?.default_epiweek ?? allMax,
      provinces: null,
      isFallbackBounds: false,
    });
  }

  for (const id of SELECTOR_SOURCE_IDS) {
    const known = KNOWN_SOURCES[id];
    const live = boundsById.get(id);
    const fallback = STATIC_FALLBACK_BOUNDS[id];
    const min = live?.min ?? fallback?.min;
    const max = live?.max ?? fallback?.max;
    if (!min || !max) continue; // genuinely nothing known about this source — omit rather than fabricate
    defs.push({
      id,
      label: friendlyLabel(id, min, max, live?.scopeLabel),
      scopeLabel: live?.scopeLabel ?? known?.scopeLabel ?? 'Unknown scope',
      minEpiweek: min,
      maxEpiweek: max,
      defaultEpiweek: live?.defaultWeek ?? max,
      provinces: live?.provinces ?? known?.provinces ?? null,
      isFallbackBounds: !live,
    });
  }

  return defs;
}

export interface CoverageGap {
  startIndex: number;
  endIndex: number;
  startWeek: string;
  endWeek: string;
}

/**
 * Finds contiguous runs of weeks (by index into `weeks`) not covered by ANY
 * real, non-synthetic source's [min,max] window — e.g. the ~2.5-year
 * PITB(2018)->NIH(2021) reporting gap, and any trailing climate-only tail
 * past the newest disease week. Runs shorter than 2 weeks are dropped as
 * noise (a single missing week at a source boundary isn't the "gap" the UI
 * needs to call out). String comparison on "YYYY-Www" is safe here: fixed
 * width, zero-padded, so lexicographic order matches chronological order.
 */
export function computeCoverageGaps(weeks: string[], sourceDefs: SourceDef[]): CoverageGap[] {
  const realSources = sourceDefs.filter((s) => s.id !== ALL_SOURCES_ID);
  if (realSources.length === 0 || weeks.length === 0) return [];

  const covered = weeks.map((w) => realSources.some((s) => w >= s.minEpiweek && w <= s.maxEpiweek));

  // Only flag gaps *within* the overall disease-covered span, plus a
  // trailing tail past the newest disease week (climate-only weeks) — a
  // leading tail before the earliest disease week shouldn't occur given the
  // real dataset, but the same logic handles it if it ever does.
  const gaps: CoverageGap[] = [];
  let runStart = -1;
  for (let i = 0; i < weeks.length; i++) {
    if (!covered[i]) {
      if (runStart === -1) runStart = i;
    } else if (runStart !== -1) {
      if (i - runStart >= 2) gaps.push({ startIndex: runStart, endIndex: i - 1, startWeek: weeks[runStart], endWeek: weeks[i - 1] });
      runStart = -1;
    }
  }
  if (runStart !== -1 && weeks.length - runStart >= 2) {
    gaps.push({ startIndex: runStart, endIndex: weeks.length - 1, startWeek: weeks[runStart], endWeek: weeks[weeks.length - 1] });
  }
  return gaps;
}

/** Human sentence for a gap's tooltip. */
export function gapTooltip(gap: CoverageGap): string {
  const nWeeks = gap.endIndex - gap.startIndex + 1;
  return `No disease surveillance data, ${gap.startWeek} → ${gap.endWeek}, ${nWeeks} week${nWeeks === 1 ? '' : 's'}`;
}

/**
 * Resolves reporting gaps for the slider's gap indicator, preferring the
 * live, backend-computed `/api/meta.reporting_gaps` (verified 2026-08-28:
 * 8 gaps, largest 2020-W53→2021-W24 at 25 weeks — the PITB→NIH break; note
 * several other gaps sit *inside* a single source's own span, e.g.
 * 2022-W05..2022-W08 is inside NIH's own 2021-2026 window, so this is
 * strictly more accurate than inferring gaps purely from source min/max
 * bounds). Falls back to computeCoverageGaps() when the backend hasn't
 * shipped the field. Gap weeks not found in `weeks` (shouldn't happen given
 * the real dataset) are dropped rather than guessed at.
 */
export function resolveCoverageGaps(
  meta: import('../api/types').MetaResponse | undefined,
  weeks: string[],
  sourceDefs: SourceDef[],
): CoverageGap[] {
  if (meta?.reporting_gaps && meta.reporting_gaps.length > 0) {
    const gaps: CoverageGap[] = [];
    for (const g of meta.reporting_gaps) {
      const startIndex = weeks.indexOf(g.start_week);
      const endIndex = weeks.indexOf(g.end_week);
      if (startIndex === -1 || endIndex === -1 || endIndex < startIndex) continue;
      gaps.push({ startIndex, endIndex, startWeek: g.start_week, endWeek: g.end_week });
    }
    if (gaps.length > 0) return gaps;
  }
  return computeCoverageGaps(weeks, sourceDefs);
}
