// Colorblind-safe sequential ramp (viridis-family, per subsystem-06 §3.5's
// accessibility guidance) for the choropleth, plus explicit, distinct
// treatments for "zero" and "not reported" so they are never confused with
// a low value on the same ramp.

/** Viridis-ish 6-stop ramp, low -> high. */
export const SEQUENTIAL_RAMP: string[] = [
  '#f7fbef',
  '#c9e6b9',
  '#7fcdbb',
  '#2ca7c2',
  '#2166ac',
  '#0b3766',
];

/** A true zero-case report: distinct fully white area, NOT missing data
 * (shows pure white when data is confirmed 0 cases and data is NOT missing). */
export const ZERO_COLOR = '#ffffff';

/** Not reported: mid-grey, rendered with a hatch pattern on the map so it
 * reads as "we don't know", not as any position on the value scale. */
export const NOT_REPORTED_COLOR = '#9aa5b1';

/** Rank-censored (NIH top-N table truncation — see
 * docs/FINDING-rank-censoring.md): the district DID report, but this
 * category didn't rank into the published table, so the true value is
 * bounded but unknown. Distinct amber/ochre hue (neither the "we have no
 * idea" grey of not-reported nor a position on the case-count ramp) with
 * its own cross-hatch pattern so it reads as "reported, but truncated",
 * a different epistemic state from NR. */
export const RANK_CENSORED_COLOR = '#c98a1f';

/** "Rate / 100k" mode only: the district DID report a real case count, but
 * no census population figure exists for it (5 districts as of 2026-08-28
 * — Darel, Gupis-Yasin, Rondu, Surab, Tangir — all provisional post-2022
 * splits with no gazetteer population yet). A rate cannot honestly be
 * computed, so this renders as its own dotted pattern in a slate-blue hue
 * distinct from every other state: NOT the "we don't know if it reported"
 * grey of not-reported, NOT the amber of rank-censoring, and NEVER 0 or a
 * low position on the ramp (which would imply a low, known rate). */
export const NO_POPULATION_COLOR = '#5b7a99';

/** Hover/selection strokes are drawn as a colour line ON TOP OF a white
 * halo line (see MapView's LAYER_HALO/LAYER_HIGHLIGHT) so they read
 * clearly regardless of what's underneath — the palest ramp stop, the
 * darkest, the NR/RC patterns, or the flat zero grey. Blue vs red keeps
 * hover and selection unambiguous from each other, and neither hue
 * appears anywhere else on the map. */
export const HOVER_OUTLINE = '#0f62fe';
export const SELECTED_OUTLINE = '#da1e28';
export const OUTLINE_HALO = '#ffffff';
export const DEFAULT_OUTLINE = '#525252';
export const NO_DATA_COLOR = '#eef1f5';

/** Binning strategy for the choropleth ramp's stop positions:
 *  - 'linear': even steps from 0 to max. Simple, but when one district's
 *    count dominates (e.g. a single outbreak district in the thousands
 *    while most reporting districts are in the 1-10 range), every other
 *    district gets pushed into the ramp's palest few percent and reads as
 *    "basically white" — visually indistinguishable from a true zero.
 *  - 'log': stops spaced by log1p(value), so each order of magnitude (1,
 *    10, 100, 1000...) gets roughly equal visual weight on the ramp
 *    instead of equal absolute weight. This is the default for 'count' and
 *    'rate' modes specifically to fix the washing-out problem above: a
 *    1-4 case district now lands visibly past the palest stop rather than
 *    blending into it.
 *  - 'quantile': stops positioned at the actual observed values'
 *    percentiles (needs `sampleValues`), so ramp colour differences track
 *    the real distribution of this week's data rather than a fixed
 *    mathematical curve. Falls back to 'log' when too few distinct samples
 *    are provided to form meaningful quantile breaks.
 */
export type BinningMode = 'linear' | 'log' | 'quantile';

/** Which binning mode each scale mode uses by default. 'share' (0-100%)
 * is already a bounded, evenly-meaningful unit, so it stays linear; 'count'
 * and 'rate' are unbounded and skewed in real surveillance data, so they
 * get log binning. */
export function binningModeForScale(scaleMode: ScaleMode): BinningMode {
  return scaleMode === 'share' ? 'linear' : 'log';
}

/** Builds a MapLibre `interpolate` color-stop expression for a given
 * [min, max] domain against SEQUENTIAL_RAMP, using the given binning mode.
 * `sampleValues` (the actual per-district display values this week) is
 * only used by 'quantile' mode. */
