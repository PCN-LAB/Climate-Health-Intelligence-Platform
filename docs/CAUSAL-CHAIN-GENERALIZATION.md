# Causal chains in CHIP: what's algorithmic, what's hardcoded, and how to generalize the engine

**Scope.** This document does two things. Part A is an implementation audit: for every place in
the codebase that produces or renders a "causal chain," it identifies the exact mechanism and
classifies it as **algorithmic** (computed generically from data, would change if the data
changed) or **hardcoded** (a fixed topology/label/number a person wrote, that will not change no
matter what the data says) — with file:line citations. Part B proposes engine architectures for
turning the hardcoded parts into a generalized, auditable causal/associational-chain *discovery*
system that works over unseen data, not just the one dengue example.

This complements two existing documents rather than repeating them:
`docs/CAUSAL-CHAIN-TECHNIQUE.md` explains *why* the current chain was built the way it was, from
the data-availability constraint outward. `docs/GROUNDING-AUDIT.md` addresses a different problem
— whether the current hardcoded chain's *claims* are cited to literature. Neither proposes a
mechanism for discovering chains from data CHIP doesn't have yet, which is what's asked for here.

---

## Part A — Implementation audit

### A.1 The five layers, and where "causal chain" logic actually lives

CHIP's pipeline has five layers between raw bulletins and the graph API. Tracing "causal chain"
logic through all five is the point — a system can be algorithmic at the bottom (data extraction)
and completely hardcoded at the top (the chain itself), and CHIP is exactly that shape.

