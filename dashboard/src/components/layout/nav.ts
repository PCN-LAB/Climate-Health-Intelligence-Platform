// Sidebar navigation config — single source of truth for both the Sidebar
// (renders the links) and the TopBar (looks up the current page title).
// Mirrors the grouping in the reference's chip-shell.js: a single
// "Dashboard" entry, then two labelled groups. Order matters: the
// audience is people trying to understand climate-health risk, not
// pipeline operators, so ANALYTICS comes before RESEARCH.

export interface NavItem {
  id: string;
  label: string;
  href: string;
  /** Whether this route is actually built. Unbuilt routes still get a
   * real link + an honest "Not built yet" screen — never a dead link and
   * never a fake one implying data that doesn't exist (see spec §1). */
  built: boolean;
}

export const DASHBOARD_ITEM: NavItem = { id: 'dashboard', label: 'Dashboard', href: '/', built: true };

// The map is a primary screen, not a detail view — it was previously reachable only
// by an in-page link, which buried the product's most-used feature.
export const MAP_ITEM: NavItem = { id: 'map', label: 'Map', href: '/map', built: true };

export const ANALYTICS_NAV: NavItem[] = [
  { id: 'trends', label: 'Trends', href: '/trends', built: true },
  { id: 'forecast', label: 'Forecast', href: '/forecast', built: true },
  { id: 'graph', label: 'Knowledge Graph', href: '/graph', built: true },
];

export const RESEARCH_NAV: NavItem[] = [
  { id: 'nlp', label: 'NLP Inspector', href: '/nlp', built: true },
  { id: 'pipeline', label: 'Pipeline Monitor', href: '/pipeline', built: true },
];

export const ALL_NAV: NavItem[] = [DASHBOARD_ITEM, MAP_ITEM, ...ANALYTICS_NAV, ...RESEARCH_NAV];

/** Page title shown in the TopBar for a given pathname. Falls back to the
 * app name for routes not in the sidebar at all (map, district, styleguide
 * — reached via in-page links, not primary nav, same as the reference). */
export function pageTitleFor(pathname: string): string {
  if (pathname === '/') return 'Dashboard';
  if (pathname.startsWith('/district/')) return 'District detail';
  if (pathname.startsWith('/styleguide')) return 'Style guide';
  const item = ALL_NAV.find((n) => pathname === n.href || pathname.startsWith(`${n.href}/`));
  return item?.label ?? 'CHIP';
}
