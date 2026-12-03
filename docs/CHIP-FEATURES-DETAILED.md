# CHIP: Features in detail, built and planned

**CHIP (Climate–Health Intelligence Platform)** comes from the PCN Research Group at FAST-NUCES Islamabad and is
NRPU-funded. It joins Pakistan's disease surveillance and climate data on one shared grain, **district ×
epidemiological week**. On top of that it builds a knowledge graph, forecasts, a review workflow and a dashboard,
for NIH, NDMA/PDMAs and MoCC.

The short version is `CHIP-FEATURES.md`. This file adds the numbers, rules and design reasons. Status is as of
2026-12-03. Figures come from `HANDOFF.md`, `CHIP-EXPLAINED.md`, `CAUSAL-CHAIN-2.0.md`, the decision and
architecture docs, and `CHIP_pitch/docs/`.

**Two codebases:**

| | CHIP_full | CHIP_pitch |
|---|---|---|
| Purpose | Full research platform (authoritative) | Clean demo for doctors and investors |
| Scope | Pakistan, district × epi-week, many diseases | Global dengue + Pakistan dengue view |
| Stack | FastAPI + DuckDB, React + Carbon + MapLibre (Vite dev server) | FastAPI serving built React on one port (8800) |
| Graph | CHIP knowledge graph (about 6.1M triples) | Dengue literature knowledge graph (13 GB Oxigraph store) |

---

## Part 1: Built

### 1. Data sources

| Family | What it is | Coverage |
|---|---|---|
| **NIH-IDSR** | National weekly disease bulletins, district tables | 2021–2026, national |
| **PITB-DSS** | Punjab dengue surveillance, district and entomology tables | 2015–2018, Punjab only |
| **DHIS-2** | District health information system extracts | Partial |
| **AJK, Punjab Health Week** | Smaller bulletin families | Small |
| **WHO-DEWS / KPK** | Older outbreak bulletins (11,832 rows recovered) | 2012–2014, plus KPK 2017. Historical baseline only, no climate overlap |
| **ERA5 via Open-Meteo** | Daily reanalysis weather, aggregated weekly | 160 districts, 2020-W53 to 2026-W31 |
| **geonews.db** | 10,807 transcribed and translated Pakistani TV news items | 2023-04 to 2026-07. Corpus only, not yet used |
| **PPHI Sindh** | Facility / MNCH reports (1.7 GB) | Not yet used |

### 2. Ingestion and the gold panels

**Extraction.** Bulletin PDFs are parsed to HTML tables, then `pipeline/gold/extract_gold_panel.py` turns them
into long-format rows. Each row keeps full provenance: source file, table number and caption, publication date,
and the **exact source-cell coordinates** (`src_row/src_col`, header cells, `table_idx`).

**`gold_disease_panel_typed.parquet`: 247,547 rows**, from 2015-W03 to 2026-W20.
- Grain: district string × epi-week × category string.
- About 194k rows are district grain; the rest are province or aggregate.

**Five correctness features of the panel:**

- **Missing-data states.** Each cell is one of:
  - `reported`
  - `zero`
  - `not_reported`
  - `rank_censored`: NIH district tables list only each week's top 10 diseases, so absence means "not in the top
    10". The true value lies between 0 and the table's smallest listed value.

  These are never merged into zero (`COALESCE(value, 0)` is banned). 91% of dengue district-weeks are
  rank-censored.
- **Transposed-table detection.** `verify_orientation()` checks each table's axes against the gazetteer and the
  disease vocabulary. This made 21 orientation corrections and took leaked rows from about 3,100 in each
  direction to zero.
- **Cumulative-table flag.** Tables like "Focusing Meningitis (Week 1 to Week 31)" are year-to-date totals. They
  are flagged `is_cumulative`, so they don't appear as single-week spikes.
- **Zero-case districts in spanning cells.** Some PITB footers list zero-case districts across a merged cell.
  These are read as confirmed zero, not "unparsed".
- **Unit typing.** `value_type` is one of count, rate_pct, ratio or unknown, so percentages (for example, malaria
  slide positivity) are never summed with case counts.

**Other panels:**
- **`gold_climate_panel.parquet`: 46,720 rows.**
  - Measures: weekly rain total, rain days over 1 mm, mean/max/min temperature, humidity, ET0 and heat-stress days
    (40 °C or more).
  - Derived features: a 4-week rolling rain total and lags of 1–4 weeks for rain and temperature.
  - Seasonality checks out: rain peaks in July at 30.7 mm/week. AJK and GB keep winter precipitation.
