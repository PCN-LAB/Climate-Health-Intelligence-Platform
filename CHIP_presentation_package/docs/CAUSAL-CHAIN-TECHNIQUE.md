# The flagship causal chain: what it is, why it was built this way, and how

This document explains, from first principles, the technique behind CHIP's
"climate → dengue" causal chain — the 5-node pathway served by
`GET /api/graph/pathway` (`backend/app/modules/graph/service.py:791`) and
described narratively in `docs/KG-VIZ-SPEC.md` §4.2. It exists because the
question "how did we arrive at this chain — is it inferred or asserted?"
comes up repeatedly, and the honest answer has enough moving parts (an
ontology decision, a data-completeness bug, and two different statistical
techniques) that it deserves one place to live.

---

## 1. What the chain actually is

Five nodes, four typed edges:

```
climate:Precipitation ──INCREASES──▶ hazard:StandingWaterEvent
climate:AirTemperature ─┐            │
                         │            ENABLES
                         │            ▼
                         │      vector:AedesContainerSurveillance
                         │            │
                         │          INCREASES
                         │            ▼
                         └────CORRELATES_WITH────▶ cat:dengue
                              CORRELATES_WITH
```

Every edge in the real graph carries three fields the diagram above can't
show: a `type` (`INCREASES` / `ENABLES` / `CORRELATES_WITH`), an
`epistemic_status` (`asserted` / `hypothesized`), and a free-text
`provenance` string that says exactly what evidence — if any — backs that
specific arrow. That third field is the actual point of the whole design,
and section 3 explains why.

---

## 2. Ground zero: why does this chain exist at all?

Walk back to the actual constraint that produced it, because the shape of
the chain is a direct consequence of what data CHIP has, not a modeling
choice made in the abstract.

- The project's mandate is a **climate-health early-warning platform** for
  Pakistan. Dengue is the disease with the clearest seasonal, climate-linked
  signal in the surveillance data, so it's the natural flagship example.
- CHIP has **three real, disjoint data sources** that each cover one piece
  of the mechanism and nothing else:
  - **Open-Meteo/ERA5** → daily precipitation and temperature, back to 1940,
    per district (decision D2 in `docs/HANDOFF.md` — this replaced an
    unusable 7-day GRIB sample that had no precipitation variable at all).
  - **PITB-DSS entomological bulletins** → real container-index mosquito
    surveys in specific Punjab districts (this is where
    `vector:AedesContainerSurveillance` comes from — it is the one node in
    the chain grounded in actual field observation, not remote sensing or
    inference).
  - **NIH IDSR weekly bulletins** → disease case counts per district, dengue
    included.
- Nothing in CHIP's data directly observes **standing water**. There is no
  flood-extent satellite layer, no PDMA inundation report, ingested yet.
  `hazard:StandingWaterEvent` exists in the ontology (`docs/CHIP-ONTOLOGY-v2.md`
  §1, mapped to ENVO:03501370 "stagnant water") as a *class*, with **zero**
  individuals asserted anywhere in the graph.

So the chain's shape is simply: *walk the only mechanistic path that
connects the three real datasets CHIP has, and be honest about the one
gap in the middle where no data exists at all.* Nothing about the topology
was inferred by an algorithm — it was chosen by a person because it's the
one path where every node corresponds to something in the data model, and
it's short enough to explain in one sentence.

---

## 3. The core design decision: separate the *shape* of the story from the *evidence* for each step

This is the actual engineering decision worth understanding, because it's
not obvious and it's the reason the implementation looks the way it does.

A naive version of this feature would draw one arrow from "rain" to
"dengue outbreak" and call it done. That would be **actively misleading**:
it implies a single, uniformly-supported causal claim, when in reality the
five nodes are backed by three completely different epistemic situations:

| Situation | Example in this chain | What "evidence" means here |
|---|---|---|
| **Pure domain knowledge, zero data** | rain → standing water; standing water → breeding | Nothing is measured. These are textbook vector-ecology facts, asserted because they're true in general, not because CHIP observed them happening. |
| **Grounded by adjacent data, not directly measured** | vector density → dengue transmission | Real mosquito-survey numbers exist upstream (PITB-DSS), but the specific step "more mosquitoes → more transmission" is not itself computed from CHIP data — it's asserted, but next to real numbers rather than in a vacuum. |
| **A real, computed statistic** | rain → dengue (direct); temperature → dengue (direct) | An actual correlation was computed from actual joined climate + disease data. This is the only part of the chain that is "data-driven" in the sense of "a number came out of a calculation," as opposed to "a person wrote a plausible sentence." |

The system's answer to this problem is to make the *evidence type itself*
a first-class, queryable field on every edge (`epistemic_status`,
`provenance`), rather than hiding the distinction in a doc that most
consumers of the API will never read. That's why `get_pathway()` in
`service.py` builds each edge with an explicit provenance string instead of
just a label — e.g. the rain→standing-water edge's provenance literally
says *"0 ABox instances are asserted in the graph"*, in the data returned
to the frontend, not just in a code comment.

