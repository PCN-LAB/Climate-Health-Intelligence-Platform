# CHIP Dashboard

Climate-Health Intelligence Platform dashboard for Pakistan — a district-level
disease-surveillance choropleth, national overview, and per-district drill-down,
built against the API contract in [`API-CONTRACT.md`](./API-CONTRACT.md).

Stack: React 18 + Vite 5 + TypeScript, IBM Carbon Design System
(`@carbon/react` v11), MapLibre GL JS v4 for the map, `@carbon/charts-react`
for charts, react-router v6, TanStack Query for server state. See
`../docs/ORCHESTRATOR-FINDINGS.md` finding F-F for why Carbon supersedes the
Ant Design pick in the subsystem-06 doc.

## Requirements

- **Node.js 18.19+** (this project is deliberately pinned to versions that
  run on Node 18 — see "Version pins" below; it has not been tested on
  Node 20+, though it should also work there).
- npm 9+.

## Quick start

```bash
npm install
npm run dev
```

Open http://localhost:5173. That's it — `npm run dev` starts the mock API
in-process (no second terminal, no separate mock server to remember to
start) and serves synthetic-but-realistic Pakistan district data: ~30 epi
weeks, seasonal dengue/malaria curves peaking in the monsoon window, and
~8% of cells deliberately marked "not reported" so that code path is
actually exercised.

To verify a production build:

```bash
npm run build      # tsc -b && vite build -> dashboard/dist/
npm run preview    # serves dist/ locally
```

## Mock vs. real backend

One flag. Copy `.env.example` to `.env.local` and set:

```
VITE_USE_MOCK=false
VITE_API_BASE=https://your-real-backend/api   # or /api if same-origin behind a reverse proxy
```

With `VITE_USE_MOCK=false`, the Vite dev server does not mount its mock
middleware and every request goes straight to `VITE_API_BASE`. No code
changes are needed on either side as long as the backend matches
`API-CONTRACT.md`.

The mock server also runs standalone, useful for testing a production
build against a real HTTP server on its own port instead of Vite's
in-process middleware:

```bash
npm run mock        # node mock/server.mjs — listens on :8787 by default
```

`mock/handlers.mjs` (the request-routing/response logic) and
`mock/data.mjs` (the synthetic data generator) are plain, dependency-free
ESM shared by both the standalone server and the Vite dev middleware in
`vite.config.ts` — there is exactly one implementation of the mock API, not
two that can drift.

## Geometry: GeoJSON join key

The map needs district polygons. `scripts/sync-geo.mjs` runs automatically
before `dev`/`build` (via `predev`/`prebuild`) and copies the best
available file from the sibling `../geo/` directory into
`public/geo/pakistan_districts.geojson`:

1. `geo/pakistan_districts_web.geojson` if present — the P-code-tagged,
   web-simplified file. **This now exists** (produced by a concurrent
   worker partway through this build) and is what's actually in use: 160
   districts, joined on its `pcode` property, with `district_en` /
   `province_en` for display names.
2. Otherwise `geo/pakistan_districts.geojson` (the original 126-feature
   file, keyed only by a free-text `shapeName`).

The join key is **not hardcoded**: `scripts/sync-geo.mjs` detects it (looks
for a `pcode`-ish property) and writes `public/geo/meta.json` recording
which file it used and what property to join on; the frontend
(`src/utils/geojoin.ts`) reads that at runtime, so switching geometry files
requires no code change, only re-running `npm run dev`/`build`. An explicit
override is available via `VITE_GEOJSON_JOIN_PROPERTY` in `.env.local` if
you need to force it.

**Mismatch reporting** (an explicit requirement, not an afterthought): every
time map data loads, the frontend computes the join between GeoJSON
polygons and API rows and:

- logs a `console.warn` listing every unmatched polygon name and every
  unmatched data row (pcode + district), so a real coverage gap is
  immediately diagnosable from devtools;
- shows a small dismissible "N districts unmatched" `InlineNotification`
  toast on the map screen itself, so the gap is visible without opening
  devtools.

