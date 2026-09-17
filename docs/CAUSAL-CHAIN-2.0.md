# Causal Chain 2.0: how the flagship pathway runs now

**Companion to, not a replacement for:** `docs/CAUSAL-CHAIN-TECHNIQUE.md` (why the chain has the
shape it has — still entirely correct) and `docs/CAUSAL-CHAIN-GENERALIZATION.md` (the audit of
what's algorithmic vs. hardcoded, and the proposed engine for discovering chains from unseen
data — still the future direction, unbuilt). This document is the third piece: a precise account
of what changed on 2026-09-17 between "1.0" and "2.0", and exactly how a request for
`/api/graph/pathway` is answered today, end to end, with real file:line references. Write this
down now, while the change is fresh, so "2.0" doesn't quietly drift into folklore the way the
1.0 numbers (`rho=+0.208`/`+0.253`) did.

---

## 1. The one-sentence version

**1.0:** five hardcoded nodes, four hardcoded edges, two of which carried a Spearman ρ computed
once by hand in 2026-08 and never touched again. **2.0:** the same five hardcoded nodes (topology
is still a human decision — see §5), but the two statistical edges now carry a real,
reproducible, re-runnable censoring-aware estimate with its significance surfaced all the way to
the pixel, and the two views that previously silently returned zero nodes (a URL bug) or hung in
an infinite render loop (a stale-reference bug) both actually work.

---

## 2. What was broken before today, concretely

Three independent defects, found in the course of wiring in real numbers — none were introduced
today, all three were silently making parts of the Knowledge Graph screen non-functional:

1. **`/api/graph/pathway` returned stale literals.** `service.py` hand-wrote
   `weight=0.208`/`weight=0.253` at build time in 2026-08 and never updated them, even after
   `pipeline/analysis/censored_correlation.py` proved the precipitation figure was an artifact of
   dropping rank-censored weeks (`docs/FINDING-censored-correlation-recompute.md`).
2. **The Causal Pathway view never actually loaded any data.** `dashboard/src/components/graph/
   api.ts`'s `pathway()` embedded `?include_grounding=...` directly in the request path; `buildUrl()`
   then appended its own `?mode=...`, producing `/graph/pathway?include_grounding=false?mode=real`
   — a malformed query string that the backend rejected with HTTP 422 on every single request.
   The view's own fallback logic silently caught this as "endpoint not implemented" and showed an
   empty graph. This predates 2.0 and had nothing to do with the edge weights; it just happened to
   be the thing standing between "the backend returns correct data" and "a human can see it."
3. **The Schema view infinite-rendered.** `SchemaView.tsx` (and, latently, `PathwayView.tsx` and
   `ObservationView.tsx`) computed `queryResult.data?.nodes ?? []` inline. While the query is
   loading, `data` is `undefined`, so this expression evaluates to a **new** array literal on
   every render. That array fed `useEffect(() => onNodesInViewChange(nodes), [nodes])`, whose
   effect calls a parent `setState` — which re-renders the component, produces a new `[]`, and
   fires the effect again. React eventually throws "Maximum update depth exceeded." This hit
   Schema hardest because its catalog has the slowest cold-build time (~1-3s of TBox scans), giving
   the loop the widest window to run before real data arrived and broke it.

All three are fixed now (§4). None of them are "causal chain" work in the sense of §3 below, but
none of the rest of this document would have been verifiable without fixing them first —
verification against a broken pipe is not verification.

---

## 3. How `/api/graph/pathway` is answered today, step by step

