# CHIP — Session Handoff / State of Play

**Last updated:** 2026-08-18
**Working folder:** `/home/usaid/Desktop/CHIP_full` (the single authoritative folder — everything else on Desktop is raw input or a superseded snapshot)

This document is the entry point for any new session. It records **what exists, what is verified,
what is known-broken, and what is next**. Numbers here were measured, not estimated; where a figure
is an estimate it says so.

---

## 0. What CHIP is

A **climate–health integration platform** for Pakistan: disease surveillance (district × epi-week)
joined to climate observations on the same spatial and temporal keys, with a knowledge graph over
both and a dashboard on top. Project charter is `Tasks.pdf` on the Desktop (FAST–NUCES / PCN
research group assessment brief). Architecture is in `docs/architecture_v1/` — 15 ADRs plus
7 subsystem specs. **Read the ADRs before overriding any design decision.**

---

## 1. Repository layout

| Path | Contents | State |
|---|---|---|
| `Data_sources_1/` | 7 health-bulletin families, pre-parsed to `MD/` (HTML tables) + `TXT/` | input, read-only |
| `Data_sources_2/news/` | `geonews.db` — 10,807 transcribed+translated news items | input, new |
| `Data_sources_2/climate_sample/` | 3 ECMWF GRIB files — **format reference only** | input, superseded |
| `Data_sources_2/pphi/` | PPHI Sindh facility/MNCH reports (1.7G) | input, unexploited |
| `docs/` | architecture, ontology design, findings, this file | docs |
| `ontology/` | `chip-ontology-v2.ttl` + `surveillance_category_map.csv` | **done** |
| `geo/` | gazetteer, crosswalk, canonical + web GeoJSON | **done** |
| `pipeline/{bronze,acquisition,silver}/` | pre-existing extractor (consolidated from Desktop snapshots) | legacy, works |
| `pipeline/gold/` | canonical panels + extractor | **done** |
| `pipeline/climate/` | ERA5 fetcher + epiweek aggregator | **done** |
| `pipeline/kg/` | knowledge-graph builder | **done** |
| `backend/` | FastAPI + DuckDB serving the gold panels | **done** |
| `dashboard/` | React + Vite + Carbon + MapLibre SPA | **done (live API)** |
| `legacy_dashboard/` | old vanilla-JS Leaflet prototype | reference only |
| `reference/` | DB dumps, scraper variants, `run_pipeline.sh` | reference |
| `.venv/` | python3.12 env: pandas, pyarrow, rdflib, geopandas, shapely, rapidfuzz, bs4, lxml | tooling |

---

## 2. Verified data assets

### `pipeline/gold/gold_disease_panel.parquet` — 247,547 rows
*(was 245,961 before the 2026-08-18 orientation fix; the breakdown below predates that +1,586 and is indicative, not exact — `/api/quality` and `build_stats.json` carry current figures.)*
Grain: `district_raw × epiweek × category_raw`. Columns: `admin_level, district_raw, province,
epi_year, epi_week, epiweek_id, category_raw, value, value_status, is_total, orientation, source,
source_file, table_no, table_caption, publication_date`.

- `admin_level`: district 202,914 · province 32,318 · aggregate 10,729
- `value_status`: **reported 183,585 · zero 45,334 · not_reported 16,881 · unparsed 161**
- `orientation`: district_rows 194,946 · **transposed 51,015**
- Range **2015-W03 → 2026-W20**; 322 distinct district strings; 553 distinct category strings
- By source: NIH 196,600 · DHIS 37,262 · PITB-DSS 11,362 · AJK 410 · Punjab Health Week 327

### `pipeline/gold/gold_climate_panel.parquet` — 46,720 rows
160 districts × epiweek, **2020-W53 → 2026-W31**. Metrics: `precip_sum_mm, precip_days_gt1mm,
temp_max_mean, temp_min_mean, temp_mean, rh_mean, et0_mean, heat_stress_days_ge40c,
precip_sum_mm_roll4w_sum`, and `lag_1w…lag_4w` for precipitation and temperature.

