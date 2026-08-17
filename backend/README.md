# CHIP Serving Backend

FastAPI app implementing `dashboard/API-CONTRACT.md` over the gold parquet
panels (`pipeline/gold/*.parquet`), joined against the geo crosswalk and
ontology category map at startup. Replaces `dashboard/mock/`.

## Architecture

One process, DuckDB in-memory, built once at startup (`app/data/build.py`)
and queried per-request by thin FastAPI routers. Modular layout per
ADR-001 (one module per endpoint, `router.py` parses/shapes, `service.py`
holds the query logic), scoped down for this MVP — no auth/serving-schema
modules, since subsystem 06 §5 auth/RBAC is explicitly out of scope.

```
backend/app/
├── main.py              # app factory, CORS, startup hook, router mounts
├── config.py             # paths to pipeline/gold, geo/, ontology/
├── problems.py           # RFC-7807-ish error helper
├── data/build.py         # THE joins: district_raw->pcode, category_raw->
│                          # canonical category, disease x climate, plus
│                          # the NIH rank-censoring inference. Everything
│                          # else only ever SELECTs from tables built here.
└── modules/{meta,map,timeseries,district,top,national_timeseries,quality,health}/
    ├── router.py
    └── service.py
```

## Data model notes (read before changing anything in `data/build.py`)

- **`district_raw -> pcode`**: joined against `geo/district_crosswalk.csv`
  on `(raw_string, source, province_context)` — not `raw_string` alone,
  which fans out 1.9x because the same district name is reported by
  different provinces' bulletins with different `source`/`province`
  combinations. Rows whose crosswalk `match_method = 'unmatched'` (35
  distinct raw strings, several of which are not districts at all — e.g.
  `Typhoid`/`SARI` leaked into the district column by an upstream
  KP-table parsing issue) are **excluded** from `/api/map`,
  `/api/district`, `/api/top`, but counted in `/api/quality`.