export function buildColorStops(
  max: number,
  mode: BinningMode = 'linear',
  sampleValues?: Array<number | null>,
): Array<number | string> {
  const domainMax = Math.max(max, 1);
  const n = SEQUENTIAL_RAMP.length;
  const stops: Array<number | string> = [];

  if (mode === 'quantile' && sampleValues) {
    const sorted = sampleValues
      .filter((v): v is number => v !== null && Number.isFinite(v) && v >= 0)
      .sort((a, b) => a - b);
    // Need enough distinct data points to make quantile breaks meaningful;
    // otherwise fall through to log binning below.
    if (new Set(sorted).size >= n) {
      let prev = -1;
      for (let i = 0; i < n; i++) {
        const frac = i / (n - 1);
        const idx = Math.min(sorted.length - 1, Math.round(frac * (sorted.length - 1)));
        let v = sorted[idx];
        if (v <= prev) v = prev + 1e-6; // MapLibre interpolate stops must strictly increase
        stops.push(v, SEQUENTIAL_RAMP[i]);
        prev = v;
      }
      return stops;
    }
  }

  if (mode === 'log') {
    const logMax = Math.log1p(domainMax);
    let prev = -1;
    for (let i = 0; i < n; i++) {
      const frac = i / (n - 1);
      let v = Math.expm1(frac * logMax);
      if (v <= prev) v = prev + 1e-6;
      stops.push(v, SEQUENTIAL_RAMP[i]);
      prev = v;
    }
    return stops;
  }

  // linear (default / fallback)
  for (let i = 0; i < n; i++) {
    const v = (domainMax * i) / (n - 1);
    stops.push(v, SEQUENTIAL_RAMP[i]);
  }
  return stops;
}

/* ============================================================
   Scale modes
   ------------------------------------------------------------
   Per-capita ("rate") IS now offered: /api/map serves real `population`/
   `rate_per_100k` per district (verified live 2026-08-28), with
   src/utils/population.ts as a client-side fallback keyed off the same
   gazetteer the backend derives its own figures from — so a rate is never
   a fabricated denominator, and a genuinely unknown population renders as
   its own distinct "no population data" state rather than 0.
     - "count": the raw reported case count (or literal 0), exactly as
       published.
     - "share": that same count as a percentage of the sum of every
       REPORTED-OR-ZERO district's count for this category+week — i.e.
       "how much of this week's national total for this disease came
       from this district". Districts that are not_reported or
       rank_censored are excluded from both the numerator and the
       denominator (their true value is unknown, not zero), so the
       percentages describe only the observed subset — labelled as such
       in the legend/tooltip, never presented as a population rate.
     - "rate": cases per 100,000 population — reveals a different risk
       ranking than raw counts (e.g. at 2026-W12, Mirpur Khas has the
       highest raw count but Sujawal ranks #1 by rate at 172.1/100k). A
       row whose resolved population is unknown carries `resolvedRate:
       null`; callers (MapView) must render that as the distinct
       "no population data" state, never as 0 or a low ramp colour.
   ============================================================ */
export type ScaleMode = 'count' | 'share' | 'rate';

interface ScalableRow {
  value: number | null;
  value_status: string;
  /** Only meaningful in 'rate' mode — the resolved (backend-first,
   * client-gazetteer-fallback) cases-per-100k value. null means population
   * is genuinely unknown for this district; omit/undefined when not
   * computed (e.g. scale mode isn't 'rate'). */
  resolvedRate?: number | null;
}

/** Sum of every district's count for this category+week where a real
 * number is known (`reported` or `zero`). Rank-censored/not-reported
 * rows contribute nothing — their true value is unknown, not zero, so
 * including them at 0 would understate the total (the same mistake
 * docs/FINDING-rank-censoring.md warns against, just one level up). */
export function computeWeekTotal(features: ScalableRow[]): number {
  return features.reduce(
    (sum, f) => (f.value_status === 'reported' || f.value_status === 'zero' ? sum + (f.value ?? 0) : sum),
    0,
  );
}

/** The value actually driving the choropleth colour/circle-size for one
 * row, in the active scale mode's units. Returns null for the two
 * missing-data states — callers must never substitute 0 here, that is
 * exactly the COALESCE(value,0) bug the data-integrity rules forbid. */