**Plausibility verified** (this is the check that proves the pipeline is physically correct):
mean weekly precipitation peaks in **July at 30.7 mm** and August 25.4 mm, troughs in
Nov–Dec at 3.5–4.0 mm. By province, monsoon (Jul–Sep) vs dry (Nov–Feb):
Sindh 21.0 / 0.9 · Punjab 25.3 / 3.9 · Balochistan 10.4 / 3.2 (driest) ·
KP 29.1 / 13.5 · AJK 34.7 / 18.0 · GB 25.3 / 16.6.
AJK and GB retaining winter precipitation is correct — western disturbances / snowfall.

### `pipeline/gold/gold_vector_panel.parquet` — 31,296 rows
PITB-DSS **entomological** surveillance (containers checked/positive, spots, houses) at district
grain. This is what makes the `rainfall → standing water → Aedes → dengue` chain *partly observed*
rather than entirely hypothesized (finding F-E).

### `geo/` — spatial keys
- `district_gazetteer.csv`: **164 districts** (160 COD-AB + 4 CHIP-provisional post-split), `pcode` form `PK101…`, with province,
  boundary vintage, centroid lat/lon, area, alt names. Punjab 36 · Balochistan 35 · KP 35 ·
  Sindh 29 · GB 14 · AJK 10 · Islamabad 1.
- `district_crosswalk.csv`: **610 rows**, zero orphan P-codes, **99.68% of district rows match**.
- `pakistan_districts_web.geojson`: 246 kB, 160 features, P-coded — used by the dashboard.
- `pakistan_districts.geojson` (old, 126 features) is the superseded vintage. Do not join on it.

### `ontology/chip-ontology-v2.ttl` — 540 triples, parses clean (rdflib 7.x)
Plus `surveillance_category_map.csv`: **596 surface forms → 195 canonical categories** with verified
SKOS→DOID mappings (**99.18% row coverage**; 87.93% in analytic scope).

---

## 3. Decisions that supersede the architecture docs

These were made deliberately. Each needs a formal superseding ADR written (not yet done).

| # | Decision | Supersedes | Rationale |
|---|---|---|---|
| D1 | **IBM Carbon Design System** for the UI | subsystem 06 §3.1 (Ant Design 5) | Project lead requirement. Cost: weaker RTL/Urdu support than AntD — needs manual logical-property discipline. Charts moved to `@carbon/charts`. |
| D2 | **Open-Meteo ERA5 archive API** as primary climate source | `00-ARCHITECTURE-OVERVIEW` ("Open-Meteo/ERA5", never sourced) | The on-disk GRIB sample is 7 days, global, and has **no precipitation variable** — unusable for the flagship causal chain. Open-Meteo is free, keyless, daily, back to 1940, verified working from this machine. |
| D3 | **RDF/Turtle + SPARQL** as MVP KG store; Neo4j via exporter | ADR-001/010 (Neo4j) | No Docker on this box; the ontology is RDF-native. Neo4j remains the production target — exporter keeps it a non-dead-end. **Provisional: user has not confirmed.** |
| D3b | **Oxigraph (`pyoxigraph`) as the query engine, not in-memory rdflib** | — | Measured: rdflib exceeded **900 s** to load the 5.89 M-triple graph (and stalled a build agent); Oxigraph loads it in **5.9 s** and answers queries in 0.05–0.86 s. Embedded, no server, SPARQL 1.1. Load **both** ABox and TBox or DOID queries silently return nothing. |
| D4 | **MapLibre GL retained** alongside Carbon | — | Carbon has no map component. |
| D5 | `geonews.db` adopted as an on-disk news corpus | prior "irrelevant" verdict | 10,807 dated, translated items overlapping the surveillance window (2,740 flood / 672 monsoon / 151 dengue mentions). |

---

## 4. Known problems — read before trusting anything

0. **NIH district tables are RANK-CENSORED (top-10), so absence is not zero.** 409 of 517 NIH
   district tables have exactly 10 disease columns; dengue appears in only 12% of them. A missing
   (district, epiweek, category) row means "did not rank this week", with the true value
   interval-censored in `[0, min reported value in that table]`. **Never `COALESCE(value, 0)`.**
   This is a *fourth* missing-data state, distinct from `not_reported`. It also means the
   climate–disease correlations measured so far are attenuated lower bounds. Full analysis and
   required changes: **`docs/FINDING-rank-censoring.md`**. Read it before doing any analytics.