This single decision — evidence-type-as-data instead of evidence-type-as-
prose — is the throughline for the rest of this document. Every other
choice described below exists to make that distinction trustworthy rather
than decorative.

---

## 4. How the chain is actually produced (mechanically)

There is **no discovery algorithm**. `get_pathway()` selects five
hard-coded node IDs out of whatever's currently in the concept catalog:

```python
_PATHWAY_NODE_IDS = [
    "climate:Precipitation", "climate:AirTemperature", "hazard:StandingWaterEvent",
    "vector:AedesContainerSurveillance", "cat:dengue",
]
```

Every API call returns the same five nodes and the same edge types, every
time, regardless of what's in the triple store at that moment (the only
thing that varies per-request is the `OBSERVED_IN` grounding edges to real
districts, and whether `include_grounding` is set). This is a deliberate,
not an accidental, simplification — see section 6 for why generalizing it
is not simply an upgrade.

For each of the four causal/statistical edges, the code adds it only if
both endpoint nodes exist in the catalog, and attaches a provenance string
written by a person at the time the edge was authored:

- **rain → standing water** (`INCREASES`): provenance states plainly that
  zero `StandingWaterEvent` individuals exist in the graph — this edge is
  a pure ontological/mechanistic assertion, full stop.
- **standing water → vector** (`ENABLES`): same category — standard vector
  ecology, not measured.
- **vector → dengue** (`INCREASES`): provenance notes the *count* of real
  PITB-DSS container-index readings backing the vector node
  (`vec_count` districts), while being explicit that the vector→transmission
  step itself isn't measured — grounded-but-still-hypothesized.
- **rain → dengue** and **temperature → dengue** (`CORRELATES_WITH`): these
  carry an actual `weight` (the correlation coefficient) and `attrs` with
  `lag_weeks`, `rho`, and `n_district_weeks` — this is the one place a real
  statistic was computed and frozen into the code as a literal.

---

## 5. The statistic behind the two `CORRELATES_WITH` edges — old method, why it broke, and the fix

This is the part of the chain that was ever actually "data-driven," so it's
worth tracing precisely.

### 5.1 What was originally computed (and its bug)

A one-off analysis (documented in `docs/FINDING-rank-censoring.md`, no
reusable script existed for it) inner-joined the climate panel and the NIH
dengue panel on `(district, epiweek)`, lagged precipitation by 2 weeks and
temperature by 4 weeks, and ran `scipy.stats.spearmanr` — a **rank
correlation**, chosen over Pearson because dengue counts are heavily
right-skewed (a handful of outbreak weeks, many near-zero weeks), and rank
correlation is robust to that non-linearity in a way a raw linear
correlation isn't. That produced ρ = +0.208 (precipitation) and ρ = +0.253
(temperature), on a sample of 1,304 district-weeks / 141 districts, which
were then hand-copied as `weight=` literals into `service.py`.

The bug: **the join itself is a selection filter.** NIH district bulletins
are rank-censored — 409 of 517 tables report only their top-10 diseases
that week (`docs/FINDING-rank-censoring.md`). Dengue appears in just 12%
of NIH district tables. An inner join on "rows where dengue has a value"
keeps only the weeks where dengue was big enough to crack the top 10, and
silently drops every week where dengue existed but didn't rank —
which is not the same as dengue being zero. Correlating a variable against
a version of itself with the low end sliced off is a textbook case of
**range restriction**, which mechanically distorts a rank correlation. The
finding doc's own conclusion was that this makes ρ an underestimate — a
directional assumption that turns out to only be half right (section 5.3).

### 5.2 The fix: interval-censored (Tobit-style) maximum likelihood

`pipeline/analysis/censored_correlation.py` replaces the naive join with a
model that uses the missing weeks instead of discarding them. For every
NIH district-week, three states are distinguished (this is the KG's own
tri-state missing-data discipline, applied here at the analysis layer):

1. **Exact** — dengue was one of that week's ranked categories, and the
   district's cell has a real reported/zero value. Known exactly.
2. **Rank-censored** — dengue was not one of that table's tracked
   categories *at all* that week (the whole table only ever listed N other
   diseases). The true count is unknown but **bounded**: it lies in
   `[0, U]`, where `U` is the smallest value the district reported among
   the categories that *did* make that table. This is real, usable
   information that a plain join throws away.
