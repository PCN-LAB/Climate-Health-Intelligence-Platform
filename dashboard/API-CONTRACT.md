# CHIP Dashboard — API Contract

This is the contract the frontend (`dashboard/`) is built against. It is
authoritative for the backend worker implementing `chip-serving`: match
these shapes exactly for the core endpoints and the frontend needs zero
changes to switch from the mock server to the real one (see "Switching from
mock to real" below).

TypeScript types for every shape here live in `src/api/types.ts` — treat
that file as the machine-readable mirror of this document; if they ever
diverge, `types.ts` reflects what the frontend actually sends/parses.

All endpoints are `GET`, JSON, no auth (auth/session/RBAC from subsystem
06 §5 is out of scope for this MVP — every request here is unauthenticated).
Errors return a small RFC-7807-flavored body:

```
{ "title": string, "status": number, "detail"?: string }
```

## Demo mode: `mode=real|synthetic`

Every endpoint below (core, supplementary, and the knowledge-graph group)
additionally accepts `mode=real|synthetic`, defaulting to `real` when
omitted — this is the query-string hook for the UI's real/synthetic demo
toggle. `real` is the actual, gappy Pakistani surveillance data (the
tri-state `value_status` semantics below are exactly what makes that
honest). `synthetic` is a complete, gap-free dataset with the identical
schema, meant to demonstrate what the platform looks like with ideal data
— against it, `/api/quality` naturally reports ~100% `reported`/`zero`
coverage and zero `not_reported`/`rank_censored` cells, since the synthetic
panel has none by construction.

Both datasets are loaded simultaneously in the backend process at startup
(see `backend/app/data/build.py` and `backend/app/data/graph_store.py`), so
the toggle is instant — no backend restart needed to switch. If a client
requests `mode=synthetic` and the synthetic dataset/KG store hasn't been
built yet (the pipeline worker producing it may still be running), the
endpoint returns a plain 4xx in the same `{title, status, detail}` shape
above (`title: "Synthetic dataset not available"` for the data endpoints,
`"Synthetic knowledge graph not available"` for the `/api/graph*` group)
rather than crashing or silently falling back to real data. An unrecognized
`mode` value (anything other than `real`/`synthetic`) is also a 4xx.

## Core contract

### `GET /api/meta?mode=real|synthetic`

Everything the UI needs to populate its dropdowns/slider before any chart
or map data loads.

```
200 {
  "categories": [ { "id": "dengue", "label": "Dengue", "kind": "disease" }, ... ],
  "weeks": ["2026-W05", "2026-W06", ..., "2026-W34"],   // ascending
  "provinces": [ { "pcode": "PKP-1YQG", "name": "Azad Kashmir" }, ... ],
  "boundary_vintage": "mock-pcode-160geom-160data-2026-08-17"
}
```

- `categories[].kind` is `"disease"` or `"syndrome"` — per
  ORCHESTRATOR-FINDINGS.md F-D, IDSR reports mix confirmed diseases with
  syndromic surveillance categories (ILI, AWD, AFP); the frontend doesn't
  currently render this distinction differently, but the field is real and
  should stay honest so a future UI pass can (e.g. a "suspected/syndromic"
  badge).
- `weeks` are ISO-ish epi-week strings, `YYYY-Www`, matching subsystem 06's
  `epi_week` convention.
- `boundary_vintage` is a free-text tag identifying which geometry file the
  data was generated/joined against — surfaced so a stale-geometry bug is
  diagnosable from the API response alone.

### `GET /api/map?category=<id>&epiweek=<YYYY-Www>&mode=real|synthetic`

The choropleth payload: one row per district for one category/week.

```
200 {
  "epiweek": "2026-W34",
  "category": "dengue",
  "features": [
    { "pcode": "PK101", "district": "Bagh", "province": "Azad Kashmir",
      "value": 16, "value_status": "reported" },
    { "pcode": "PK102", "district": "Bhimber", "province": "Azad Kashmir",
      "value": 0, "value_status": "zero" },
    { "pcode": "PK108", "district": "Barkhan", "province": "Balochistan",
      "value": null, "value_status": "not_reported" },
    ...
  ]
}
```

- `value_status` is a **tri-state**, not a boolean: `"reported"` (a real
  count > 0), `"zero"` (explicitly reported as zero cases — a real
  observation), `"not_reported"` (no data — `value` is `null`). Collapsing
  "zero" and "not_reported" together was flagged as the single most
  consequential defect in the existing bronze pipeline
  (ORCHESTRATOR-FINDINGS.md F-B point 4) — this contract exists specifically
  so the dashboard never repeats that mistake. **`value` must be `null`,
  never `0`, when `value_status` is `"not_reported"`.**
- `pcode` should be an OCHA COD-AB admin-2 P-code (subsystem 06 §0's
  `district_code` convention). The mock server uses whatever `pcode` the
  geometry file provides, so this is already end-to-end consistent with
  `geo/pakistan_districts_web.geojson` if that's the file in use.
- One `/api/map` response is expected to contain **every district you know
  about**, even ones with no data — send `value_status: "not_reported"`
  rather than omitting the row. The frontend logs a mismatch warning (and
  shows a small toast) for any geometry polygon with no corresponding row,
  or any row with no corresponding polygon — omitting rows only makes that
  noisier, not cleaner.

### `GET /api/timeseries?pcode=<p>&category=<id>&mode=real|synthetic`

One district's full history for one category, climate-joined per point.

```
200 {
  "pcode": "PK101",
  "category": "dengue",
  "points": [
    { "epiweek": "2026-W05", "week_start": "2026-01-26",
      "value": 4, "value_status": "reported",
      "precip_sum_mm": 12.3, "temp_mean": 14.1 },
    ...
  ]
}
```

- `points` should cover the full `weeks` range from `/api/meta`, in
  ascending order.
- `precip_sum_mm` / `temp_mean` are expected on **every** point regardless
  of `value_status` — climate data has its own, independent completeness
  and shouldn't be withheld just because the epi count is missing that
  week.

### `GET /api/district/:pcode?mode=real|synthetic`

The district-detail summary: latest snapshot across all categories, plus a
rolled-up data-quality count.

```
200 {
  "pcode": "PK101", "district": "Bagh", "province": "Azad Kashmir",
  "latest_epiweek": "2026-W34",
  "categories": [
    { "id": "dengue", "label": "Dengue", "value": 16, "value_status": "reported" },
    { "id": "ili", "label": "Influenza-like Illness (ILI)", "value": null, "value_status": "not_reported" },
    ...
  ],
  "quality": { "reported": 144, "zero": 22, "not_reported": 14 }
}
```

- `quality` counts are cell-level, across **all categories and all weeks**
  in the series (i.e. `categories.length * weeks.length` cells total) — it
  answers "how trustworthy is this district's reporting overall", which is
  a different question than any single category's current status.

### `GET /api/top?epiweek=<w>&category=<id>&limit=<n>&mode=real|synthetic`

Ranked list for the Overview screen's "top districts this week" panel.

```
200 { "items": [ { "pcode": "PK306", "district": "Hunza", "value": 50 }, ... ] }
```

- Sorted descending by `value`. Rows with `value_status !== "reported"`
  should be excluded (a district with 40 cases beats an NR district — NR
  isn't a value to rank).
- `limit` defaults to 10, capped at 100 by the mock server; match that cap
  or document a different one.

### `GET /api/trends/climate-threshold?metric=<id>&op=gt|gte|lt|lte&value=<n>&epiweek=<YYYY-Www>&category=<id>&mode=real|synthetic`

Powers the Trends screen's climate-threshold search (part B): "which
districts had `metric` `op` `value` in `epiweek`, and what was their
`category` disease value that week?" Every district is returned, not just
the ones that met the condition, with its disease value honestly
tri-stated exactly like `/api/map` — a rank-censored or not-reported
district is never coerced to "did not meet the condition" by zeroing it.

`metric` is validated server-side against an allow-list of `climate_dim`
columns (see `backend/app/modules/trends/service.py`): `precip_sum_mm`,
`precip_days_gt1mm`, `temp_max_mean`, `temp_min_mean`, `temp_mean`,
`rh_mean`, `et0_mean`, `heat_stress_days_ge40c`, `precip_sum_mm_roll4w_sum`,
and the `_lag_1w`..`_lag_4w` variants of `precip_sum_mm`/`temp_mean`. An
unknown metric or `op` returns `400`.

```
200 {
  "metric": "precip_sum_mm", "op": "gt", "value": 50.0,
  "epiweek": "2024-W30", "category": "dengue",
  "districts": [
    { "pcode": "PK526", "district": "Nowshera", "province": "Khyber Pakhtunkhwa",
      "metric_value": 72.8, "meets_condition": true,
      "value": null, "value_status": "rank_censored", "upper_bound": 0.0 },
    { "pcode": "PK630", "district": "Rawalpindi", "province": "Punjab",
      "metric_value": 71.5, "meets_condition": true,
      "value": null, "value_status": "not_reported" },
    { "pcode": "PK101", "district": "Bagh", "province": "Azad Kashmir",
      "metric_value": 12.1, "meets_condition": false,
      "value": 16, "value_status": "reported" },
    ...
  ]
}
```

- `districts` always contains **all 164 districts** — filter/sort
  client-side on `meets_condition`, never drop rows server-side.
- `metric_value` is `null` when the climate panel has no reading for that
  district/week (e.g. before the 2020-W53 climate-panel start) — distinct
  from `metric_value: 0`, and such a district always has
  `meets_condition: false`.
- `value`/`value_status` follow the exact tri-state (+`rank_censored`)
  semantics as `/api/map` and `/api/timeseries` — `upper_bound` is present
  only when `value_status === "rank_censored"`.
- Sort order: districts with `meets_condition: true` first (strongest
  `metric_value` first within that group), then the rest — a convenience,
  not a substitute for `meets_condition`-based filtering.

## Supplementary endpoint (additive, not required)

### `GET /api/national-timeseries?category=<id>&mode=real|synthetic`

Pre-aggregated national series powering the Overview screen's epi-curve +
climate-overlay chart, so the frontend doesn't have to fan out to 150+
`/api/timeseries` calls just to draw one chart.

```
200 {
  "category": "dengue",
  "points": [
    { "epiweek": "2026-W05", "week_start": "2026-01-26",
      "total_cases": 712, "districts_reported": 148, "precip_mean_mm": 9.4 },
    ...
  ]
}
```

This is **not** part of the core contract — it's additive and non-breaking,
included because the real backend already has `gold.epi_weekly` /
`gold.climate_weekly` aggregated in Postgres and can expose the same shape
cheaply (a `GROUP BY epi_week` over the same views the other endpoints
already query). If the real backend doesn't implement it yet, the Overview
screen degrades to showing "National epi curve unavailable" rather than
failing — it does not block the Map or District screens, which don't call
it.

### `GET /api/quality?mode=real|synthetic`

Also additive, not part of the core contract. Data-quality rollups for the
whole loaded panel (row counts by `value_status`/`value_type`, district/
category matching gaps, per-source epi-week coverage, climate-join
coverage, NIH rank-censoring counts) — see `backend/app/modules/quality/`
for the full response shape, which is stable and unchanged by this
revision except for a new top-level `"mode"` echo field. **This is the
demo's main proof point**: run with `mode=synthetic` it naturally reports
~100% `reported`/`zero` rows and `rank_censored_cells: 0`, since none of
the rollup queries hardcode an assumption that gaps or censoring exist —
they just count what's actually in the panel for that mode.

## Knowledge graph endpoints (additive, not required)

Backing the Knowledge Graph screen (`CHIP_Screen_03_KnowledgeGraph.html` / `chip-graph.js`).
Real data: the backend queries a persistent, on-disk Oxigraph store built from
`pipeline/kg/out/chip-kg-full.nt` (6.14M triples) + `chip-tbox.ttl`, opened
read-only. See `backend/app/data/graph_store.py` and
`pipeline/kg/build_graph_store.py` for the one-time build step — if the
store hasn't been built, every endpoint below 503s with the exact build
command rather than 500ing or falling back to fake data.

**2026-08-20 revision.** The original projection exposed exactly four edge
types (`REPORTS`/`MEASURES`/`OBSERVED_IN`/`REPORTS_FOR`) and a `focus=cat:dengue`
neighbourhood was 100% `REPORTS` spokes — "a fan, not a knowledge graph"
(see `docs/KG-VIZ-SPEC.md` §1 for the full diagnosis). This revision adds
the ontology hierarchy, SKOS bridge, provenance chain, and epi-week spine to
every endpoint's response, plus three new endpoints (`/schema`, `/pathway`,
`/observation/{id}`) and an `edge_types`/`exclude_edge_types` filter on the
explorer. **Every node's `type` and every edge's `edge_class` changed
shape** (see below) — this is a breaking change to the contract, not an
addition, if you built against the pre-2026-08-20 version.

The graph the API serves is still mostly a **concept projection**, not the
raw store — nodes are `Location` (district/province), `SurveillanceCategory`
(disease/syndromic/exposure — id matches `/api/map`'s category slug, e.g.
`dengue`), `ClimateVariable`, `SurveillanceSystem`, one synthetic
`VectorMeasure` node grounded in real PITB-DSS entomological observations,
`HazardEvent` TBox concepts (e.g. Standing Water Event), `ExternalConcept`
nodes for DOID/ENVO mappings, plus (new) `EpiWeek` (451, one per real
calendar week), `Class`/`Property` (the TBox itself), and
`ConfirmationStatus` (suspected/probable/confirmed) — roughly 700 nodes
total now, not the ~760k individual weekly observations the store actually
holds (those are one node per district-week-category and are surfaced on
demand, see `/api/graph/observation/{id}` and `?district=&category=&epiweek=`
below).

Node ids are prefixed by type: `loc:PK101`, `cat:dengue`,
`climate:Precipitation`, `system:PITB_DSS`, `vector:AedesContainerSurveillance`,
`hazard:StandingWaterEvent`, `doid:12205`, `week:2024-W20`,
`class:DiseaseCategory`, `prop:reportedBy`, `status:suspected`. An individual
observation pulled in via drill-down uses its raw graph-store local path
prefixed `obs:`, e.g. `obs:obs/disease/136987`, `obs:rc/313038`
(rank-censored), `obs:gap/disease/101787` (reporting gap).

### The shared contract

Every endpoint below returns the same shape:

```
{ nodes: [{id, label, type, subtype, degree, count, attrs:{...}}],
  edges: [{source, target, type, edge_class, label, weight, evidence,
           epistemic_status, attrs:{...}}],
  stats: {entities, relations, avg_degree, density},
  truncated: bool, message?: string }
```

- `type` is one of the node classes in `docs/KG-VIZ-SPEC.md` §2: `Class`,
  `Property`, `SurveillanceCategory`, `ExternalConcept`, `Location`,
  `EpiWeek`, `ClimateVariable`, `HazardEvent`, `VectorMeasure`,
  `SurveillanceSystem`, `Procedure`, `Observation`, `ReportingGap`,
  `RankCensoredObservation` — plus `ConfirmationStatus` (a small, real
  controlled vocabulary — suspected/probable/confirmed — that doesn't map
  cleanly onto any class in the spec's table; flagged here rather than
  forced into an unrelated type).
- `subtype` narrows some types: `SurveillanceCategory` → `Disease` /
  `Syndromic` / `Exposure`; `HazardEvent` → `Flood` / `Drought` /
  `StandingWater` / `HeatWave`; `Observation` → `Disease` / `Climate` /
  `Vector`; `Class`/`Property` → `chip` / `external` (external = a
  sosa:/time: superclass reached via `subClassOf`/`subPropertyOf` that this
  store never imported, so it has no local definition — see `/schema`).
  `null` where there's no meaningful subtype.
- `count` is populated on `Class` nodes only (real instance count, for
  sizing by population per `docs/KG-VIZ-SPEC.md` §4.1) and on the
  `VectorMeasure`/`HazardEvent` nodes (grounding observation counts already
  present pre-revision). `null` elsewhere — not fabricated for node types
  where no meaningful count exists.
- `edge_class` is one of `semantic | structural | temporal | causal |
  reporting` (KG-VIZ-SPEC §2). `REPORTS`/`MEASURES`/`REPORTS_FOR` →
  `reporting`; SKOS mappings, `SUBCLASS_OF`, `INSTANCE_OF`,
  `CONFIRMATION_STATUS`, `MONITORS` (reportedBy) →`semantic`; `PRECEDES` →
  `temporal`; `INCREASES`/`ENABLES`/`CORRELATES_WITH` (the flagship chain) →
  `causal`; every SOSA structural link (`HAS_FEATURE_OF_INTEREST`,
  `OBSERVED_PROPERTY`, `PHENOMENON_TIME`, `MADE_BY_SENSOR`,
  `USED_PROCEDURE`, `GAP_*`, `DOMAIN`, `RANGE`, `OBSERVED_IN`) → `structural`.
- `epistemic_status` ∈ `observed | asserted | hypothesized`. Rule of thumb:
  **`observed`** = backed by a real extracted data row (SOSA links, REPORTS
  mesh, cell-detail observation edges). **`asserted`** = true by
  construction of the ontology/graph, not measured (SKOS mappings,
  `subClassOf`/`domain`/`range`/`subPropertyOf`, `INSTANCE_OF`,
  `CONFIRMATION_STATUS`, `MONITORS`, `PRECEDES`). **`hypothesized`** = the
  flagship mechanistic/statistical chain only.
- **Nothing is dropped silently.** Any endpoint that caps output sets
  `truncated: true` and states exactly what was omitted and why in
  `message`. An explicit user filter (`edge_types=`/`exclude_edge_types=`)
  removing edges is not "dropping silently" — it's the requested view — and
  does not set `truncated`.

### `GET /api/graph/meta?mode=real|synthetic`

```
200 {
  "entity_types": [ {"id":"Location","label":"Location","count":171},
                     {"id":"DiseaseObs","label":"Disease observation","count":156664},
                     {"id":"RankCensoredObservation","label":"Rank-censored observation","count":330413}, ... ],
  "relation_types": [ {"id":"hasFeatureOfInterest","label":"located at","count":751089}, ... ],
  "total_entities": 762392, "total_relations": <sum>,
  "store": {"open_seconds": 1.33, "triples": 6140980}
}
```

`entity_types`/`relation_types` counts are the real RDF class/predicate
census of the store (cached after the first call — a full-store scan, ~1.5s
cold, <1ms warm). Unchanged by this revision.

### `GET /api/graph/schema?mode=real|synthetic`

The TBox as a graph (`docs/KG-VIZ-SPEC.md` §4.1) — small (tens of nodes),
built once from five cheap SPARQL scans (~0.5s cold, cached forever after),
independent of the concept catalog below so it stays correct even if that
larger build has a bug. p50 **2.8ms** warm.

```
200 {
  "nodes": [
    {"id":"class:DiseaseCategory","label":"Disease category","type":"Class","subtype":"chip",
     "count":31,"degree":32,"attrs":{"local_name":"DiseaseCategory","iri":"https://chip.pcn.nu.edu.pk/ns/DiseaseCategory"}},
    {"id":"prop:reportedBy","label":"reported by system","type":"Property","subtype":"object",
     "degree":1,"attrs":{"local_name":"reportedBy","iri":"..."}},
    {"id":"term:Dengue","label":"Dengue","type":"SurveillanceCategory","subtype":"Disease",
     "degree":1,"attrs":{"local_name":"Dengue","iri":"..."}},
    {"id":"doid:12205","label":"dengue disease","type":"ExternalConcept","degree":1,"attrs":{"iri":"..."}}, ...
  ],
  "edges": [
    {"source":"class:DiseaseCategory","target":"class:SurveillanceCategory","type":"SUBCLASS_OF",
     "edge_class":"semantic","epistemic_status":"asserted", ...},
    {"source":"prop:reportedBy","target":"class:SurveillanceCategory","type":"DOMAIN", ...},
    {"source":"term:Dengue","target":"doid:12205","type":"EXACTMATCH","edge_class":"semantic", ...}, ...
  ],
  "stats": {"entities":123,"relations":89, ...}, "truncated": false
}
```

Verified counts (must match `/api/graph/meta`'s raw predicate census
exactly): `SUBCLASS_OF` 17, `EXACTMATCH` 33, `NARROWMATCH` 8, `RELATEDMATCH`
5, `BROADMATCH` 2, `CLOSEMATCH` 2, `SUBPROPERTY_OF` 1. `DOMAIN`/`RANGE` edges
are only drawn when the property's domain/range is an entity class (14
`DOMAIN`, 7 `RANGE`) — the other 10 `rdfs:range` triples point at an `xsd:`
datatype (`xsd:string`/`double`/`integer`), which has no node to point to;
those are recorded on the property node's `attrs.range_literal` instead of
fabricated as an edge to a non-existent literal node. The SKOS bridge's
source nodes include not just `SurveillanceCategory`/`ClimateVariable`
individuals but the 3 `HazardEvent` subclasses that are themselves
SKOS-mapped straight to ENVO (`StandingWaterEvent`, `FloodEvent`,
`DroughtEvent`) — those reuse their existing `class:` node id rather than
minting a duplicate.

