/** Small helpers for the "YYYY-Www" epi-week strings the API contract uses. */

export function parseEpiWeek(s: string): { year: number; week: number } | null {
  const m = /^(\d{4})-W(\d{2})$/.exec(s);
  if (!m) return null;
  return { year: Number(m[1]), week: Number(m[2]) };
}

export function formatEpiWeekLabel(s: string): string {
  const p = parseEpiWeek(s);
  if (!p) return s;
  return `Week ${p.week}, ${p.year}`;
}

export function formatEpiWeekShort(s: string): string {
  const p = parseEpiWeek(s);
  if (!p) return s;
  return `W${p.week}`;
}

/** Distinct calendar years present across a list of "YYYY-Www" strings,
 * ascending. Used to populate the date-range popover's year selector from
 * real meta.weeks coverage rather than a hardcoded range. */
export function uniqueYears(weeks: string[]): number[] {
  const years = new Set<number>();
  for (const w of weeks) {
    const p = parseEpiWeek(w);
    if (p) years.add(p.year);
  }
  return [...years].sort((a, b) => a - b);
}