```
GET /api/graph/pathway?include_grounding=false
        │
        ▼
router.py → service.get_pathway()                (backend/app/modules/graph/service.py:811)
        │
        ▼
get_catalog("real")  ── cached forever, built once from ~15 SPARQL scans over the Oxigraph store
        │                (service.py:546 — unrelated to this change, unchanged)
        ▼
_build_catalog() constructs the flagship chain's nodes/edges (service.py:474-519):
    ├─ INCREASES   precip → StandingWaterEvent      still a hardcoded assertion (§5)
    ├─ ENABLES     StandingWaterEvent → vector        still a hardcoded assertion (§5)
    ├─ INCREASES   vector → dengue                    still a hardcoded assertion (§5)
    └─ CORRELATES_WITH × 2   ← THIS is what changed. service.py:584-590:

        pathway_weights = _load_pathway_edge_weights().get("edges", {})   # service.py:240
        precip_stats = pathway_weights.get("precipitation")
        temp_stats = pathway_weights.get("temperature")
        if precip_stats: add_edge(_correlates_with_edge(precip, dengue, precip_stats))
        if temp_stats:   add_edge(_correlates_with_edge(temp, dengue, temp_stats))
        │
        ▼
_load_pathway_edge_weights() (service.py:240) — a plain, cached json.load() of
pipeline/analysis/pathway_edge_weights.json. No numpy/scipy/pandas import in the request path.
If the file is missing, logs a warning and the two edges are OMITTED (never a stale fallback —
this is the same "degrade honestly" discipline the rest of the codebase already uses, e.g.
DOID_LABELS' bare-id fallback).
        │
        ▼
_correlates_with_edge() (service.py:260) assembles the edge's label/evidence/weight/attrs FROM
the numbers in that JSON — the evidence string is composed at request time from real fields, not
hand-typed prose, so it structurally cannot drift out of sync with the analysis the way the 1.0
literal did.
```

### 3.1 Where the JSON artifact comes from

`pipeline/analysis/pathway_edge_weights.json` is not computed at request time or at backend
startup — it's a versioned, offline-generated artifact, produced by:

```
.venv/bin/python pipeline/analysis/compute_pathway_edge_weights.py
```

That script (new, ~150 lines) imports `censored_correlation.py`'s model **unchanged** — it does
not reimplement the statistics — and runs it for both predictors:

- interval-censored (Tobit-style) MLE of `log1p(dengue_count) ~ Normal(β0 + β1·x, σ)`, where
  rank-censored district-weeks contribute the probability mass inside `[0, log1p(upper_bound)]`
  rather than being dropped
- SE/CI/p-value from a 300-resample cluster bootstrap over districts (not i.i.d. row-level,
  since weeks within a district are autocorrelated)