### `GET /api/graph/pathway?include_grounding=true&mode=real|synthetic`

The flagship causal chain (`docs/KG-VIZ-SPEC.md` §4.2) as a first-class
endpoint with the same contract as everything else — previously only
reachable indirectly via BFS from the concept catalog. Reuses the cached
catalog, no new store queries. p50 **1.8ms** warm (~5s on the very first
request after a restart, while the catalog itself builds).

```
200 {
  "nodes": [ {"id":"climate:Precipitation", ...}, {"id":"climate:AirTemperature", ...},
             {"id":"hazard:StandingWaterEvent", ...}, {"id":"vector:AedesContainerSurveillance", ...},
             {"id":"cat:dengue", ...}, {"id":"loc:PK606", ...}, ... /* + grounding districts */ ],
  "edges": [
    {"source":"climate:Precipitation","target":"hazard:StandingWaterEvent","type":"INCREASES",
     "edge_class":"causal","epistemic_status":"hypothesized", ...},
    {"source":"hazard:StandingWaterEvent","target":"vector:AedesContainerSurveillance","type":"ENABLES", ...},
    {"source":"vector:AedesContainerSurveillance","target":"cat:dengue","type":"INCREASES", ...},
    {"source":"climate:Precipitation","target":"cat:dengue","type":"CORRELATES_WITH",
     "weight":0.208,"attrs":{"lag_weeks":2,"rho":0.208}, ...},
    {"source":"climate:AirTemperature","target":"cat:dengue","type":"CORRELATES_WITH",
     "weight":0.253,"attrs":{"lag_weeks":4}, ...},
    {"source":"vector:AedesContainerSurveillance","target":"loc:PK606","type":"OBSERVED_IN",
     "edge_class":"structural","epistemic_status":"observed", ...}, /* x36 districts */
  ],
  "stats": {"entities":41,"relations":41, ...}, "truncated": false,
  "message": "includes 36 OBSERVED_IN edges from the vector node to the real districts it is grounded in (PITB-DSS container surveys); pass include_grounding=false to see only the 4-node causal chain"
}
```

