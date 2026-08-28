// Central runtime configuration. Everything that can differ between a
// mock-backed dev environment and a real chip-serving deployment lives here,
// driven by Vite env vars (see .env.example).

/** Base URL prepended to every API call. Relative ('/api') works with the
 * dev-time mock middleware and with a same-origin reverse proxy in prod.
 * Set to an absolute URL (e.g. https://api.chip.example) to talk to a real
 * backend directly from the Vite dev server. */
export const API_BASE: string = (import.meta.env.VITE_API_BASE as string) || '/api';

/** Single on/off switch for the mock server. true (default) => the Vite dev
 * server answers /api/* itself with synthetic data (see mock/handlers.mjs).
 * false => requests go straight to API_BASE, i.e. a real backend. This flag
 * has no effect on the production build; it only controls the dev server's
 * middleware registration. */
export const USE_MOCK: boolean = (import.meta.env.VITE_USE_MOCK ?? 'true') !== 'false';

/** Property on each GeoJSON feature used to join map polygons to API rows.
 * Default assumes the P-code-tagged geo/pakistan_districts_web.geojson
 * (property `pcode`) is present, since that's what scripts/sync-geo.mjs
 * prefers when available. If only the legacy geo/pakistan_districts.geojson
 * exists (name-keyed, property `shapeName`), sync-geo detects that too and
 * the app auto-corrects at runtime via public/geo/meta.json — this env var
 * is an explicit override for either case, e.g.
 * VITE_GEOJSON_JOIN_PROPERTY=shapeName. */
export const GEOJSON_JOIN_PROPERTY_OVERRIDE: string | undefined = import.meta.env
  .VITE_GEOJSON_JOIN_PROPERTY as string | undefined;
export const GEOJSON_JOIN_PROPERTY_DEFAULT = 'pcode';

/** Static URL the frontend fetches district polygons from. Populated by
 * `npm run sync-geo` (also runs automatically before dev/build) which copies
 * the best available file from ../geo into public/geo/. */
export const GEOJSON_URL: string =
  (import.meta.env.VITE_GEOJSON_URL as string) || '/geo/pakistan_districts.geojson';

/** Static URL for the client-side population lookup written by
 * `npm run sync-population` (scripts/sync-population.mjs), sourced from
 * geo/district_gazetteer.csv. Used as a fallback for the "Rate / 100k"
 * colour-scale mode when the backend response doesn't yet carry
 * `population`/`rate_per_100k` on /api/map features (see
 * src/utils/population.ts) — the backend field always wins when present. */
export const POPULATION_URL: string = '/geo/population.json';

export const MAP_INITIAL_CENTER: [number, number] = [69.35, 30.38];
export const MAP_INITIAL_ZOOM = 4.5;
// Pakistan's district geometry spans lon 60.88..77.83, lat 23.69..37.08. These panning
// limits are deliberately a couple of degrees LOOSER than that: maxBounds constrains the
// viewport, so bounds drawn tight to the geometry stop fitBounds from ever framing the
// whole country once padding is reserved for the control panel and legend overlays —
// which clipped Karachi off the bottom edge.
export const MAP_MAX_BOUNDS: [[number, number], [number, number]] = [
  [57, 20],
  [81, 40],
];