- **`gold_vector_panel.parquet`: 31,296 rows** of PITB entomology (containers checked and positive, larval spots,
  houses). This observes the middle of the rain → standing water → Aedes → dengue chain.
- **`source_tables.parquet`** holds the stitched grid of 962 bulletin tables, for the Inspector.

### 3. Geography

- **Gazetteer:** 164 districts.
  - 160 come from COD-AB.
  - 4 are post-2022 splits with **provisional P-codes**: Hub `PK217A`, Surab `PK213A`, South Waziristan
    Upper/Lower `PK530A/B`. These can never collide with official numbering.
  - Each district carries its province, boundary vintage, centroid, area and alternative names.
- **Crosswalk:** 610 raw-name rows with zero orphan P-codes, and a **99.68% district match rate**.
  - Old FATA agencies map to modern KP districts with vintage notes.
  - Matching is always province-constrained. Muzaffargarh (Punjab) vs Muzaffarabad (AJK) is the known trap.
- **Map shapes:** P-coded GeoJSON (160 shapes, 246 kB). The 4 provisional districts have data but no polygon yet.

### 4. Ontology

- **CHIP ontology v2** (`chip-ontology-v2.ttl`) is built on existing standards:
  - SOSA/SSN for observations
  - SKOS for vocabulary
  - DOID for diseases
  - ENVO and PATO for environment and qualities
  - PROV-O for provenance
- **Category map:** 596 bulletin surface forms map to **195 canonical categories**, with verified SKOS matches to
  DOID.
  - Row coverage is 99.24%; 87.93% of rows are in analytic scope.
  - Outpatient non-communicable labels (diabetes, cancer and so on) are deliberately left **OutOfScope** rather
    than forced into a disease.
- **Label normalisation** (`normalize_category.py`): NFKC, control-character stripping and punctuation rules, with
  tests.
- **Syndromes without a cause** (for example "Acute Watery Diarrhoea", SARI) are modelled as syndromic categories,
  not as a disease they might be.
- Rows split by sex or week (stratified rows) are flagged so they are never added to their parent total.

### 5. Knowledge graph

- **RDF, about 6.14M triples.** Contents:
  - 156,664 disease observations
  - 330,413 rank-censored observations
  - 233,600 climate observations
  - 30,412 vector (mosquito) observations
  - 9,635 reporting gaps
- **Query engine: Oxigraph** (`pyoxigraph`). It loads in about 6 s, against 900 s or more for rdflib, and answers
  queries in 0.05–0.9 s. Both the data (ABox) and the schema (TBox) must be loaded, or DOID queries come back
  empty.
- **Node types:**
  - surveillance categories (disease / syndromic / exposure)
  - external concepts (DOID, ENVO)
  - locations
  - epi-weeks, chained by `precedes`
  - climate variables
  - hazard events
  - vector measures
  - surveillance systems and procedures
  - the four observation states
- **Neo4j CSV exporter**, kept so Neo4j remains an option for production.
- Earlier builds (`out_v1/`, `out_v2/`) are kept, so improvements can be audited.

### 6. Causal chain and analytics

- **Causal-chain view.** The pathway is rain → standing water → Aedes → dengue (with temperature as well).
  - The topology is hand-designed.
  - The statistical edges carry live estimates that account for censoring (re-run 2026-09-17):
    - **Temperature at a 4-week lag:** β = +0.134, 95% CI [0.074, 0.203], significant.
    - **Rain at a 2-week lag:** β = +0.037, not distinguishable from zero.

    Earlier naive correlations (ρ about 0.21–0.25) overstated both, and the UI now says so.
- **Lag finding (headline).** A 26-week distributed-lag model finds a **two-peak** dengue response to rain:
  - **Heavy rain:** peak about 9 weeks later, RR 1.31 (1.06–1.63).
  - **Moderate rain:** a second peak at about 14–15 weeks.

  The same peaks appear with and without the censored weeks. Malaria shows no reliable rain lag, and that
  negative result is reported too.
- **Censoring-aware statistics.** `censored_fact.py` and `censored_correlation.py` treat rank-censored weeks as
  intervals rather than dropping them.

### 7. Backend API (FastAPI + DuckDB)