| Layer | File(s) | What it does | Algorithmic or hardcoded |
|---|---|---|---|
| 1. Extraction | `pipeline/bronze`, `pipeline/silver`, `pipeline/gold/*.py` | PDF/table → typed rows, with per-row `source_file`/`table_no`/`source_row` provenance | **Algorithmic** (generic parsers, but ontology *mappings* — category/district lookup tables — are hand-curated, see A.5) |
| 2. KG population (ABox) | `pipeline/kg/build_kg.py` | Gold panel rows → RDF individuals (`DiseaseObs`, `ClimateObs`, `VectorObs`, `ReportingGap`, `RankCensoredObservation`) | **Algorithmic** — iterates every row, resolves it, emits triples; scales with data (A.4) |
| 3. Ontology (TBox) | `ontology/chip-ontology-v2.ttl`, `pipeline/kg/tbox_extension.ttl` | Class/property schema: `SurveillanceCategory`, `ClimateVariable`, `HazardEvent`, etc. | **Hand-authored by design** — this is a schema, not a discoverable artifact (appropriate; see A.6) |
| 4. Concept catalog | `backend/app/modules/graph/service.py:226-543` (`_build_catalog`) | ~700-node projection of the 6.14M-triple store, built from ~15 generic SPARQL scans | **Algorithmic**, except one block (A.2) |
| 5. Causal/pathway layer | `backend/app/modules/graph/service.py:474-519` (`get_pathway`'s edges), `:804-850` | The "flagship" 5-node, 4-edge chain | **100% hardcoded** (A.2) |

Layers 1–4 are the honest, working part of the system: the ETL, the KG instantiation, and the
generic concept-graph projection all genuinely compute their output from whatever is in the gold
panels / triple store at build time. If you add a new disease category or a new district, layers
1–4 pick it up automatically. Layer 5 will not, no matter what you add — it is four Python function
calls with literal string and float arguments.

### A.2 The causal-chain layer itself: line-by-line

`get_pathway()` (`service.py:811`) does not search, rank, or infer anything. It intersects a fixed
list against whatever nodes exist:

```python
_PATHWAY_NODE_IDS = [
    "climate:Precipitation", "climate:AirTemperature", "hazard:StandingWaterEvent",
    "vector:AedesContainerSurveillance", "cat:dengue",
]                                                                    # service.py:804-807
```

The five nodes and the edges between them are constructed inside `_build_catalog()` at
`service.py:474-519`, one `_new_edge(...)` call per edge, each with a literal `label`, a literal
`evidence` string written in prose by a person, and a literal `epistemic_status`
(`"hypothesized"` for three of the four; the fourth pair, `CORRELATES_WITH`, also hardcodes a
`weight=` float):

```python
add_edge(_new_edge(
    precip, dengue, "CORRELATES_WITH", "precipitation, 2-week lag (Spearman rho +0.208)",
    "hypothesized: statistical association, Spearman rho on the joinable dengue subset "
    "(1,304 district-weeks, 141 districts) — see docs/FINDING-rank-censoring.md. ...",
    "hypothesized", weight=0.208, attrs={"lag_weeks": 2, "rho": 0.208, ...},
))                                                                   # service.py:505-513
```

Three concrete consequences of this being hardcoded rather than computed:

1. **It never changes.** Every call to `/api/graph/pathway` returns the same five nodes and the
   same four edges, "every time, regardless of what's in the triple store at that moment"
   (`service.py:1` docstring, and stated explicitly at `CAUSAL-CHAIN-TECHNIQUE.md` §4). If PDMA
   flood-extent data were ingested tomorrow and gave `hazard:StandingWaterEvent` real individuals,
   `get_pathway()` would still print the identical hand-written evidence string claiming zero
   individuals exist.
2. **The numbers are stale relative to CHIP's own later work.** `weight=0.208` / `weight=0.253`
   are the *original*, since-superseded Spearman correlations. `pipeline/analysis/
   censored_correlation.py` (§A.3 below) recomputed these properly and got a materially different
   answer for precipitation (not distinguishable from zero once censoring is handled correctly —
   see `docs/FINDING-censored-correlation-recompute.md`), and `service.py`'s literals were
   deliberately **not** updated to match (`CAUSAL-CHAIN-TECHNIQUE.md` §7, last bullet — a conscious
   decision, not an oversight, because changing the number changes the API response shape).
3. **The edge *types themselves* (`INCREASES`, `ENABLES`, `CORRELATES_WITH`) and
   `epistemic_status` are not TBox-defined.** A grep of both ontology files
   (`ontology/chip-ontology-v2.ttl`, `pipeline/kg/tbox_extension.ttl`) for these strings returns
   nothing — they exist purely as Python string literals in `service.py`, not as
   `owl:ObjectProperty` declarations anywhere the ontology's own consistency checking would see
   them. The causal layer sits *outside* the formal knowledge model entirely.

### A.3 What's already genuinely algorithmic — and unused by the chain

This is the most important finding for Part B: CHIP already contains real statistical machinery
capable of producing evidence for causal/associational edges. None of it feeds the pathway layer.

- **`pipeline/analysis/censored_correlation.py`** — fits `log1p(dengue_count) ~ Normal(β0 + β1·x,
  σ)` by direct negative-log-likelihood minimization, treating NIH's rank-censored district-weeks
  as interval-censored (`[0, U]`) rather than dropped, with a cluster bootstrap over districts for
  SEs/CIs. This is real interval-regression MLE, but it is wired to exactly two hardcoded
  predictors (`PREDICTORS = {"precipitation": ..., "temperature": ...}`, lines 103–114) and one
  hardcoded outcome (dengue, via `_is_dengue()`). Generalizable in principle; not generalized.
- **`pipeline/analysis/dlnm.py`** — a full Gasparrini-style distributed-lag non-linear model:
  tensor-product natural-cubic-spline cross-basis over 0–26 week lags, Fourier seasonal control,
  trend spline, cluster-robust Poisson GLM, plus a hand-derived censored-Poisson MLE with an
  analytic gradient and cluster-robust sandwich covariance. This is by a wide margin the most
  rigorous piece of statistics in the repo, and it directly supersedes the 2-/4-week hardcoded lag
  choice the audit flags as contradicting the literature (`GROUNDING-AUDIT.md` §5). It is hardwired
  to `category in {"Dengue", "Malaria"}` and to precipitation/temperature only
  (`PRECIP_VE, PRECIP_VL`, `TEMP_VE, TEMP_VL` at lines 126–127); nothing calls it from the
  backend, and its output (`dlnm_results.json`) is not read by `service.py`.
- **`find_path()` / `/api/graph/path`** (`service.py:1417-1454`) — a genuine Dijkstra search over
  the concept catalog, from *any* node to *any* node, not limited to the flagship five. This
  directly contradicts the flat claim in `CAUSAL-CHAIN-TECHNIQUE.md` §6 that "there is no
  discovery algorithm" — there is one, it's just not the one `get_pathway()` uses. Its weakness is
  `_edge_cost()` (`service.py:1388-1414`): a hand-tuned lookup table of fixed costs per edge
  *type* (`INCREASES`/`ENABLES` → 0.3, `OBSERVED_IN` → 0.1, `REPORTS`/`MEASURES` → 5.0, ...), not
  a cost derived from any computed evidence strength. It is a generic pathfinder over a
  non-generic, hand-scored graph.
- **`pipeline/kg/build_kg.py`'s rank-censoring bound computation** (lines 397–417,
  `table_ranked`/`table_district_min`) — for every NIH table, algorithmically determines which
  categories were rank-censored that week and computes each district's upper bound from its own
  row. This is exactly the kind of per-observation, provenance-carrying computation the causal
  layer lacks entirely.
