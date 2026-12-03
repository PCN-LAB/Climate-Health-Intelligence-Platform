# CHIP: Features, built and planned

**CHIP (Climate–Health Intelligence Platform)** puts Pakistan's disease surveillance and climate data on the same
keys (district × epi-week). It builds a knowledge graph over both and adds a dashboard, forecasts and a review
workflow on top.

There are two versions:
- **CHIP_full** is the full research platform. It is the authoritative one.
- **CHIP_pitch** is a clean, light-mode demo for doctors and investors. It adds a global dengue knowledge graph.

Status as of 2026-12-03.

---

## 1. Built

### Data pipeline
- **Bulletin extraction.** Weekly health bulletins (NIH-IDSR, PITB-DSS, DHIS-2, AJK, Punjab Health Week,
  WHO-DEWS/KPK) become one disease panel of about 247k rows, covering 2015 to 2026.
- **Correct missing-data states.** A cell is *reported*, *reported zero*, *not reported* or *rank-censored*
  (NIH tables list only each week's top 10). A missing value is never treated as zero.
- **Data cleanup.**
  - Transposed tables are detected and fixed automatically.
  - Cumulative year-to-date tables are flagged, so they don't show up as fake spikes.
  - Units are typed (count vs. rate), so percentages are never added to case counts.
- **Climate panel.** Weekly ERA5 data (Open-Meteo) for 160 districts from 2021 onward: rain, temperature,
  humidity, heat-stress days and lagged features.
- **Mosquito (entomology) panel.** Larval and container surveys from Punjab (PITB). This observes the middle of the
  rain → standing water → mosquito → dengue chain.
- **Place matching.** A 164-district gazetteer with P-codes, a 610-row name crosswalk (99.7% match rate) and
  post-2022 districts. Names are never fuzzy-matched across provinces.

### Ontology and knowledge graph
- **CHIP ontology v2.** Built on SOSA/SSN, SKOS and DOID. 596 bulletin disease labels map to 195 canonical
  diseases, covering 99% of rows.
- **Knowledge graph.** RDF, about 6M triples, queried with SPARQL through Oxigraph. It holds disease, climate and
  mosquito observations, reporting gaps and censoring. A Neo4j export is available.
- **Causal-chain view.** The rain → water → mosquito → dengue pathway, with lag evidence (a two-peak lag pattern)
  and the source behind each link.

### Dashboard (React, Carbon, MapLibre)
- **Map.** District choropleth with a week slider.
  - Colour by raw cases, rate per 100k or share of the week's cases, on log or quantile scales.
  - Data-source selector (NIH, PITB, DHIS, All). The timeline is clamped to the selected source, with a gap
    marker for 2018 to 2021.
  - Hatching distinguishes not-reported districts from censored ones.
- **District page.** Weekly series for one district with climate alongside.
- **Trends.** National series and climate-threshold analysis.
- **Knowledge graph explorer.** Search, node details, paths between nodes, the schema view and the causal pathway.
- **NLP / Document Inspector.** Each bulletin table is shown as the parser saw it. Every cell shows what it
  resolved to (district → P-code, label → disease), flagging conflicts.
- **Curation with four-eyes approval.** A reviewer proposes a fix for an unresolved cell and a second person
  approves it. The database then rebuilds live (about 2 s) from an append-only ledger.
- **Pipeline / quality page.** Shows censoring by category and coverage gaps openly instead of hiding them.
- **Forecast page.** Seasonal-naive baseline plus a censoring-aware negative-binomial GLM with dual-lag climate.
  Includes a district risk scan and a validation view. *These models are currently fit on synthetic data only;
  see §2.*

### CHIP_pitch (demo version)
- **Six pages:** Landing, Map (world, plus Pakistan districts), Trends, Forecast, Knowledge Graph, Document
  Inspector.
- **Global dengue knowledge graph.** 3,842 literature claims plus OpenDengue case data. Every number traces back
  to its paper, page or dataset row.
- **Plain language first.** Labels read like "Yellow fever mosquito (Aedes aegypti)". Each term credits its
  original ontology.
- **Real-data monthly forecast** (1 to 3 months ahead) with an 80% range and a Low/Medium/High outbreak flag.
  It shows only where it beats simple baselines and says so honestly elsewhere.
- **Pakistan surveillance view** on top of the CHIP panel, using the same missing-data rules.
- **Precomputed caches** so there are no cold starts in front of guests. One port, shareable through ngrok.

---

## 2. Planned / proposed

### Near-term
- **Curation fixes in the pipeline.** Approved fixes appear in the dashboard today, but the knowledge-graph build
  and analyses still read the base files.
- **Forecast on real data.** Validate the censoring-aware model on distorted synthetic data, then retrain from
  scratch on real data with a weekly refresh, as a series of versioned models.
- **Censoring-aware analytics everywhere** (interval/Tobit methods). Today's climate–disease correlations are lower
  bounds.
- **Polygons for the 4 new districts** (Hub, Surab, South Waziristan Upper/Lower). They have data but no map
  shape yet.
- **Extend climate back before 2021**, so the 2015–2018 PITB data can be joined with weather.
- **Formal superseding records (ADRs)** for decisions already taken: Carbon UI, Open-Meteo, RDF/Oxigraph,
  MapLibre, news corpus.
- **More diseases in the pitch** (malaria, chikungunya, Zika, cholera). They are currently listed as "coming soon".

### Platform (architecture decided, not yet built)
- **Ingestion rebuild:** Kafka + Dagster + scoped Spark, an immutable raw archive (MinIO) and replayable
  re-parsing. Instrumented for a **benchmarking deliverable** (throughput and latency).
- **Pluggable connectors**, so new sources (NDMA/PDMA situation reports, PMD weather under an MOU, NIH live feeds)
  need no redesign.
- **News layer:** hazard events (floods, monsoon, dengue mentions) from the news corpus or the NAaaS API. A
  rules-based pass first, LLM extraction later.
- **Urdu/English NLP:** fine-tuned NER and relation extraction, plus media-signal features in the panel.
- **Model ladder:** GLM/DLNM baseline → Prophet → LSTM, each reported only if it honestly beats the one before.
  Anomaly detection, with MLflow model registry.
- **Alerts:** explainable, evidence-backed alerts with a human-in-the-loop triage workflow for NIH, NDMA and MoCC.
- **Graph-RAG:** "why" questions answered over the knowledge graph with cited summaries.
- **Production stack:** Postgres + pgvector, Neo4j as the production graph, versioned boundaries
  (SCD-2 gazetteer), as-of (vintage) joins to prevent leakage.

### Horizon (parked until key questions are answered)
- **Live hospital feed:** about 200 Punjab DHQ/THQ hospitals reporting daily. This would turn CHIP into
  near-real-time surveillance. It depends on two open questions:
  1. Is there one HMIS endpoint, or 200 separate facility systems?
  2. Aggregate counts or patient-level data? Patient-level data needs new ethics approval.
- **Finer geography** (tehsil level) and other countries, through gazetteer versioning.
- **Institutional rollout:** MOUs for NIH, PMD and NDMA feeds, runbooks and stakeholder training.
- **Public namespace:** the `chip.pcn.nu.edu.pk` IRI needs a DNS record before the ontology can be published.
