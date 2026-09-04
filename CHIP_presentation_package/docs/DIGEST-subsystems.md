# CHIP Architecture — Technical Digest

Sources digested: subsystem docs 01 (data model), 02 (ingestion), 03 (NLP), 05 (analytics/forecasting/alerting), 07 (infrastructure); zoomed-in layers 1 (data source catalog), 2 (connectors), 3 (extractors); all 15 ADRs.

---

## 1. Canonical data model

### 1.0 Cross-cutting conventions
- Naming: `snake_case`; tables prefixed `dim_*`, `fact_*`, `bridge_*`, `stg_*`, `raw_*`.
- Surrogate keys: `BIGINT GENERATED ALWAYS AS IDENTITY`. Natural keys kept as `*_code`/`*_natural_key`, `UNIQUE`.
- Timestamps: `TIMESTAMPTZ` UTC always; calendar-only dates are `DATE`.
- Text: `TEXT` everywhere, DB `ENCODING 'UTF8'`, `LC_COLLATE 'und-x-icu'` (ICU collation for Urdu sort).
- Every transform stamps `transform_version` (semver of the producing code module).
- Provenance mandatory on every silver/gold row (§1.6 below).
- Extensions required: `postgis`, `timescaledb`, `vector`, `pg_trgm`.

### 1.1 Canonical gazetteer (spatial backbone)
- **Source of record: OCHA/HDX COD-AB Pakistan** (`cod-ab-pak`). Admin hierarchy: `admin0`=country, `admin1`=province (7 units: Punjab, Sindh, KP, Balochistan, ICT, AJK, GB), **`admin2`=district = CHIP canonical grain**, `admin3`=tehsil (not the grain, kept for drill-down).
- **Canonical spatial key (ADR-006): COD-AB `admin2` P-code**, e.g. `PK101`. Treated as opaque — never parse digits for hierarchy. All other code spaces (GADM 4.1, GeoNames, PBS census codes, PMD station registry, NIH reporting-unit lists) are alias/enrichment sources only, crosswalked in, never primary keys. This reconciles a real conflict: NLP geo-linker (03) previously emitted `gadm_id`, CHKG (04) said "PBS/HDX", analytics (05) used opaque `district_id` — all now resolve to `pcode`.
- Secondary/enrichment sources: GADM + geoBoundaries (geometry cross-check, tehsil gaps); PMD station registry, NIH reporting-unit list (crosswalked into COD-AB districts, §5.5).

**`dim_location`** (SCD-2 slowly-changing dimension):
`location_sk BIGINT PK`, `pcode TEXT NOT NULL`, `admin_level SMALLINT DEFAULT 2`, `name_en TEXT NOT NULL`, `name_ur TEXT`, `province_pcode TEXT NOT NULL`, `province_name_en TEXT NOT NULL`, `cod_ab_version TEXT NOT NULL` (e.g. `'2024-09'`), `valid_from DATE NOT NULL`, `valid_to DATE` (NULL=current), `is_current BOOLEAN DEFAULT TRUE`, `geom GEOMETRY(MultiPolygon,4326)`, `centroid GEOMETRY(Point,4326)`, `source_id BIGINT REFERENCES dim_source`, `retrieved_at TIMESTAMPTZ NOT NULL`, `transform_version TEXT NOT NULL`. `UNIQUE(pcode, valid_from)`. GIST index on `geom`; partial index on current rows.

**`location_alias`**: `alias_sk PK`, `location_sk FK`, `alias_text TEXT` (surface form), `alias_norm TEXT` (normalized key), `script TEXT CHECK IN ('latin','arabic','mixed')`, `alias_type TEXT` (`official|transliteration|historical|colloquial|misspelling|nih_unit|pmd_station`), `confidence REAL DEFAULT 1.0`, `source_id FK`, `created_at`. Trigram GIN index (`pg_trgm`) on `alias_norm` for fuzzy fallback.

Alias resolution priority: (1) exact match on `alias_norm`; (2) trigram fuzzy match, similarity ≥0.6, returns candidates never auto-committed below threshold; (3) unmatched → quarantine (§6.3) for weekly curation. Normalization (`alias_norm`, in `libs/geonorm`): Unicode NFKC → casefold → strip diacritics/tashkeel → collapse whitespace/hyphens → transliterate Arabic-script Urdu via fixed table (ITOS/UN romanization + CHIP override list). Seeded from COD-AB names, a hand-curated CSV (`data/gazetteer/aliases_seed.csv`), and the quarantine queue.

**`location_lineage`** (boundary change history, ADR-015): `old_location_sk`, `new_location_sk`, `change_type CHECK IN ('split','merge','rename','recode')`, `area_fraction REAL` (for apportioning historical counts across a split — **defaults to population-weighted, not area-weighted**, per ADR-015: "cases follow people, not hectares"), `effective_date DATE`, `note TEXT`. PK on `(old_location_sk, new_location_sk, effective_date)`.

Facts resolve to the district set valid on the fact's own date; marts needing a single stable panel apply `area_fraction` and must declare an **`analysis_vintage`** (the COD-AB version the panel is projected onto — default: current version). A gold-layer assertion check fails the build if any fact resolves to a `dim_location` row whose validity window doesn't contain the fact's date.

### 1.2 Epidemiological-week library (`libs/epiweek`)
- **ADR-008 decision: WHO/ISO (Monday-start), week 1 contains the year's first Thursday** — default, because Pakistan's IDSR runs under WHO/EMRO guidance. **Validation-gated (OQ-1, still open):** NIH bulletins print "Week N" without date ranges, so the true convention is unverified; both WHO/ISO and CDC/MMWR (Sunday-start) are built in, switchable via `CHIP_EPIWEEK_SYSTEM` env var (`"iso"` default / `"cdc"`). This overturns subsystem 05's earlier (wrong) assumption of MMWR.
- Wraps the `epiweeks` PyPI package; never hand-roll week math.
- **Canonical week key: `epiweek_id = year*100 + week`** (e.g. `202526`) — the FK across all facts, the CloudEvents `chip_epiweek` extension attribute, and the KG `EpiWeek.epi_week_id`.
- Golden-table unit test (2013–2026) guards against silent convention drift.
- Sub-daily observations (weather, news) get `epiweek_id` via `from_date(observation_date)` — the single join key onto the disease panel.

**`dim_epiweek`**: `epiweek_id INTEGER PK` (year*100+week), `epi_year SMALLINT`, `epi_week SMALLINT`, `start_date DATE`, `end_date DATE`, `system TEXT DEFAULT 'iso'` (`iso|cdc`), `is_53_week BOOLEAN`.

**`dim_date`** (day grain for weather joins): `date_id DATE PK`, `epiweek_id FK`, `dow`, `month`, `year`, `is_monsoon BOOLEAN`.

### 1.3 Dimensions
**`dim_disease`**: `disease_sk PK`, `disease_code TEXT UNIQUE` (canonical, e.g. `DEN`,`MAL`,`CHOL`,`ARI`), `name_en`, `nih_label TEXT` (exact IDSR bulletin string, e.g. `'AWD (S. Cholera)'`), `category TEXT` (`vector-borne|water-food-borne|respiratory|vpd`), `icd10_code`, `icd11_code`, `icd_mapping_confidence REAL DEFAULT 1.0`, `is_climate_sensitive BOOLEAN DEFAULT TRUE`. ICD is an attribute not a key; canonical `disease_code` is curated by hand via `data/vocab/disease_crosswalk.csv`, phase-1 focus (dengue/malaria/cholera/ARI) mapped first.

**`dim_hazard_type`**: `hazard_sk PK`, `hazard_code UNIQUE` (`FLOOD|HEATWAVE|DROUGHT|SMOG`), `name_en`, `hazard_class` (`hydromet|climatological|air-quality`).

**`dim_source`**: `source_id PK`, `source_slug UNIQUE` (`nih-idsr`,`pmd`,`ndma`,`dawn`,`tribune`,`cod-ab`...), `source_name`, `custodian`, `modality` (`surveillance|weather|disaster|media|gazetteer`), **`access_tier`** (`public|historical|mou-pending|restricted` — gates agentic-parse eligibility per ADR-012), `license`, `cadence` (`weekly|daily|continuous|event`).

### 1.4 Fact tables
**`fact_disease_cases`** — grain: district × epi-week × disease. `fact_sk`, `location_sk FK`, `epiweek_id FK`, `disease_sk FK`, `suspected_cases INTEGER`, `confirmed_cases INTEGER`, `deaths INTEGER`, `reporting_unit TEXT`, + mandatory provenance block (§1.6). PK `(location_sk, epiweek_id, disease_sk, source_id)`. Check: `suspected_cases >= 0`.