1. ~~WHO DEWS and KPK contribute ZERO disease rows.~~ **RECOVERED 2026-08-17** —
   `pipeline/gold/extract_who_kpk.py` adds **11,832 rows** (WHO 11,442 / KPK 390) in a
   concat-compatible schema at `gold_disease_panel_who_kpk.parquet`. The main panel is untouched
   at 245,961 rows (verified).
   **But mind the limits:** it covers **epi_year 2012–2014 plus KPK 2017 only**, so it has
   **zero overlap with the climate panel** (2020-W53→) and cannot participate in climate–health
   joins — its value is historical baseline, not integration. It is also mostly province grain
   (8,283 province / 2,752 district / 797 aggregate). ~75% of WHO tables (1,381) remain
   unrecovered and legitimately so: they are week/year trend charts and national cumulative
   tables with no table-level spatial column. WHO DEWS is a different instrument from NIH IDSR —
   dominated by outbreak line-lists and province metrics. See
   `pipeline/gold/WHO-KPK-RECOVERY-REPORT.md` and `WHO-KPK-ARCHETYPES.md`.
   **32 new district strings** need crosswalk entries (`district_strings_observed_who_kpk.csv`).

1b. **Units were mixed; now flagged.** Both panels stored percentages in the same `value` column as
   case counts, with no unit column — e.g. `Malaria | SPR` (0–43.75) beside counts reaching 1.3M.
   `pipeline/gold/add_value_type.py` adds a derived `value_type` ∈
   {count, rate_pct, ratio, unknown} and writes `*_typed.parquet`. Main panel: 245,745 count /
   216 rate_pct. WHO/KPK: 10,294 count / 1,538 rate_pct.
   **Consumers must filter `value_type='count'` before summing, and must never put rate rows on a
   count colour scale.** Prefer the `_typed` panels over the originals.
2. ~~61,647 panel rows have no ontology mapping.~~ **CLOSED 2026-08-18 — row coverage 65.4% →
   99.24%.** `ontology/normalize_category.py` (NFKC + control-char stripping + punctuation rules,
   with tests) and `ontology/extend_category_map.py` (curation into 9 explicit families) grew the
   map 185 → **596** surface forms. KG category-join failures fell **61,647 → 1,684 rows**;
   `chip:DiseaseObs` rose 137,791 → **151,953**. Inventory of every label and its disposition:
   `ontology/category_gap_inventory.csv`.
   **87.93% of rows are in analytic scope** — the gap to 99.24% is deliberate: the OPD outpatient
   family is largely non-communicable disease (diabetes, cancers, cataract) and is classified
   `OutOfScope` rather than force-fitted into a disease ontology.
   ⚠ `Stratified` rows (sex- and week-split series, e.g. `DIPHTHERIA | Total No. of Males`) must
   **never be summed with their unstratified parent** — double counting.

2b. ~~Bidirectional column leakage + gazetteer vintage drift.~~ **BOTH FIXED 2026-08-18.**
   `verify_orientation()` in the extractor cross-checks the column axis against the gazetteer and
   the disease vocabulary: **21 orientation corrections, 0 tables rejected, panel grew
   245,961 → 247,547**, and BOTH leak directions went to **zero** (3,089 and 3,132 rows
   respectively). `geo/add_missing_districts.py` added the four post-vintage districts
   (`PK217A` Hub, `PK213A` Surab, `PK530A/B` South Waziristan Upper/Lower) using
   **parent+letter provisional P-codes that cannot collide with official COD-AB numbering**.
   District-join failures fell **8,032 → 733**; district match rate is now **99.68%**.
   ⚠ The four new districts have **no geometry**, so they serve data via the API and table view
   but do not render on the choropleth. Details and the two traps encountered:
   `docs/FINDING-column-leakage-and-vintage.md`.

3. ~~35 unmatched district strings.~~ **ADDRESSED** — `geo/district_crosswalk.csv` extended
   476 → 610 rows, zero orphan P-codes, FATA agencies mapped to modern KP districts with
   pre-2018-vintage notes. Two genuine non-districts left unmatched deliberately (a leaked PDF page
   header; `Gaddap`, a Karachi town) plus 3 structurally ambiguous bare names (Chitral, Kohistan,
   Karachi). Rebuilding the KG should shrink its 8,032 unjoined-district rows. Never fuzzy-match
   across provinces (Muzaffargarh/Punjab vs Muzaffarabad/AJK is the trap).