- **Startup:** builds its DuckDB tables once at startup (about 1 s). Restart it after any data rebuild. CORS
  allows only the dashboard on port 5173.
- **Endpoints by area:**
  - **Core:** `/api/meta`, `/api/health`, `/api/quality`
  - **Map and series:** `/api/map` (with `source=`, rate per 100k), `/api/timeseries`, `/api/national-timeseries`,
    `/api/top`, `/api/district/{pcode}`
  - **Trends:** `/api/trends/climate-threshold`
  - **Graph:** `/api/graph`, `/graph/meta`, `/graph/schema`, `/graph/search`, `/graph/node/{id}`, `/graph/path`,
    `/graph/pathway`, `/graph/observation/{id}`
  - **NLP:** `/api/nlp/documents`, `/api/nlp/document` (grid + cell annotations + conflict candidates)
  - **Pipeline:** `/api/pipeline/censoring-by-category`
  - **Forecast:** `/api/forecast/disease`, `/forecast/risk-scan`, `/forecast/validation`
  - **Curation:** `/proposals` (create, approve, reject, withdraw), `/categories`, `/districts`
- `/api/quality` deliberately shows the shortfalls: unmatched districts, unmapped categories, censoring.
- **Tests:** 25 backend tests (pytest) plus a headless map check (`dashboard/scripts/verify-map.mjs`).

### 8. Dashboard (React + Vite + IBM Carbon + MapLibre)

| Page | What it does |
|---|---|
| **Overview** `/` | Headline numbers, latest week, entry points |
| **Map** `/map` | District choropleth with week slider; see the details below |
| **District** `/district/:pcode` | One district's weekly disease series with its climate alongside |
| **Trends** `/trends` | National series and climate-threshold analysis |
| **Forecast** `/forecast` | Per-district forecast, risk scan of all districts, validation view |
| **Knowledge Graph** `/graph` | Search, node details, shortest paths, schema view, causal-pathway view |
| **NLP Inspector** `/nlp` | Each bulletin table as the parser saw it, with the curation review queue |
| **Pipeline** `/pipeline` | Censoring by category and coverage gaps |

**Map page details:**
- **Colour modes:** raw cases, rate per 100k or share of the week's cases, on log or quantile scales, so low counts
  aren't washed out.
- **Source selector:** All / NIH-IDSR / PITB-DSS / DHIS-2. The slider is clamped to the chosen source's weeks, with
  a gap marker for 2018 to 2021.
- **Header:** shows the source, scope, week and any note (such as "cumulative" or "single featured disease").
- **Cell styles:** distinct for reported, zero, not reported and censored.
- **Punjab-only views:** auto-zoom to Punjab and draw other provinces as neutral background.

**Inspector details:**
- Every header and value cell is annotated with what it resolved to, for example
  `"Lahore" → PK0603 · crosswalk: exact`.
- Cells whose rows disagree are flagged as **conflicts**, with each candidate resolution listed. There are
  currently none.
- 790 of the 962 tables are viewable.

**Accessibility:** contrast and sizing were raised for a 50+ audience (UI redesign spec).

### 9. Curation workflow (four-eyes)

- **Proposal.** A reviewer proposes a fix for an unresolved or conflicted district or category cell.
- **Approval.** A **different** named person must approve it. The server refuses self-approval.
- **Rebuild.** Approval rebuilds the database in about 1.3–1.9 s and swaps it in atomically, with 0 errors under
  6 concurrent readers. If a rebuild fails, the old database keeps serving.
- **Ledger.** Fixes go in an append-only ledger (`curation/resolution_ledger.jsonl`, flock + fsync). The override
  CSVs are generated from it and never edited by hand.
- **Override keys.** Each override is keyed on (raw string, source, province), never on the raw string alone.
- **Identity.** A typed name provides attribution; it is not a security control.

### 10. Forecasting (CHIP_full)

- **Models.** For dengue, malaria, cholera and ARI there are two levels:
  - **L1:** seasonal-naive baseline
  - **L2:** censoring-aware negative-binomial GLM with a dual-lag climate cross-basis. This fixes an earlier
    inverted, too-short lag bug.
- **Model cards.** Each model has a model card (`pipeline/forecast/models/*_model_card.json`).
- **Validation.** A synthetic ground-truth recovery check (`validate_recovery.py`) tests whether the model can
  recover a known effect from deliberately distorted synthetic data.