- **The NLP Inspector** (`backend/app/modules/nlp/service.py`) — exposes, per extracted table,
  every raw string, whether it matched, and the resolved value, with zero fabrication ("Nothing
  here is fabricated: every row returned is a real row of `district_mapped`," line 9). This *is*
  a working white-box audit trail — it just stops at the extraction layer and never reaches the
  causal layer, where audit trail matters most.

### A.4 Why the ETL/KG layers *are* algorithmic (for contrast)

`build_kg.py`'s main loop (`for row in df.itertuples(...)`, line 419) processes every one of the
~2M+ gold-panel rows generically: resolve district via a crosswalk lookup table, resolve category
via a normalized-label lookup, resolve epiweek, branch on `value_status` into one of four typed
RDF shapes (`DiseaseObs` / `ReportingGap` / rank-censored). Add a new district to the gazetteer or
a new disease category to the surveillance map, and the *volume* of KG content changes
automatically — nobody edits `build_kg.py` per-district or per-category. This is the correct
baseline against which layer 5's fixed five-node list should be judged: the rest of the system
proves CHIP knows how to build things that scale with data; the causal layer is the one place that
doesn't.

### A.5 The parts that are hand-curated *and should stay that way*

Not every hardcoded piece is a defect. Three lookup tables are hand-authored and that's correct
engineering, not a shortcut to fix:

- `CANON2LOCAL` (`build_kg.py:132-172`) — canonical category name → ontology individual. This is a
  controlled-vocabulary mapping; a human has to decide that "AWD (Acute Watery Diarrhoea /
  Suspected Cholera)" is one thing. No algorithm should invent this.
- `PROVINCE_RAW2PCODE`, `SOURCE2SYSTEM` (`build_kg.py:174-192`) — small, closed, stable reference
  data (7 provinces, 6 systems). Correct to hardcode; the cost of getting this wrong (silently
  merging two provinces) is much higher than the cost of a human maintaining ~10 dict entries.
- `DOID_LABELS`, `ENVO_LABELS` (`service.py:49-66`) — display-label fallbacks for external
  ontology terms, explicitly documented as "falls back to the bare `DOID:<n>` id when a term isn't
  in this small hand-curated set" (line 47). A missing entry degrades gracefully; it doesn't break.

The distinguishing test, used throughout Part B: **does getting this wrong silently produce a
false claim, or does it just need occasional human maintenance of a small closed vocabulary?**
Category/province mappings are the second kind. The causal chain's topology and weights are the
first kind — `service.py` asserts `hazard:StandingWaterEvent` has "0 ABox instances" as a
*fact about the current graph state*, computed nowhere, true only because a person checked once.

### A.6 Why the ontology (TBox) staying hand-authored is *also* correct

Schema design — deciding that `DiseaseObs` is a `sosa:Observation`, that `HazardEvent` has
subclasses `FloodEvent`/`DroughtEvent`/`StandingWaterEvent` — is not something a generalization
effort should try to make "algorithmic." Every real-world ontology (SOSA, DOID, ENVO) is
hand-curated by a standards body; that's the correct process. `docs/DERIVATIONS.md` records this
was a deliberate departure from the original architecture's bespoke schema toward W3C SOSA/SKOS
specifically *because* hand-authoring against an external, governed standard is stronger than
inventing one, not weaker. Part B's proposal does not touch this layer; it targets the *ABox*
of causal assertions (specific edges, specific weights) sitting on top of a TBox that should
remain human-designed.

### A.7 Summary table