4. **The legacy `pipeline/silver/parse_silver.py` destroys the NR tri-state** (`clean_cell`
   collapses `NR`/`-`/`""` to NULL). The new `pipeline/gold/extract_gold_panel.py` fixes this.
   Do not reintroduce the old path.
5. **Climate panel starts 2020-W53; disease panel starts 2015-W03.** Joint climate–health analysis
   is only possible from 2021 onward. Extending the ERA5 pull backwards is cheap (the fetcher is
   resumable and cached) if pre-2021 disease data matters.
6. **`Data_sources_2/news/kg_pipeline/`**: the LLM extraction ran over 2,051 videos and persisted
   **zero** rows into `natural_disasters_llm.db`. Silent failure — unfinished work, not an asset.
   Note the original `api_keys.json` held live plaintext Gemini keys and was deliberately **not**
   copied.
7. ~~Dashboard runs on MOCK data.~~ **DONE — the MVP is live end-to-end.** `backend/` is a
   FastAPI + DuckDB app implementing `dashboard/API-CONTRACT.md`; `dashboard/.env.local` sets
   `VITE_USE_MOCK=false`. Verified by the orchestrator: backend :8000 and frontend :5173 both
   return 200, `/api/meta` serves 39 categories / 446 weeks / 7 provinces, and
   `/api/map?category=dengue&epiweek=2024-W21` returns all 160 districts with the **four-state**
   semantics (62 rank_censored / 66 not_reported / 29 zero / 3 reported; top reported Kech 309,
   Gwadar 207). **Geometry join: 0 unmatched** against `pakistan_districts_web.geojson`.
   Endpoints: meta, map, timeseries, district/{pcode}, top, national-timeseries, health, quality.
   `/api/quality` deliberately exposes the shortfalls rather than burying them.
   Re-runnable headless check: `dashboard/scripts/verify-map.mjs`.

7b. **⚠ Restart the backend after any panel/crosswalk rebuild.** It builds its DuckDB tables once at
   startup, and it was started against the **476-row** crosswalk — `/api/meta` reports
   `boundary_vintage: gazetteer-160-district_crosswalk-476-2026-08-17`. The crosswalk is now
   **610 rows**, so a restart should reduce its 7,976 unmatched district rows. Likewise after the
   category-normalization rebuild lands.
8. `chip:` namespace IRI `chip.pcn.nu.edu.pk` **has no DNS record** — blocks external publication.
9. Dashboard cosmetic: IBM Plex webfonts don't resolve under Vite's CSS pipeline (Carbon's
   webpack-style `~` path); falls back to system sans-serif.

---

## 4b. Current verified state (2026-08-18)

| Artifact | State |
|---|---|
| `gold_disease_panel_typed.parquet` | **247,547** rows (+ 11,832 WHO/KPK in a separate file) |
| `gold_climate_panel.parquet` | 46,720 rows, 160 districts, monsoon seasonality verified |
| `gold_vector_panel.parquet` | 31,296 rows (PITB entomological) |
| `surveillance_category_map.csv` | **596** surface forms → 195 canonical, one kind each |
| Category row coverage | **99.24%** (87.93% in analytic scope) |
| `district_gazetteer.csv` | **164** districts (160 COD-AB + 4 CHIP-provisional post-split) |
| `district_crosswalk.csv` | 610 rows, zero orphan P-codes, **99.68%** district match rate |
| KG (`pipeline/kg/out/`) | **6,140,374 triples** · 156,664 DiseaseObs · 330,413 RankCensored · 233,600 ClimateObs · 30,412 VectorObs · 9,635 ReportingGap |
| Backend `/api/health` | **154,393** fact cells · 183 categories · **164** districts · 1.0 s startup |
| Dashboard | Carbon + MapLibre, real API; 4 provisional districts have no polygon yet |

Previous KGs kept at `pipeline/kg/out_v1/` and `out_v2/` with `build_stats_v1.json` so the improvement is auditable.

**To bring the stack up** (use `setsid`/`nohup` — a plain background job dies when the
launching shell is torn down, which has silently taken both servers down before):
```bash
cd backend   && setsid nohup ../.venv/bin/python -m uvicorn app.main:app \
                  --host 127.0.0.1 --port 8000 > /tmp/chip-backend.log  2>&1 < /dev/null &
cd dashboard && setsid nohup npm run dev        > /tmp/chip-frontend.log 2>&1 < /dev/null &
# dashboard/.env.local already points at the real API (VITE_USE_MOCK=false)
# map: http://localhost:5173/map   API: http://localhost:8000/api/health
```
The backend builds its DuckDB tables **once at startup**, so restart it after any panel,
crosswalk, gazetteer or category-map rebuild. Uvicorn is not run with `--reload`, so code
changes need a restart too.