then writes the result — β, 95% CI, bootstrap p, sample sizes, method name, script path, exact
params (`n_boot`, `seed`), and a `_provenance` block (generated-by, UTC timestamp, git commit if
available) — to the JSON file. It also reads `pipeline/analysis/dlnm_results.json` (produced
separately by `dlnm.py`) and attaches the DLNM lag-response peak as **corroborating context only**
— explicitly not substituted in as the edge weight, because DLNM's output is a whole
RR(lag, exposure) surface, not one comparable number (see
`docs/CAUSAL-CHAIN-GENERALIZATION.md` §B.2 Stage 2 for why that's a separate wiring problem).

### 3.2 What actually came out (re-run 2026-09-17, current data)

| Predictor | β (standardized) | 95% CI | bootstrap p | n exact / rank-censored | significant? |
|---|---|---|---|---|---|
| Precipitation, 2-week lag | +0.037 | [-0.005, +0.085] | 0.073 | 1,023 / 10,905 (99 districts) | **No** |
| Temperature, 4-week lag | +0.134 | [+0.074, +0.203] | < 0.0033 | 1,023 / 10,905 (99 districts) | **Yes** |

The 1.0 literals (ρ=+0.208 / +0.253) were both Spearman correlations computed by dropping every
rank-censored week — i.e. computed only on the high tail of a heavily-censored variable (dengue
appears in just 12% of NIH district tables). Once the censored weeks are modeled instead of
discarded, precipitation's apparent association is **not distinguishable from zero**, and
temperature's is real but roughly half the size originally published. This is not a new finding —
`docs/FINDING-censored-correlation-recompute.md` already established it in 2026-08 — 2.0's
contribution is that the live API and the UI now say this, instead of the 1.0 numbers sitting
frozen in `service.py` while the correction sat unread in a separate markdown file.

---

## 4. What changed in the frontend

The API returning honest numbers is only useful if a viewer can tell the difference between the
two `CORRELATES_WITH` edges without reading source code — that was the actual ask for this round.
Everything below reads from `edge.attrs["significant_at_0.05"]`, `attrs["ci95"]`,
`attrs["beta1_standardized"]`, `attrs["p_bootstrap"]` (the fields `_correlates_with_edge` attaches
above), through one new shared reader so nothing downstream re-derives the attrs shape itself:

- **`visualEncoding.ts`** — `getCorrelationStats(edge)` returns a typed
  `{significant, beta1, ci95, pDisplay, nExact, nCensored, nDistricts, method} | undefined`
  (`undefined` for every edge that isn't a computed `CORRELATES_WITH` edge — deliberately distinct
  from `significant: false`, which means "tested, and it wasn't"). `SIGNIFICANCE_LABEL` gives the
  one canonical sentence for each state.
- **`elements.ts`** — appends `· significant` / `· not significant` to the on-canvas edge label
  (text, not just colour — "colour is never the only signal" is this file's own stated rule) and
  sets a `significant` Cytoscape data field.
- **`stylesheet.ts`** — non-significant `CORRELATES_WITH` edges render at opacity 0.35, significant
  ones at 0.95. Deliberately **not** a line-colour or line-style change: colour still carries
  `edge_class` (causal = red) and line-style still carries `epistemic_status` (dashed =
  hypothesized, true of both edges regardless of significance — significance is an orthogonal
  axis to epistemic status, not a replacement for it).
- **`Legend.tsx`** — adds a "significant (tested)" / "not significant (tested)" row, shown only
  when the current view actually has such an edge.
- **`DetailPanel.tsx`** — clicking either edge shows a **Significant (p<0.05)** / **Not
  significant** pill (glyph-coded, per this app's colour-blind-safe `Pill` component) plus a full
  plain-language sentence: β, 95% CI, bootstrap p, exact/censored/district counts.
- **`PathwayView.tsx`** — the view's own description text now explains the opacity encoding in
  plain language, so it isn't discoverable only by clicking.

Verified live (not just type-checked): started the real backend and `npm run dev`, drove headless
Chrome via Playwright against `google-chrome`, navigated to Causal Pathway, and confirmed the
precipitation edge renders faint with a "Not significant" pill and the temperature edge renders at
full opacity with a "Significant (p<0.05)" pill, matching §3.2's numbers exactly. Both dev servers
are left running (`:8000` backend, `:5173` frontend) per current instructions.

---

## 5. What 2.0 explicitly did NOT change

Worth stating plainly, because it's easy to read "the causal chain now uses real statistics" as
broader than it is:

- **The topology is still five hardcoded node IDs** (`_PATHWAY_NODE_IDS`, `service.py:804`).
  `/api/graph/pathway` still returns the same five nodes every time regardless of what's in the
  store. Nothing about *which* nodes form the chain is computed.
- **The two mechanistic edges are still pure assertions.** `rain → standing water` and
  `standing water → vector` still have zero data behind them — there is still no ingested
  flood/inundation dataset, so there is nothing a script could compute for those edges even in
  principle (see `docs/CAUSAL-CHAIN-GENERALIZATION.md` §A.2 for why this is a data-availability
  wall, not a modeling gap). 2.0 did not touch these two edges at all.
- **`vector → dengue` is also unchanged** — grounded next to 30,412 real PITB-DSS readings, but
  the specific mechanistic step (vector density → transmission) still isn't computed from CHIP
  data.
- **No new discovery happened.** 2.0 answered "what is the real number for the two edges that
  were always meant to be numbers" — it did not search for *other* candidate edges (e.g.
  precipitation vs. typhoid, or any pair besides the two already hardcoded). That remains the
  scope of the Part B engine in `docs/CAUSAL-CHAIN-GENERALIZATION.md`, unbuilt.

---

## 6. Versioning, for when this document is itself out of date

| Version | What it means | Status |
|---|---|---|
| **1.0** | Five hardcoded nodes/edges; two edges carry a literal Spearman ρ, computed once by hand, frozen indefinitely. | Superseded 2026-09-17 |
| **2.0** (this document) | Same five hardcoded nodes; the two statistical edges are computed by a re-runnable, provenance-carrying offline script and read live from a JSON artifact; significance is surfaced in the API response and in the UI (opacity, label, legend, detail panel). | **Current** |
| **3.0** (proposed, unbuilt) | Topology itself becomes an output of a candidate-generation + evidence-scoring + plausibility-gating + human-review pipeline, per `docs/CAUSAL-CHAIN-GENERALIZATION.md` Part B — chains for pairs CHIP has never hardcoded, each with the same audit trail 2.0 introduced for just the two dengue edges. | Proposed, not started |

To refresh 2.0's numbers when the gold panels change:
`.venv/bin/python pipeline/analysis/compute_pathway_edge_weights.py` (~70s, offline, writes
`pipeline/analysis/pathway_edge_weights.json`). The backend picks it up on its next catalog build
(process restart, or the next cold cache) — no code change needed.
