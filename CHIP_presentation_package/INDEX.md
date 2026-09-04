# CHIP Documentation Package — Index

Start here: **docs/CHIP-EXPLAINED.md** (plain-language overview, best source for slide narrative)
then **docs/HANDOFF.md** (current state, verified numbers — most recently updated).

## docs/
- `CHIP-EXPLAINED.md` — what CHIP is, data sources, methodology, headline finding, limitations, glossary
- `HANDOFF.md` — current state of play, verified data-asset numbers, repo layout
- `DERIVATIONS.md` — how every derived metric/score is computed
- `CAUSAL-CHAIN-TECHNIQUE.md` — the flagship climate→dengue causal chain, explained from first principles
- `CHIP-ONTOLOGY-v1.md`, `CHIP-ONTOLOGY-v2.md` — ontology design and evolution
- `ONTOLOGY-RESEARCH-geo.md`, `ONTOLOGY-RESEARCH-health.md` — background research behind ontology choices
- `KG-VIZ-SPEC.md` — knowledge-graph visualization spec
- `GROUNDING-AUDIT.md`, `GROUNDING-IMPLEMENTATION.md` — factual-grounding verification work
- `FINDING-*.md` — specific data-quality bugs found and fixed (rank censoring, column leakage, censored correlation)
- `DECISION-ingestion-and-forecast-architecture.md` — architecture decision record
- `POPULATION-SOURCES.md`, `RELATED-WORK.md`, `CONSOLIDATION-COMPLETE.md`, `UI-REDESIGN-SPEC.md`,
  `DIGEST-desktop-survey.md`, `DIGEST-subsystems.md`, `ORCHESTRATOR-FINDINGS.md` — supporting docs
- `derivations.html`, `supervisor-agenda.html` — standalone HTML versions

### docs/architecture_v1/
- `architecture_diagram.png` / `.excalidraw` / `draw.png` — the system architecture diagrams (slide-ready images)
- `Project Overview-*.md` — full project overview
- `architecture/00-ARCHITECTURE-OVERVIEW.md` — written architecture overview
- `architecture/CRITIQUE-AND-OPEN-ISSUES.md`, `DECISIONS-AND-ALTERNATIVES.md`, `ARCHITECTURE-DIAGRAM-GUIDE.md`
- `architecture/adr/001..015` — 15 Architecture Decision Records (service topology, storage, Kafka scope,
  spatial/epiweek conventions, embedding model, document parsing, GPU allocation, boundary versioning, etc.)
- `architecture/subsystems/01..07` — deep specs for each subsystem (data model, ingestion connectors,
  NLP pipeline, knowledge graph/RAG, analytics/forecasting/alerting, serving/dashboard, infra/ops)
- `zoomed_in_layer/layer1..3` — data-source catalog, connector model, document-extractor detail

## ontology/
- `chip-ontology-v2.ttl` — the ontology itself (Turtle/RDF)
- `surveillance_category_map.csv`, `category_gap_inventory.csv` — disease-category mapping + gap tracking
- `normalize_category.py`, `extend_category_map.py` — the scripts that build/maintain the category map

## geo/
- `GAZETTEER-REPORT.md` — methodology for the district gazetteer/crosswalk
- `district_gazetteer.csv`, `district_crosswalk*.csv` — the canonical district reference data
- `add_missing_districts.py` — script that added the 4 newly-created districts
(Large `.geojson` boundary files intentionally omitted — geometry data, not documentation.)

## pipeline/
- `README.md` — pipeline overview
- `analysis/DLNM-REPORT.md` — the DLNM (distributed lag non-linear model) analysis writeup — this is the
  source of the headline "climate predicts disease N weeks later" result
- `analysis/dlnm.py`, `censored_correlation.py`, `censored_fact.py` — the analysis code
- `analysis/dlnm_lag_response_*.png` — the actual result charts (dengue baseline, dengue censored, malaria)
- `analysis/dlnm_results.json` — raw numeric results

## backend/, dashboard/
- `backend/README.md` — FastAPI + DuckDB serving layer
- `dashboard/README.md`, `dashboard/API-CONTRACT.md` — React/Vite/Carbon/MapLibre frontend + its API contract

## reference/
- `run_pipeline.sh` — end-to-end pipeline orchestration script

## root
- `CLAUDE_TASK_SPECIFICATION.md` — original project/task brief

---
**Intentionally excluded** (raw data, not documentation — ask if you need these too):
- `reference/*.sql` — full database dumps (~31 MB)
- `Data_sources_1/`, `Data_sources_2/` — raw bulletin/news source files
- `geo/*.geojson` — district boundary geometry files
- `legacy_dashboard/` — superseded prototype (reference only)