### 4c. Source-cell provenance & annotated NLP Inspector (2026-10-01)

The NLP Inspector now shows each extracted bulletin table **as the parser saw it**. Every
district header, category header and value cell is annotated with what it resolved into
(`"Lahore" → PK0603 · crosswalk: exact`).

- **New panel columns.** These are in `gold_disease_panel(_typed)` and flow via `SELECT *` into
  `district_mapped`:
  - `table_idx`
  - `src_row`/`src_col` (the value cell)
  - `district_cell_row/col` and `category_cell_row/col`
  - `category_prefix`
  
  All coordinates are 0-based into the sidecar grid and are recorded at parse time. **Never
  recover a cell by string-matching it back into the grid**: duplicate district names across
  provinces make that wrong. Real rows have 100% coverage; synthetic rows are all NULL.
  `build.py` adds any missing columns as NULL, so synthetic builds don't need them.
- **`pipeline/gold/source_tables.parquet`** has one row per `(source_file, table_idx)`, 962 tables.
  It holds the expanded and stitched grid (`grid_json`), the span origins (`spans_json`) and
  `n_header_rows` (1 for every table today). Grid row order is the header rows, then the data rows,
  pre-transposition. `build.py` loads it as the `source_tables` table (real mode only).
- **Key change:** a document is `(source_file, table_idx)`, **not** `table_no`, because
  `(source_file, table_no)` collides for 3 NIH keys. `/api/nlp/document` now takes `table_idx`.
  Before this change the inspector silently merged `Weekly Report-47-2023.md` tables idx 4 and 8.
- **PITB composite categories:** `category_raw = category_prefix || grid[r][c]`. The prefix is the
  section heading outside the grid. It is verified on all 11,362 PITB rows, and the UI shows it as
  a "Section heading" banner.
- **`[col N]` suffix:** 716 category rows carry the extractor's duplicate-header suffix
  (`SARI [col 2]`). The coordinate is correct, but the cell text has no suffix.
- **API:** `/api/nlp/document` returns `grid`, `cell_annotations` (deduplicated per
  (row, col, role)) and `resolution_summary`. If the rows pointing at one cell disagree, the
  annotation has `conflict=true`, the top-level fields are nulled, and `candidates` lists every
  competing resolution with row counts. Real data has **0 conflicts** today. The schema is in
  `dashboard/API-CONTRACT.md`, and the test is `backend/tests/test_nlp_conflict_candidates.py`
  (run with `../.venv/bin/python -m pytest -q tests` from `backend/`).
- **Coverage:** 790 of 962 tables appear in the inspector. The other 172 have no district-level
  rows. Stitched (multi-page) tables are only structurally verified, because none currently
  yields district rows.
- **Backups:** `pipeline/gold/pre-coordfix_*` hold the pre-change gold outputs. Apart from the new
  columns, the regenerated panel matches them exactly (EXCEPT ALL = 0 both ways).
- The CORS allowlist only admits the dashboard on **:5173**. A Vite on any other port gets
  blocked fetches.
- `/api/health` now reports **139,551** fact cells, not the 154,393 in the §4b table (dated
  08-18). This is **not** caused by this change. Building from the `pre-coordfix_` panel with the
  current `build.py` gives identical stats: 139,551 fact cells · 285,932 rank-censored ·
  1,125 unmatched-pcode rows · 18,874 unmapped-category rows. The §4b figure predates later
  pipeline changes and should be refreshed.

### 4d. Manual resolution with second-person approval (2026-10-01)

Unresolved or conflicted district and category cells can be fixed from the NLP Inspector. The full spec is
`docs/CURATION-CONTRACT.md` (v1 + v1.1).

- **Flow:** a reviewer proposes a fix from a cell. A *different* name approves it in the "Review queue" tab, after an
  "Approve and rebuild?" confirm. Approval rebuilds **only the real DB** (~1.3–1.9 s) and swaps it in atomically.
  - Under 6 concurrent readers during the swap: 0 errors.
  - If the rebuild fails, the approval stays in the ledger and the old DB keeps serving.