- **Weekly retraining script** (`retrain_weekly.py`).
- **Caveat:** current models are fit **only on synthetic distorted data**. Real-data retraining is planned (Part 2).

### 11. CHIP_pitch (demo version)

**Pages:** Landing · Map (world + Pakistan districts) · Trends · Forecast · Knowledge Graph · Document Inspector.

**Data:**
- **Dengue cases:** 2.83M case records, mostly OpenDengue, plus the CDC 2015 set and literature records.
- **Places:** 11,776 places (182 countries, 1,009 admin1 regions).
- **Climate:** NASA POWER monthly data 1990–2025, plus CHIP's ERA5 for Pakistan districts.
- **Boundaries:** geoBoundaries.
- **Double counting prevented by rules:**
  - Weekly series are preferred over monthly ones.
  - Admin1 totals are built from admin2 rows only when the region has none of its own.
  - Country totals are built from admin1 only for months with no national row.

**Global dengue knowledge graph:**
- 3,842 literature claims, aggregated into 1,928 relations. Of these, 73 are supported by 2 or more primary
  studies and 95 are contested.
- Every number traces back to its paper, page, quote or dataset row (`/api/trace`).
- 37/37 integrity checks pass.

**Plain language:**
- Each label is shown plain-first with the technical term in brackets, for example "Yellow fever mosquito (Aedes
  aegypti)".
- Every term credits its source ontology (DOID, SOSA, RO, NCBITaxon, ChEBI, HP, NCIT, ENVO…). "CHIP ontology" is
  used only for terms CHIP created or changed (`ontology/attribution.csv`).

**Real-data forecast** for 287 places (44 countries, 243 provinces):
- **Views:** the usual pattern (5-year same-month average), a weather-adjusted 1–3-month forecast with an 80% range,
  and outbreak risk (Low / Medium / High against the place's 75th percentile).
- **Honest results:**
  - Beats both simple baselines in 113/267 places at 1 month ahead. The forecast view is the default only there.
  - The 80% range contains the true value 82% of the time.
  - The outbreak flag is correct in 85% of months.
  - Most of the skill comes from recent cases and seasonality, not weather.

**Pakistan view:**
- Uses CHIP's dengue panel with the same status codes (reported, zero, not reported, not in top reported,
  partial month).
- Covers district and province series, cell-level source details and a season summary.

**Performance:** graph payloads are precomputed and an in-memory LRU cache serves them in under 100 ms. Uncached
requests run in a process pool and stay under 5 s. There are no cold starts.

**Sharing:** one port means one ngrok link (`scripts/serve_public.sh`).

---

## Part 2: Planned / proposed

### A. Near-term (unfinished work on what exists)

1. **Use curation fixes in the pipeline.** Switch `build_kg.py`, `censored_fact.py` and `censored_correlation.py`
   to `curation.overrides.effective_*_sql`. Until then, approved fixes appear in the dashboard but not in the
   knowledge graph or the analyses.
2. **Forecast on real data.** Retrain L2 from scratch on the real panel once synthetic recovery passes. Then
   refresh weekly, keeping a versioned series of models. One set of model outputs serves both the forecast page and
   the risk scan.
3. **Censoring-aware analytics throughout** (interval/Tobit models, or only in-table district-weeks). Any effect
   computed on observed rows alone is a lower bound and must be labelled as one.
4. **Polygons for Hub, Surab and South Waziristan Upper/Lower**, plus parent → child district lineage.
5. **Extend ERA5 back before 2021** (the fetcher is resumable and cached), so the 2015–2018 PITB data joins with
   weather.
6. **Crosswalk the 32 new WHO/KPK district strings.**
7. **Write superseding ADRs** for:
   - D1 Carbon instead of Ant Design
   - D2 Open-Meteo instead of GRIB
   - D3 RDF + SPARQL instead of Neo4j for the MVP (still provisional)
   - D3b Oxigraph instead of rdflib
   - D4 MapLibre
   - D5 geonews.db
8. **Fix the Carbon IBM Plex webfont path under Vite.** It currently falls back to the system sans-serif.
9. **Pitch: more diseases.** Malaria, chikungunya, Zika and cholera are listed as "coming soon".

### B. Platform rebuild (decided 2026-09-03, not yet implemented)

