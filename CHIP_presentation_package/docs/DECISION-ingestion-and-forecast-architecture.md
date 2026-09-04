# Decision: Ingestion/orchestration rebuild + Forecast model architecture

**Date:** 2026-09-03 · **Status:** decided in discussion, not yet implemented · **Owner intent:** hand this to a fresh implementation agent

---

## 0. How to use this document

This file is a complete record of an architecture discussion between the project owner and an
orchestrating session. It exists so a **new agent with zero conversation context** can implement
the decisions below correctly. Read `docs/HANDOFF.md` first for overall project state, then this
file for the two workstreams described here. Where this document references a file, endpoint, or
row count, it has been verified against the actual repo as of 2026-09-03 — treat it as ground
truth, but re-verify anything load-bearing before building on it (files change).

**Two parallel workstreams, decided together, implemented independently:**

1. **Ingestion & orchestration rebuild** (§1) — Kafka + Dagster + scoped Spark, replacing today's
   manual batch scripts, sized for future live multi-source ingestion (hospitals, live NIH feeds)
   and instrumented for a benchmarking deliverable.
2. **Forecast model architecture** (§2) — a censoring-aware, dual-lag-corrected disease-risk model,
   trained/validated on deliberately-distorted synthetic data first, retrained from scratch on real
   data, refreshed weekly, orchestrated as part of the same Dagster graph as (1).

They share one scheduler (Dagster) but are otherwise independent workstreams and can be built in
either order or in parallel by different agents.

---

## 1. Ingestion & orchestration rebuild

### 1.1 Why (do not skip — this reverses an earlier recommendation in this same conversation)

The current pipeline (`pipeline/bronze/`, `pipeline/silver/`, `pipeline/gold/`) is a set of
manually-run Python scripts feeding DuckDB via parquet files. This is adequate for today's measured
data volume (`docs/architecture_v1/architecture/adr/002-kafka-spark-scope.md` measured real
ingestion at **~200–1,500 messages/day total** — NIH IDSR is 1 document/week, PMD weather ~160
records/day). An earlier pass of this discussion argued the full Kafka/Spark/Dagster stack from
`docs/architecture_v1/architecture/subsystems/07-infrastructure-operations.md` was premature
given that measured volume.

**That recommendation was overridden by the project owner for two concrete reasons, and the
override is correct — do not re-litigate it:**

1. **A benchmarking deliverable is required.** The assessment needs demonstrated ingestion
   throughput/latency/scalability numbers, not just "DuckDB is fast at batch queries." You cannot
   benchmark infrastructure that doesn't exist.
2. **Live multi-source ingestion is a near-term real requirement, not speculative.** Hospital data
   connections are under active discussion, and live/expanded NIH feeds are anticipated. The
   ingestion layer must onboard new live sources with zero architectural rework.

**Verified feasibility (checked 2026-09-03):** Docker is not currently installed on this machine
but the user has `sudo` access — installable in minutes, not a blocker. Hardware: 12 cores, 31GB
RAM, 18GB available — comfortably sufficient for a single-broker Kafka + Dagster + local-mode Spark
setup. **Disk is the one real constraint: 41GB free of 937GB (96% full).** Kafka topic retention
and Dagster run-history must be bounded/pruned deliberately — do not run with unbounded defaults.

### 1.2 What to build

Adopt the design `ADR-002` already scoped (not the naive "Kafka everywhere as a cluster" strawman
it explicitly rejects) — this is a *single-machine, cheap* setup, not a distributed system:

- **Single-broker Kafka, KRaft mode (no Zookeeper), via Docker Compose.** ~4GB RAM / 2vCPU per
  ADR-002's own sizing. Every source (NIH, PMD/weather via Open-Meteo, future hospital feeds, any
  future live NIH feed) gets its own topic, schema-registry-governed.