The mock dataset deliberately manufactures a small mismatch in both
directions so this path is exercised rather than only ever showing "0
unmatched" in dev: 2 Gilgit-Baltistan districts are present in the geometry
but withheld from the generated data (simulating the real ragged coverage
noted in `../docs/ORCHESTRATOR-FINDINGS.md` finding F-B — GB/ICT are the
actual thin spots in the real corpus), and 2 "ghost" pcodes are present in
the data but not in the geometry (simulating a renamed/merged district code
from an upstream source). Expect to see **"4 districts unmatched"** on the
map screen against the mock data — that is intentional, not a bug.

## Screens

### Map (`/map`) — the priority screen

Full-viewport MapLibre GL map of Pakistan (EPSG:4326 GeoJSON, Web Mercator
projection, centered ~`[69.35, 30.38]`, initial zoom 4.5, `maxBounds`
roughly `[60,23]`–`[78,38]`). No external tiles or basemap — a plain
background color only, so the app makes zero external network requests and
renders identically offline or behind a restrictive government firewall.

- **Choropleth** of the selected disease/syndrome category for the
  selected epi week, colored on a colorblind-safe sequential ramp.
  "Zero reported" and "not reported" are rendered as visually distinct,
  non-scale states (a pale neutral fill for zero; a diagonal hatch pattern
  for not-reported) so neither is mistaken for a low value on the color
  scale — the legend spells out all four states (scale, zero, NR, "no
  data joined to geometry").
- **Hover** shows a tooltip with district name, province, the selected
  disease/category, its case count, and its `value_status`. Hover
  highlighting and the tooltip are driven entirely by MapLibre
  `feature-state` (`hover`, `value`, `status`, `district`, `province`) —
  the GeoJSON source is set once on load and never re-set on
  mousemove/data-change, only individual feature states are patched, so
  panning/hovering/animating stays smooth regardless of dataset size.
- **Click** a district to open a Carbon-styled side panel (built from
  Carbon `Tile`/`Tag`/`Button` primitives — Carbon v11 doesn't ship a
  dedicated drawer/side-panel component, so this is a custom slide-in
  container using Carbon primitives inside it) showing that district's
  time series (epi curve + precipitation, dual-axis combo chart), its top
  categories that week, and a data-quality bar (reported/zero/not-reported
  counts).
- **Controls**: disease/syndrome dropdown, province filter (dims
  non-matching districts rather than hiding them, so geography stays
  legible), an epi-week slider with a play/pause animate button
  (auto-advances ~1 week/900ms and stops at the latest week), and the
  legend described above.
- **"Switch to table" toggle** replaces the map with a sortable, searchable
  Carbon `DataTable` of the identical district/province/cases/status data —
  the low-bandwidth and accessibility fallback called for in subsystem
  06 §3.4/§3.5, and a genuinely useful "copy data out" view on its own.

### Overview (`/`) — landing screen

KPI tiles (total cases this week for the selected category, week-over-week
% change, districts reporting out of total, not-reported count), a national
epi curve with a climate overlay (dual-axis: total cases as a line, mean
precipitation as a shaded area, via the supplementary
`/api/national-timeseries` endpoint — see API-CONTRACT.md), and a "top
districts this week" list linking into each district's detail page.

### District detail (`/district/:pcode`)

The same per-district content as the map's side panel, as a full page: epi
curve with precipitation overlaid, a category-breakdown tag list for the
latest week, and a data-quality panel (reported/zero/not-reported counts
across all categories and all 30 mock weeks).

## Theming

Carbon SCSS themes via `@use '@carbon/react'` and `@carbon/styles`'
`theme()` mixin, emitting both the `white` (light, default) and `g100`
(dark) token sets (`src/styles/app.scss`). The header's moon/sun icon
toggles between them using Carbon's `<Theme>` component; the choice
persists in `localStorage`.

## Responsive behavior

Designed and verified at 1280px+ (the stated floor). The map screen's
control bar wraps at narrower widths rather than overflowing; below 1280px
things are usable but not a design target — no mobile layout was
attempted, per scope.

## Known compromises / follow-ups

- **IBM Plex webfonts don't resolve under Vite's CSS pipeline.** Carbon's
  SCSS points `@font-face src: url(...)` at `~@ibm/plex/...`, a
  webpack-style tilde alias; Vite's CSS asset handling doesn't fully
  resolve nested font paths through it (you'll see harmless "didn't
  resolve at build time" warnings during `npm run build`). The UI falls
  back to the system sans-serif stack — cosmetic only, doesn't affect
  layout or functionality. Fix, if pixel-perfect Plex typography matters:
  copy `@ibm/plex`'s font files into `public/fonts/` and override Carbon's
  `$font-path` config variable to a path Vite can serve directly.
- **Bundle size** exceeds subsystem 06 §3.4's aggressive ≤300kB gz landing
  budget. Route-level code-splitting is in place (MapLibre GL + Carbon
  Charts only load when you navigate to `/map` or a district page, not on
  the Overview screen), which is the biggest win available cheaply; the
  Overview screen's own eager chunk is ~230kB gz and the Map screen's lazy
  chunk (MapLibre + Carbon Charts + the map UI) is ~250kB gz. Further
  reduction would mean splitting Carbon Charts from MapLibre into separate
  chunks and/or vendor-chunking Carbon/React — not done here for time.
- **National epi curve is a supplementary, non-contractual endpoint**
  (`/api/national-timeseries`) rather than something the core five
  endpoints could produce without a 150+-request fan-out. See
  API-CONTRACT.md's "Supplementary endpoint" section for the reasoning and
  the graceful-degradation behavior if a real backend doesn't implement it.
- **Auth, alerts, forecasts, RAG summaries, KG explorer, briefs, i18n/RTL**
  from subsystem 06's fuller design are out of scope for this MVP by
  instruction — this dashboard implements the map/overview/district-detail
  slice only, against the API contract given.
- A one-time Sass `DEPRECATION WARNING [legacy-js-api]` prints on `npm run
  dev` — harmless, from Vite 5's Sass integration invoking the
  soon-to-be-legacy JS API; does not affect output.

## Version pins (Node 18 constraint)

Node 18.19.1 / npm 9.2.0 was the stated environment. Notable pins made to
stay compatible (later majors of these require Node ≥20):

| Package | Pinned | Why |
|---|---|---|
| `vite` | `^5.4.10` (Vite 5, not 6/7) | Vite 6/7 require Node 20+ |
| `sass` | `1.99.0` exact | `sass@1.100+` requires Node ≥20.19; `1.99.0` is the newest release that still supports Node 18 |
| `@carbon/react` / `@carbon/styles` | `^1.114.0` / `^1.113.0` | current "Carbon v11" design-system line; these specific npm majors run fine on Node 18 (their own `engines` fields are permissive down to Node 16) |
| `maplibre-gl` | `^4.7.1` (v4, not v5+) | v4 was current at build time and Node-18-safe; not forced by an engines constraint, kept for consistency with the brief's "MapLibre GL JS v4" instruction |
| `react-router-dom` | `^6.30.4` (v6, not v7) | per instructions; v7 has a different data-router API |

`npm install` prints a handful of `EBADENGINE` warnings for *transitive*
sub-dependencies (`@carbon/themes`, `eslint-visitor-keys`, some Mapbox
build tooling) that declare `node >= 20` or `>= 22` in their own
`package.json`. These are warnings, not install failures, and in practice
none of the affected code paths execute at Vite build/dev time on Node
18.19.1 — both `npm run build` and `npm run dev` were verified working end
to end (dev server serving `/`, `/map`, `/district/:pcode`, and `/api/*`;
production build completing and `npm run preview` serving the built
bundle), including interactive verification of map hover/click/table-toggle
via a headless-Chromium smoke pass.