**`fact_weather_station`** — grain: station × day, **TimescaleDB hypertable** (chunk interval 30 days) — the *only* hypertable in the disease/weather set (weekly disease data at ~160 districts stays a plain table; a hypertable there would be pure ops burden for no gain). `station_id TEXT` (PMD code), `location_sk FK` (station's district, via `ST_Contains`), `obs_time TIMESTAMPTZ`, `temp_c/temp_min_c/temp_max_c REAL`, `precip_mm REAL`, `humidity_pct REAL`, + provenance.

**`fact_hazard_event`** — event grain (episodic, spans dates & districts): `event_sk PK`, `hazard_sk FK`, `start_date`, `end_date`, `severity TEXT` (`minor|moderate|severe`), `headline TEXT`, + provenance. Bridged via **`bridge_hazard_location`**: `(event_sk, location_sk, epiweek_id)` PK.

**`fact_media_signal`** — one row per (article, extracted claim), entity-linked: `signal_sk PK`, `article_url_hash`, `location_sk FK NULLABLE`, `epiweek_id FK NULLABLE` (HeidelTime-normalized), `disease_sk FK`, `hazard_sk FK`, `signal_type` (`outbreak_mention|hazard_mention|service_pressure`), `polarity REAL`, `snippet TEXT`, `lang TEXT` (`en|ur`), `ner_model_version TEXT`, + provenance.

**Station→district aggregation** (`v_weather_by_district_epiweek`, TimescaleDB continuous aggregate): stations mapped to district via `ST_Contains` at load; multi-station districts averaged for temp/humidity, **summed for precip**; stationless districts NULL + flagged (IDW interpolation is OQ-3, still open).

### 1.5 Gold layer
**`mart_district_epiweek`** materialized view — the headline gold panel, the join surface for LSTM/Prophet/GLM-lag models and the dashboard. Columns: `pcode`, `district`, `epiweek_id`, `start_date`, `end_date`, disease block (`dengue_cases, malaria_cases, cholera_cases, ari_cases`), weather block (`temp_mean_c, temp_max_c, precip_mm_sum, humidity_mean_pct`), hazard block (`active_hazard_types` array), media block (`media_signal_count, media_risk_score`), `materialized_at`. Unique index on `(pcode, epiweek_id)`.

### 1.6 Mandatory provenance pattern (every silver/gold row)
```sql
source_id         BIGINT NOT NULL REFERENCES dim_source(source_id),
bronze_uri         TEXT   NOT NULL,   -- exact MinIO object this row derives from
retrieved_at       TIMESTAMPTZ NOT NULL,
transform_version  TEXT   NOT NULL,
ingested_at        TIMESTAMPTZ NOT NULL DEFAULT now()
```
A row without a resolvable `bronze_uri` is a bug, enforced by a pandera check. ADR-012 adds `parser_id@parser_version` as a first-class provenance field alongside `transform_version`.

### 1.7 pgvector — RAG chunks
**`rag_chunk`**: `chunk_sk PK`, `doc_bronze_uri`, `source_id FK`, `chunk_index INTEGER`, `char_start/char_end INTEGER`, `lang TEXT` (`en|ur`), `content TEXT`, `token_count`, `location_sk FK`, `epiweek_id FK`, `chkg_node_ids TEXT[]`, **`embedding VECTOR(1024)`** (ADR-011: `BAAI/bge-m3`, dense, 1024-dim — supersedes earlier `multilingual-e5-base`/LaBSE 768-dim assumption), `embed_model TEXT`, `embed_version TEXT`, `created_at`. `UNIQUE(doc_bronze_uri, chunk_index, embed_model)`. HNSW index, `vector_cosine_ops`. Chunking: sentence-aware, ~512-token windows, ~64-token overlap, language-segmented (never mix Urdu/English in one chunk); re-embed is a versioned batch, old/new vectors coexist during migration.

### 1.8 Schema evolution / drift
Three decoupled versioning layers: (1) wire schema — major version in Kafka **topic name**, breaking change = new topic; (2) `transform_version` — semver on parse/transform code, new institutional layout = new parser module selected by `layout_fingerprint`, never an edit to the old one; (3) storage schema — Alembic forward-only migrations, additive by default. Registry compatibility default **BACKWARD**; CI gate runs Apicurio's compatibility check.

**`quarantine_record`**: `q_id PK`, `source_id FK`, `bronze_uri`, `stage TEXT` (`parse|geocode|epiweek|validate|schema`), `reason_code`, `raw_payload JSONB`, `layout_fingerprint TEXT`, `detected_at`, `status TEXT DEFAULT 'open'` (`open|curated|wontfix|replayed`), `resolution_note`. Weekly Dagster curation review clusters by `layout_fingerprint`.

**`ingestion_revision`** (ADR-015 Part B — instruments the normalizer UPSERT to measure, not assume, IDSR revision behavior): `revision_id PK`, `location_sk`, `epiweek_id`, `disease_sk`, `source_id`, `field TEXT` (`suspected_cases|confirmed_cases|deaths`), `old_value`, `new_value`, `old_bronze_uri`, `new_bronze_uri`, `old_retrieved_at`, `new_retrieved_at`, `detected_at`. Written whenever an incoming UPSERT value differs from a stored one, **before** overwriting — the only place a revision is observable (the KG reads the panel *after* overwrite, so it cannot recover this later).

### 1.9 Data quality
**`transform_run`**: `run_id`, `job_name`, `transform_version`, `input_zone`/`output_zone` (`bronze|silver`), `input_ref`, `rows_in/rows_out/rows_quarantined`, `started_at/finished_at`, `status` (`success|partial|failed`).
**`dq_metric`**: `metric_id`, `source_id`, `epiweek_id`, `metric_name` (`freshness_hours|completeness_pct|quarantine_rate`), `metric_value`, `threshold`, `breached BOOLEAN`, `measured_at`.
Validation tool: **pandera** (primary; schema-as-Python-code, inline in bronze→silver, `strict="filter"` routes unknown columns to quarantine). Great Expectations is documented as a later, optional add for stakeholder dashboards — not both as gates.

---

## 2. Ingestion & connectors

### 2.1 Connector contract (production design, `libs/chip_connectors`)
Custom Python SDK chosen over Kafka Connect — sources are PDFs behind WordPress, ad-hoc HTML, RSS, paid met data, one-off HDX CSVs; no off-the-shelf connector fits, and SMTs can't do PDF table extraction/Urdu normalization/LLM-assisted parsing.

Six-stage lifecycle: `discover → fetch → archive_raw → parse → validate → produce`. SDK-owned: `archive_raw`, `produce` (authors never write MinIO/Kafka code). Author-owned: `discover`, `fetch`, `parse`, `validate`.

Core interfaces: `DiscoveredItem(source_uri, identity, hints)`, `RawArtifact(item, content, content_type, fetched_at, http_meta)` with `.content_hash` (sha256), `SourceRecord(payload, record_key, occurred_at)`, `Provenance(source, connector_version, transform_version, retrieved_at, raw_object_key, content_hash, source_uri, identity)`.

**Critical ordering rule** (fixed 2026-07-13): `ctx.producer.flush()` (which raises on delivery failure) **must** happen before `record_content()` and `watermark.advance()` — confluent-kafka's `produce()` is async/buffered; without the flush-first ordering a crash mid-run causes silent, permanent data loss (watermark says "done", but messages never left the buffer). Prefer at-least-once + idempotent UPSERT downstream; never risk at-most-once.

**Three dedup layers**: (1) identity dedup — `ingestion.seen_items(source, identity, first_seen, last_content_hash)`; (2) content dedup — `ingestion.seen_content` (sha256), catches re-uploads with cache-busters; (3) record dedup — Kafka key = `record_key` + idempotent normalizer UPSERT.

**Retry policy**: `max_attempts=5`, exponential backoff (base 2.0, initial 1.0, max 60s, jitter), retry on `TimeoutError/HTTP5xx/ConnectionError/HTTP429` (honors `Retry-After`), give up immediately on `HTTP404/401/403` → DLQ.

**Rate limiting**: per-host token bucket, e.g. `requests_per_minute: 20, max_concurrency: 2, min_interval_ms: 500, respect_retry_after: true`.

**DLQ vs quarantine** (two distinct channels): DLQ = operational failure (fetch/MinIO write failed) → `chip.dlq.<source>` + `ingestion.dead_letter` row, Dagster replay job. Quarantine = data-quality failure (parse/validate rejected after fetch succeeded) → `chip.quarantine.<source>` + `ingestion.quarantine`, human triages, bumps `transform_version`, replays from bronze.

### 2.2 Bronze layout (MinIO)
Two competing layouts existed; **02 §1.7 wins over 01 §4.1** (explicitly reconciled in-doc):
```
s3://chip-bronze/<source>/<partition.../><content_hash>/
    <original_filename>              ← raw bytes, immutable
    parse/<parser_id>@<version>.json ← cached agentic-parse output (ADR-012), immutable, NEVER overwritten
```
Content-addressed, idempotent, WORM object-lock, bucket versioning ON, never auto-delete. Cached parses keyed `(content_hash, parser_id@version)`.

### 2.3 Named sources (production design, subsystem 02)

| Connector slug | Source | Format | Cadence | Access tier | Notes |
|---|---|---|---|---|---|
| `nih_idsr` | NIH IDSR weekly bulletins (`nih.org.pk`) | PDF, agentic parse (ADR-012) | Weekly, cron `0 6 * * 2` PKT | public | Listing-page scrape (URLs not templatable); 6+ filename patterns; `known_editions.yaml`; extracts FULL retrospective table (ADR-015 insurance); mandatory totals reconciliation, `on_totals_mismatch: quarantine_document` |
| `pmd_weather` | Open-Meteo Historical/Archive API (ERA5/ERA5-Land, primary), NOAA GSOD/GHCN (validation), ERA5 via CDS `cdsapi` (heavy backfill), Open-Meteo Air-Quality (CAMS, smog/PM2.5) | JSON API | Daily | public | PMD/CDPC itself rejected as Phase-1 primary — paid single-end-user license conflicts with redistribution; PMD becomes validation-only feed pending MOU (OQ-1 still open) |
| `ndma_sitrep` (+`pdma_punjab`,`pdma_sindh`,...) | NDMA/PDMA daily disaster SITREPs (`ndma.gov.pk/sitreps`, `/dews`) | PDF (opaque random-slug filenames), agentic parse | Daily in monsoon (Jun–Sep), 2–3×/wk off-season | public | Same reconciliation defence as IDSR |
| `reliefweb` | ReliefWeb API (`api.reliefweb.int/v1/reports`) | JSON | Daily poll | public | Structured redundancy for NDMA; needs pre-approved `appname`, 1000 calls/day |
| `naaas` | NAaaS API (ADR-013) — replaces 6 scraper connectors (Dawn, Tribune, express.pk, Jang, BBC Urdu, Geo) | JSON (keyword+date query) | 15–30 min poll (live), date-range partitions (backfill) | public | See §2.5 below |
| `bootstrap/*` | OpenDengue (figshare CSV), HDX Pakistan group (CKAN), COD-AB (HDX), PITB DATS/DEAG/DGHS, data.gov.pk, WHO DON | CSV/CKAN | one-shot/monthly | public | Phase-1 bootstrap on public data only |

### 2.4 Prototype connectors (Data_sources_1, layers 1–3 — currently implemented)
Four sources feed the canonical grain directly (Layer 1 decision L1-07): **`nih_idsr`** (174 docs, 2021–2026, district-level for Sindh/Balochistan/KP only), **`pitb_dss`** (169 docs, 2015–2018, all 36 Punjab districts), **`ajk_idsrs`** (3 docs, 2026 weeks 18–20, all 10 AJK districts), **`dhis_punjab_weekly`** (DHIS-II era 2022 only, 31 districts; DHIS2 era 2024–25 deferred — province-aggregate only). Deferred to a second pass: WHO DEWS (national-only, no district breakdown), KPK Report 2017 (annual, not weekly), Punjab Health Week (screening campaign, different measurement paradigm → separate `fact_screening_campaign` table).

**Thin connector model (Layer 2, deviates from production 02 spec)**: connector does `discover → fetch → archive_raw → signal` only — **no parse, no validate**. Rationale: raw artifacts are pre-parsed markdown containing full bulletins (tables + prose + narrative); multiple downstream consumers (analytics tables, KG entity mentions, RAG full text) need the whole document, so a connector that extracts-and-discards would strand the other consumers. Parse moves to a new **Layer 3 Extractor** stage. Connector→extractor handoff (prototype) is via Postgres `ingestion.raw_documents` table, not Kafka (graduates to Kafka `chip.<domain>.<source>.document_ingested.v1` in production/live mode).

`ingestion.raw_documents`: `id, source, identity, bronze_uri, content_hash, content_type, original_filename, source_uri, connector_version, retrieved_at, file_size_bytes, created_at`, `UNIQUE(source, identity)`.
`ingestion.extractor_registry`: `(source, extractor_name)` — maps each source to its registered extractors, seeded e.g. `('nih_idsr','nih_idsr_disease_tables')`.
`ingestion.extractor_status`: `(raw_document_id, extractor_name)` unique, `status ∈ {pending, extracting, extracted, failed}`, `records_produced`, `error_message`.

**Layer 3 extractor**: format-aware adapter, one per source (~80 lines each), reads bronze bytes, parses source-native tables, emits `SourceRecord(payload, record_key, occurred_at)` to Kafka topics `chip.health.<source>.disease_case_report.v1` (CloudEvents envelope, ADR-007-compliant). Extractor understands document *structure*, not data *semantics* — no disease-code mapping, no P-code resolution, no epi-week ID mapping, no totals reconciliation (all normalizer/Layer-4 jobs, since reconciliation needs all records from a document collected first). NIH extractor must auto-detect table **orientation** (`transposed`: diseases=rows, era 2021–2022; `pivoted`: districts=rows, era 2023–2026) via header heuristics against known disease/district label lists.

### 2.5 NAaaS news connector (ADR-013)
News enters via **one** connector querying the PCN lab's own NAaaS (News Analytics as a Service) API — keyword+date-range → articles. Replaces 6 per-outlet scrapers. **Relevance gate lives upstream by construction**: only ~2–5% of the firehose is health/climate-relevant; CHIP never ingests the other 95–98%, which is what makes GPU/pgvector/CHKG sizing in 03/04/07 true rather than 20–50× inflated.

**Two mandatory contracts CHIP must obtain from NAaaS** (agree now, while API is designed):
- **C1 — unfiltered count endpoint** `GET /v1/counts?district=&date_from=&date_to=&granularity=day` → total_articles. Needed for (a) the `media_surge_z` denominator (05 §2.4 — without it the headline "news leads surveillance" hypothesis is untestable) and (b) upstream liveness detection (distinguishing "no news" from "NAaaS is down").
- **C2 — stable document identity + durability**: stable `doc_id` (never reused/mutated), content hash, byte-identical retrievability for 3+ years, versioned re-extraction. If NAaaS cannot guarantee this, CHIP must re-archive full text into its own bronze.

Dedup: NAaaS owns exact/near-dup at collection; CHIP owns only cross-outlet wire-story clustering **unless** NAaaS already returns a cluster id (unresolved — "ask them"). Urdu normalization (NFC, confusable code points ی/ي ہ/ه ک/ك, RLM/LRM/ZWNJ stripping) moves to NAaaS, but CHIP **re-applies its own normalization** before entity linking rather than trusting upstream.

### 2.6 Kafka wire contract (ADR-007 — reconciles 3 conflicting envelope/topic schemes across docs 01/02/03)
**Envelope: CloudEvents 1.0**, structured-content JSON. Source-native record in `data`; provenance block at `data.provenance` (`source`, `bronze_uri`, `retrieved_at`, `transform_version`). CHIP extension attributes duplicated at envelope level: `chip_epiweek` (int), `chip_pcode` (string), `chip_traceid`.

**Serialization: JSON Schema, not Avro** — tiny volume, Python-first rotating team, directly inspectable in `kafka-console-consumer`/MinIO/logs, Postgres is JSON-native.

**Schema registry: Apicurio (ADR-009)**, Postgres-backed (Apache-2.0, no Confluent license; persists in the same Postgres ADR-003 already mandates, so it rides pgBackRest with **no separate export job** — this is why Apicurio beat Karapace, which stores schemas in a compacted Kafka topic requiring nightly JSON export). Compatibility policy per subject: default **BACKWARD**.

**Topic naming: `chip.<domain>.<source>.<entity>.v<major>`**, `<domain> ∈ {health, weather, hazard, media, gazetteer}`. Breaking change = new topic (blue/green cutover).

```
chip.health.nih_idsr.disease_case_report.v1
chip.weather.pmd.station_obs.v1  (or chip.weather.openmeteo.district_daily_obs.v1)
chip.hazard.ndma.disaster_event.v1
chip.media.naaas.article.v1                  ← ONE topic (ADR-013), outlet is now a field
chip.media.enriched.media_signal.v1          ← Spark NLP output
chip.gazetteer.cod_ab.location_upsert.v1
chip.<domain>.<source>.<entity>.dlq.v1
chip.<domain>.<source>.<entity>.quarantine.v1
```

Keys: structured sources key=`pcode` (weekly ordering per district on one partition); media raw key=`article_url_hash`; media enriched key=`pcode`. Partition count: 6/topic. Retention: raw event topics `delete`, effectively infinite/~90d replay (MinIO bronze is true archive); derived/enriched `delete` 30–90d; compacted state (gazetteer) `compact` infinite; DLQ `delete` 180d.

### 2.7 Scheduling — Dagster
Software-defined assets per source (`raw_<source>`), with `FreshnessPolicy`/`RetryPolicy`. **Low-frequency sources (`nih_idsr`, `pmd_weather`, `ndma_sitrep`) are Dagster batch drains, NOT long-running Kafka consumers** (ADR-002 §A3): bounded reads from last-committed-offset to high-water-mark, one per asset materialization, commit-offsets-and-exit. Only `naaas` keeps a genuine Spark Structured Streaming job with its own checkpoint. Partitioned backfills via `WeeklyPartitionsDefinition`/`MultiPartitionsDefinition` (district×week for weather), tagged `run_tag: backfill`.

**Freshness SLOs**: `nih_idsr` 8 days; `pmd_weather` 48h; `ndma_sitrep` monsoon 30h / off-season 4 days; `reliefweb` 36h; `naaas` 90 min (borrowed SLO from NAaaS — must distinguish "no news" from "NAaaS down" via the C1 count endpoint as liveness probe); bootstrap datasets 45 days.

### 2.8 Historical backfill = highest-value task (§4a, subsystem 02)
Framed as a sequencing decision, not a data-volume one: NIH backfill ~500+ PDFs/~10,000 pages ≈1.5GB, bounded by parser API cost not CPU (well under an hour of local compute); weather ~500 API calls; NDMA same order as IDSR; news solved entirely by NAaaS (no scraping). **No Spark cluster needed for any of it.** Rationale: it's the only training data that will ever exist (each extra year of bulletins ≈20% more panel data); it's the vintage record (ADR-015); it's the best integration test (drives the full parse→validate→quarantine→normalize→panel→KG path through a large, layout-drifting corpus); the live pipeline (~200–1,500 msgs/day) is trivially small by comparison and validates nothing on its own.

---

## 3. NLP pipeline

**Scope**: Spark is the *only* subsystem permitted to use Spark (ADR-002); this pipeline consumes NAaaS news off Kafka, produces provenance-tagged structured records for CHKG + forecasting. NIH/PMD/NDMA institutional PDFs are a second document class reusing the same model-serving/geo/temporal services but orchestrated by Dagster batch jobs, not the Spark stream.

**Relevance gate now lives upstream (ADR-013)** — this is "the most consequential change" flagged in the doc: without the NAaaS keyword gate, full-corpus enrichment sizing was 2–6 GPU-days (vs ~hours), pgvector ~3M chunks/12GB (HNSW wouldn't build against 16GB Postgres) vs ~150k chunks/600MB, CHKG 5–10M nodes vs ~2–3M (the stated design point). Two obligations follow: preserve the denominator (NAaaS contract C1) and measure the gate's recall (sample ~1% of NAaaS non-matches into review queue, track miss rate per disease/language).

### 3.1 Models named and roles (ADR-011, ADR-014)
| Role | Model | Device |
|---|---|---|
| Primary online NER + RE | **XLM-RoBERTa**-base/large fine-tuned (token-classification + RE head) | GPU 0, resident, ~4GB |
| Embeddings | **BAAI/bge-m3**, 1024-dim (ADR-011) | GPU 0, resident, ~3GB |
| Graph-RAG serving LLM | 7–14B AWQ | GPU 0, resident, ~8–12GB |
| Benchmark comparators | **MuRIL**, English RoBERTa/BioClinicalBERT | GPU 1, offline |
| Cold-start/bootstrap NER | **GLiNER-multilingual** (zero-shot) | GPU 1, light |
| Annotation pre-labeler + teacher | **Qwen3-30B-A3B Q4** (or dense ~27–32B AWQ) via vLLM | GPU 1, owns card |
| Causal-narrative hard-case fallback | same LLM, constrained JSON | GPU 1, offline micro-batch |

Proposal's "BERT and RoBERTa" commitment satisfied literally: XLM-R fine-tune = the RoBERTa deliverable; MuRIL fine-tune (BERT-family) = the BERT deliverable + comparative study. Distillation loop: LLM teacher (GPU 1) labels unlabelled pool → trains/refreshes XLM-R student (GPU 1) → XLM-R serves online (GPU 0).

### 3.2 Entity types (10) and relations (7)
Entities: `DISEASE`, `SYMPTOM`, `CLIMATE_VAR`, `HAZARD_EVENT`, `LOCATION` (admin level resolved downstream by geo-linking, not the NER label), `ORGANIZATION`, `CASE_COUNT` (structured attrs: `value`, `count_type∈{cases,deaths,admissions,suspected,confirmed}`, `polarity∈{new,cumulative,active}` — highest-value, lowest-agreement type), `TEMPORAL_EXPR`, `DEMOGRAPHIC`, `INTERVENTION`. Flat BIO, no nested entities in v1.

Relations: `located_in`, `during`, `reports_count`, `affects`, `co_occurs` (symmetric, weak), `causes_hypothesized` (the epidemiologically load-bearing, hardest relation — CHIP never asserts causation, only records that a source narrative asserts it), `response_to`.

**Causal-narrative classifier**: `causality_class ∈ {EXPLICIT, IMPLIED, CORRELATIONAL, NONE}` + `direction` + `polarity` + `confidence`. v1: cue lexicon (EN+UR) gates EXPLICIT/CORRELATIONAL, XLM-R sentence-pair classifier for IMPLIED/NONE. v2: low-confidence pairs re-scored by LLM fallback with constrained JSON.

### 3.3 Output schema — enriched document JSON (per source doc)
Written to `enriched.news` / silver layer. Top-level: `doc_id`, `source{outlet,url,section}`, `provenance{ingested_at, dct, pipeline_run_id, transform_version, model_versions{lang_id, ner, re, causal, temporal, geo, embed}}`, `language{primary,mixed,confidence}`, `text{title,body,char_len}`, `entities[]` (each with `id,type,text,span,norm,cui,conf`, plus type-specific `attrs`/`geo`/`timex`), `relations[]` (`type,head,tail,conf`), `causal_narratives[]` (`id,cause,effect,class,direction,polarity,evidence_span,resolver,conf`), **`media_signals[]`** (the canonical atomic emission: `signal_id, disease, hazard, pcode, epi_week, count{value,type,polarity}, causal_link, signal_conf`), `embedding_ref`, `flags{needs_geo_review, needs_causal_review, dedup_of}`. `media_signal[]` is the contract with CHKG + forecasting; everything else is evidence/audit trail. Geo output field is `pcode` (COD-AB, ADR-006) — not `gadm_id`.

### 3.4 Temporal normalization
**HeidelTime runs as a containerized JVM sidecar** (Spring/Javalin), not embedded in Spark executors — HeidelTime has hand-crafted resources for 13 languages, **Urdu is not one of them**, and the Python wrappers (`py-heideltime`) are abandoned/discontinued. Three-tier: EN→HeidelTime sidecar; UR→rule-based Urdu TIMEX resolver (curated pattern set: Gregorian+Islamic months, Urdu/Arabic-Indic numerals, relative refs `گزشتہ ہفتے`/`کل`/`رواں ماہ`); low-confidence/unparsed→LLM offline batch. DCT (document-creation-time) = article publish date, anchors relative expressions, snaps to epi-week (ISO).

### 3.5 Geo entity linking
District-level PostGIS gazetteer. Candidate generation: exact alias match (EN+UR), fuzzy transliterated match (rapidfuzz), phonetic (double-metaphone). Disambiguation score: `s = w1*string_sim + w2*admin_context + w3*population_prior + w4*source_prior + w5*cooccur_prior` (default weights: 0.40/0.25/0.15/0.10/0.10). Confidence thresholds: `link_conf ≥0.85` → auto-link; `0.60–0.85` → auto-link + flag `needs_geo_review`; `<0.60` or no candidate → no link, push to review queue. Every human correction becomes a new gazetteer alias (self-improving loop).

### 3.6 Pipeline engineering (Spark Structured Streaming)
Single topic `chip.media.naaas.article.v1` (ADR-013+ADR-007), already relevance-filtered. Stage graph: [0] decode+validate → DLQ; [1] language ID (fastText lid.176) + **re-apply** Urdu confusable normalization (never trust upstream); [2] cross-outlet story clustering (MinHash/LSH, 7-day watermark — **skip entirely if NAaaS returns a wire-story cluster id**, the one genuinely stateful/Spark-shaped stage); [3] NER, [4] RE, [5] causal (all via inference service on GPU 0/Triton); [6] temporal; [7] geo-link → `pcode`; [8] embed (BGE-M3); [9] assemble media_signals[]. Trigger every 30–60s, target micro-batch 50–300 docs, `maxOffsetsPerTrigger` caps backlog impact.

**Inference service, not in-executor models**: Spark calls external Triton (GPU 0, resident, xlmr-ner/re/causal + bge-m3, dynamic batching) and vLLM (GPU 1, offline teacher/fallback) over gRPC/HTTP — never loads models into executors, given only 1–2 GPUs.

### 3.7 Annotation program
Label Studio (self-hosted, Postgres-backed). Corpus sampling: relevance pre-filter (2–5% of firehose) → stratify by language/outlet/disease family/hazard/season (Urdu ≥45% of tokens enforced) → event-anchored oversampling (2022 floods, dengue peaks, smog season) → active learning after round 1. LLM/GLiNER pre-labels, human corrects (never auto-accept into gold). IAA targets: NER κ≥0.80 (floor 0.75); CASE_COUNT κ≥0.75 (floor 0.70); relations F1≥0.75 (floor 0.70); causal stance Krippendorff's α≥0.67 (floor 0.60). Dataset sizes: NER/RE train 1,500–2,500 docs; gold dev 250; gold test (frozen) 300–400 (≥45% Urdu); causal-stance 1,500–2,000 pairs; silver (LLM-distilled) 20k–50k docs.

### 3.8 Model lifecycle
MLflow registry (self-hosted, Postgres+MinIO). `transform_version` = pinned bundle of all component versions. Re-enrichment is additive (old rows kept, keyed by `transform_version`). Gate: new model must not regress overall F1, must not regress Urdu F1 by >1 point.

---

## 4. Analytics, forecasting & alerting

**Grain**: district × ISO epi-week (~160 districts × weekly). **Diseases v1**: dengue, malaria, cholera, other diarrhoeal, ARI.

**Design philosophy**: "credibility ladder, not model zoo" — simplest defensible model first, climb only when a rung beats the one below on a pre-registered metric. Default stakeholder deliverable = **negative-binomial GLM with distributed-lag climate terms**, not an LSTM.

### 4.1 Model roadmap (rungs, all kept as baselines forever)
| # | Model | Status |
|---|---|---|
| L0 | STL/seasonal decomposition, cross-correlation, structural-break markers | Production (EDA) |
| L1 | **Seasonal-naive** | Production, mandatory baseline |
| L2 | **Negative-binomial GLM + DLNM** (distributed-lag non-linear model) | Production, **primary model** |
| L3 | **Prophet** per district | Production, secondary baseline |
| L4 | Global gradient-boosted quantile (LightGBM via `mlforecast`) | Candidate |
| L5 | **LSTM**/DeepAR/NBEATSx/TFT (global only, via `neuralforecast`) | Research track |
| L6 | Media-signal-augmented variants of L2/L4/L5 | Research track → promote if lead-time proven |

**L2 GLM+DLNM structure**: `cases ~ NegBinomial(mu, alpha)`; `log(mu) = log(pop) + cb_temp(lag) + cb_precip(lag) + cb_humidity + s_seasonal(week) + f(year) + hazard_flags + district_effect + AR(cases_{t-1..k})`. Disease-specific lag windows (biology-informed): dengue/malaria **0–12 weeks** (vector breeding + incubation), cholera/diarrhoeal **0–4 weeks** (flood-driven contamination), ARI **0–3 weeks**. Tooling: Python `pydlnm`/`crossbasis` + `statsmodels GLM(NegativeBinomial)`, cross-validated against R's reference `dlnm` package via `rpy2` bridge.

**L5 LSTM constraints**: global only (no per-district nets — ~200–400 points/district is too little), district as learned embedding, probabilistic output required (NB likelihood or quantile loss, not MSE). Promotion gate: must beat L2 and L4 on paired mean CRPS across rolling-origin folds AND not lose to seasonal-naive in any disease-region stratum.

**L6 media fusion**: media features enter as lagged covariates (0–4 weeks). Two variants run head-to-head: (A) climate+surveillance only, (B) +media. Lead-time measured via (1) GLM lag coefficient significance/sign, (2) Granger-style/transfer-entropy check, (3) CRPS delta at 1–2 week nowcast horizon during outbreak onsets, (4) guard against reverse causation (media *echoing* not leading).

### 4.2 Feature engineering
Panel spine: one row per `(district_id=pcode, disease, epi_week)`. Climate anomaly features (departures from local climatological baseline, not raw values): temperature anomaly, heatwave indicator (degree-weeks), precipitation SPI-like index (4/8/12-week accumulation z-score), humidity anomaly, hazard-event flags. Media-surge features: `media_mentions[disease]`, `media_surge_z[disease]` (z-score vs district's own rolling baseline), `media_hazard_mentions`, `media_topic_intensity`, normalized by district total news volume (needs NAaaS contract C1).

**Leakage prevention (§2.5) — the vintage/as-of join rule, now conditional on ADR-015's empirical measurement**: bitemporal storage `(value, valid_week, knowledge_time)`; every feature build takes a `decision_time` arg and joins only `knowledge_time <= decision_time`; target = value at fixed maturity (e.g. count as known 8 weeks after the week); no same-week leakage; backtest = full vintage replay. **If `ingestion_revision` (§1.8 above) comes back empty, most of this bitemporal machinery is unnecessary** — CHIP then forecasts *first-reported* counts, not truth, and that must be stated in every model card and stakeholder-facing forecast.

### 4.3 Evaluation protocol
Rolling-origin CV, expanding window, origins every 4 weeks, horizons h=1..8, blocked by season (must cover monsoon onsets + 2022-flood out-of-regime fold). Metrics: **CRPS** (primary, via `properscoring`/`scoringrules`), log score, Dawid–Sebastiani/ranked probability score (cross-check via `epysurv`/rpy2), PIT calibration, MAE/MASE (companions only). Operational metrics: outbreak-detection sensitivity/specificity/false-alarm rate, timeliness (median lead weeks), PPV. Spatial holdout: leave-districts-out CV. Every model reports against seasonal-naive (L1) and GLM (L2) baselines in the same table — must beat both on CRPS to be promoted.

**Outbreak gold standard**: endemic-channel / mean+2SD of seasonal baseline on **revision-mature** counts, persisting ≥2 weeks, cross-referenced with declared outbreaks where available. **Flagged as unbuildable if `ingestion_revision` comes back empty** — must then redefine on provisional counts or NIH's declared-outbreak records (open, §7 below).

### 4.4 Anomaly & alerting
**Surveillance detectors** (backbone): EARS C1/C2/C3 (CDC control-chart, good for short-history districts), Farrington/Farrington-Flexible (quasi-Poisson, ≥3yr history), NB GLR-CUSUM. Tooling: Python `epysurv` (RKI-maintained), cross-checked against R `surveillance` via rpy2.

**Model-based detection**: forecast-exceedance (observed > 95th pctile of 1-week-ahead predictive NB) and residual surge (standardized GLM residuals).

**Fusion logic**: `S_surv`, `S_fore`, `S_media` combine into candidate types — surveillance-anomaly/forecast-exceedance (counts already moving); media early-signal (lead-time play, escalated only if corroborated by a hazard flag or climate anomaly with the right lag); compound/high-confidence (independent streams agree). Media-echo guard: contemporaneous media surge = confirmation not lead credit.

**Alert taxonomy**: surveillance anomaly (0 lead), forecast exceedance (+1..8wk), media early-signal (leading), compound climate-health risk. **Severity**: Watch/Warning/Alert, function of exceedance magnitude × corroborating streams × district vulnerability × persistence. **Hysteresis** anti-flapping: raise on upper threshold, hold on lower, de-escalate only after N=2 consecutive weeks below release threshold.

**Triage (§5.4.1)**: ~160 districts × 5 diseases = ~800 candidate slots/week — no human reviews all. Design: most slots silent (candidates only where a detector fires); rank not threshold; **auto-issue nothing, auto-suppress nothing** — below-line candidates are deferred not discarded, stay visible, re-scored next week; track missed-outbreak rate among *unreviewed* candidates specifically (the number that distinguishes triage from suppression); `media early-signal` gets a **reserved quota** since it's structurally weak/early/uncorroborated and would otherwise always lose on rank.

**State machine**: `CANDIDATE → REVIEWED → ISSUED → {RESOLVED | FALSE_ALARM}`, plus `CANDIDATE → FALSE_ALARM` (pre-issue reject) and self-loop `REVIEWED` (held). Every transition timestamped/attributed.

**False-alarm tracking**: false-alarm rate per district-year, PPV of issued alerts, missed-outbreak rate, time-to-resolution, reviewer override rate. False-alarm budget per severity is a design constraint agreed with NIH/NDMA — **governs the operating point, not CRPS.**

**Evidence bundle**: every issued alert carries feature attributions (GLM coefficients/DLNM RR curves, or SHAP for L4/L5), KG paths (e.g. `HeavyRainfall→StandingWater→AedesBreeding→Dengue`), provenance (vintage, model id+version, run timestamp). **"An alert with no evidence bundle cannot leave CANDIDATE."** Per ADR-010, KG evidence is assertion-shaped (`status∈{observed,statistical,hypothesized,refuted}` + `confidence`), never a raw semantic edge.

### 4.5 Serving
Weekly batch only via Dagster — **explicitly no real-time serving** in this subsystem (streaming belongs to ingestion, not forecasting). `forecast` table (TimescaleDB): quantiles (q05/q25/q50/q75/q95) + `dist_params JSONB`, keyed `(district_id, disease, target_week, horizon_weeks, origin_week, model_name, model_version)`, carries `mlflow_run_id` and `data_vintage_id` for leakage audit. `backtest_score` table stores per-fold CRPS/log-score/operational metrics.

Research-track vs production-track split: production = L0/L1/L2/L3 + surveillance + fusion + alert SM; research = L4/L5/L6/GNN/novel methods. One-way promotion gate: beat L1+L2 on CRPS, not lose to naive in any stratum, calibrated, meet false-alarm budget → shadow-run ≥1 season → visible promotion. Demotion is symmetric and automatic.

---

## 5. Infrastructure

**Storage basis**: ~0.5–1TB lifetime (corrected 2026-07-13 from a previously inconsistent "tens of GB/year" vs "<100GB lifetime"). Single largest lever: ADR-013's NAaaS relevance gate (without it, news bronze alone ≈100GB/**year**, and pgvector/Neo4j sizings would be 20–50× off).

### 5.1 Services, ports/access, storage engines (steady-state sizing table)

| Service group | vCPU | RAM | Disk (3yr) | Storage engine / notes |
|---|---|---|---|---|
| PostgreSQL (PostGIS+TimescaleDB+pgvector) | 4 | 16GB | 500GB NVMe | Analytical core; `shared_buffers` 4GB |
| MinIO | 2 | 2GB | 2–4TB HDD | Raw docs, MLflow artifacts, Dagster logs, pgBackRest repo replica |
| Neo4j Community | 2 | 8GB | 100GB NVMe | Single instance, no clustering |
| Kafka (KRaft single broker) + **Apicurio** | 2 | 4GB | 200GB | ADR-009: Apicurio persists schemas in main Postgres, rides pgBackRest, no separate export |
| Dagster (webserver+daemon+3 code locations) | 2 | 6GB | 20GB | Run/event storage in Postgres; runs the batch drains |
| Spark (on-demand local-mode job container) | 0–8 burst | 0–16GB burst | 100GB scratch | Not resident — a library with a JVM, not a cluster |
| Triton (**GPU 0**, resident serving) | 2 | 8GB + ~7GB VRAM | 50GB | XLM-R NER/RE/causal + BGE-M3 |
| vLLM graph-RAG (**GPU 0**, resident) | 4 | 16GB + ~8–12GB VRAM | 100GB | 7–14B AWQ, shares GPU0 (~15–18GB total), never preempted |
| vLLM teacher/batch (**GPU 1**) | 4 | 16GB + ~17–20GB VRAM | 100GB | Qwen3-30B-A3B Q4, offline only, shares w/ fine-tuning+GNN training, preemptible |
| FastAPI+SPA+Caddy | 1 | 2GB | 10GB | |
| Superset | 1 | 4GB | 10GB | Metadata DB inside main Postgres |
| MLflow | 0.5 | 1GB | — | Backend=Postgres, artifacts=MinIO |
| Label Studio | 1 | 2GB | — | DB=Postgres, files=MinIO |
| Observability (Prometheus/Grafana/Loki/Alertmanager/exporters) | 2 | 6GB | 200GB | 30-day retention |
| **Total steady state** | **~20 vCPU** | **~75GB** | **~3.5TB** | Bursts to ~28vCPU/~100GB during Spark backfills |

### 5.2 GPU allocation (ADR-014)
**2 × 24GB GPUs** (RTX 3090 used/budget or RTX 4090), split by role, not merged into 1×48GB — failure isolation is the deciding argument (a student's fine-tune OOM on GPU 1 cannot touch GPU 0's serving stack; a single 48GB card would need MIG/MPS a rotating team won't maintain). Isolation enforced purely by `CUDA_VISIBLE_DEVICES` — no scheduler, no preemption policy needed.
- **GPU 0** (never preempted, resident): Triton (xlmr-ner/re/causal, bge-m3) + vLLM (7–14B AWQ graph-RAG). ~15–18GB total.
- **GPU 1** (preemptible, batch/training, may OOM freely): LLM teacher (30B-Q4 class), XLM-R fine-tuning, historical enrichment backfill, GNN training.

Buying the hosted agentic parser (ADR-012) removes a GPU workload (no local VLM for parsing) — part of why 2 cards suffice, not 3. Do NOT buy A100/H100-class hardware.

### 5.3 Hardware tiers
- **Tier A (month 0–6)**: `chip-dev-01` (16C/32T, 128GB ECC, 2×4TB NVMe RAID1 + 2×8TB HDD RAID1) + `chip-gpu-01` (Ryzen 9, 64–128GB, 2×24GB GPU, 1200W+ PSU). ~USD 8,000–13,000 combined.
- **Tier B (months 6–24, pilot/prod)**: three machines — `chip-core-01` (24–32C/128–192GB ECC, Postgres/MinIO/Neo4j/Kafka/Dagster/Spark/FastAPI/Superset/MLflow/Label Studio/Caddy), `chip-gpu-01` (2×24GB), `chip-ops-01` (repurposable, Prometheus/Grafana/Loki/Alertmanager/pgBackRest primary/WireGuard/staging).
- **Tier C (months 24+, gated on triggers T1–T5)**: never pre-bought. Growth order: RAM/disk in place → second core node → second GPU/card → second-site replica (backup target first, DR site only if needed). Never: SAN/NAS, VMware/Proxmox, non-k3s Kubernetes, GPUs >24GB class.

### 5.4 Container platform / networking
- **Docker Compose**, split via `include:` into per-service-group files (`data.yaml`, `streaming.yaml`, `orchestration.yaml`, `ml.yaml`, `llm.yaml`, `apps.yaml`, `observability.yaml`, `edge.yaml`). k3s migration triggers T1 (zero-downtime SLA)–T5 (multi-tenancy), any two or T1 alone; never before month 12.
- **Reverse proxy: Caddy** (not Traefik/nginx) — automatic TLS, zero cert-expiry incidents.
- **DNS/TLS**: independent domain, Let's Encrypt via DNS-01 (Cloudflare DNS-only). Internal DNS: dnsmasq `*.chip.internal`.
- **Image registry: GHCR** (private, PCN org) — not Harbor (rejected: extra stateful service). Offline resilience via `docker save` bundles in MinIO + off-site drives.
- **Access**: dashboard/API public HTTPS + OIDC (default for government users, no VPN required); WireGuard for admins/bulk-pull partners (`wg-easy`); no SSH exposed to internet.
- **Kafka**: single-broker KRaft combined mode until Tier C; RF=1; raw topics 14-day retention, enriched 7-day, reference topics log-compacted; topic creation is declarative (`topics.yaml` + idempotent Dagster asset).
- **Spark**: no resident cluster below Tier C; `spark-submit --master local[*]`, capped 8 CPU/16GB, launched by Dagster.
- **Dagster**: `DockerRunLauncher` (fresh container per run); run/event storage in main Postgres.

### 5.5 Data protection
Backup surface deliberately narrow (principle: fewest stateful services): **Postgres** (canonical, PITR via pgBackRest — full weekly, diff daily, continuous WAL, RPO≤5min/RTO≤1h) and **MinIO** (canonical, NOT re-derivable — bucket versioning + `mc mirror` nightly, RPO≤24h/RTO≤2h) are the only true backup obligations. Neo4j is **derived** (rebuild via `dagster job launch --job rebuild_chkg` from Postgres; weekly offline dump — Community has no online backup, ~10–20min downtime window Sun 02:30). Kafka is explicitly **NOT backed up** (transit buffer; recreate topics from `topics.yaml`, connectors re-fetch/replay from MinIO). Apicurio schemas ride Postgres backup automatically (ADR-009).

3-2-1 off-site: live (core-01) → on-site mirror (ops-01) → rotating encrypted USB drives (`restic`, weekly swap, off-campus custody) now, second-campus replica box later. Secrets: **SOPS + age** (not Vault — rejected as wrong operational complexity for the team), sealed-envelope escrow in PI's safe.

### 5.6 Observability
Prometheus + Alertmanager + Grafana + Loki (no tracing — request volume doesn't justify it). Golden signals are **staleness-oriented** (not latency): source freshness per connector, last-successful-Dagster-run age, Kafka consumer lag, disk headroom + days-to-full projection, backup recency, cert expiry, edge availability (blackbox probe), dead-man's-switch (Alertmanager Watchdog → healthchecks.io — the one sanctioned external dependency). Alert channel: Discord (`#chip-alerts`/`#chip-warnings`).

### 5.7 CI/CD
GitHub Actions hosted runners (no self-hosted initially). uv workspace monorepo; git SHA is the version of everything (CalVer release tags `vYYYY.MM.PATCH` are pointers). Deploy is pull-based (`chipctl deploy vYYYY.MM.P` via WireGuard SSH) — CI never holds prod SSH keys. Alembic migrations: expand-contract discipline, single-head enforced, explicit `chipctl migrate` step (never on container startup).

---

## 6. ADR index

| # | Title | Decision |
|---|---|---|
| 001 | Service Topology | Event-driven pipeline (5–7 coarse deployables around Kafka) + one modular-monolith serving app. Rejected full microservices and single monolith. |
| 002 | Kafka/Spark Scope | Kafka carries ALL sources (justified by fan-out + uniformity against turnover risk, NOT throughput — amendment explicitly withdraws the throughput claim). Spark scoped to news NLP enrichment + backfills only, local-mode on-demand container, never a cluster. Low-frequency sources are Dagster **batch drains**, not long-running consumers (A3 amendment). |
| 003 | Storage Strategy | Three systems total: PostgreSQL (PostGIS+TimescaleDB+pgvector), MinIO (bronze), Neo4j Community (CHKG). Rejected lakehouse-first and polyglot best-of-breed. |
| 004 | Self-Hosted Infrastructure | Everything self-hosted on NUCES hardware, Docker Compose first (k3s only on explicit triggers), no managed cloud services, cloud-portable by construction. |
| 005 | Canonical Grain & Provenance | District P-code + epi-week is the canonical grain; mandatory provenance (`source_id`, `retrieved_at`, `raw_object_uri`, `transform_version`) on every derived record. |
| 006 | Canonical Spatial Key | Single key = COD-AB `admin2` P-code. Resolves a real 3-way conflict (GADM in NLP, "PBS/HDX" in CHKG, opaque `district_id` in analytics) — all now conform to `pcode`. |
| 007 | Kafka Wire Contract | Subsystem 01 §3 is authoritative: CloudEvents 1.0 envelope, JSON Schema, `chip.<domain>.<source>.<entity>.v<major>` topics. Resolves 3 competing envelope/topic schemes across docs 01/02/03. |
| 008 | Epi-Week Convention | Default = WHO/ISO Monday-start (Pakistan's IDSR runs under WHO/EMRO); `libs/epiweek` is convention-parameterized, switchable to CDC/MMWR. Validation-gated (OQ-1 remains open). Overrides 05's earlier wrong MMWR assumption. |
| 009 | Schema Registry | Apicurio (Postgres-backed, Apache-2.0) over Karapace — folds registry state into the Postgres backup surface instead of adding a compacted-Kafka-topic export job. |
| 010 | KG Consumption Contract | CHKG public read contract is assertion-shaped: definitional edges traversable directly, but semantic/causal/statistical links must be `:Assertion` nodes with `status`/`confidence`/`derivation` — no raw `INCREASES_RISK_OF`-style edges. Fixes a serving-doc (06) design that assumed a graph shape the KG builder never produces. |
| 011 | Embedding Model | `BAAI/bge-m3`, dense, 1024-dim, for both NLP and graph-RAG embeddings. Resolves a dimension conflict (01 said 1024, NLP doc said e5-base/LaBSE 768). |
| 012 | Document Parsing | Agentic parse (LlamaParse-class) is primary for institutional PDFs (deterministic pdfplumber/camelot demoted to cross-validator); every parse result cached immutably in bronze keyed `(content_hash, parser_id@version)`, never overwritten. `dim_source.access_tier` gates which docs may go to a cloud parser (`public`/`historical` yes; `mou-pending`/`restricted` on-prem only, SDK-enforced). Numeric totals reconciliation is mandatory, not optional. |
| 013 | News via NAaaS | News enters via one `naaas` connector querying the lab's own NAaaS API; six per-outlet scrapers retired entirely. Requires two contracts from NAaaS: C1 (unfiltered count endpoint) and C2 (stable doc_id + durable text). |
| 014 | GPU Allocation | Two 24GB GPUs, split serving (GPU 0, never preempted)/batch (GPU 1, preemptible) — chosen over one 48GB card for failure isolation, not raw VRAM. Closes the GPU-contention question by removing contention structurally. |
| 015 | Boundary Versioning & Revisions | Part A: boundary SCD-2 design already existed in subsystem 01 (§1.2/1.4) — ADR pins it as binding and closes 3 subsystems' duplicate open questions; area_fraction apportionment defaults population-weighted. Part B: instrument the normalizer UPSERT (`ingestion_revision` table) to *measure* whether IDSR revises counts, rather than assuming either way — downgrades 05's vintage-leakage design from a blocker to a to-be-measured simplification opportunity. |

---

## 7. EXPLICIT GAPS

Exhaustive list of everything the docs mark TODO / undecided / "open issue" / "future" / specified-but-unimplemented, with direct doc language quoted where useful.

### 7.1 Subsystem 01 (data model) — Open Questions §8
- **OQ-1 (epi-week convention, still open despite ADR-008's default):** "Confirm empirically whether NIH IDSR bulletins follow WHO/ISO (Mon-start) or CDC/MMWR (Sun-start)... **Blocks locking `dim_epiweek`.**"
- **OQ-2 (gazetteer license):** "Record the exact HDX `cod-ab-pak` license string in `dim_source` before any external redistribution of derived boundaries; internal use is fine now."
- **OQ-3 (weather gaps):** "Policy for districts with no PMD station — leave NULL vs IDW/kriging interpolation vs borrow-from-neighbor. Affects GLM-lag model inputs; decide with the modeling team."
- **OQ-4 (disease crosswalk granularity):** "Should composite NIH labels (`VH (B,C&D)`, `AVH (A & E)`, `ALRI <5 years`) be split into ICD-precise diseases or kept as reported bins? ... Lean toward keeping bins, mapped to ICD *ranges*." — unresolved.
- **OQ-5 (institutional grain):** "Whether incoming NIH/PMD feeds report at district (admin2) or a finer/coarser unit than COD-AB... we need a crosswalk table before their MOU data lands." (Note: Layer-1 doc later declares this "removed as an open question" for its own scope, but the production-subsystem version remains open.)
- **OQ-6 (news dedup & backfill grain):** "Confirm `article_url_hash` is stable across Dawn/Tribune URL canonicalization (query strings, AMP variants) before relying on it as the media key." — now stale/superseded in spirit by ADR-013 (NAaaS owns dedup) but never explicitly closed in the doc text.
- **OQ-7 (embedding dimension):** Closed by ADR-011, but "pending the Urdu quality spike" — i.e. **Urdu retrieval quality on bge-m3 has not yet been empirically confirmed.**

### 7.2 Subsystem 02 (ingestion) — Open Questions §7, "Still open" (10 items)
1. **PMD licensing path**: "Is a CDPC data-sharing MOU realistically obtainable... If not, reanalysis is *permanently* primary and PMD is a validation feed only."
2. **Parser billing unresolved**: "⚠️ Verify before committing to a quota. Agentic parsers typically bill **per page**. ~500 bulletins × 15–20 pages ≈ **10,000 pages**, not 500 documents — a 20× difference..."
3. **NAaaS contract C1 (unfiltered count endpoint)** — not yet confirmed obtained.
4. **NAaaS contract C2 (document durability)** — not yet confirmed obtained; "If not, CHIP must re-archive full text into its own bronze."
5. **Does NAaaS return a wire-story cluster id?** — "ask them"; unresolved, determines whether 03's cross-outlet clustering stage is needed at all.
6. **IDSR machine-readable feed**: "Will NIH provide CSV/API under MOU? ... fix a go/no-go accuracy threshold for the reconciliation checks before trusting parsed epi numbers in a policy brief." — no threshold set yet.
7. **Urdu geocoding accuracy**: "Needs a labelled eval set before news-derived spatial signals are trusted." — eval set not yet built.
8. **ReliefWeb `appname` approval** — pending.
9. **PDMA coverage scope**: "Build all four in Phase 1, or start with Punjab + Sindh..." — undecided.
10. **Kafka retention split**: 90-day vs indefinite compaction — undecided (framed as low-stakes).

### 7.3 Subsystem 03 (NLP) — Open Questions §8, "Still open" (8 items)
1. **LLM primacy revisit**: "If annotation stalls and gold stays thin, is an LLM-primary online path... acceptable? Needs a throughput + reproducibility spike on the real GPU."
2. **HeidelTime longevity**: "Keep the JVM sidecar, or go rules + LLM for both languages... Depends on the English TIMEX quality delta in our eval." — eval not done.
3. **Urdu gold ceiling**: "Can rotating MS students realistically produce 1,500–2,500 Urdu-inclusive gold docs in year 1 at κ ≥0.75?" — unknown.
4. **`causes_hypothesized` epistemics**: "Where does the CHKG draw the line between a reported causal claim and an asserted one, and does forecasting ever consume IMPLIED/CORRELATIONAL links, or only EXPLICIT? Joint decision with the CHKG (04) + forecasting (05) owners." — no owner decision recorded.
5. **Sub-district signal retention**: "do we retain the finer location for future re-aggregation, and does retaining it risk indirect re-identification (the proposal's own ethics concern)?"
6. **Code-mixed inference**: "One XLM-R pass per doc, or split UR/EN segments? ... measure whether it costs Urdu F1."
7. **⭐ Relevance-gate recall (§0.1)**: "What is its false-negative rate? ... Requires: a labelled recall eval, a ~1% sample of NAaaS non-matches routed to the review queue, and a lexicon-expansion loop. **A silent filter is how you miss an outbreak.**" — eval not yet run.
8. **⭐ Does NAaaS coverage match CHIP's needs?**: "Is its district-level reporting deep enough for a 160-district panel, or is it metro-biased? A geographic coverage audit is a Phase-1 prerequisite." — audit not yet done.

### 7.4 Subsystem 05 (analytics/forecasting/alerting) — Open Questions §8, "Still open" (10 items)
1. **⚠️ Outbreak gold-standard definition, coupled to ADR-015**: "If IDSR turns out never to revise, 'revision-mature' does not exist and this definition is unbuildable — it must be redefined... **This choice drives every operational metric in §3.2, so it must be settled before the evaluation harness is frozen.**"
2. **Usable history per disease-district**: "How many series have enough weeks to forecast at all in v1? A data-audit gate decides the v1 scope." — not yet run; "the binding constraint on the whole project."
3. **Media signal reliability & reverse causation**: needs the lead-time experiment "on real data before media is trusted in production alerting"; plus two bias sources flagged unresolved from 02/03 (NAaaS metro bias; unresolved wire-copy inflation).
4. **⚠️ Media-surge denominator depends on NAaaS contract C1**: "If C1 is not obtained, `media_surge_z` is uninterpretable and the project's headline hypothesis cannot be tested honestly." — C1 not yet confirmed (cross-ref 02 gap #3).
5. **Climate baseline for anomalies**: "What climatological reference period and product define 'normal' per district, and how do we handle non-stationarity (warming trend)?" — undecided.
6. **DLNM cross-basis Python validation**: "`pydlnm`/`crossbasis` must be numerically validated against R `dlnm`... Who owns that regression test, and is rpy2/R in the production image acceptable to ops?" — not yet done/decided.
7. **False-alarm budget**: "must be **agreed with NIH/NDMA**, not chosen by us. Until set, alerting stays in shadow mode."
8. **Small-count/zero-inflation strata policy**: forecast vs aggregate-to-region vs surveillance-only — undecided.
9. **Structural-break (2022-flood-scale) handling**: explicit regime-shift modeling vs accept-degraded-skill — undecided.
10. **⭐ Mechanistic priors have no owner**: "Those intermediate nodes are disease biology and exist in no data source — they must be hand-curated and cited... this subsystem's headline deliverable is blocked on a workstream that currently has no owner."

### 7.5 Subsystem 07 (infrastructure) — Open Questions §10 (11 items)
1. **OQ-1**: actual hardware inventory PCN already owns — unknown, blocks procurement list.
2. **OQ-2**: NUCES server-room rack/generator/cooling allocation — unconfirmed.
3. **OQ-3**: will NUCES IT grant the 443 DNAT / UDP 51820 firewall rules, and lead time — unconfirmed ("File the request in month 1 regardless").
4. **OQ-4**: domain/DNS ownership (`chip.nuces.edu.pk` delegation vs independent domain, who holds the registrar account) — undecided.
5. **OQ-5**: data-sharing agreement constraints on dev/staging environments and off-site backup residency; **extended by ADR-012** to also govern which documents may be sent to the third-party cloud parser — "**Confirm with the DSAs before the first restricted feed lands**" — not yet confirmed.
6. **OQ-7**: GPU procurement reality — import duties/used-3090 market availability in Pakistan at purchase time — unconfirmed.
7. **OQ-8**: will NIH/NDMA/MoCC accept email-based OIDC, or require IP allowlists/mTLS/official domains? — unconfirmed, affects auth tiering.
8. **OQ-9**: does a second NUCES campus/building exist for the Tier-C replica box? — unconfirmed.
9. **OQ-10**: GitHub Actions minutes/education-plan quota sufficiency — unconfirmed.
10. **OQ-11**: Superset public exposure — "Deferred decision; requires its own ADR + security review."
11. Generator changeover circuit confirmation for the server room (mentioned inline in §1.5, tagged "Open question OQ-2" — duplicate/overlap with the OQ-2 above).

### 7.6 Layer 1 (data sources catalog) — quality issues explicitly marked as unresolved gaps
- **NIH-02/NIH-03**: Punjab entirely `NR` in all of 2023, and absent as a column entirely in 2021–2022 — "Document as known gap."
- **WHO-01/WHO-02**: WHO DEWS has *no district-level breakdown at all* — national aggregate only, cannot feed the canonical panel directly.
- **DHIS-02**: "DHIS2 era has NO district-level disease tables... 2024–2025 data is province aggregate only — cannot contribute to canonical grain."
- **DHIS-03/DHIS-04**: DHIS filenames don't encode year and have up to 4 duplicate files per week number with unclear year attribution — content-based disambiguation is the mitigation, not fully risk-free.
- **KPK-01**: KPK 2017 report is annual-only — "Cannot contribute to weekly canonical grain."
- **PHW-01/PHW-03**: Punjab Health Week is point-in-time campaign data with no epi-week mapping — explicitly not forced into the disease-cases schema, kept as a separate, still-unmodeled-in-detail `fact_screening_campaign` table (schema not fully specified anywhere in the read docs).
- Geographic coverage gaps stated outright: "AJ&K and GB have no district-level data in NIH (only AJK IDSRS has 3 weeks for AJ&K)"; "ICT/Islamabad has no district-level data anywhere"; "Sindh, Balochistan, KP have no district-level data outside of NIH IDSR."
- District name normalization: 30+ observed spelling/abbreviation variants per province documented as "the #1 integration risk," with the `location_alias` seed registry flagged as a prerequisite that must be built "before writing any connector" (L1-08) — not yet confirmed built.

### 7.7 Layer 2 (connectors) — Deferred/Open (§6.2–6.3)
- **L2-08**: "When `fetch()` becomes HTTP, how does the SDK rate-limiter work for local file reads?" — deferred, `http.py` is currently a stub.
- **L2-09**: whether `.txt` files should also be archived for completeness — deferred.
- **L2-10**: how to handle identity-derivation failures (currently: log WARN + skip; alternative of archiving under `UNKNOWN` for human triage not implemented).

### 7.8 Layer 3 (extractors) — Deferred (§7.2)
- **L3-07**: whether the future JSON API extractor (Open-Meteo weather) needs the same base class or a fundamentally different one (pagination/schema pattern) — undecided, not yet built (weather/PDF/CSV extractor types are all marked "🔜 Future" in §0.3's type table).
- **L3-08**: per-record vs batched Kafka produce — deferred pending throughput pressure.
- **L3-09**: whether to cross-validate identity's year/week against the document's own title text — "good for production, overkill for prototype," not implemented.

### 7.9 Cross-cutting / structural gaps called out by name across docs
- **No production HTTP fetch path exists yet** — the entire Layer 1–3 prototype operates on local pre-parsed Markdown files (`Data_sources_1/`), not live PDF/HTML/API ingestion; the production-mode connector `fetch()` implementations, rate limiting, and the full six-stage `parse`/`validate` connector contract from subsystem 02 are **not yet implemented for any live source** — the thin-connector prototype explicitly defers that entire path ("Fetch source: Local filesystem... Production (future): HTTP").
- **GPU procurement not yet executed** — ADR-014 fixes the target (2×24GB) but actual hardware acquisition is gated on OQ-1/OQ-7 (07).
- **NAaaS API does not yet exist in finalized form** — ADR-013's entire news pipeline is contingent on NAaaS agreeing to build contracts C1 and C2 "**now, while the API is being designed**" — i.e., at time of writing this is a request, not a confirmed API surface.
- **In-house local parser (alternative to hosted LlamaParse) is an open eval track, not built**: ADR-012 explicitly says "the cached agentic outputs become the ground-truth training/eval set for a local parser (Docling / Marker / MinerU / a local VLM)... If a local path reaches parity... we switch."
- **Mechanistic/biological-prior ontology for KG causal paths has no owner** (05 OQ-10, cross-referenced from 04 §0.2) — flagged as blocking the alerting subsystem's headline explainability deliverable.
- **Ownership matrix in 07 §9.2 is a template with blank rows** ("Primary (student) / Secondary (student) / Faculty sponsor" — all cells show `—`) — i.e., no actual staffing assignments exist yet in the document itself.
- **Runbooks RB-01 through RB-15 are specified by title only** — infrastructure doc §9.1 states "write these before prod go-live, not after," meaning none are confirmed written at time of writing; any runbook not yet executed by someone other than its author is to be marked `UNVERIFIED`.