- **Dagster as the single orchestrator** for both ingestion *and* the weekly forecast retrain (§2.6)
  — one scheduler, one place to answer "did this run happen." Low-frequency/future-live sources are
  consumed as **bounded batch drains** (last-committed-offset → current high-water-mark → process →
  upsert → commit offset → exit), never as long-running consumers — see ADR-002 §A3 for the exact
  rationale (a long-running consumer for weekly-cadence data is a liability: idles 99.99% of the
  time, can die silently, and makes Dagster's asset graph a lie about what actually ran).
- **Spark, local mode only, scoped to exactly two jobs** per ADR-002: (a) news NLP enrichment, (b)
  historical backfills/reprocessing when parsers/models improve. Not a cluster. Not used for the
  core disease/climate ingestion path.
- **A lightweight ingestion ledger/watermark**, even for today's still-manual sources: a table
  (`source_id`, `last_ingested_at`, `last_record_id` or equivalent cursor) that every adapter reads
  and updates. This is what makes onboarding a future live hospital feed a zero-rework addition —
  the new adapter just writes to the same ledger using the same batch-drain discipline as everything
  else. Suggested location: a new `pipeline/ingest_state/` module (does not yet exist) rather than
  overloading `pipeline/bronze/`.
- **Do not build**: a Kafka cluster (multi-broker), Spark Structured Streaming for the core
  disease/climate path (only news gets a genuine streaming job, per ADR-002 §A3's stated exception),
  real-time/streaming *model* serving (see §2.1 — serving stays weekly batch regardless of ingestion
  cadence), or TimescaleDB/Postgres migration (out of scope for this decision — DuckDB stays the
  analytical engine; see §1.4 for the one specific gap that would ever require revisiting this).

### 1.3 Benchmarking deliverable — what to instrument from day one

Build these as first-class, reproducible measurements, not an afterthought:

- **Sustained throughput** (messages/sec) and **p50/p99 ingestion-to-queryable latency**, per source
  topic.
- **Scalability curve**: partition count vs. throughput, explicitly showing headroom above the
  ADR-002-measured real volume (~1,500 msgs/day) — frame this as "here is the ceiling, here is how
  far below it we run today."
- **Failure/replay recovery time**: kill a consumer mid-drain, demonstrate Dagster resumes from the
  correct offset with no data loss or duplication.
- **A synthetic load generator** simulating N concurrent hospital-like sources pushing data, so the
  benchmark is real and reproducible *before* an actual hospital connection exists. This should be
  buildable as a standalone script producing to the Kafka topics at a configurable rate.

### 1.4 The one specific technical gap to keep in mind (not to fix now)

DuckDB is single-writer. If/when multiple live sources genuinely push **concurrently** at the same
instant, that specific gap needs a minimal fix — an append-only per-source drop zone (files or a
queue table) that a single periodic consolidation job merges into DuckDB — **not** a full
Postgres/TimescaleDB migration. Do not build this preemptively; it's a half-day fix to reach for
only once concurrent-write contention is an observed, not hypothetical, problem.

### 1.5 Explicitly deferred / open questions for whoever implements this

- Exact schema-registry format/tool choice (Avro + Confluent Schema Registry is the conventional
  pairing with Kafka; not yet decided here).
- Whether hospital data arrives at facility-level/daily grain or aggregates cleanly to the existing
  district×epiweek grain — unknown until the actual integration is scoped. Do not assume; this
  affects whether new sources need a grain extension to the gold panel schema (see §2.7).
- Where exactly Dagster assets should live in the repo relative to existing `pipeline/{bronze,
  silver,gold}/` scripts (convert in place vs. new `pipeline/dagster/` wrapping the existing scripts
  as asset bodies) — not decided; use judgment based on minimizing churn to scripts that already
  work.

---

## 2. Forecast model architecture

### 2.1 Design philosophy — inherited, not invented here

`docs/architecture_v1/architecture/subsystems/05-analytics-forecasting-alerting.md` already
specifies a binding, detailed modeling philosophy for this project: a **credibility ladder** (ship
the simplest defensible model, climb only when a rung beats the one below it on a pre-registered
metric), baselines as permanent first-class citizens, probabilistic/count-native outputs, and —
critically — **weekly batch scoring with explicitly no real-time serving**, because disease
transmission is a weekly-grain biological process and there is no decision-value in scoring faster.
**This principle still holds even though ingestion (§1) may become live/streaming** — live hospital
data's value is *completeness* (fixing rank-censoring at the source), not *forecast latency*. Do not
conflate "ingestion is now live" with "the model must serve in real time." It must not.

Read subsystem 05 in full before implementing §2 — this document only records what changed or was
made concrete in this discussion; it does not repeat subsystem 05's full content (feature list,
evaluation protocol, alert taxonomy, etc.), which still applies.

### 2.2 The dual-lag bug this model must fix

`docs/GROUNDING-AUDIT.md` §5 ("The lag structure contradicts the published literature") found the
existing `gold_climate_panel.parquet`'s `lag_1w…lag_4w` columns are **both too short and inverted**
relative to the literature:

| Driver | Mechanism | Literature lag | Current pipeline |
|---|---|---|---|
| Rainfall | container filling → larval development → adult emergence → transmission | **8–15 weeks** (long, slow) | capped at 4 weeks |
| Temperature | vector development rate/biting speed + viral extrinsic incubation | **0–3 weeks** (short, fast) | peaks at 4 weeks (slower than rain — backwards) |

**The forecast model must use two separate cross-basis terms with disease-specific windows**, per
subsystem 05 §2.2's table (reproduced here for convenience):

| Disease | Climate lag window | Rationale |
|---|---|---|
| Dengue | 0–12 weeks (both precip and temp, different shapes) | mosquito development + extrinsic (8–12d) + intrinsic (4–7d) incubation |
| Malaria | 0–12 weeks | similar vector-borne cascade |
| Cholera | 0–4 weeks | short incubation, flood-driven |
| Diarrhoeal (other) | 0–4 weeks | short incubation |
| ARI | 0–3 weeks | short latency, direct temperature exposure |

Do not share one lag window between precip and temp. This is not a style preference — it's the
literal bug GROUNDING-AUDIT.md identified as the most serious finding in that audit.

### 2.3 Model structure — censoring-aware from day one (not deferred)

Per-disease model:

```
observed_count_{d,t} ~ NegativeBinomial(mu_{d,t}, alpha)      -- when actually reported
P(true_count_{d,t} <= upper_bound_{d,t})  under the same NB    -- when rank-censored (§2.4 below)

log(mu_{d,t}) = log(pop_d)
              + f_precip(precip_{d, t-0..L_precip})   -- separate cross-basis, long/slow window
              + f_temp(temp_{d, t-0..L_temp})         -- separate cross-basis, short/fast window
              + seasonal(week_of_year)                -- cyclic harmonics or natural cubic spline
              + district_effect_d
```

**The likelihood is a mixture**: ordinary NB probability mass for rows with an actual observed
value; the NB **survival function** `P(X ≤ upper_bound)` for rows known only to be rank-censored
below some cap. This is the standard interval-censored/Tobit-style construction (same family as
Stata's `intreg` / R's `icenReg`, applied to a count distribution rather than Gaussian) — not
exotic, but not a one-line library call either. Implement via a custom likelihood
(`statsmodels.base.model.GenericLikelihoodModel` or direct `scipy.optimize` MLE). Verify whether
`pydlnm`/`crossbasis` (named in subsystem 05 §1.2 as the DLNM cross-basis tooling) can supply the
cross-basis matrices even though this needs a custom likelihood layered on top — check availability
in `.venv` before assuming.

**Decision: build the censoring-aware likelihood from the start, not as a deferred "phase 2" swap.**
The rationale is §2.5 below — synthetic data is the only place this can actually be *validated*
against a known ground truth, so the validation and the initial build happen together.

### 2.4 Reproducing the real censoring mechanism (needed for §2.5's validation)

The real censoring process (`docs/FINDING-rank-censoring.md`): NIH district tables publish only the
**top-10 categories by value per table**; everything else is absent, with the true value known only
to lie in `[0, min(reported values in that table that week)]`. To validate the model against this
honestly, the synthetic-data distortion step (§2.5) must replicate this exact mechanism — not a
generic "randomly hide some values" simulation:

1. Group synthetic ground-truth rows the same way real NIH tables are grouped (by district×epiweek,
   or however `source_file`/`table_no` groupings are structured in the real panel — check
   `pipeline/gold/extract_gold_panel.py`'s table-grouping logic for the exact real mechanism to
   mirror).
2. Within each group, keep the top-10 categories by true value as `reported`; for the rest, discard
   the true value and record `upper_bound = min(top-10 values in that group)`, `value_status =
   rank_censored` — mirroring the real `rank_censored_cells` table's semantics in
   `backend/app/data/build.py` (~line 536).
3. **Retain the discarded true value separately, out-of-band, as the answer key** — this is what
   makes the ground-truth recovery experiment in §2.5 possible. Do not let the true value leak into
   any file the model training code reads.

### 2.5 Synthetic data's role: R&D/validation sandbox, not the final training set

**Two categories of "real data issues" — only one belongs in the model's training distribution:**

- **Belongs**: rank-censoring (§2.4) and the NR tri-state (mark some fraction of cells
  `not_reported` at roughly the real observed rate — HANDOFF.md reports **16,950/247,547 ≈ 6.8%**
  of real rows are `not_reported`; match this rate, or deliberately exceed it as a stress test —
  either is defensible, just be explicit about which). These are properties of how surveillance data
  is *generated*, and the model's likelihood must represent them regardless of source.
- **Does NOT belong**: extraction bugs (transposed tables, cross-province name collisions,
  orientation errors — `docs/HANDOFF.md` §4 items 0–3). These are being fixed upstream in the
  parser/crosswalk. Do not inject them into training data; doing so would train the model to fit
  pipeline bugs rather than epidemiology.

**Sequence:**

1. Start from the existing clean synthetic ground truth:
   `pipeline/gold_synthetic/gold_disease_panel_synthetic_typed.parquet` (5,145,664 rows, full grid,
   164 districts × 592 epiweeks × 53 in-scope categories, all `value_status='reported'` — see
   `pipeline/gold_synthetic/README.md` for exact generation parameters/seed) and
   `gold_climate_panel_synthetic.parquet`.
2. Build a **new distortion script** (does not exist yet — suggested location
   `pipeline/gold_synthetic/distort_synthetic_gold.py`) that applies §2.4's rank-censoring mechanism
   and NR injection on top of this ground truth, writing a new file (e.g.
   `gold_disease_panel_synthetic_distorted.parquet`) **plus** a separate answer-key file (e.g.
   `synthetic_censoring_ground_truth.parquet`) holding the true values that were hidden — kept
   fully separate from anything the training pipeline reads.
3. **Use the distorted panel to**: (a) select cross-basis hyperparameters (spline degrees of
   freedom, exact lag window widths per disease) using synthetic data's cheap unlimited volume —
   real data (~292 weeks of climate–disease overlap) is too thin to tune these safely; (b) run the
   **ground-truth recovery validation**: fit the censoring-aware model on the distorted view only,
   compare its corrected estimates against the withheld answer key. Report this as a real metric
   (e.g., correlation or RMSE between corrected estimate and true value, specifically for the
   *censored* cells) — this is the scientific deliverable from the synthetic phase, not just "the
   pipeline ran without crashing."
4. **Full retrain from scratch on real data** once available, using the architecture/hyperparameters
   validated in step 3 — not fine-tuning, not transfer learning, a fresh fit on real (thin, actually
   censored) data. This is deliberate: it avoids ending up with a model more complex than real data
   volume can honestly support, which would create an awkward mismatch between a polished demo and
   a materially simpler "real" model.

### 2.6 Weekly retraining mechanism ("a series of models")

Not literally many models running simultaneously forever — a **credibility ladder**, each rung
periodically refit, evaluated against baselines, with only the best-performing promoted rung
actually served. Runs as a Dagster asset (§1.2) alongside ingestion, one scheduler for both:

```
gold panel refreshes (weekly, from §1's ingestion)
  → recompute per-category data-sufficiency gate
      (reuse/extend the EXISTING endpoint: GET /api/pipeline/censoring-by-category,
       backend/app/modules/pipeline/service.py — this already computes rank-censoring rate
       per category; a category crossing below some threshold rate + minimum history length
       becomes eligible for a real L2 fit this week)
  → refit L1 (seasonal-naive) for every district-category — always, cheap, never skipped
  → refit L2 (censored NB-GLM + dual-lag cross-basis, §2.3) for every category clearing the gate
      — FULL refit on an expanding window, not incremental/online update (an NB-GLM refit is
      seconds of compute even at real volume; there is no efficiency argument for incremental
      updates, and full refit avoids concept-drift/silent-corruption failure modes)
  → evaluate each refit against last week's L1/L2 on held-out recent weeks (rolling-origin
      backtest, matching subsystem 05 §3's evaluation protocol)
  → version + store the artifact: model file + a small JSON model card (fit timestamp, data
      vintage, feature config, per-category coverage/censoring stats at fit time, metrics vs.
      baseline) — needed for auditability regardless of whether full MLflow (subsystem 05 §3.6)
      is ever stood up
  → promote only if it does not regress against the standing baseline; otherwise keep serving
      last week's promoted version and flag the regression (do not silently serve a worse model)
```

**The sufficiency gate is recomputed every week, not fixed once** — as real data (especially future
hospital data) accumulates, a category that couldn't support a real L2 model today may cross the
threshold later, and the system must notice this automatically.

**L4 (pooled gradient-boosted model across diseases/districts)** stays a later, optional rung —
subsystem 05's own promotion rule applies: only build/promote it once there's a real reason to
believe pooled data volume (post hospital-integration) gives it a genuine edge over L2, and only if
it actually beats L2 on held-out skill. Do not build L4 preemptively.

### 2.7 Serving both dashboard functionalities off the same artifacts

No separate model families needed:

- **Functionality 1** (today's weather → which diseases are at risk): evaluate every currently-
  promoted per-disease model at today's actual climate reading, rank by relative risk.
- **Functionality 2** (pick disease X → likelihood/timeframe/area): project that one disease's
  currently-promoted model forward across the horizon (1–8 weeks) and across districts, return which
  districts/weeks cross a risk threshold.

Both read off "whichever model is currently promoted for category X" — the UI never needs to know
whether it's looking at week 3's or week 12's fitted artifact, only that it's the current one.

### 2.8 Source-agnosticism (carried over from the toggle/multi-source discussion)

The model layer must only ever consume the canonical `district × epiweek × category` feature shape
(already how the real/synthetic mode toggle and the multi-source disease panel work today — `source`
is a filter on `fact_dws`/`climate_dim`, never something the model branches on). If/when a live
hospital feed lands (§1), it enters as one more `source` value feeding the same fact tables; the
model does not change unless hospital data turns out to be at a finer grain than district-week (open
question, §1.5) — that would require a grain extension, which is out of scope for this decision and
should be revisited empirically once the actual hospital data shape is known, not assumed now.

### 2.9 Explicitly out of scope for this decision

- Real-time/streaming model serving (§2.1 — stays weekly batch, permanently, regardless of §1).
- Online/incremental learning (§2.6 — full refit only).
- L5 deep/global models (subsystem 05 rung, gated behind L2/L4 beating baselines first — not
  relevant until real data volume, post hospital-integration, actually justifies attempting it).
- Alerting/alert state machine (subsystem 05 §5) — this decision covers the forecast/risk-scoring
  models only, not the human-review alert workflow layered on top in the full architecture doc.

---

## 3. Cross-references

- `docs/HANDOFF.md` — overall project state; read first.
- `docs/architecture_v1/architecture/subsystems/05-analytics-forecasting-alerting.md` — binding
  modeling philosophy, full feature list, evaluation protocol; this decision only records what's
  new/concrete on top of it.
- `docs/architecture_v1/architecture/adr/002-kafka-spark-scope.md` — the ingestion scoping this
  decision adopts, including the honest throughput numbers.
- `docs/GROUNDING-AUDIT.md` §5 — the dual-lag finding.
- `docs/FINDING-rank-censoring.md` — the censoring mechanism §2.4 must replicate.
- `pipeline/gold_synthetic/README.md` — exact synthetic generation parameters to distort on top of.
- `backend/app/modules/pipeline/service.py` — existing censoring-by-category endpoint, reused as
  the data-sufficiency gate in §2.6.