| Artifact | Mechanism | Class | Scales with new data? |
|---|---|---|---|
| Gold panel extraction | Table/PDF parsers | Algorithmic | Yes |
| District/category vocab lookup | Hand-curated CSV/dict | Hardcoded (correctly) | No — by design |
| KG ABox instantiation | Row-by-row typed emission | Algorithmic | Yes |
| Ontology TBox | Hand-authored schema | Hardcoded (correctly) | No — by design |
| Concept catalog (~700 nodes) | ~15 generic SPARQL scans | Algorithmic | Yes |
| `_PATHWAY_NODE_IDS` | Literal list of 5 strings | **Hardcoded** | **No** |
| Pathway edges (topology, labels, evidence text) | Four `_new_edge()` calls | **Hardcoded** | **No** |
| `CORRELATES_WITH` weights (0.208 / 0.253) | Literal floats, computed once by hand, never refreshed | **Hardcoded** (frozen algorithmic output) | **No** |
| `censored_correlation.py` model | Interval-censored MLE + cluster bootstrap | Algorithmic | Yes, but wired to 2 fixed predictors |
| `dlnm.py` model | DLNM cross-basis + censored Poisson MLE | Algorithmic | Yes, but wired to 2 fixed categories |
| `find_path()` traversal | Dijkstra | Algorithmic | Yes |
| `_edge_cost()` weights | Hand-tuned per-edge-type constants | **Hardcoded** | No |

---

## Part B — Toward a generalized causal/associational-chain engine

### B.1 What "generalize" has to mean here, precisely

`CAUSAL-CHAIN-TECHNIQUE.md` §6 already raises the correct objection to a naive fix: running a
generic path-ranker over the current graph, where three of four edges have no computed weight at
all, "would happily surface confident-looking paths built entirely out of guesses, with a ranking
score attached that implies more rigor than exists." Any proposal that doesn't answer this
objection directly is not an improvement, it's the same problem with more automation. So the
design constraint driving everything below is:

> **Every edge the engine emits must carry, as data (not prose), exactly what produced it, so a
> human or downstream consumer can tell a computed statistic from a domain-knowledge assertion
> from an untested guess — without reading source code.**

That is a description of a **white-box, graded-evidence system**, not a black-box causal-discovery
model. This also rules out reaching for the most "generalized-sounding" tool by default —
end-to-end neural causal discovery, or an LLM asked to "find causal chains in this graph," would
technically produce chains from unseen data, but would produce them *without* the audit trail the
task requires, which is the actual hard part CHIP hasn't solved yet. The rest of this document is
organized around building the audit trail as the primary artifact, with edge-discovery algorithms
as producers that feed it — not the other way around.

### B.2 Architecture overview: five stages, one shared record type

```
 ┌──────────────┐   ┌───────────────┐   ┌────────────────┐   ┌───────────────┐   ┌──────────────┐
 │ 1. Candidate  │ → │ 2. Evidence    │ → │ 3. Plausibility │ → │ 4. Chain       │ → │ 5. Review &  │
 │    generation │   │    scoring     │   │    gating       │   │    assembly    │   │    audit     │
 └──────────────┘   └───────────────┘   └────────────────┘   └───────────────┘   └──────────────┘
        │                    │                    │                   │                   │
        └────────────────────┴────────────────────┴───────────────────┴───────────────────┘
                     every stage reads/writes the same typed record: EdgeAssertion
```

Every stage consumes and produces the **same record type** (`EdgeAssertion`, defined in B.4) so
that the pipeline is inspectable at every step, not just at the end — this is what makes it
white-box rather than a black box with a report bolted on afterward.

#### Stage 1 — Candidate generation (replaces `_PATHWAY_NODE_IDS`)

Instead of a fixed 5-node list, enumerate **all** typed pairs the ontology says are potentially
related: every `(ClimateVariable | HazardEvent | ExposureCategory, DiseaseCategory |
SyndromicCategory)` pair present in the concept catalog with enough joined data to test
(`n_district_weeks` above some floor — reuse the exact join logic `censored_correlation.py`
already has, generalized from `PREDICTORS`/`_is_dengue()` to iterate every climate variable ×
every category). This is a direct generalization of code that already exists — not a new
statistical method, just removing the hardcoded predictor/outcome dict and looping.