3. **True missing** — dengue *is* one of the table's tracked categories,
   but the district's cell is explicitly `NR` (not reported). This is a
   different failure mode (the district didn't report, vs. the disease
   didn't rank) and is genuinely unknown — it's dropped, never treated as
   0 or as bounded by `U`.

The model: `log1p(dengue_count)` is treated as a latent Normal variable
with mean `β0 + β1·x` (x = standardized precipitation-lag-2w or
temperature-lag-4w). Exact rows contribute a normal density term to the
likelihood; rank-censored rows contribute the probability mass the model
places inside `[0, log1p(U)]` via the normal CDF — this is what "interval
regression" / "Tobit-style" means mechanically. There's no off-the-shelf
`statsmodels`/`sklearn` estimator for a per-row-varying censoring bound
like this, so the negative log-likelihood is written out explicitly and
minimized with `scipy.optimize.minimize`.

A second, independent correction is layered on top: standard errors, the
95% CI, and the p-value come from a **cluster bootstrap over districts**
(resample whole districts with replacement, not individual district-weeks)
because weeks within the same district are autocorrelated — the original
analysis also implicitly (and incorrectly) treated every district-week row
as independent.

### 5.3 What actually came out, and why it matters

Running the script produced a genuinely non-obvious result — the kind that
justifies why "properly handling censoring" needed a real model rather
than a doc-level assumption:

| Predictor | Old ρ (naive, exact-only) | Censoring-aware standardized β₁ | 95% CI | Verdict |
|---|---|---|---|---|
| Precipitation, lag 2w | +0.208 | **+0.037** | [-0.005, +0.085] | **Not distinguishable from zero** |
| Temperature, lag 4w | +0.253 | **+0.134** | [+0.074, +0.203] | Real, but roughly half the naive size |

The finding doc assumed censoring would make *every* association look
**stronger** once corrected ("the true association is likely stronger than
these numbers"). That assumption held for temperature and **failed** for
precipitation. The reason is visible in the data: most rank-censored
district-weeks have an upper bound of 0 (the median computed upper bound
across ~11,700 censored district-weeks is exactly 0) — meaning most of the
"missing" weeks were weeks where essentially every disease that district
tracked was reported as zero or near-zero that week, i.e. genuinely quiet
weeks, not high-dengue weeks that got arbitrarily excluded. Once those
quiet weeks are folded back in with their correct (near-zero) bound
instead of being dropped, precipitation's apparent association — which was
measured entirely on a self-selected high-tail sample — mostly evaporates,
while temperature's holds up because it's actually present broadly across
the sample, not just in the tail.

**The general lesson, stated plainly:** attenuation from truncating a
variable's range does not have a knowable direction or magnitude in
advance — it depends on *where* the missing values would have sat in the
distribution, and that has to be measured, not assumed. This is precisely
why `docs/FINDING-rank-censoring.md`'s Required Changes item 4 says
"analytics must use censoring-aware methods... rather than naive
correlation on observed rows" — and why that requirement is not
theoretical box-ticking.

### 5.4 Honest limitation of the fix itself

The upper bound `U` is computed **per district-row** — the smallest value
that specific district reported among the categories the table did track
that week — not from the true province/national aggregate ranking
threshold NIH actually used to decide the table's top-10. It's the
tightest bound derivable from the panel as it exists today, and it's
exactly what the finding doc's Required Changes item 1 asks for, but it's
an approximation, not a proof. The honest next step, per that same doc, is
a first-class `chip:RankCensoredObservation` KG class carrying
`chip:upperBound` and `chip:censoringRank` as asserted data, so this bound
is computed once during ingestion and queried, rather than reconstructed
by a script every time someone wants to check it.

---

## 6. Why the chain's *topology* stays hard-coded (for now)

Section 4 already established there's no path-finding algorithm — the five
nodes are a fixed list. This is worth defending explicitly, because "make
it data-driven" sounds like a strict improvement, and here it isn't, yet.

A generic version would run a graph query — e.g. a SPARQL property path —
that finds and ranks *any* path from a climate variable to a disease
category by edge weight or statistical significance, instead of
special-casing dengue. The problem: **three of this chain's four edges are
`hypothesized`, with no computed weight behind two of them at all** (the
mechanistic ones have no `weight` field — there's nothing to rank by).
A generic path-ranker run over a graph that's still mostly
domain-knowledge assertions rather than measured edges would happily
surface confident-looking paths built entirely out of guesses, with a
ranking score attached that implies more rigor than exists. Making the
*evidence* trustworthy (section 5, and the `chip:RankCensoredObservation`
work it points to) has to come before making the *path selection* generic
— otherwise the generalization just produces more convincing-looking
nonsense faster.

---

## 7. Where this leaves the implementation today

- The chain's **shape** (5 nodes, 4 edge types) is hand-authored and static
  — a deliberate simplification, not a placeholder for a missing feature.
- **Two of the four edges have zero data behind them** (rain→standing
  water, standing water→vector) and are labeled `hypothesized` accordingly
  — this is not a bug, it's the system correctly representing a real gap
  (no flood/inundation data source is ingested yet).
- **One edge is grounded-but-unmeasured** (vector→dengue) — real
  entomological data sits next to it, but the specific mechanistic step
  isn't computed from CHIP data.
- **Two edges (`CORRELATES_WITH`) are the only ones a computation actually
  produced**, and that computation had a real, now-fixed bug. The
  corrected numbers live in `docs/FINDING-censored-correlation-recompute.md`
  — `service.py`'s literals (`weight=0.208` / `weight=0.253`) have **not**
  been changed to match; that's a separate decision (swapping a rank
  correlation for a regression coefficient changes the API's response
  shape and what the frontend displays) and should be made deliberately
  rather than as a side effect of this analysis.