- **`category_raw -> canonical_category`**: joined against
  `ontology/surveillance_category_map.csv` after whitespace/punctuation-
  insensitive normalization (strip everything but alphanumerics to a
  single space, lowercase) so spelling variants like `AD (Non- Cholera)` /
  `AD (non- cholera)` / `AD (Non-Cholera)` collapse to one canonical
  category instead of three. Even after normalization, most of the 553
  distinct `category_raw` values in the panel have no ontology entry at
  all (genuinely absent surface forms, e.g. `Gonorrhea`, `HIV/AIDS`,
  PITB-DSS's sex-disaggregated `X | Total No. of Males` columns) — see
  `/api/quality`'s `category_mapping` block for the exact count and the
  top-20 unmapped strings by row frequency. **Multiple raw labels mapping
  to the same canonical category for the same district-week are SUMMED**
  (not averaged, not first-wins) — this is a deliberate, documented
  choice, not an oversight.
- **Rank-censoring** (`docs/FINDING-rank-censoring.md`): NIH IDSR district
  tables publish only the top-N ("most frequently reported") categories
  per `(source_file, table_no)` — 79% of the 517 NIH district tables have
  exactly 10 categories. A `(district, epiweek, category)` cell with no
  explicit row, but covered by an NIH table that didn't rank that
  category, is `value_status: "rank_censored"` with `value: null` and an
  `upper_bound` (the smallest reported value in that table — the true
  value lies in `[0, upper_bound]`). This is **additive to the contract**:
  `reported`/`zero`/`not_reported` behave exactly as
  `dashboard/API-CONTRACT.md` specifies; `rank_censored` and `upper_bound`
  are new fields a contract-only client can ignore. `/api/district`'s
  `quality` object gains an additive `rank_censored` key alongside the
  three contractual ones. **We never `COALESCE` a missing row to 0
  anywhere in this service** — a missing cell is `not_reported` only if no
  NIH table covering that district-week exists at all; otherwise it's
  `rank_censored`.
- **Climate join**: `gold_climate_panel.parquet` is already keyed on
  `pcode` (no crosswalk needed), joined to disease facts on
  `(pcode, epiweek_id)`. Climate starts 2020-W53, disease starts
  2015-W03 — climate fields are `null` (never `0`) before 2020-W53.
- **Count vs. rate units** (`pipeline/gold/add_value_type.py`): the panel's
  `value` column silently mixes case counts with percentages/rates (e.g.
  "Malaria | SPR" slide-positivity-rate, 0–43.75, "Malaria HW1 (%)").
  We load `gold_disease_panel_typed.parquet` (adds a `value_type` column:
  `count`/`rate_pct`/`ratio`/`unknown`) and filter every aggregate to
  `value_type = 'count'` — 216 of 245,961 rows are `rate_pct` and are
  excluded from `/api/map`, `/api/timeseries`, `/api/district`, `/api/top`
  and `/api/national-timeseries` entirely for this MVP (not exposed as a
  separate metric with its own scale). Breakdown in `/api/quality`.
- **WHO DEWS + KPK-2017 recovery, deliberately not loaded**: a second
  panel (`gold_disease_panel_who_kpk_typed.parquet`, +11,832 rows) exists
  on disk but is **not** wired into any endpoint here. It covers epi_year
  2012–2014 and KPK-2017 only — zero overlap with the climate panel
  (2020-W53–2026-W31) and almost none with the main panel's own
  2015-W03–2026-W20 range — and is mostly province/aggregate grain (8,283
  province / 2,752 district / 797 aggregate). Loading it into the primary
  map/timeseries endpoints without a visible source split would let a
  consumer build a climate-health comparison over years climate data
  doesn't exist for. If a future pass wants it, put it behind an explicit
  `source` query parameter and surface each source's epiweek range in
  `/api/meta`, not merge it silently into the default series.

## Concurrency note

`app/data/build.py` builds the dataset once into a single in-memory DuckDB
database at startup, but **every request gets its own cursor**
(`get_conn()` = `_DB.cursor()`), never the shared build-time connection
(`get_db()`, startup-only). FastAPI runs sync `def` route handlers in a
thread pool, and a single `DuckDBPyConnection` object is not safe to
issue concurrent queries from multiple threads — sharing it directly
caused intermittent wrong-answer 400s under concurrent load (verified
with 50 parallel requests before/after the fix). Cursors share the
underlying tables read-only at request time, so this is free — no lock,
no serialization.

## Run

```bash
# from repo root, using the shared venv (has pandas/pyarrow already;
# this adds fastapi/uvicorn/duckdb)
source .venv/bin/activate
pip install -r backend/requirements.txt

cd backend
export PYTHONPATH=$(pwd)
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Verify:

```bash
curl localhost:8000/api/health      # row counts actually loaded
curl localhost:8000/api/quality     # the honest data-quality picture
```

If `pip install` conflicts with another agent's environment, use a
separate venv (`python3 -m venv .venv-api && source .venv-api/bin/activate`)
instead of `.venv`.

## Run the dashboard against it

```bash
cd dashboard
cp .env.example .env.local   # then set VITE_USE_MOCK=false, VITE_API_BASE=http://localhost:8000/api
npm install
npm run dev
```

Open http://localhost:5173 — the Vite dev server will call the FastAPI
backend directly (CORS is enabled for `http://localhost:5173` in
`app/config.py`'s `CORS_ORIGINS`).

## Endpoints

All of `dashboard/API-CONTRACT.md`'s core five, plus the supplementary
`/api/national-timeseries`, plus two additions:

- `GET /api/health` — row counts actually loaded (`app/data/build.py`'s
  build stats), so a misconfigured deploy (wrong `CHIP_REPO_ROOT`, stale
  parquet) is obvious immediately rather than surfacing as empty charts.
- `GET /api/quality` — rows total, by `value_status`, unmatched-district
  detail, unmapped-category detail, per-source epiweek coverage, climate-
  join coverage rate, and the rank-censoring breakdown. Not part of
  `API-CONTRACT.md`; additive, for the data-quality story this platform
  exists to tell honestly.