Output: one `EdgeAssertion` candidate per pair, `epistemic_status = "candidate"`, no evidence yet.

#### Stage 2 — Evidence scoring (replaces the frozen 0.208/0.253 literals)

For every candidate pair, run the **already-built** DLNM machinery (`dlnm.py`), generalized the
same way as Stage 1 (loop over categories/variables instead of hardcoding `"Dengue"`/`"Malaria"`),
producing: a lag-response surface (0–26 weeks, not just 2 or 4), a censored-likelihood fit where
rank-censoring is material, cluster-robust CIs, and — critically, since this stage now runs
thousands of tests instead of two (audit §5b already computes this: "52 lags × 6 climate variables
× 39 categories ≈ 12,000 tests") — a **multiple-testing correction** (Benjamini-Hochberg FDR
across the whole candidate set, not per-pair p-values read in isolation). An edge only leaves this
stage with a non-null `weight` if it survives correction; otherwise it's recorded with
`epistemic_status = "tested_not_significant"` and *kept*, not deleted — a negative result is
itself an auditable fact ("we tested rainfall→typhoid and found nothing," which is exactly the
kind of claim the current system cannot make about anything outside its five nodes).

Statistical/methodological guardrails to carry over from what CHIP already learned the hard way:
- Deseasonalize and detrend every series before scoring (`dlnm.py`'s Fourier + spline trend terms)
  — skipping this is exactly how the audit's §5b warns an unbounded lag search "would produce the
  most impressive coefficients in the analysis, all of them artefacts."
- Use the tri/four-state missing-data discipline (reported/zero/rank-censored/not-reported) at
  every join, never a naive inner join — this is the bug that produced the original 0.208/0.253
  numbers in the first place (`CAUSAL-CHAIN-TECHNIQUE.md` §5.1).
- Cluster-bootstrap or cluster-robust SEs by district, never i.i.d. row-level SEs — CHIP's own
  code already does this correctly in two places; the generalized engine should inherit it, not
  relax it for speed.

#### Stage 3 — Plausibility gating (this is the answer to §6's objection)

A purely statistical score is not enough to chain edges — that's precisely the "convincing-looking
nonsense" risk. Stage 3 adds a **symbolic constraint layer**, driven by the TBox, that limits which
statistically-supported edges are even *eligible* to be linked into a multi-hop chain:

- Extend the ontology with a small, explicit **mechanism-class compatibility table** — e.g.
  `chip:ClimateVariable` may plausibly precede `chip:HazardEvent`, which may precede
  `chip:VectorMeasure` or a direct `ClimateVariable → DiseaseCategory` edge, but a
  `SurveillanceSystem → DiseaseCategory` "co-reporting" edge (the kind `_edge_cost()` currently
  punishes with a cost of 5.0 — `REPORTS`/`MEASURES`/`REPORTS_FOR`) is *never* eligible for a
  causal chain regardless of any statistic, because it's structurally co-location, not mechanism.
  This formalizes, as ontology-level typed constraints, the same distinction `_edge_cost()`
  currently encodes only as an ad hoc weight in the pathfinder.
- Every mechanistic (non-statistical) edge in this layer — e.g. "standing water enables Aedes
  breeding" — requires a **citation**, per `GROUNDING-AUDIT.md` §4/§3.3's recommendation to adopt
  **SEPIO** (Scientific Evidence and Provenance Information Ontology) for exactly this kind of
  claim. A mechanistic edge with no citation is not eligible to gate anything; it stays
  `epistemic_status = "unsupported"` and is excluded from chain assembly, visibly rather than
  silently.
- This stage is where the *type system* lives that keeps a future automatic chain-finder from
  doing what the current doc worries about: statistical strength alone never promotes an edge into
  a chain; it also has to pass through a class-compatible, cited mechanistic step, or be flagged
  explicitly as "correlational, no mechanism asserted" when presented (which is an honest and
  useful thing to say — it's what the current `CORRELATES_WITH` edges already do correctly for
  the two edges that are actually measured).

#### Stage 4 — Chain assembly (generalizes `find_path`, not `get_pathway`)

Reuse `find_path()`'s Dijkstra machinery, but replace `_edge_cost()`'s hand-tuned per-type
constants with a cost derived from the `EdgeAssertion` record itself: something like
`cost = f(q_value, effect_size, epistemic_status)` where `f` is monotonic in actual computed
evidence strength, structural co-location edges (`REPORTS`/`MEASURES`) remain excluded entirely
(not just expensive — Stage 3 already ruled them ineligible for causal framing), and edges with no
computed evidence at all cannot participate no matter how "plausible" their labels sound. The
"flagship dengue chain" becomes one output of `find_path("climate:Precipitation", "cat:dengue")`
under this scheme rather than a specially-coded endpoint — and critically, the *same* call for
`("climate:Precipitation", "cat:typhoid")` either returns a real (possibly weak, possibly
"not significant") answer or an honest "no eligible path," instead of simply not existing as a
concept.

#### Stage 5 — Review, promotion, and the audit trail

Nothing produced by Stages 1–4 should auto-publish as `asserted`. Borrowing directly from
`GROUNDING-AUDIT.md`'s own REUSED/ADAPTED/MINTED discipline (§0) and its SEPIO recommendation
(§3.3), every `EdgeAssertion` moves through an explicit state machine:

```
candidate → tested_not_significant  (terminal; kept, not deleted)
         → tested_significant → pending_review → hypothesized (statistical, cited-or-not)
                                              → asserted (mechanistic, cited, human-reviewed)
                                              → refuted (explicitly tested and rejected)
```

Promotion out of `pending_review` requires a human decision recorded in the same store (reviewer,
timestamp, rationale) — this is the human-in-the-loop step that prevents the engine from
"discovering" and silently publishing a chain built out of a seasonality artifact. This is not
extra bureaucracy bolted on; it is what turns a statistics job into a white-box system: every
number the frontend ever displays traces to a specific run, of a specific script version, that a
specific person looked at before it became visible.

### B.3 Why not [the obvious alternatives], briefly

| Approach | Why it's not the recommendation |
|---|---|
| Pearl-style formal causal discovery (PC/FCI/GES) over the KG | Requires causal sufficiency and faithfulness assumptions that heavily censored, confounded-by-seasonality surveillance data plausibly violates; would produce a *confident*-looking DAG with no natural way to express "hypothesized" vs "observed" per edge — a regression, not an improvement, on CHIP's existing graded epistemics. Worth revisiting only after Stage 2's deseasonalized, censoring-aware pairwise evidence is solid and can supply cleaner conditional-independence tests. |
| LLM-based chain extraction from bulletins/literature directly | Attractive for "unseen data," but produces claims with no reproducible numeric backing — the opposite of the audit-trail requirement. Could legitimately assist Stage 3's citation-gathering (semi-automating what `GROUNDING-IMPLEMENTATION.md` did by hand for the current chain), but every LLM-sourced claim must land as `epistemic_status="unsupported"` pending a human-verified citation, never auto-promoted. |
| Fully automatic path-ranking over current edge weights (i.e., just delete `_PATHWAY_NODE_IDS` and call `find_path` generically today) | This is exactly the failure mode `CAUSAL-CHAIN-TECHNIQUE.md` §6 already identified: most edges have no computed weight, so ranking would reward confident-sounding hardcoded labels over honest absence of data. Must not ship before Stage 2/3 exist. |
| Granger causality / transfer entropy on raw time series | A reasonable *addition* to Stage 2's evidence-scoring toolbox for variable pairs with dense enough series, but not a replacement for the censoring-aware DLNM approach CHIP already validated works for its specific (heavily censored, seasonal) data — use as a secondary corroborating signal, not the primary estimator. |

### B.4 Minimal data model addition

One new record type carries the whole system; it can be materialized either as new SOSA/SEPIO-
shaped triples in the existing store (consistent with CHIP's "everything is real RDF" discipline)
or as a parallel Parquet/DuckDB table the graph service reads at catalog-build time — the audit
trail matters more than the storage format:

```
EdgeAssertion
  id                    stable hash of (source, target, edge_type, method, version)
  source, target        concept-catalog node ids (climate:*, cat:*, hazard:*, vector:*, ...)
  edge_type             INCREASES | ENABLES | CORRELATES_WITH | ... (TBox-declared, not a bare string)
  epistemic_status       candidate | tested_not_significant | tested_significant | pending_review
                          | hypothesized | asserted | refuted
  evidence_type          statistical | mechanistic | literature
  method                 e.g. "dlnm.py v3, censored-Poisson, districts clustered"
  script, git_commit     reproducibility: exact code that produced this record
  params                 JSON: lag range, spline df, seed, n_boot, etc.
  n_obs, n_censored, n_clusters
  effect_size, ci95, p_value, q_value (post multiple-testing correction)
  citations[]            DOI/URL list (mechanistic/literature edges only; required to reach `asserted`)
  superseded_by          link to the record that replaced this one (never overwrite in place —
                          `service.py` already does this manually today by leaving 0.208 stale
                          instead of editing it; make that discipline structural)
  reviewed_by, reviewed_at, review_note   (set only at pending_review -> hypothesized/asserted/refuted)
```

This is a direct generalization of fields CHIP already has scattered across different places: the
`evidence`/`epistemic_status`/`weight`/`attrs` fields `_new_edge()` already builds
(`service.py:216-223`), the `sourceFile`/`tableNo`/`sourceRow` provenance triples `build_kg.py`
already emits on every observation, and the REUSED/ADAPTED/MINTED discipline
`GROUNDING-AUDIT.md` §0 already applies by hand. The proposal is to make all three the same typed
thing instead of three different conventions living in three different files.

### B.5 Phased rollout (so this doesn't become a rewrite)

1. **Generalize Stage 1+2 only**, offline, as a batch script (`pipeline/analysis/
   edge_discovery.py`, sibling to `dlnm.py`) that loops every climate/hazard/exposure ×
   disease/syndromic category pair and writes `EdgeAssertion` rows to a new Parquet table. No
   backend change yet. This alone answers "does anything besides rain/temp→dengue show a real
   signal" — currently an unanswerable question.
2. **Add Stage 3's plausibility table** as a small hand-authored CSV/TTL extension (same spirit as
   `CANON2LOCAL` — a short, human-reviewed, closed vocabulary, not an algorithm) gating which
   `EdgeAssertion` rows are chain-eligible.
3. **Wire `service.py`'s `_build_catalog()` to read the `EdgeAssertion` table** instead of the four
   literal `_new_edge()` calls at lines 474-519, keeping `_PATHWAY_NODE_IDS` as one *optional*
   curated view (a saved query, not the only view) rather than deleting the flagship endpoint
   outright — it remains a legitimate "handpicked, editorially reviewed example" surfaced
   alongside the general `find_path` result, not instead of it.
4. **Replace `_edge_cost()`'s constants with the `EdgeAssertion.effect_size`/`q_value`-derived
   cost** described in B.2 Stage 4, so `/api/graph/path` between arbitrary nodes reflects real
   evidence.
5. **Only then** consider Stage 5's review UI (a small internal tool to move records through the
   state machine) and, further out, semi-automated literature-citation assistance for Stage 3.