`include_grounding=false` returns just the 5-node/5-edge causal chain
(Precipitation, AirTemperature, StandingWaterEvent,
AedesContainerSurveillance, Dengue).

### `GET /api/graph/observation/sample?district=&category=&epiweek=&limit=3&mode=real|synthetic`

Finds real observation ids to seed the anatomy view — honours any subset of
the three filters (including none, which just samples arbitrarily from each
state). p50 **1.3ms**.

```
200 {
  "items": [
    {"id":"obs/disease/236327","type":"DiseaseObs","state":"reported"},
    {"id":"obs/vector/23193","type":"VectorObs","state":"zero"},
    {"id":"rc/77653","type":"RankCensoredObservation","state":"rank_censored"},
    {"id":"gap/disease/235230","type":"ReportingGap","state":"not_reported"}, ...
  ],
  "filters": {"district":null,"category":null,"epiweek":null}
}
```

Feed an `id` straight into the endpoint below (with or without the `obs:`
prefix — both accepted).

### `GET /api/graph/observation/{id}?mode=real|synthetic`

One observation exploded into its SOSA parts (`docs/KG-VIZ-SPEC.md` §4.3).
Live index-pattern lookups against the raw store (not the concept catalog —
there's no useful way to precompute ~750k individual observations). p50
**0.9ms** (a handful of indexed point lookups per request).

```
200 {
  "nodes": [
    {"id":"obs:obs/disease/236327","label":"DiseaseObs = 1","type":"Observation","subtype":"Disease",
     "degree":4,"attrs":{"result_value":1.0,"value_status":"reported","source_file":"DSS-Bulletin-Week-30.md",
                          "table_no":"6","source_row":"Faisalabad | PERTUSSIS | Total No. of Females"}},
    {"id":"loc:PK608","label":"Faisalabad","type":"Location", ...},
    {"id":"cat:pertussis","label":"Pertussis","type":"SurveillanceCategory","subtype":"Disease", ...},
    {"id":"week:2015-W30","label":"2015-W30","type":"EpiWeek", ...},
    {"id":"system:PITB_DSS","label":"PITB Dengue Surveillance System","type":"SurveillanceSystem", ...}
  ],
  "edges": [
    {"source":"obs:obs/disease/236327","target":"loc:PK608","type":"HAS_FEATURE_OF_INTEREST", ...},
    {"source":"obs:obs/disease/236327","target":"cat:pertussis","type":"OBSERVED_PROPERTY", ...},
    {"source":"obs:obs/disease/236327","target":"week:2015-W30","type":"PHENOMENON_TIME", ...},
    {"source":"obs:obs/disease/236327","target":"system:PITB_DSS","type":"MADE_BY_SENSOR", ...}
  ],
  "stats": {"entities":5,"relations":4, ...}, "truncated": false, "center": "obs:obs/disease/236327"
}
```

All four data states are genuinely distinct subgraphs, verified live:

- **reported/zero** (`DiseaseObs`/`ClimateObs`/`VectorObs`): `hasResult` →
  `attrs.result_value` + `value_status` (`reported` if >0, else `zero`);
  `usedProcedure` → a `Procedure` node when present (only `ClimateObs`
  carries this — `chip:ERA5Reanalysis`); `VectorObs` has no
  `observedProperty` node (there is no such individual in the store —
  `chip:vectorMeasure` is a free-text literal per observation, e.g. "Indoor
  Surveillance Number of Houses Positive", surfaced as `attrs.vector_measure`
  rather than fabricated as a node).
- **rank_censored** (`RankCensoredObservation`): same SOSA links, no
  `hasResult`; `attrs.upper_bound` + `attrs.censoring_rank` instead.
- **not_reported** (`ReportingGap`): a completely different predicate set
  (`gapLocation`/`gapCategory`/`gapEpiWeek`/`gapSourceSystem`/`gapReason`,
  not `sosa:*`) — never carries a result value at all, by construction.
- All four carry `chip:sourceFile`/`tableNo`/`sourceRow` provenance as node
  attrs when present, so the exact source bulletin and row are always one
  hop away.

Unknown/non-observation ids 404 with a message naming the five valid types.

### `GET /api/graph?focus=<id>&depth=1..3&district=<pcode>&category=<id>&epiweek=<YYYY-Www>&edge_types=<csv>&exclude_edge_types=<csv>&mode=real|synthetic`

```
200 {
  "nodes": [ {"id":"cat:dengue","label":"Dengue","type":"SurveillanceCategory","subtype":"Disease",
              "degree":147,"attrs":{"kind":"DiseaseCategory","iri":"https://chip.pcn.nu.edu.pk/ns/Dengue"}}, ... ],
  "edges": [ {"source":"loc:PK211","target":"cat:dengue","type":"REPORTS","edge_class":"reporting",
              "weight":6,"evidence":"observed","epistemic_status":"observed",
              "attrs":{"n_observations":6}}, ... ],
  "stats": {"entities":41,"relations":40,"avg_degree":1.95,"density":0.0244}
}
```

- No `focus` and no filters returns the domain-model overview (categories,
  climate variables, systems, the flagship chain, SKOS mappings, the TBox
  `Class`/`Property` nodes) — deliberately excludes the 164 district nodes
  and the 451-node `EpiWeek` spine, either of which would swamp a default
  view. `district=<pcode>` or `category=<id>` without `focus` is treated as
  `focus=loc:<pcode>` / `focus=cat:<id>`.
- `depth` is neighbour-expansion radius (BFS), capped at 300 nodes total
  (`truncated: true` + `message` when hit) and 40 highest-weight neighbours
  per hop per node (a documented density limitation — see below). **The
  edge-type filter is applied before this cap**, not after — otherwise
  weight-sorted `REPORTS` edges would still crowd out semantic ones even
  when explicitly excluded.
- **`edge_types=<comma-separated list>`** (allow-list, e.g.
  `edge_types=EXACTMATCH,SUBCLASS_OF`) or **`exclude_edge_types=<csv>`**
  (deny-list, e.g. `exclude_edge_types=REPORTS`) — case-insensitive,
  matched against the edge `type` field. `edge_types` wins if both are
  given. **This is the single option that turns the dengue fan into a
  readable semantic neighbourhood**: verified live,
  `focus=cat:dengue&depth=1` (unfiltered) is 41 nodes / 40 edges, 100%
  `REPORTS`; the same focus with `exclude_edge_types=REPORTS` is **9 nodes /
  8 edges** — `MONITORS`(×2, reportedBy), `CORRELATES_WITH`(×2, the
  climate-lag statistical edges), `INCREASES`(×1, the mechanistic chain),
  `EXACTMATCH`(×1, → `doid:12205`), `INSTANCE_OF`(×1, → `class:DiseaseCategory`),
  `CONFIRMATION_STATUS`(×1, → `status:suspected`).
- When `district`, `category` AND `epiweek` are all given, the response
  additionally includes the **real observation node** for that exact cell
  (type `Observation`/`RankCensoredObservation`/`ReportingGap` — the same
  three types `/api/graph/observation/{id}` uses), carrying
  `attrs.value_status` in all four states — `reported` / `zero` /
  `not_reported` / `rank_censored` (with `upper_bound`/`censoring_rank` for
  the last) — never flattened to a missing row. See
  docs/FINDING-rank-censoring.md.
- Every edge carries `evidence` (free text) and `epistemic_status`
  (`"observed"` | `"asserted"` | `"hypothesized"`) — this is how the
  rainfall → standing water → Aedes breeding → dengue chain is expressed:
  `climate:Precipitation --INCREASES(hypothesized)--> hazard:StandingWaterEvent
  --ENABLES(hypothesized)--> vector:AedesContainerSurveillance
  --INCREASES(hypothesized)--> cat:dengue`, where the vector node itself is
  grounded in 30,412 real PITB-DSS container-surveillance readings across 36
  districts (`OBSERVED_IN` edges to those districts, `epistemic_status:
  "observed"`). A direct `CORRELATES_WITH` edge (climate → dengue,
  `epistemic_status: "hypothesized"`, real Spearman rho + lag from
  docs/FINDING-rank-censoring.md) is also present, with the 91%-rank-censoring
  caveat quoted in its `evidence` string. See `/api/graph/pathway` for this
  chain as a dedicated endpoint.
- **New in this revision**: `EpiWeek` nodes now exist in the catalog
  (`week:2024-W20`) with real `PRECEDES` edges forming the calendar spine
  (`edge_class: "temporal"`) — traverse both directions from any `EpiWeek`
  node (the underlying `chip:precedes` predicate is one-directional, but BFS
  treats every edge as bidirectional, so "precedes" and "follows" both fall
  out of the same edge set). Every `SurveillanceCategory` node now also
  carries an `INSTANCE_OF` edge up to its `Class` node
  (`class:DiseaseCategory`/`SyndromicCategory`/`ExposureCategory`), which in
  turn `SUBCLASS_OF`s `class:SurveillanceCategory`, and a
  `CONFIRMATION_STATUS` edge to its `chip:confirmationStatus` individual.

### `GET /api/graph/search?q=<text>&limit=20&mode=real|synthetic`

```
200 {"items":[{"id":"cat:dengue","label":"Dengue","type":"SurveillanceCategory","degree":149},
              {"id":"system:PITB_DSS","label":"PITB Dengue Surveillance System","type":"SurveillanceSystem","degree":52},
              {"id":"doid:12205","label":"dengue disease","type":"ExternalConcept","degree":1}]}
```

### `GET /api/graph/node/{id}?mode=real|synthetic`

Concept nodes (`cat:`, `loc:`, `climate:`, `system:`, `vector:`, `hazard:`,
`week:`, `class:`, `prop:`, `status:`) return attrs + DOID/ENVO mappings + a
neighbour-by-relation-type summary. Any other id is tried as a raw
graph-store local path (e.g. `rc/313038`, `obs/disease/136987`,
`Location/PK101`) via a live lookup, returning every predicate on that
individual plus reverse links (who points to it) — this is how a specific
rank-censored/reporting-gap/observation individual's full provenance
(`sourceFile`, `tableNo`) is reachable. Prefer
`/api/graph/observation/{id}` for observation individuals specifically — it
returns the full exploded SOSA subgraph in the shared contract shape rather
than a flat attrs dump.

### `GET /api/graph/path?from=<id>&to=<id>&max_hops=4&mode=real|synthetic`

"Trace strongest path" — Dijkstra over the concept graph, edge cost set so
statistical/mechanistic/observed edges (the flagship chain, real
entomological data) are preferred over bulk co-location edges (`REPORTS`/
`MEASURES`/`REPORTS_FOR`, deliberately expensive — two things sharing a
district is not evidence they're related). No path within `max_hops`
returns `{"found": false, "nodes": [], "edges": [], "reason": "..."}`
rather than a 404 or an empty 200 with no explanation.

### Known limitations for the UI worker

- **Startup cost**: opening the pre-built store read-only adds ~1.3-1.4s to
  backend boot (measured; was ~6ms in isolation, slower on first process
  touch of the 750MB store — still trivial next to the >900s an in-memory
  rdflib load would cost). The concept catalog (the ~700-node projection
  above, now including the 451 `EpiWeek` nodes) is NOT built at startup —
  it's built lazily on the first `/api/graph`, `/api/graph/pathway` or
  `/api/graph/search`/`node`/`path` request (~5-6s) and cached in memory for
  the process lifetime. `/api/graph/schema` and
  `/api/graph/observation/{id}`/`sample` do **not** depend on that catalog
  build — they're either independently cached (`schema`, ~0.5s cold) or hit
  the store directly per request (`observation`, sub-ms every time) — so
  they're fast even before the first `/api/graph` call warms the catalog.
  **The first `/api/graph*` request after a restart that touches the
  catalog is slow; every one after that is sub-20ms.** Consider a warm-up
  ping after deploy if the first real user shouldn't see that.
- **Edge density at depth=2+**: a category focus at depth=2 can return
  >1000 edges among ~80 nodes (e.g. `focus=cat:dengue&depth=2` → 79 nodes /
  1091 edges) because many districts share many categories. depth=1 is
  clean (tree-like); **use `exclude_edge_types=REPORTS,MEASURES,REPORTS_FOR`
  to cut straight to the semantic layer** instead of client-side filtering
  after the fact — it's applied server-side before the fan-out cap, so it
  actually surfaces the semantic edges rather than just hiding
  already-truncated results.
- **Cell drill-down cost**: the `district`+`category`+`epiweek` per-cell
  lookup is a live store query, not cached — measured p50 ~85-120ms per
  distinct cell (it's an index-pattern intersection, not a SPARQL UNION,
  which measured 13x slower at ~1.5s for the same query — avoid reverting
  to SPARQL here if this code is touched). `/api/graph/observation/{id}`
  uses the same index-pattern-lookup approach and is faster in practice
  (sub-ms measured) because it fetches by a known subject IRI directly
  rather than intersecting three index scans.
- Rebuilding the KG (`pipeline/kg/build_kg.py`) requires re-running
  `pipeline/kg/build_graph_store.py` (~14s) before the backend picks up new
  data — the store is not watched for changes.
- **Not delivered**: a `follows` edge *type* distinct from `PRECEDES` — the
  spec's "for EpiWeek nodes, precedes/follows" is satisfied by BFS treating
  `PRECEDES` as traversable in both directions (confirmed: a focus on any
  `week:` node reaches both its predecessor and successor), not by minting
  a second, redundant inverse-predicate edge that isn't actually asserted
  in the store — see "do not fabricate structure."

## NLP Inspector endpoints (additive, not required)

Backing the NLP Inspector screen (`/nlp`) — bulletin-extraction inspection
tooling for the ingestion pipeline. Exposes `district_mapped`, the
row-level table `backend/app/data/build.py` already builds at startup
(every `admin_level='district'` raw disease row, joined against the
district crosswalk and category ontology map, carrying `resolved_pcode`/
`match_method` (NULL if the district string didn't match) and
`canonical_category`/`category_id` (NULL if the category string didn't
map) — nothing here is a new join, just a new read of an existing table)
grouped by the source bulletin table it came from
(`source_file` + `table_idx`). This is meant to make the platform's
data-provenance rigor visible: every row shown is a real extracted row,
never fabricated, and unmatched/unmapped strings are surfaced rather than
hidden.

**Synthetic mode**: verified live, every row of the synthetic panel
carries the placeholder `source_file = 'synthetic_generator_v1'` and
`source = 'synthetic'` — not a real bulletin filename or table number.
Both endpoints below refuse `mode=synthetic` rather than presenting that
placeholder as if it were a real source document: `/api/nlp/documents`
returns `{"items": [], "total": 0, "note": "..."}`; `/api/nlp/document`
400s with the same note in `detail`.

### `GET /api/nlp/documents?mode=real|synthetic&q=<text>`

```
200 {
  "mode": "real",
  "items": [
    { "source_file": "IDSR-WEEKLY-BULLETIN-AJK_EPI-Week-20_2026.md", "table_idx": 3, "table_no": 3,
      "table_caption": "# District Wise Detail of Reported Cases (Epi Week 20)",
      "source": "AJK", "publication_date": null,
      "total_rows": 180, "unmatched_district_rows": 0, "unmapped_category_rows": 0,
      "min_epiweek": "2026-W20", "max_epiweek": "2026-W20" }, ...
  ],
  "total": 790,
  "note": null
}
```

- A document is keyed by `(source_file, table_idx)`. `table_no` is display-only:
  `(source_file, table_no)` collides for 3 NIH keys. One item per distinct
  `(source_file, table_idx)` in `district_mapped` (790 for `mode=real`; tables with only
  province/total rows have no district rows and are not listed). No pagination; `q`
  (case-insensitive substring over `source_file`/`table_caption`/`source`) narrows it.
- `unmatched_district_rows` / `unmapped_category_rows`: per-document counts of rows whose
  `resolved_pcode`/`category_id` is NULL (rows manually excluded via curation, `match_method =
  'manual-excluded'`, are not counted as unmatched).
- Ordered newest-`max_epiweek`-first (NULLS LAST), then `source_file`, `table_idx`.
- `mode=synthetic` -> `items: []`, `note` explains why.

### `GET /api/nlp/document?source_file=<name>&table_idx=<n>&mode=real|synthetic`

`table_idx` (required int) replaces `table_no`, which is no longer accepted.

```
200 {
  "mode": "real", "source_file": "...", "table_idx": 3, "table_no": 3,
  "table_caption": "...", "source": "AJK", "publication_date": null,
  "total_rows": 180, "unmatched_district_rows": 0, "unmapped_category_rows": 0,
  "min_epiweek": "2026-W20", "max_epiweek": "2026-W20",
  "rows": [ { "district_raw", "province", "resolved_pcode", "match_method",
              "category_raw", "canonical_category", "category_id", "value", "value_status",
              "orientation", "epiweek_id", "table_idx", "src_row", "src_col",
              "district_cell_row", "district_cell_col", "category_cell_row",
              "category_cell_col", "category_prefix" /* string|null */, "value_type" }, ... ],
  "grid": { "n_rows", "n_cols", "n_header_rows", "orientation" /* district_rows|transposed|null */,
            "cells": string[][], "spans": [{ "row", "col", "rowspan", "colspan" }] } | null,
  "cell_annotations": CellAnnotation[],
  "resolution_summary": {
    "district_match_methods": { "<match_method>": n, "unmatched": n, "manual-excluded": n },
    "category": { "mapped": n, "unmapped": n },
    "value_status": { "<status>": n },
    "unresolved_district_strings": [{ "raw", "n_cells" }],
    "unmapped_category_strings": [{ "raw", "n_cells" }],
    "conflicts": n
  }
}
```

`CellAnnotation` (one per `(row, col, role)`, coordinates indexed into `grid.cells`):

- `role: 'district'`: `raw, province, resolved_pcode, district_name` (from `districts_dim`; null
  if unresolved), `match_method, resolved, conflict, n_rows`.
- `role: 'category'`: `raw, prefix` (PITB composite heading prefix that is NOT in the cell text,
  so `prefix + cell text == raw`), `canonical_category, category_id, resolved, conflict, n_rows`.
- `role: 'value'`: `value, value_status, value_type, epiweek_id, resolved` (resolved_pcode and
  category_id both non-null), `conflict, n_rows`. `not_reported` and `zero` stay distinct.

Every annotation also carries `candidates`: `null` when `conflict` is false; when true, an array with
one entry per distinct resolution (sorted by `n_rows` desc), each with its row count `n_rows`:
- district: `{ raw, resolved_pcode, district_name, match_method, n_rows }`
- category: `{ raw, prefix, canonical_category, category_id, n_rows }`
- value: `{ value, value_status, n_rows }`

Curation fields (see `docs/CURATION-CONTRACT.md`, "v1.1 additions"), on `district` and `category` annotations only:
- `key`: the exact curation key to POST to `/api/curation/proposals`, verbatim. district:
  `{raw_string, source, province_context}` (the values the crosswalk join used for that cell's rows;
  `province_context` null when the NULL-province fallback applies). If one cell's rows carry different keys,
  `key` is `null` and `keys: [{raw_string, source, province_context, n_rows}]` lists them (0 such cells today).
  category: `{reported_label}` = the stored `raw` verbatim (PITB prefix and ` [col N]` suffix included; the suffix
  survives normalization, so `SARI [col 2]` never matches `SARI`). `null` on conflicted cells. `keys` is `null`
  except in the multi-key district case.
- `pending_proposal_id: string | null`: id of the pending proposal whose key matches this cell (district: the
  full `(raw, source = the document's source, province)` key; category: normalized `raw`), else `null`.
  Null on conflicted cells.
- `override: { proposal_id, approved_by, approved_at } | null`: set when an approved override applies to this
  cell (district: `match_method` is `manual` or `manual-excluded`; category: an approved override exists for the
  normalized label), else `null`.
- A category resolved out of scope by an override: `resolved: true`, `canonical_category: "Out of scope (manual)"`,
  `category_id: null`, `override` set. Value cells in excluded / out-of-scope rows stay `resolved: false`.
- A district cell excluded by an approved override has `match_method: "manual-excluded"`, `resolved_pcode: null`,
  `resolved: true`, `override` set. It is NOT unmatched: `resolution_summary.district_match_methods` counts it under its own
  `"manual-excluded"` key (never under `"unmatched"`), it is omitted from `unresolved_district_strings`, and it is
  not counted in the document's `unmatched_district_rows`.

Rules and notes:
- Annotations come only from the stored coordinates, aggregated per `(row, col, role)`; cells
  with no annotation are plain text. Totals rows never reach `district_mapped`.
- `conflict = true` when rows pointing at one cell disagree (different resolved_pcode /
  category_id, raw string, value, status...). The disputed fields are then returned as null
  and `resolved` is false; nothing is silently picked, and `candidates` lists what disagreed. Currently 0 conflicts across all tables.
- `n_rows` = number of `district_mapped` rows referencing that cell in that role.
- `grid` is null only if the sidecar (`pipeline/gold/source_tables.parquet`, loaded as the
  `source_tables` table in real mode) has no entry.
- Duplicate-header disambiguation: some category cells have `raw` = cell text + `" [col N]"`
  (e.g. `SARI [col 2]` over a cell reading `SARI`); `prefix` is null there. The suffix is
  pipeline-added, not part of the cell text.
- Unknown `(source_file, table_idx)` -> `404 {title: "Unknown document"}`;
  `mode=synthetic` -> `400 {title: "No source documents in synthetic mode"}`.

## Curation endpoints (`/api/curation`)

Propose -> second-person approval of district / category resolutions. Authoritative spec:
`docs/CURATION-CONTRACT.md`. Notes on the implementation:
- Every POST needs `X-CHIP-Reviewer: <name>` (400 if missing/blank). CORS allows POST and that header.
- `GET /proposals?status=` defaults to `pending` when omitted; newest first.
- Errors use the usual `{title, status, detail}`: 400 missing reviewer / reject without comment, 403 approver
  equals proposer (case/whitespace-insensitive) or non-proposer withdraw, 404 unknown proposal, 409 second pending
  proposal on the same key or deciding a non-pending proposal, 422 invalid body, unknown pcode / category, or
  province mismatch without `province_mismatch_ack`.
- `decided_by`, `decided_at`, `decision_comment` are omitted until decided. `previous` is `null` when the key
  currently matches no rows (district) or no map entry (category).
- Province-mismatch check: the expected provinces of a `province_context` are the provinces of the base
  crosswalk's own matched rows with that context (plus a direct gazetteer province-name match). A NULL context, or
  one with no evidence, is never a mismatch.
- `POST .../approve` returns `{proposal, rebuild: {ok, seconds, before, after, error?}}`. `rebuild.ok=false` means
  the approval IS recorded (ledger + override files) but the real DB was not swapped; it keeps serving as before.
  Rebuild takes about 1.3 s. Only `mode=real` is affected; the synthetic DB never applies overrides.

## Pipeline Monitor endpoints (additive, not required)

Backing the Pipeline Monitor screen (`src/components/pipeline/PipelineMonitorScreen.tsx`,
route `/pipeline`). This project has **no job scheduler or run-history log** — it is a
batch-run academic pipeline, not a continuously scheduled system — so this screen is
deliberately a **live snapshot of the current build**, never a fabricated run history with
invented timestamps/statuses. It combines the already-live `/api/health` (build snapshot)
and `/api/quality` (data-quality rollups, see above) with one new endpoint:

### `GET /api/pipeline/censoring-by-category?mode=real|synthetic`

Per-category breakdown of NIH rank-censoring (see `docs/FINDING-rank-censoring.md`), so the
UI can show *which* categories are most affected rather than only `/api/quality`'s single
global `rank_censoring` count.

```
200 {
  "mode": "real",
  "categories": [
    { "category_id": "visceral-leishmaniasis", "category_label": "Visceral Leishmaniasis",
      "reported_cells": 3, "zero_cells": 20, "not_reported_cells": 0,
      "rank_censored_cells": 12566, "censoring_rate": 0.9982 },
    { "category_id": "dengue", "category_label": "Dengue",
      "reported_cells": 849, "zero_cells": 607, "not_reported_cells": 300,
      "rank_censored_cells": 11488, "censoring_rate": 0.8875 },
    ...
  ]
}
```

- Grain: one row per canonical category. `reported_cells`/`zero_cells`/`not_reported_cells`
  are counted from `fact_dw` (district × epiweek × category, all sources combined) grouped
  by `category_id`/`value_status`; `rank_censored_cells` is counted from
  `rank_censored_cells` (the inferred NIH top-N truncation table) grouped by `category_id`.
- `censoring_rate = rank_censored_cells / (rank_censored_cells + reported_cells +
  zero_cells)`. **`not_reported_cells` is deliberately excluded from the denominator** — a
  `not_reported` cell means the district failed to report at all (a different epistemic
  state from rank-censoring, where the district *did* report and the publication
  truncated the table) — see the FINDING doc's "why this matters" table. `not_reported_cells`
  is still returned as a raw count for the frontend to display, just not folded into the
  rate.
- Sorted by `censoring_rate` descending. Only categories with at least one cell across the
  four counts are included — a category never observed at all would produce an undefined
  (0/0) rate and is correctly omitted rather than shown as 0%.
- **Note on the headline figure**: `docs/HANDOFF.md`/`docs/FINDING-rank-censoring.md` quote
  "91% of dengue district-weeks are rank-censored". Verified live against this endpoint,
  dengue's rate is **88.75%** (mode=real, 2026-09-03) — in the same ballpark but not
  identical, for two reasons: (1) the underlying panel has grown since that figure was
  computed (998/877/167/10,926 reported/zero/not_reported/rank_censored in the doc vs.
  849/607/300/11,488 now), and (2) applying *this* endpoint's formula to the doc's own
  numbers yields 85.4%, while `10,926/(10,926+998) = 91.6%` matches the doc's "91%" almost
  exactly — implying the original figure's denominator was `rank_censored + reported` only
  (excluding `zero_cells`), a narrower methodology than the one specified for this endpoint.
  Both are defensible; this endpoint documents its own choice explicitly so the two numbers
  are never confused. Dengue is **not** the single most rank-censored category under this
  formula — several rarer diseases (Visceral Leishmaniasis, Rabies, Rubella, Syphilis, ...)
  exceed 99%, because they almost never rank into a NIH top-10 table at all, whereas dengue,
  being more prominent, has proportionally more `reported`/`zero` cells pulling its rate down.
- In `mode=synthetic`, every category is still listed (it has real `reported_cells`/
  `zero_cells`) but `rank_censored_cells` is `0` and `censoring_rate` is `0` for all of
  them — the synthetic panel has no rank-censoring by construction. This is correct and
  expected, shown naturally rather than hidden, same as `/api/quality` elsewhere.

## Forecast endpoints (additive, not required)

Backing the Forecast screen (`src/components/forecast/ForecastScreen.tsx`, route
`/forecast`), served off the artifacts in `pipeline/forecast/models/` (decision-doc
`docs/DECISION-ingestion-and-forecast-architecture.md` §2). Covers 4 diseases: `dengue`,
`malaria`, `cholera`, `ari`.

**These endpoints do NOT accept `mode=real|synthetic`, unlike every endpoint above.**
Every model here was fit only on the distorted *synthetic* disease panel (see each disease's
model card — `data_vintage.mode` is always `"synthetic (distorted)"`, echoed in every
response below) and always reads climate from `gold_climate_panel_synthetic.parquet`. There
is currently only one trained flavor, so there is nothing for a mode toggle to switch
between; the frontend must **not** thread the global real/synthetic toggle into these calls,
and must show its own persistent "synthetic-only" badge on this screen regardless of what
the global toggle elsewhere shows.

### `GET /api/forecast/risk-scan?district=<pcode>&epiweek=<YYYY-Www>`

Functionality 1 (decision-doc §2.7): one district, one week, all 4 diseases' currently-fit
models evaluated and ranked by relative risk. Both params optional — `district` defaults to
the alphabetically-first district, `epiweek` to the latest week the synthetic climate panel
covers.

```
200 {
  "district": { "pcode": "PK501", "district": "Abbottabad", "province": "Khyber Pakhtunkhwa" },
  "epiweek": "2026-W31",
  "diseases": [
    { "disease": "dengue", "category_raw": "Dengue",
      "l2_predicted_mean": 14.79,
      "l1_baseline": { "mean": null, "std": null, "n_years": 0 },
      "relative_risk_ratio": 1.37, "risk_reference_source": "disease_typical_level",
      "data_vintage": { "disease_panel": "gold_disease_panel_synthetic_distorted.parquet",
                        "climate_panel": "gold_climate_panel_synthetic.parquet",
                        "mode": "synthetic (distorted)" },
      "risk_rank": 1 },
    { "disease": "malaria", "category_raw": "Malaria", "l2_predicted_mean": 276.17,
      "l1_baseline": { "mean": 229.8, "std": 41.17, "n_years": 5 },
      "relative_risk_ratio": 1.20, "risk_reference_source": "district_seasonal_history",
      "data_vintage": {...}, "risk_rank": 2 },
    ...
  ],
  "available_districts": [ { "pcode": "PK101", "district": "Bagh", "province": "Azad Kashmir" }, ... ],
  "available_epiweeks": [ "2020-W53", "2020-W54", ..., "2026-W31" ]
}
```

- `l2_predicted_mean`: the censored-NB-GLM's predicted mean count (`CensoredNBGLM.predict_mean`),
  built from the disease's dual-lag precip/temp cross-basis + seasonal harmonics + province
  fixed effect at this district/week, exactly reproducing the feature shape the model was fit
  on. `null` only if the linear predictor overflowed (guarded, should not occur in practice).
- `l1_baseline`: the seasonal-naive baseline (same epi-week in prior years) — **always
  included alongside the L2 number, never omitted**, per subsystem 05's baselines-as-first-
  class-citizens rule. Frequently `null`/`0 n_years` — the baseline lookup only has history for
  district/week/disease combinations that had an actual reported (non-rank-censored) count in
  the synthetic training panel, which is sparse (as low as ~1% of rows for some diseases).
- `relative_risk_ratio = l2_predicted_mean / reference`, where `reference` is the district's
  own L1 baseline mean when available (`risk_reference_source: "district_seasonal_history"`),
  else that disease's overall mean true value among validated rank-censored cells from
  `/api/forecast/validation` (`"disease_typical_level"`) — a cross-disease-comparable "how
  elevated is this vs. normal" scale, since raw predicted counts aren't comparable across
  diseases of very different typical magnitude (malaria ~100s/week vs. cholera <1/week here).
  `null` (and `risk_reference_source: null`) if neither reference is available.
- `diseases` is sorted by `relative_risk_ratio` descending (entries with no ratio sort last,
  ordered by raw `l2_predicted_mean` as a fallback, then arbitrarily) — `risk_rank` is 1-indexed.
- `available_districts`/`available_epiweeks`: the full picker options (164 districts, ~292
  weeks) — included in every response so the frontend never needs a separate metadata call
  (and never touches `/api/meta`, which is mode-aware).
- `400` for an unknown `district` pcode or an `epiweek` outside the synthetic climate panel's
  coverage; `404` if a district/week combination has no climate row (should not occur — the
  panel is a full district×week grid).

### `GET /api/forecast/disease?category=<dengue|malaria|cholera|ari>&epiweek=<YYYY-Www>&horizon_weeks=<1..8>`

Functionality 2 (decision-doc §2.7): one disease's currently-fit model, projected across
every district and a short horizon. `category` required; `epiweek` optional (defaults to the
latest available week); `horizon_weeks` optional, default 4.

```
200 {
  "disease": "malaria", "category_raw": "Malaria", "epiweek": "2026-W10",
  "horizon_weeks_requested": 4, "horizon_weeks_available": 4,
  "data_vintage": { "mode": "synthetic (distorted)", ... },
  "districts": [
    { "pcode": "PK501", "district": "Abbottabad", "province": "Khyber Pakhtunkhwa",
      "forecast": [
        { "epiweek": "2026-W10", "weeks_ahead": 0, "l2_predicted_mean": 44.43, "l1_baseline_mean": 49.0 },
        { "epiweek": "2026-W11", "weeks_ahead": 1, "l2_predicted_mean": 44.88, "l1_baseline_mean": 77.5 },
        { "epiweek": "2026-W12", "weeks_ahead": 2, "l2_predicted_mean": 47.52, "l1_baseline_mean": null },
        { "epiweek": "2026-W13", "weeks_ahead": 3, "l2_predicted_mean": 48.53, "l1_baseline_mean": 84.0 }
      ] },
    ...
  ],
  "available_districts": [...], "available_epiweeks": [...]
}
```

- **Horizon note**: this projects forward by evaluating the model at *later rows of the same
  historical synthetic climate panel*, not by forecasting climate itself (out of scope
  everywhere in this project). `horizon_weeks_available` is the true number of weeks actually
  computed — smaller than `horizon_weeks_requested` when `epiweek` is near the panel's last
  covered week (e.g. requesting the very last week yields `horizon_weeks_available: 1`).
- One row per district (164 total) × up to `horizon_weeks` weeks — a full-grid batch
  computation, ~0.5–3s depending on horizon; there is no per-district endpoint variant since
  the whole point is "which districts, how likely, in what timeframe" in one call.
- `400` for an unknown `category` or an `epiweek` outside the panel's coverage.

### `GET /api/forecast/validation`

Surfaces the ground-truth recovery validation report (decision-doc §2.4/§2.5) — the
censoring-aware model's corrected estimate for censored cells, compared against a withheld
synthetic answer key, vs. a naive "treat rank-censored as zero" baseline. No parameters.

```
200 {
  "methodology_note": "Ground-truth recovery validation: ...",
  "results": [
    { "disease": "dengue", "n_censored_validated": 45615, "mean_true_value_censored_cells": 10.82,
      "censored_aware_model": { "pearson_r": 0.663, "spearman_r": 0.695, "rmse": 10.84 },
      "naive_treat_as_zero": { "pearson_r": null, "spearman_r": null, "rmse": 15.44 },
      "rmse_improvement_pct": 29.79 },
    { "disease": "malaria", ..., "rmse_improvement_pct": -11.74 },
    ...
  ]
}
```

- `naive_treat_as_zero.pearson_r`/`spearman_r` are `null` by construction (a constant-zero
  prediction has no defined correlation) — passed through as-is, not fabricated as 0.
- `rmse_improvement_pct` is **negative for malaria** in the current run (the naive-zero
  baseline actually has lower RMSE there) — passed through unedited. A validation report that
  only showed the wins would defeat the point of publishing it.

## Design notes for whoever implements the real backend

- **Tri-state `value_status` is the entire point of this contract.** Please
  don't flatten it back to null-vs-number at the SQL layer; the frontend's
  choropleth, legend, and data-quality panel all key off the three states
  explicitly (see `src/utils/color.ts` and `src/components/district/DistrictPanel.tsx`).
- **Epi-week format**: `YYYY-Www`, zero-padded week (`W05`, not `W5`),
  matching subsystem 06 §0's `epi_week` convention (ISO-8601 week strings).
- **`pcode` is the join key everywhere.** The frontend's map layer joins
  GeoJSON polygons to these rows on a configurable property (see
  `src/config.ts`'s `GEOJSON_JOIN_PROPERTY_*`, currently `pcode`) — as long
  as the `pcode` values here match the `pcode` property on whatever
  `geo/pakistan_districts_web.geojson` (or successor) ships, the join is
  exact. If a P-code changes across a boundary vintage, bump
  `boundary_vintage` in `/api/meta` so that's diagnosable.
- **CORS**: if the real backend is served from a different origin than the
  built SPA, it needs permissive-enough CORS for these five GETs (the mock
  server sends `Access-Control-Allow-Origin: *` for convenience; a real
  deployment behind the reverse proxy described in subsystem 06 §9
  shouldn't need CORS at all since `/api` is same-origin there).

## Switching the frontend from mock to real

One env var. See `dashboard/.env.example`:

```
VITE_USE_MOCK=false
VITE_API_BASE=https://your-real-backend/api   # or /api if same-origin
```

No code changes required on either side as long as the shapes above match.