export function computeDisplayValue(row: ScalableRow, scaleMode: ScaleMode, weekTotal: number): number | null {
  if (row.value_status !== 'reported' && row.value_status !== 'zero') return null;
  if (scaleMode === 'rate') return row.resolvedRate ?? null; // null = no population data, never 0
  const v = row.value ?? 0;
  if (scaleMode === 'share') return weekTotal > 0 ? (v / weekTotal) * 100 : 0;
  return v;
}

/** Domain max for the colour ramp / circle-radius scale, in the active
 * scale mode's units. Always >= 1 so a lone reported value still gets a
 * visible position on the ramp. */
export function computeMaxDisplayValue(features: ScalableRow[], scaleMode: ScaleMode): number {
  const total = computeWeekTotal(features);
  let max = 1;
  for (const f of features) {
    const d = computeDisplayValue(f, scaleMode, total);
    if (d !== null && d > max) max = d;
  }
  return max;
}

/** Formats a display value for legend/tooltip text, honest about units:
 * a real case count, an explicit "% of week total", or "/100k population". */
export function formatScaleValue(scaleMode: ScaleMode, value: number): string {
  if (scaleMode === 'share') return `${value.toFixed(1)}%`;
  if (scaleMode === 'rate') return `${value.toFixed(1)}/100k`;
  return Math.round(value).toLocaleString();
}

/** Draws a diagonal-hatch pattern used for "not reported" polygons so the
 * distinction survives print/greyscale, not just hue. Returns raw RGBA
 * pixel data suitable for map.addImage(). */
export function buildHatchPattern(size = 12): { width: number; height: number; data: Uint8Array } {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = 'rgba(154, 165, 177, 0.55)'; // NOT_REPORTED_COLOR-ish, translucent
  ctx.fillRect(0, 0, size, size);
  ctx.strokeStyle = 'rgba(90, 100, 112, 0.9)';
  ctx.lineWidth = 2;
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(size, 0);
  ctx.moveTo(-size / 4, size / 4);
  ctx.lineTo(size / 4, -size / 4);
  ctx.moveTo(size * 0.75, size * 1.25);
  ctx.lineTo(size * 1.25, size * 0.75);
  ctx.stroke();
  const imgData = ctx.getImageData(0, 0, size, size);
  return { width: size, height: size, data: new Uint8Array(imgData.data.buffer) };
}

/** Dotted pattern for "Rate/100k" mode's "no population data" state —
 * visually distinct from both hatch patterns above (dots, not lines) and
 * from the plain ZERO_COLOR fill, so a district that reported real cases
 * but has no census figure never reads as "confirmed zero risk" or "we
 * don't know if it reported". */
export function buildNoPopulationPattern(size = 12): { width: number; height: number; data: Uint8Array } {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = 'rgba(91, 122, 153, 0.35)'; // NO_POPULATION_COLOR-ish, translucent
  ctx.fillRect(0, 0, size, size);
  ctx.fillStyle = 'rgba(45, 70, 95, 0.9)';
  const r = Math.max(1, size / 8);
  for (const [cx, cy] of [
    [size * 0.25, size * 0.25],
    [size * 0.75, size * 0.75],
  ]) {
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fill();
  }
  const imgData = ctx.getImageData(0, 0, size, size);
  return { width: size, height: size, data: new Uint8Array(imgData.data.buffer) };
}

/** Cross-hatch pattern for "rank-censored" polygons — visually distinct
 * from the not-reported diagonal hatch (crossed lines vs. single diagonal)
 * so the two "we don't have a number" states don't read as one thing. */
export function buildRankCensoredPattern(size = 12): { width: number; height: number; data: Uint8Array } {
  const canvas = document.createElement('canvas');
  canvas.width = size;
  canvas.height = size;
  const ctx = canvas.getContext('2d')!;
  ctx.fillStyle = 'rgba(201, 138, 31, 0.5)'; // RANK_CENSORED_COLOR-ish, translucent
  ctx.fillRect(0, 0, size, size);
  ctx.strokeStyle = 'rgba(140, 95, 15, 0.9)';
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  ctx.moveTo(0, size);
  ctx.lineTo(size, 0);
  ctx.moveTo(0, 0);
  ctx.lineTo(size, size);
  ctx.stroke();
  const imgData = ctx.getImageData(0, 0, size, size);
  return { width: size, height: size, data: new Uint8Array(imgData.data.buffer) };
}