Each step is independently shippable and independently useful — step 1 alone, run once, already
answers questions the current system structurally cannot (e.g., "is there a real climate signal
for typhoid?"), and nothing before step 3 touches the API or the frontend at all.

### B.6 What this buys, concretely

- **Coverage**: every climate/hazard/exposure-vs-outcome pair the data can support gets tested,
  not just the one pair a person picked in 2026.
- **Honesty at scale**: "no significant association found" becomes a representable, storable,
  displayable fact instead of simply absent from the graph — which is itself a form of grounding
  the current system cannot do (it can only be silent about untested pairs, which looks identical
  to "we checked and found nothing").
- **A real audit trail**: any edge, old or new, answers "how do you know that" with a script name,
  a git commit, a sample size, and a p-value — not a hand-written sentence that has to be manually
  kept in sync with a script that runs separately (the exact drift that already happened once:
  `service.py`'s 0.208 vs. `censored_correlation.py`'s corrected estimate).
- **Direct alignment with `GROUNDING-AUDIT.md`'s own top recommendation** (§7, item 1: "Extend
  lags to 0–26 weeks and re-analyse as a DLNM surface") and with the original architecture's
  `Assertion`/`Evidence` design (`docs/DERIVATIONS.md` §I.1) that was scoped but never built —
  this proposal is best read as finishing that original design with the statistical rigor CHIP
  has since developed (`dlnm.py`, `censored_correlation.py`), rather than as a new direction.