**Ingestion and orchestration** (`DECISION-ingestion-and-forecast-architecture.md`, ADR-002):
- **Connector flow.** Each source runs as a pull-based connector: discover → fetch → **archive first** to MinIO
  (bronze, the permanent system of record) → parse → validate → produce to Kafka.
- **Kafka role.** Kafka has per-source topics, a schema registry and dead-letter queues. It is transport, not the
  archive.
- **Scheduling and compute.** Dagster schedules everything. Spark is used only for news NLP and backfills.
- **Replay.** Re-parsing from bronze with a bumped `transform_version` re-derives everything downstream.
- **Benchmarking deliverable.** Throughput, latency and scalability are instrumented from day one.
- **Limits.** Docker is installable. Disk is the main constraint, so Kafka retention and Dagster history must be
  bounded.

**New sources:**
- NDMA/PDMA situation reports
- PMD weather (pending an MOU)
- Live or expanded NIH feeds
- News through the NAaaS API, with a keyword relevance gate that keeps volume 20–50× smaller

**NLP (subsystem 03):**
- Language ID → Urdu/English NER and relation extraction → temporal and geo-linking → media-signal facts in the
  gold panel.
- Starts with a rules-based hazard-event pass over geonews.db (floods, monsoon, dengue mentions). LLM extraction
  comes later.
- Agentic parsing of documents (ADR-012).

**Knowledge graph (subsystem 04):**
- Evidence-reified edges.
- A mechanistic prior ontology of about 50–200 cited assertions.
- A 10-question Cypher-vs-SQL gate before committing to Neo4j.
- **Graph-RAG:** cited answers to "why" questions.

**Models and alerts (subsystem 05):**
- **Model ladder:** descriptive (L0) → NB-GLM + DLNM (L2, the primary product) → Prophet per district (L3) → LSTM,
  only if the baselines are beaten (L5) → media-signal fusion with measured lead time (L6).
- **Rules:**
  - Rolling-origin cross-validation at district-week grain.
  - **As-of (vintage) joins** to prevent leakage.
  - Every model is reported honestly against the baselines.
- **Features:** climate anomalies (not just raw values), media-surge features and biology-informed lags.
- **Alerts:** anomaly detection plus **explainable, evidence-backed alerts** with a human-in-the-loop triage
  workflow.
- **Registry:** MLflow, with `model_version` on every forecast row.

**Production storage:** Postgres (silver + gold) + pgvector, Neo4j (CHKG), MinIO, and an SCD-2 gazetteer with
boundary versioning (ADR-015).

**Phase plan:**

| Phase | Theme |
|---|---|
| 0 | Foundations (gazetteer, epi-week, Kafka/registry/Postgres/MinIO) |
| 1 | Historical backfill end-to-end, first |
| 2 | NLP |
| 3 | Knowledge graph + RAG |
| 4 | Models & alerts |
| 5 | Institutional feeds through MOUs, hardening, training |

### C. Horizon (parked on purpose)

- **Live provincial hospital feed.** About 200 Punjab DHQ/THQ hospitals reporting daily, roughly 8k rows a day.
  - **Value:** it would make CHIP near-real-time, give lag models daily resolution and solve the vintage problem.
  - **Fit:** it is the first source that really justifies Kafka, and the first that might push data rather than
    be polled.
  - **Open questions that must be answered first:**
    1. Is there one HMIS/DHIS2 endpoint, or 200 separate facility systems?
    2. Aggregate counts or patient-level data? Patient-level data needs amended ethics approval, a data-sharing
       agreement, de-identification and a segregated zone.
- **Push-based ingest endpoint:** an authenticated FastAPI receiver for sources that send data.
- **Finer grain and other countries:** tehsil level and beyond, through gazetteer versions. Grain is configuration.
- **New diseases and languages without code changes:** a new disease is a vocabulary row, and a new language is a
  new NLP branch.
- **Publication:** the `chip.pcn.nu.edu.pk` namespace needs a DNS record before the ontology and knowledge graph
  can be published.

---

## Part 3: Ground rules every feature follows

- Bulletin counts are **suspected** cases, not confirmed ones.
- **Missing is never zero.** Keep the reported / zero / not-reported / rank-censored states separate.
- Never sum stratified rows with their parent, rates with counts, or the same district-week from two sources.
- Never fuzzy-match place names across provinces.
- Report weak or negative results (rain lag, malaria, forecast skill) as plainly as strong ones.
- Every number should trace back to its source cell, paper or dataset row.