- **Identity is a typed name, not a login.** The server refuses an approval when the approver equals the proposer
  (case/space-insensitive). That makes it attribution plus a four-eyes convention, **not security**.
- **Source of truth:** `curation/resolution_ledger.jsonl` (append-only, flock + fsync).
  - `geo/district_crosswalk_overrides.csv` and `ontology/category_map_overrides.csv` are derived from it on every
    approval. Never hand-edit them.
  - The base crosswalk and category map are never edited, because `add_missing_districts.py` and
    `extend_category_map.py` regenerate them.
  - These files are created by the first approval.
- **Keys:**
  - A district override matches the full `(raw_string, source, province_context)`, NULL-safe. It never matches the raw
    string alone, which is the cross-province trap.
  - A category override matches the normalized stored `category_raw`, including any PITB prefix and `[col N]` suffix.
  - The client never derives keys: annotations carry `key` (or `keys` when a cell's rows disagree; 0 such cells today).
- **The pipeline does NOT honour overrides yet.** `build_kg.py`, `censored_fact.py` and `censored_correlation.py` still
  read the base files. The exact call sites to switch to `curation.overrides.effective_*_sql` are listed in
  `docs/CURATION-CONTRACT.md` / the curation agent report. Until they're switched, the KG and analyses will disagree
  with the dashboard for any approved fix.
- **Tests:** `backend/tests/` has 25 tests. They use tmp ledger paths via `CHIP_CURATION_LEDGER`,
  `CHIP_CROSSWALK_OVERRIDES` and `CHIP_CATEGORY_OVERRIDES`. Use the same env vars for any manual experiment so test
  proposals never reach the real ledger.
- **Verified end-to-end on real data** with a throwaway ledger: "Hydera-bad" (NIH, Sindh) → PK706 Hyderabad took
  unmatched district rows from 1,125 to 1,104. The test ledger was then deleted; the real ledger starts empty.

## 5. Next steps, in priority order

*(Items 1–4 of the original list are done — see §4b. What remains:)*

1. **Fix the transposed-table orientation bug upstream** in `pipeline/gold/extract_gold_panel.py`.
   Add a cross-check that rejects a parse when the "category" axis matches the district gazetteer,
   or the "district" axis matches the category vocabulary. This is the root cause of ~8,000
   district-join failures and ~2,000 bad category rows at once. See
   `docs/FINDING-column-leakage-and-vintage.md` §2.
2. **Add the missing post-2022 districts** to the gazetteer — `Hub`, `Surab`, `SWA`, `SWU`
   (~3,773 rows) — with parent→child lineage and their own boundary vintage. **Do not merge them
   into their parent districts.**
3. **Write superseding ADRs** for decisions D1–D5 and D3b in §3 — they are real, deliberate
   deviations from the architecture docs and currently exist only in this file.
4. **Analytics must be censoring-aware.** Per `docs/FINDING-rank-censoring.md`, 91% of dengue
   district-weeks are rank-censored. Any effect size computed on observed rows is a lower bound.
   Use interval/Tobit methods or restrict to in-table district-weeks.
   **Full architecture decided 2026-09-03**: see `docs/DECISION-ingestion-and-forecast-architecture.md`
   — a censoring-aware NB-GLM with a corrected dual-lag climate cross-basis (fixes the inverted/
   too-short lag bug in `docs/GROUNDING-AUDIT.md` §5), validated via a synthetic ground-truth
   recovery experiment before being retrained from scratch on real data, refreshed weekly. Same
   document also decides an ingestion/orchestration rebuild (Kafka + Dagster + scoped Spark) for
   live multi-source ingestion (hospital feeds under discussion) and a benchmarking deliverable —
   not yet implemented as of this writing.
5. Optional: hazard-event layer from the news corpus (rules-based keyword+date+gazetteer pass is
   the cheap first cut; LLM extraction is the expensive one).
6. Optional: extend the ERA5 pull back before 2021 if pre-2021 disease data matters — the fetcher
   is resumable and cached, so this is cheap.

---

## 6. Operational gotcha

An **API session limit** killed three subagents mid-run during the 2026-08-17 session. Their
artifacts survived because they were instructed to write incrementally. **Always tell subagents to
write output early and incrementally rather than at the end**, and verify what actually landed on
disk rather than trusting a "failed" status — two of the three had in fact completed their
deliverables.
