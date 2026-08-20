# Knowledge-graph visualisation — rebuild spec

**Date:** 2026-08-20 · **Status:** authoritative
**Trigger:** the first KG screen was rejected — "shows a fan, not a knowledge graph".

---

## 1. Diagnosis: the renderer was not the main problem

The default view (`focus=cat:dengue&depth=1`) is 41 nodes / 40 edges where **every edge is
`REPORTS`** — one disease node with 40 district spokes. Depth 2 gives 79 nodes / 1,091 edges of
which **856 are still `REPORTS`**. Four edge types exist in the whole projection:
`REPORTS`, `MEASURES`, `OBSERVED_IN`, `REPORTS_FOR`. All 1,091 are `epistemic_status: observed`.

That is a **bipartite co-occurrence mesh**, not a knowledge graph. No hierarchy, no ontology
mappings, no provenance chain, no direction of meaning — so no layout could have made it
informative.

Meanwhile the store *does* hold the interesting structure — it is simply not projected:

| Relation | Count | What it gives us |
|---|---:|---|
| `exactMatch` / `narrowMatch` / `relatedMatch` / `broadMatch` / `closeMatch` | 33 / 8 / 5 / 2 / 2 | the SKOS bridge to **DOID / ENVO** — cross-ontology alignment |
| `subClassOf` | 17 | the **class hierarchy** (SurveillanceCategory → Disease/Syndromic/Exposure) |
| `precedes` | 450 | the **epi-week spine** — the time axis as a real path |
| `domain` / `range` / `subPropertyOf` | 14 / 17 / 1 | the **schema (TBox)** itself |
| `hasFeatureOfInterest` / `observedProperty` / `phenomenonTime` / `madeBySensor` / `usedProcedure` | 751k / 720k / 751k / 517k / 233k | the **SOSA observation pattern** — the actual information flow |
| `reportedBy` / `confirmationStatus` / `reportedAs` | 53 / 37 / 181 | provenance + epistemic qualifiers |

**So the fix is two-sided: enrich the projection, then render it properly.**

## 2. Node and edge typing (the contract)

Every node carries `type`; every edge carries `type` **and** `epistemic_status`.
The renderer styles by these — one visual language, no per-screen special-casing.

**Node classes** (distinct shape *and* colour, never colour alone):

| Class | Meaning |
|---|---|
| `Class` / `Property` | TBox schema terms |
| `SurveillanceCategory` (+ Disease / Syndromic / Exposure subtypes) | what is counted |
| `ExternalConcept` | DOID / ENVO / PATO terms reached by SKOS |
| `Location` | district / province |
| `EpiWeek` | time |
| `ClimateVariable` · `HazardEvent` · `VectorMeasure` | the mechanism |
| `SurveillanceSystem` · `Procedure` | who/how it was produced |
| `Observation` (Disease / Climate / Vector) · `ReportingGap` · `RankCensoredObservation` | the four data states |

**Edge classes:** `semantic` (SKOS, subClassOf), `structural` (SOSA links), `temporal`
(`precedes`), `causal` (the flagship chain), `reporting` (the bulk REPORTS/MEASURES mesh).
Render `epistemic_status` as line style: **solid = observed, dashed = hypothesized,
dotted = asserted**.

## 3. Renderer requirements

- **Cytoscape.js** (`cytoscape@3.34`, `cytoscape-fcose`, `cytoscape-dagre` — all verified to load
  on Node 18) replaces the hand-rolled d3 force layout.
- **Layouts, user-switchable:** `dagre` for directional flow (the default for schema/causal
  views — this is what makes information *flow* legibly), `fcose` for exploration, `concentric`
  for ego-networks.
- **Every relationship must be visible and inspectable.** No silent client-side capping. Where a
  neighbourhood is genuinely too dense to draw, the UI must offer an explicit, user-controlled
  filter (by edge type / epistemic status / weight) and state exactly what is hidden and why —
  never drop edges quietly.
- **Edge labels** on demand (always for sparse views, on hover/selection for dense ones).
- **Inspection:** click a node or edge → full detail incl. IRI, attributes, provenance
  (source file / table), ontology mappings. This screen is also an **error-finding tool**:
  the user must be able to spot a wrong mapping or a bogus edge by eye.
- **Legend** covering every node class and edge class actually present in the current view.

## 4. Views to provide

1. **Schema / ontology view** — the TBox: classes, `subClassOf`, `domain`/`range`, and the SKOS
   bridge out to DOID/ENVO. Small, dense with meaning, dagre-layered. This is the view that
   proves the ontology is right.
2. **Causal pathway view** — Precipitation → StandingWater → AedesContainerSurveillance → Dengue,
   with observed vs hypothesized clearly distinguished.
3. **Observation anatomy view** — one `DiseaseObs` exploded into its SOSA parts
   (FeatureOfInterest / ObservedProperty / phenomenonTime / resultTime / madeBySensor /
   usedProcedure / result) — the "information flow" for a single fact, with provenance.
4. **Explorer** — free traversal from any focus node, with depth and type filters.

## 5. Correctness (unchanged, still binding)

The four data states stay distinct and never collapse: `reported` / `zero` / `not_reported` /
`rank_censored`. A hypothesized edge must never be drawn as though measured.
See `docs/FINDING-rank-censoring.md`.

---

## 6. Delivered (2026-08-20)

Rebuilt on **Cytoscape.js 3.34 + fcose + dagre**; the hand-rolled d3-force renderer is gone
(22 new files, ~3,200 LOC). Four views live on the real API. Build passes, contrast 26/26.

**Visual encoding** — shape *and* colour per node class, never colour alone:
Class/Property = rounded rect · SurveillanceCategory = ellipse · ExternalConcept (DOID/ENVO) =
hexagon · Location = pentagon · ClimateVariable = diamond · VectorMeasure = star ·
HazardEvent = triangle · SurveillanceSystem = barrel · ReportingGap / RankCensored = octagon with
a dashed hatched border and a ⊘ / ≥ badge, so they can never read as a zero even in greyscale.
Edge colour by `edge_class`; **line style by epistemic status — solid observed, dashed
hypothesized, dotted asserted.**

**Verified rendering** (live, both themes): Schema 123 nodes / 89 edges · Causal pathway 5/5
(41/41 with grounding on) · Observation anatomy 5/4 across all four data states ·
Explorer 9/8 with `REPORTS` excluded.

### Layout corrections made during review

Two views were unreadable as first built, and the cause was the same in both: **dagre lays
disconnected components side by side.**
- **Schema** contains ~33 disjoint SKOS pairs (a `chip:` term and the DOID/ENVO term it maps to,
  connected to nothing else). dagre produced a ~6000px strip that fit-to-bounds then shrank to two
  rows of unreadable dots. **Default changed to `fcose`**, which packs components.
- **Causal pathway** drew the 5-node chain together with 36 grounding districts, whose flat row
  crushed the actual story. **Grounding is now off by default** behind an explicit checkbox
  (`include_grounding=false`), so the chain reads at full size.

### Also fixed

`dashboard/.env.local` had gone missing, so Vite silently fell back to `VITE_USE_MOCK=true`. The
app looked plausible — real district names, a Pakistan map — but was serving **synthetic data**,
and every `/api/graph*` view showed "endpoint not deployed". Restored with a comment explaining
the failure mode, since it is silent and convincing.
