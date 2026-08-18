# CHIP dashboard — Tailwind redesign spec

**Date:** 2026-08-18 · **Status:** authoritative for the current UI work
**Reference design:** `/home/usaid/Desktop/CHIP_Screens/` (read-only; the lead's hand-built frontend)
**Target:** `/home/usaid/Desktop/CHIP_full/dashboard/` — the live React app, wired to the real API

---

## 0. Decisions taken (confirmed with the project lead)

| Question | Decision |
|---|---|
| Where does the work land? | **Port into the live React dashboard.** Not a static rewrite — one real app. |
| Data | **Wire to the live API** (`:8000`) — real epi-weeks, 164 districts, 247,547 rows. Not mocks. |
| Design system | **Show both.** Carbon-dominant AND Fluent-2-dominant, side by side. |
| Styling | **Tailwind CSS 3.4** (Node 18 pins us below Tailwind 4). |

**Implementation shape:** ONE codebase, two themes switchable at runtime via
`<html data-theme="carbon|fluent">`. Screens are written once against semantic tokens and re-skin
automatically. This beats forking the app: no duplicated screen logic, and the comparison is a
toggle rather than two builds that drift apart.

---

## 1. The change list, made precise

Each item below is the lead's request, followed by what it concretely means against the reference.

### 1.1 Reduce heading sizes
The reference H1 ("Pakistan's climate–health picture, at a glance.") renders ~34–40px and eats
vertical space we cannot spare at 768px tall. New ramp: **h1 24 / h2 18 / h3 15 / body 14 /
small 12**. Exposed as Tailwind `text-h1`…`text-small`; screens must not hardcode px.

### 1.2 Date range: remove the "Aug–Oct" line, make Year–Month a popup
Current control (`chip-controls.js`): a `<select>` for year (`yearField()`) **plus a dual-range
slider** (`rangeField()`, two `<input type="range">` over months 0–11) whose track is the visible
horizontal **line**, with a label like `Jun–Oct 2025`.

**Change:** delete the inline slider row entirely. Replace year + month-range with a **single
trigger button** reading e.g. `Jun–Oct 2025`, which opens a **popover** containing the year
selector and the month-range picker. Requirements:
- Keyboard accessible (Enter/Space opens, Escape closes, focus trapped while open, focus returns
  to the trigger on close).
- Applies on confirm; shows the pending range while open.
- The trigger is the only thing occupying the control bar row — that is the point of the change.

### 1.3 Group items/elements together
The reference control bar is a flat run of pills (Disease-first · Climate-first · DISEASES ·
REGION · SOURCES · YEAR · MONTHS). Group them into labelled clusters with clear separation:
**(a) View mode** (Disease-first / Climate-first) · **(b) Filters** (Diseases, Region, Sources) ·
**(c) Time** (the new date popup). Same treatment for the KPI row and the card grid — related
cards share a container and a heading rather than floating as equal siblings.

### 1.4 Card hierarchy and sizing
Currently four KPI tiles are visually equal, and the big cards below compete. Establish a
deliberate hierarchy: **primary** (the map / national risk landscape) gets the most area and the
strongest surface; **secondary** (alerts, highest-risk list) is narrower and quieter; **tertiary**
(KPI tiles) is compact and uniform. Encode this as a `Card` variant/`density` prop rather than
one-off classes.

### 1.5 Diagram fix
The Knowledge Graph causal-pathway diagram (`chip-graph.js`) has layout problems — node/label
overlap and cramped spacing inside its container. Fix the layout so nodes and labels do not
collide at 1360×768, edges are readable, and the diagram scales with its card.

### 1.6 Knowledge Graph card: expand + tooltip
- **Expand:** the KG card opens to a full-screen / maximised view (the small card cannot show a
  12-entity graph legibly). Escape closes; state preserved across expand/collapse.
- **Tooltip:** hovering a node shows entity type, label, degree, and — where present — its
  DOID/ENVO mapping and epistemic status. Must be keyboard reachable, not hover-only.

### 1.7 GIS map: district-wise disease intensity heatmap
Choropleth of **disease intensity per district**, on real data. Must preserve the platform's
four missing-data states — `reported`, `zero`, `not_reported`, `rank_censored` — each visually
distinct. **Never render a missing value as a low value:** 91% of dengue district-weeks are
rank-censored (see `docs/FINDING-rank-censoring.md`), so a naive light-colour fill would be a
factual error, not a style choice.

### 1.8 Interactivity: stroke-effect region highlight
Hover/focus/selection highlights a district with a **stroke**, not a fill change (a fill change
would corrupt the intensity reading). Drive it through MapLibre `feature-state` — do not re-set
the GeoJSON source per mousemove or the map will stutter.

### 1.9 Dimensions
Design target **1360×768**. This is wide but **short** — vertical space is the scarce resource.
Meaningful content must sit above the fold; document which regions scroll.

### 1.10 Small text
**12px** is the designated small size, for non-essential metadata only. Body text stays **≥14px**.
No user-critical value may be set in 12px.

### 1.11 Accessibility for a 50+ demographic, "double the colour contrast"
Read as: go beyond WCAG AA. Target **AAA (7:1) for body text**, **≥4.5:1 for large text and
meaningful borders/icons**. Enforced by `scripts/contrast-audit.mjs`, which measures every
semantic pair in both themes and must pass before a theme ships. Colour never carries meaning
alone — risk levels pair with a glyph or label. Focus rings clearly visible in both themes.

---

## 2. Non-negotiables carried over from the data work

These are not style choices; violating them makes the UI factually wrong.

1. **Four missing-data states stay distinct** everywhere — map, table, charts, tooltips.
   `not_reported` ≠ `zero` ≠ `rank_censored` ≠ a real value.
2. **Never `COALESCE(value, 0)`** or render an absent value as zero.
3. **Rate rows are not counts.** `value_type='count'` only in any aggregate; `rate_pct` rows
   (e.g. `Malaria | SPR`, 0–43.75) must never share a colour scale with case counts.
4. **Stratified series never sum with their parent** (e.g. `DIPHTHERIA | Total No. of Males`).
5. The 4 provisional districts (`PK217A` Hub, `PK213A` Surab, `PK530A/B` S. Waziristan Upper/Lower)
   have **data but no polygon** — they must appear in table views and be reported as unmatched on
   the map, not silently dropped.

## 3. API surface

Live at `http://localhost:8000/api` — `meta` (incl. `default_epiweek`), `map`, `timeseries`,
`district/{pcode}`, `top`, `national-timeseries`, `quality`, `health`. A Knowledge Graph API
(`/api/graph*`) is being added for §1.5–1.6. Contract: `dashboard/API-CONTRACT.md`.

⚠ `meta.weeks` spans the union of the disease and climate ranges, and climate runs ~11 weeks past
the newest bulletin. **Open on `meta.default_epiweek`**, never on `weeks[weeks.length - 1]` — that
was a real bug that made the map load fully grey.

---

## 4. Delivered (2026-08-19)

All three screens are live on the real API at 1360×768, in both themes.
`npm run build` passes; contrast audit 26/26.

| Requirement | Where it landed |
|---|---|
| §1.1 reduce headings | h1 24px (was ~38px). Ramp in `tailwind.config.ts`. |
| §1.2 remove "Aug–Oct" line, Year–Month popup | `controls/DateRangePopover.tsx` — dual-range slider deleted; single trigger opens a popover with year select + month grid. Focus-trapped, Escape returns focus. |
| §1.3 grouping | `VIEW MODE` / `FILTERS` / `TIME` clusters on the dashboard; `DISEASE` / `PROVINCE` / `COLOUR SCALE` / `WEEK` on the map. |
| §1.4 card hierarchy | `Card` `density` + variant; primary wide with accent border, secondary narrow and quiet, KPI tiles compact. |
| §1.5 diagram fix | `graph/layout.ts` — seeded force layout, collision radius includes label footprint, `resolveLabelOffsets` pass. Causal pathway renders without overlap. |
| §1.6 KG expand + tooltip | `GraphExplorerCard` Expand → Modal; node hover/focus tooltips; Escape closes, view state preserved. |
| §1.7 district heatmap | `MapView` choropleth, sequential ramp, `Cases` / `% of week total` scale modes. |
| §1.8 stroke highlight | MapLibre `feature-state` outline weight/colour; fill never changes. |
| §1.9 1360×768 | Shell fixed at `100dvh`, single scrolling region. |
| §1.10 12px small | `text-small`, metadata only; body ≥14px. |
| §1.11 contrast / 50+ | 26/26 pairs; body ≥7:1 AAA, UI ≥4.5:1, rings ≥3:1. `scripts/contrast-audit.mjs`. |

### Bugs found and fixed during integration review

Four defects that the building agents' own checks did not catch, found by rendering the
screens and looking at them:

1. **d3-force mutated shared edge objects.** `forceLink()` replaces each link's
   `source`/`target` *string id* with a *node object reference*. Because the caller's own
   array was passed in, those mutations escaped `computeForceLayout` and corrupted the
   upstream filter: on re-render `keptIds.has(e.source)` compared a Set of strings against
   an object and dropped **every** edge ("0 of 40 edges"), while `nodeById.get(e.source)`
   returned `undefined` and threw *"Cannot read properties of undefined (reading 'x')"*.
   One root cause, two symptoms. Fixed by deep-copying links before simulation and
   normalising endpoints back to ids afterwards.
2. **Graph screen collapsed to zero height.** `h-full` only resolves when every ancestor
   has a definite height; the shell's `<main>` does not. Fixed with the explicit
   `h-[calc(100vh-3rem)]` the map screen already used, a `minmax(300px,1fr)` row floor,
   and making the grid cells flex containers so `flex-1` cards actually fill them.
3. **Auto-fit framed the wrong box.** It fitted the 1040×640 *logical canvas* rather than
   the nodes' bounding box, so a 40-leaf star (~200px across) rendered as a tiny cluster
   adrift in an empty card — and worse in the expanded modal. Now fits node bounds
   including label footprint.
4. **Dashboard chart defects:** duplicate title (card header *and* chart `title` option);
   Carbon Charts' default purple ramp clashing with the mint palette; and all 446 weeks
   plotted at once, compressing a decade into ~600px of unreadable spikes. Now windowed to
   104 weeks with a footnote, brand-coloured, single title.

Plus: Tailwind preflight is disabled to protect Carbon, which also removed the UA link
reset — every nav link rendered underlined. Restored with a scoped reset that keeps
underlines on `:focus-visible`.

### Known limitations

- The 4 provisional districts (Hub, Surab, S. Waziristan Upper/Lower) have data but **no
  polygon**, so they appear in the table view and the unmatched notice, not the choropleth.
- Themes share one audited palette; they differ in shape, density, elevation and motion.
  A second palette per theme is possible but doubles the contrast surface to audit.
- First `/api/graph*` request after a backend restart takes ~5–6 s (lazy catalog build).
- Trends, Forecast, NLP Inspector and Pipeline Monitor are honest "not built yet" screens.
