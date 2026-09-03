// Fixed categorical hue order for the district-comparison chart's per-district
// lines — Carbon's own data-vis categorical set (already colorblind-tested by
// IBM), assigned by selection order and NEVER cycled/reassigned when the
// selection changes (a district keeps its color as long as it stays picked;
// see DistrictComparisonChart's useMemo keying by pcode, not index-only reuse
// across re-renders). Capped at 8 — beyond that, comparison chart lines
// stop being readable regardless of palette, so the UI caps selection there
// too rather than cycling colors.
export const DISTRICT_PALETTE = [
  '#0f62fe', // blue
  '#da1e28', // red
  '#8a3ffc', // purple
  '#ff832b', // orange
  '#08bdba', // teal
  '#ee538b', // magenta
  '#24a148', // green
  '#a56eff', // light purple
] as const;

export const MAX_COMPARISON_DISTRICTS = DISTRICT_PALETTE.length;
