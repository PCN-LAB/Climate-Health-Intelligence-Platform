# Desktop Survey — What's Outside `CHIP_full`

**Date:** 2026-08-17 · **Scope:** every top-level folder/file on `/home/usaid/Desktop` other than `CHIP_full` itself · **Method:** read-only (`find`, `du`, `head`/`pdftotext`/`pdfinfo`, Python stdlib for JSON/zip/geojson inspection). Nothing was moved, copied, unzipped-to-disk, or modified. No `chip_db.sqlite`/Postgres queries were run — dumps were inspected as text.

**Baseline for duplicate-detection** — `CHIP_full/Data_sources_1` (61M, 1,108 files, all pre-extracted `MD`+`TXT`, no raw PDFs, no code, no DB, no climate/GIS data):

| Source | Files | Layout |
|---|---|---|
| AJK | 6 | `AJK/out/{MD,TXT}` |
| DHIS | 222 | `DHIS/{MD,TXT}` (111 each) |
| KPK Report 2017 | 2 | 1 report, MD+TXT |
| NIH | 348 | `NIH/{MD,TXT}` (174 each) |
| PITB-DSS | 338 | `PITB-DSS/{2015,2016,2017,2018}/{MD,TXT}` (169 reports ×2) |
| Punjab Health Week 2 | 4 | 2 reports, MD+TXT |
| WHO | 188 | `WHO/{MD,TXT}` (94 each) |

`CHIP_full/docs/` also already contains an `architecture_v1/` plan (15 ADRs, subsystem specs) and two same-day companion docs (`DIGEST-subsystems.md`, `ORCHESTRATOR-FINDINGS.md`) that were consulted for context — several findings below (NAaaS, GIS boundaries) cross-reference specific ADRs.

---

## Headline findings

1. **The climate half of the platform exists on disk and is untouched.** `weather/` (2.1G, 23 files) holds one week of global ECMWF operational-analysis GRIB1 data. It is real, usable, and currently sitting completely outside `CHIP_full`.
2. **GIS boundary data exists too — inside a prototype, not `CHIP_full`.** `DashBoard/data/geo/*.geojson` has Pakistan province (7) and district (126) polygons.
3. **`CHIP_full` has data but no code.** Every ETL/parsing/ingest script, every working frontend, and the only populated database all live in scattered sibling folders (`CHIP_Clean`, `CHIP (2)`/`(3)`, `DashBoard`) — none of that pipeline code is in `CHIP_full`.
4. **The `*_Scrap`, raw-PDF, and `-2026070...` folders are the *source* of `Data_sources_1`, not new data.** File-count arithmetic (raw PDFs → MD+TXT) matches `Data_sources_1` almost exactly for every source. Their only incremental value is provenance (original PDFs) and the reusable `LlamaParsing.py` scraper.
5. **NAaaS is not a random personal project** — `CHIP_full/docs/.../adr/013-news-via-naaas.md` names it explicitly as the required news-ingestion backbone ("CHIP is *extending the validated NAaaS backbone*"). It's 39G and largely unrelated-looking on the surface, but it's architecturally load-bearing.
6. **`chip_db_dump.sql`** is a Postgres dump with **2,333 tables** — one table per extracted report-table from DHIS (1,215), NIH (816), and WHO (301). AJK, PITB-DSS, KPK, and Punjab are *not* in it — the DB pipeline was only ever run against three of the seven sources.
7. **`buddy`, `BaiduTester` are noise; `PCN` is an empty stub.** `PPHI_DATA` is genuinely new health data from an org not otherwise represented.

---

## A. Health-bulletin raw sources & scraper folders

All of these follow the same pattern: `bulletins/` (raw PDFs) + `LlamaParsing.py` (a LlamaCloud-SDK-based PDF→MD/TXT converter, identical script reused across folders) + a per-folder Python `venv/` (this is why they're so much larger than their content) + `out/{MD,TXT}` (the extraction CHIP_full already has).

`LlamaParsing.py` (read once, from `AJK/`, applies verbatim to `AJK`, `PITB-DSS/*`, `KPK Report 2017`, `Punjab Health Week 2`, `DHIS_Scrap`, `NIH_Scrap`, `WHO_Scrap`, `WHO Bulletin.../`, `PCN/`):

```python
"""Parse a document with the LlamaCloud SDK and write markdown + text to disk."""
import argparse, os, re, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from llama_cloud import LlamaCloud

DEFAULT_KEYS_FILE = "keys.txt"
DEFAULT_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt"}
RETRY_DELAY_SECONDS = 10
MAX_RETRY_DELAY_SECONDS = 120

# Matches "...bulletin-<week>-<ddmmyyyy>..." e.g.
# "weekly-epidemiological-bulletin-52-01012014" -> week=52, dd=01, mm=01, yyyy=2014
BULLETIN_NAME_RE = re.compile(r"bulletin-(\d{1,2})-(\d{2})(\d{2})(\d{4})")

def build_output_stem(input_path: Path) -> str:
    match = BULLETIN_NAME_RE.search(input_path.stem)
    if not match:
        return input_path.stem
    week, day, month, year = match.groups()
    return f"{week}-{day}{month}-{year}"

def load_keys(keys_file: str) -> list[str]:
    ...
```

Each folder also has a `keys.txt` / `keys.docx` with LlamaCloud API keys — **not reproduced here**; treat as a secret if any of these folders are ever pushed anywhere.

### AJK (`/home/usaid/Desktop/AJK`)
2,312 files (mostly venv), 38M. `bulletins/` = 3 raw PDFs (`IDSR-WEEKLY-BULLETIN-AJK_EPI-Week-{18,19,20}_2026.pdf`). `out/MD` and `out/TXT` = 3 files each — **byte-identical filenames** to `CHIP_full/Data_sources_1/AJK/out/`. **VERDICT: DUPLICATE** of what's in `CHIP_full` (data-wise); the only added value is the 3 source PDFs + the parser script for provenance/re-runnability.

### PITB-DSS (`/home/usaid/Desktop/PITB-DSS`)
9,719 files (4× venv), 449M. Four year-folders (`HRS - Bulletin 2015/2016/2017/2018`), each `bulletins/` + `out/{MD,TXT}`. Per-year raw PDF counts: 2015=38, 2016=52, 2017=53, 2018=26 → **169 total**, each with a matching MD file (169×2=338 in `out/`). This is **exactly** `CHIP_full/Data_sources_1/PITB-DSS`'s 338-file count. Filenames are inconsistent ("HRS Bulletin Week 4,2017.pdf" vs "DSS Bulletin Week-3-2016.pdf" vs "DSS-Bulletin-Week-53.pdf") — same source, renamed HRS↔DSS at some point historically. **VERDICT: DUPLICATE** of `CHIP_full` data; keep only for raw-PDF provenance.

### DHIS-20260707T114112Z-3-001 / DHIS_Scrap
- `DHIS-20260707T114112Z-3-001/DHIS/`: 112 raw PDFs, 225M — a flat Google-Drive-style export (`week_31(1).pdf`, `Annual_Report_2013.pdf`, etc.), no code, no extraction.
- `DHIS_Scrap/`: 2,638 files (venv-heavy), 272M — same 112 raw PDFs in `bulletins/`, plus `out/MD`=111 and `out/TXT`=111 (one PDF apparently failed extraction: 112 in, 111 out). 111 matches `CHIP_full/Data_sources_1/DHIS`'s 111-per-format count exactly.
- **VERDICT: DUPLICATE** (the `-20260707...` folder is the raw-PDF-only mirror; `DHIS_Scrap` is the working directory that produced `CHIP_full`'s DHIS content, including the ad-hoc outbreak reports `jhelum_leishmania.md` and `lahore_measles_outbreak.md` which are already in `CHIP_full`, confirmed by filename diff).

### NIH-20260707T092047Z-3-001 / NIH_Scrap
- `NIH-20260707T092047Z-3-001/NIH/`: 177 raw PDFs (some are duplicate-with-suffix, e.g. multiple naming conventions for the same week — `Weekly_Report_28_2023.pdf` vs `Weekly Report-16-2024.pdf`), 405M.
- `NIH_Scrap/`: 2,863 files, 559M. `bulletins/`=174 PDFs, `out/MD`=174, `out/TXT`=174 — **exact match** to `CHIP_full/Data_sources_1/NIH`'s 174-per-format count. Also has two extra debugging scripts not present elsewhere (`noway.py`, `huh.py`) and a `retry/` folder, suggesting extraction needed hand-holding for some files.
- **VERDICT: DUPLICATE.**

### WHO Bulletin-20260707T082018Z-3-001 (and "(2)") / WHO_Scrap
- `WHO Bulletin-20260707T082018Z-3-001/`: 97 files (96 raw PDFs named `weekly-epidemiological-bulletin-<week>-<ddmmyyyy>.pdf` + `LlamaParsing.py` + `keys.docx`), 64M.
- `WHO Bulletin-20260707T082018Z-3-001 (2)/`: 94 files, 64M, no code — pure PDF mirror, 3 fewer files than the first copy (looks like an incomplete second Drive export).
- `WHO_Scrap/`: 2,588 files, 107M. `bulletins/`=94, `out/MD`=95, `out/TXT`=95 (one MD/TXT pair with no obvious matching bulletin — likely a re-run artifact). 94-95 aligns with `CHIP_full/Data_sources_1/WHO`'s 94-per-format count.
- **VERDICT: DUPLICATE**, `(2)` is a stale/incomplete duplicate of the first WHO folder specifically.

### KPK Report 2017 (top-level) / Punjab Health Week 2 (top-level)
Both are scraper working-dirs (venv + `LlamaParsing.py` + `bulletins/` + `out/`), same pattern as above:
- `KPK Report 2017/`: 2,306 files, 203M. `bulletins/`=1 (`Annual Report 2017 Updated.pdf`), `out/MD`=1, `out/TXT`=1. Matches `CHIP_full`'s 2-file (1 MD+1 TXT) KPK entry exactly.
- `Punjab Health Week 2/`: 2,309 files, 42M. `bulletins/`=2 (`Week2VsWeek1.pdf`, `PunjabHealthReport.pdf`), `out/MD`=2, `out/TXT`=2. Matches `CHIP_full`'s 4-file Punjab entry exactly.
- **VERDICT: both DUPLICATE.**

### drive-download-20260708T070713Z-3-001
169 files, 305M — raw PDFs only, organized identically to `PITB-DSS/HRS - Bulletin {2015..2018}/bulletins/` (same 38+52+53+26=169 count, same filenames). This is simply another copy of the PITB-DSS raw-PDF source, downloaded separately (per Google Drive naming convention). **VERDICT: DUPLICATE** of the `PITB-DSS` raw PDFs.

### PCN-20260707T081951Z-3-001
3 files, 40K: `LlamaParsing.py`, `keys.docx`, a `__pycache__` — **no `bulletins/` folder, no `out/` folder, no data whatsoever.** This is scraper scaffolding for a source that was set up but never actually run (or whose output was discarded). "PCN" doesn't correspond to anything in `CHIP_full/Data_sources_1`; per the architecture docs, PCN = "PCN Research Group, NUCES/FAST Islamabad" (the project's own research group, from the architecture doc's byline) — so this looks like a placeholder for a source that was never identified/scraped, not an unresolved external acronym. **VERDICT: IRRELEVANT / empty stub** — nothing to migrate.

### OneDrive_1_7-8-2026(1) / OneDrive_1_7-8-2026.zip
`OneDrive_1_7-8-2026(1)/`: 10 files, 179M — `KPK Report 2017/Annual Report 2017 Updated.pdf` (1), `AJK/*.pdf` (3, matching AJK bulletins), `Punjab Health Week 2/` (`PunjabHealthReport.pdf` + 4 screenshots of what looks like a chat/tool session). All PDFs here are byte-pattern duplicates of ones already accounted for above. The sibling `OneDrive_1_7-8-2026.zip` (220 bytes) is an empty zip stub containing only two empty folder entries (`TXT/`, `MD/`) — an artifact of a failed/aborted export. **VERDICT: DUPLICATE** (PDFs) **+ IRRELEVANT** (empty zip, screenshots).

---

## B. Prior CHIP code/pipeline attempts

`CHIP_full` itself contains **zero code** — only `Data_sources_1/` (data) and `docs/` (architecture plans). All of the actual ETL and application code for CHIP lives in these sibling folders instead.

### CHIP (1) / CHIP (1).zip
The extracted folder `CHIP (1)/` is **empty (0 files)** — whatever was unzipped there was later deleted, leaving only the directory. The 62M sibling zip (`CHIP (1).zip`, 1,613 entries) still holds the full pipeline: `CHIP/ingest.py`, `CHIP/bronze/{dhis,nih,who}/md/`, `CHIP/bronze/metadata.db`. Its DHIS bronze set (`Analysis_2021.md`, `jhelum_leishmania.md`, `lahore_measles_outbreak.md`, month-named ad hoc reports, `week_N.md`) matches `CHIP_full/Data_sources_1/DHIS` filenames exactly — this is an **earlier snapshot of the same bronze data**, zipped and abandoned. **VERDICT: DUPLICATE data, earliest code snapshot** — keep only if you want pipeline-code archaeology.

### CHIP (2)
1,579 files, 204M. `CHIP/{ingest.py, parse_silver.py, bronze/{who,nih,dhis}, input/{WHO,DHIS,NIH}, bronze/metadata.db}`. Same ingest→bronze→silver Python pipeline shape as `DashBoard/CHIP_DB` (see below), covering only **WHO/DHIS/NIH** (no AJK, PITB-DSS, KPK, Punjab). No `chip_db_dump.sql` yet at this stage.

### CHIP (3)
1,581 files, 221M. Identical structure to CHIP (2), plus it now has `chip_db_dump.sql` / `.sql.gz` — one step later in the pipeline's evolution, still WHO/DHIS/NIH only.

### CHIP_Clean
2,586 files, 135M. **The most complete pipeline snapshot found.** `bronze/{dhis,nih,who,ajk,kpk2017reports,punjabhealthweek17,"hrs - bulletin 2015/16/17/18"}` — i.e. it ingests **all seven sources**, not just three. Also has `run_pipeline.sh`, a real ops script:

```bash
#!/bin/bash
set -e
echo "=== CHIP Data Cleaning Pipeline Setup ==="
# 1. Recreate the Python Virtual Environment
python3 -m venv venv
./venv/bin/pip install --upgrade pip
./venv/bin/pip install psycopg2-binary
# 2. Check and start PostgreSQL in Docker
...
CONTAINER_NAME="chip_postgres"
DB_NAME="chip_db"
DB_USER="admin"
DB_PASS="12345"
```
(Dev-only hardcoded Postgres credentials — fine for a local Docker container, don't reuse as-is anywhere shared.) **Tech stack: plain Python (no framework) + Docker Postgres**, no web framework, no ORM — scripts run bronze→silver transforms and load Postgres directly via `psycopg2`. **VERDICT: the closest thing to a working, complete backend ETL pipeline for all 7 sources that exists anywhere on this Desktop.** It is not in `CHIP_full`.

### DashBoard
2,677 files, 287M. **The only working frontend found in this survey.** Structure:
```
DashBoard/
  index.html, css/style.css
  js/{app.js, map.js, charts.js, dataManager.js}   ← Leaflet.js map + charts, vanilla JS, no framework/bundler
  server.py                                         ← Python stdlib http.server, no Flask/FastAPI
  data/idsr_data.json, data/geo/{pakistan_provinces,pakistan_districts}.geojson
  CHIP_DB/
    ingest.py, parse_silver.py, filter_nih.py
    chip_db.sqlite (20M), chip_db_dump.sql (16.6M, md5 6c80478d... — differs from top-level chip_db_dump.sql, md5 0df3466e...)
    bronze/{who,nih,dhis}, input/{WHO,DHIS,NIH}
  MD_With_Data/   ← ~200 files, same filenames as CHIP_full/Data_sources_1/NIH/MD (duplicate copy)
  scripts/{build_idsr_dataset.py, db_dataset_builder.py, convert_to_sqlite.py, test_sqlite_extraction.py}
```
`server.py` serves `/data/idsr_data.json?source=nih|dhis|who` by rebuilding from SQLite on demand (mtime-cached). `map.js` initializes a Leaflet map centered on Pakistan (`[30.3753, 69.3451]`, zoom 5–10) — this is a **real, runnable dashboard prototype** (`python3 server.py`, no npm/build step), just scoped to WHO/DHIS/NIH, no climate layer, no AJK/PITB/KPK/Punjab.

**Its `data/geo/*.geojson` is the only GIS boundary data found anywhere on the Desktop** (see §D). Sample from `pakistan_districts.geojson` (126 ADM2 features):
```json
{
  "type": "FeatureCollection",
  "features": [
    {
      "properties": {
        "shapeName": "Khuzdar", "shapeISO": "", "shapeID": "60131773B93066332735048",
        "shapeGroup": "PAK", "shapeType": "ADM2", "provinceName": "Balochistan"
      },
      "geometry": { "type": "Polygon", ... }
    }
  ]
}
```
The `shapeID` format (`...B93066332735048`) is a **geoBoundaries ID, not an OCHA COD-AB P-code** (CHIP's canonical spatial key per ADR-006/ADR-015, format `PK101`). Per `ORCHESTRATOR-FINDINGS.md` F-G, that's fine as a **geometry source** (ADR-006 explicitly permits GADM/geoBoundaries for geometry+alias, COD-AB stays canonical for the key) — but it needs a crosswalk to COD-AB p-codes before being wired into the canonical `dim_location`, not a straight import.

**VERDICT (DashBoard): NEW** relative to `CHIP_full` (which has no frontend, no DB, no GIS) — this is a working full-stack prototype that should inform, and could partly seed, whatever CHIP_full's real app becomes.

---

## C. Climate data — `weather/`

`/home/usaid/Desktop/weather/`: **23 files, 2.1G**, flat directory, no subfolders.

```
ec.oper.an.sfc.128_167_2t.regn1280sc.20250101.grb   ... 20250102 .. 20250107  (7 files)
ec.oper.an.sfc.128_168_2d.regn1280sc.20250101.grb   ... 20250102 .. 20250107  (7 files)
ec.oper.an.sfc.128_235_skt.regn1280sc.20250101.grb  ... 20250102 .. 20250107  (7 files)
summary_stats.json
webread   (a wget shell script)
```

**Format:** GRIB **edition 1** (confirmed via hex dump: byte offset 7 = `\x01`), not GRIB2, not NetCDF. Each file is exactly 104,858,032 bytes.

**Variables** (ECMWF GRIB parameter table 128 codes, decoded from filenames):
| Code | Variable | Files |
|---|---|---|
| `167` (`2t`) | 2-metre air temperature | 7 |
| `168` (`2d`) | 2-metre dewpoint temperature | 7 |
| `235` (`skt`) | Skin temperature | 7 |

No precipitation, wind, humidity, or pressure variables are present — only these three temperature-family fields.

**Grid / resolution:** `regn1280sc` = ECMWF's reduced Gaussian N1280 grid (**the operational HRES grid, ~9km resolution**), spectral-to-grid converted ("sc" = surface, converted). This is **global data, not clipped to Pakistan** — confirmed by `summary_stats.json`'s daily min/max (e.g. 2025-01-01 `2t`: min −61.5°C, max 44.1°C, mean 4.9°C — the −61°C minimum is consistent with Antarctic/Siberian winter, not anything in Pakistan).

**Date range:** exactly **7 days, 2025-01-01 through 2025-01-07** — a one-week test pull, not a climatology.

**Source / provenance:** `webread` is UCAR/NCAR's standard GDEX download script:
```sh
wget -N https://osdf-director.osg-htc.org/ncar/gdex/d113001/ec.oper.an.sfc/202501/ec.oper.an.sfc.128_167_2t.regn1280sc.20250101.grb
wget -N https://osdf-director.osg-htc.org/ncar/gdex/d113001/ec.oper.an.sfc/202501/ec.oper.an.sfc.128_168_2d.regn1280sc.20250101.grb
...
```
So this is **ECMWF operational analysis** (`ec.oper.an.sfc`) redistributed via NCAR's GDEX (dataset `d113001`), **not ERA5** — ERA5 is a different, coarser (~31km), longer-record reanalysis product. The architecture doc (`00-ARCHITECTURE-OVERVIEW.md`) names "Open-Meteo/ERA5" as the intended climate source, so **this sample doesn't match the planned pipeline's source** — it looks like a manual test download to see what ECMWF GRIB data looks like, using whatever GDEX dataset was easiest to grab, rather than the actual sourcing decision.

`summary_stats.json` (Python-computed, not from ECMWF) gives per-day global min/mean/max in both °C and K for each of the 3 variables, 7 days each (21 entries total) — e.g.:
```json
"2t": [
  {"date": "2025-01-01", "min_c": -61.49, "max_c": 44.06, "mean_c": 4.88,
   "min_k": 211.66, "max_k": 317.21, "mean_k": 278.03},
  ...
]
```
No GRIB-reading library (`pygrib`, `cfgrib`, `xarray`) is installed in this environment, so the raw grid arrays themselves weren't inspected beyond the header — only the derived JSON stats and file/variable/date metadata.

**VERDICT: NEW — the only climate data anywhere on this Desktop, and `CHIP_full` has none.** To integrate: (1) clip to Pakistan's bounding box (`~60–78°E, 23–38°N`) before ingest — currently it's wastefully global; (2) either re-pull the real target dataset (Open-Meteo/ERA5 per the architecture doc) or explicitly adopt `ec.oper.an.sfc`/GDEX as the actual source and update the ADR; (3) reproject/aggregate the N1280 grid to the district polygons in `DashBoard/data/geo/pakistan_districts.geojson` to get district-level climate covariates joinable to the disease panel on `epiweek_id`; (4) a GRIB-reading library (`cfgrib`+`xarray` or `pygrib`) will need to be installed wherever this gets processed — it isn't available in this environment.

---

## D. GIS / geospatial data — Desktop-wide search

```
find /home/usaid/Desktop -iname "*.shp" -o -iname "*.geojson" -o -iname "*.gpkg" \
  -o -iname "*.kml" -o -iname "*.shx" -o -iname "*.dbf"
```
Two hits, **both inside `DashBoard`** (already described in §B):
- `DashBoard/data/geo/pakistan_provinces.geojson` — 168K, 7 ADM1 features
- `DashBoard/data/geo/pakistan_districts.geojson` — 980K, 126 ADM2 features

**No shapefiles (`.shp`/`.shx`/`.dbf`), no `.gpkg`, no `.kml` exist anywhere on the Desktop.** These two GeoJSONs are the entirety of the platform's available geospatial boundary data. As noted in §B, they carry geoBoundaries-style `shapeID`s, not COD-AB p-codes — usable now for a map layer, but need a p-code crosswalk before they can back the canonical `dim_location` table per ADR-006/ADR-015.

---

## E. Database dump — `chip_db_dump.sql`

`/home/usaid/Desktop/chip_db_dump.sql`: 15.7M (plus `chip_db_dump.sql.gz`, 2.3M). PostgreSQL 15.17 `pg_dump` output (`SET` header confirms plain-text SQL dump, not custom-format).

```
head -100:
-- PostgreSQL database dump --
-- Dumped from database version 15.17
-- Dumped by pg_dump version 15.17
...
CREATE TABLE public.table_registry (
    signature text NOT NULL, table_name text NOT NULL, columns_json text NOT NULL
);
CREATE TABLE public.tbl_dhis_acute_respiratory_infection (
    id integer NOT NULL, source_file character varying(255), year integer,
    week_number integer, month integer, district text,
    median_index_2010_12 text, col_2013 text
);
CREATE TABLE public.tbl_dhis_acute_respiratory_infection_1 ( ... );
```

`grep -c "^CREATE TABLE"` → **2,333 tables total**, one per extracted report-table (the `_1`, `_2`, `_3`... suffixes are re-runs / near-duplicate table headers extracted from different bulletins that didn't dedupe into one schema):

| Table prefix | Count |
|---|---|
| `tbl_dhis_*` | 1,215 |
| `tbl_nih_*` | 816 |
| `tbl_who_*` | 301 |
| `table_registry` (schema-registry / metadata table) | 1 |

**AJK, PITB-DSS, KPK, and Punjab produced zero tables** — this dump only ever ingested WHO/DHIS/NIH, consistent with `CHIP (2)`/`CHIP (3)`/`DashBoard/CHIP_DB`'s `input/{WHO,DHIS,NIH}`-only scope; `CHIP_Clean` (which *does* ingest all 7) apparently was never run to completion into a dump, or its dump wasn't kept.

Sample rows (`COPY ... FROM stdin` block for a WHO table):
```
COPY public.tbl_who_alerts_and_outbreaks_week_23_2013 (id, source_file, year, week_number, month, disease_early_warning_system_numbers_and_type_of_outbreak_alert) FROM stdin;
1	23-1206-2013.md	2013	23	\N	Pie Chart Symbol
2	23-1206-2013.md	2013	23	\N	the total number of the alerts for the district
3	23-1206-2013.md	2013	23	\N	AD
```
This confirms the extraction is **naive one-table-per-source-table**, straight from LlamaParse's Markdown table output, column names auto-slugified from table headers/captions — not yet the canonical `dim_*`/`fact_*` star schema the architecture docs (`DIGEST-subsystems.md` §1) specify. It's a "silver, not gold" artifact: real extracted data, wrong shape for the target model.

Two different `chip_db_dump.sql` exist and are **not identical**: the top-level one (md5 `0df3466e...`, dated Jul 9) vs `DashBoard/CHIP_DB/chip_db_dump.sql` (md5 `6c80478d...`, dated Jul 23, newer — presumably a re-run with schema tweaks). **VERDICT: NEW/valuable as a demonstration of the extraction pipeline's output shape, but it's silver-layer, WHO/DHIS/NIH-only, and superseded by whichever dump DashBoard produced later.** Not something to load into `CHIP_full` as-is; useful as a reference for building the real gold schema.

---

## F. Adjacent / other projects

### NAaaS (`/home/usaid/Desktop/NAaaS`)
**116,609 files, 39G** — by far the largest folder on the Desktop, and it looks unrelated at a glance (own `.git`, `nginx.conf`, `NAaaS-x-Newsnet-Frontend.zip`, `graph-building-service-newsnet/`, `api-gateway-newsnet/`, `NAaaS-python/`, `logs/{graph,gateway,frontend,ngrok,naas}.log`). **It is not unrelated** — `CHIP_full/docs/architecture_v1/architecture/adr/013-news-via-naaas.md` names it directly:

> "The PCN research group's **previous NRPU project, News Analytics as a Service (NAaaS)**, already owns a news collection and indexing pipeline... The proposal itself frames CHIP as *'extending the validated NAaaS backbone.'*"

Per that ADR, CHIP is contractually supposed to consume news via a NAaaS query API (`GET /v1/counts?district=...`) rather than scraping outlets itself. `graph-building-service-newsnet/README.md` describes it as a FastAPI GraphRAG service ("NewsNet Implementation of GraphRAG for rags... a part of a bigger system known as NAAaS"). **VERDICT: NOT irrelevant — this is the actual news-ingestion dependency the architecture already commits to.** It needs a human decision (not a data-copy): does the CHIP team have access to/ownership of this NAaaS instance, and does its API already implement the two contracts ADR-013 requires (keyword query + unfiltered count endpoint)? That's a coordination question, not a file-copy question.

### YT_Scrapper (`/home/usaid/Desktop/YT_Scrapper`)
8,118 files, 1.6G. README: "YouTube Target News Headlines Scraper & Backfill Engine" for Pakistani TV news channels (GeoNews, ARYNews, DunyaNews, RohiTV, Abbtak, DawnNews, LahoreNews). Has `geonews.db`, `natural_disasters_llm.db`, a `kg_pipeline/` for "Knowledge Graph & natural disaster LLM extraction." Sophisticated engineering (checkpoint-resume, exponential-leap + reverse-binary-search backfill, SQLite WAL for parallel scrapers) but **scrapes YouTube video headlines/subtitles, not weather/climate/disease data**, and is not named in any ADR (unlike NAaaS). It's thematically adjacent (disaster-related NLP) but structurally a separate personal tool. **VERDICT: IRRELEVANT to CHIP's current data scope** — flag for human judgment only if CHIP's news layer is meant to include YouTube alongside NAaaS's text-outlet coverage; nothing to copy for now.

### BaiduTester (`/home/usaid/Desktop/BaiduTester`)
12 files, 22M. `script.py` connects to a Hugging Face Space (`baidu/Unlimited-OCR`) via `gradio_client` to OCR-test 5 sample IDSR PDFs (`ToScrape/`) against LlamaParse's output (`Scraped/`, 5 MD files matching filenames already in `CHIP_full/Data_sources_1/NIH`). This is a **one-off spike comparing an alternative OCR/parsing service to LlamaParse**, not a data source. **VERDICT: IRRELEVANT** — no new data (all 5 source PDFs are already-covered NIH bulletins), but worth knowing it exists if LlamaParse cost/quality ever needs a documented alternative.

### buddy (`/home/usaid/Desktop/buddy`)
10 files, **14G**. `2025-12-13 16-45-47.mp4`, `DLD session - .... - Recording.mp4`, `COAL BUDDY SESSION - ... - Recording.mp4`, `OOP buddy session - ... - Recording.mp4`, a `.webm`, plus a `DaVinci_Resolve_21.0.4_Linux/` installer. These are screen/session recordings (course sessions — "DLD", "OOP", "COAL" are CS course abbreviations) and a video editor installer. **VERDICT: IRRELEVANT** — unrelated personal/coursework files, largest non-NAaaS consumer of disk space on the Desktop.

### PPHI_DATA (`/home/usaid/Desktop/PPHI_DATA`)
79 files, **1.7G**, all PDFs, flat folder. Monthly/Quarterly/Annual reports and newsletters from **PPHI (People's Primary Healthcare Initiative) Sindh** — e.g. `PPHI Sindh_Annual Report 2024.pdf`, `Monthly Progress Report (June-25).pdf`, `49-Performance-Bulletin-April-June-2016.pdf`, `PPHI_ResearchWing_MNCH Trends Analysis_during COVID_19-March.pdf`. Sample (`Annual Report 2025.pdf`, page 1): "Annual / PPHI SINDH / REPORT / 2025". This is **facility-performance and management reporting**, not epidemiological surveillance bulletins — a different genre than the IDSR/DEWS/DHIS/HRS sources CHIP already ingests, from an org (PPHI) not present anywhere in `Data_sources_1`. **VERDICT: NEW** — genuinely new health-sector data, but it's a different data type (facility ops/MNCH performance, not disease case counts) and would need its own extraction schema; not a drop-in extension of the existing DHIS/NIH/WHO tables. No code/scraper accompanies it — just raw PDFs, unparsed, no `LlamaParsing.py`/`out/` here.

---

## G. Loose files

### chip_db_dump.sql — see §E.

### Full_Report.pdf
1.7M, 6 pages. `pdfinfo`: Title "Weekly-Epidemiological-Bulletin-76-01022012", Author MUNIRM, created 2012-02-07. `pdftotext` page 1: "Weekly Epidemiological Bulletin / Disease early warning system and response in Pakistan / Volume 3, Issue 4, Wednesday 1 February, 2012... total 77 districts... 530,151 consultations were reported through DEWS..." This is a **2012 DEWS bulletin** — same genre as the WHO Bulletin sources but a different program name (DEWS vs the WHO "weekly-epidemiological-bulletin" filename pattern) and a year (2012) not covered by the WHO corpus (which starts 2013). `Tasks.pdf` (below) explicitly calls this out as "a sample document... provided to candidates purely as a reference to calibrate expectations" for Task 1 — i.e. **it's a specimen/exemplar document, not meant to be ingested as corpus data.** **VERDICT: reference material, not a data source** — technically new (2012, DEWS-branded) but its purpose per the internship brief is illustrative, so treat it as documentation, not as a gap to backfill unless 2012 DEWS coverage is independently wanted.

### Tasks.pdf
101K, 12 pages, LaTeX/pdfTeX. This is the **assessment brief that explains what CHIP is and why**: "CHIP Research Internship Assessment — NLP, Information Extraction, Knowledge Graphs & Applied AI — Climate–Health Intelligence Platform (CHIP) | FAST–NUCES." Three tasks: (1) Disease Intelligence Knowledge Graph from a DHIS-like dataset (citing `Full_Report.pdf`-style bulletins as the calibration sample, "not the dataset to be processed"), (2) a second KG task, (3) a real-time pipeline engineering task, plus an optional bonus. 62-hour time box, partial-submission-friendly, GitHub-repo-must-run-from-README requirement, LLM-usage-must-be-documented requirement. **VERDICT: this is the project charter, not data** — essential context for interpreting everything else in this survey (it's *why* there are `LlamaParsing.py` scrapers, per-source `venv`s, and multiple half-finished pipeline snapshots scattered around: this is iterative internship/assessment work-in-progress, not a single planned rollout).

### Other loose files at Desktop root (not requested, noted for completeness)
`anydesk_8.0.4-1_amd64.deb`, `anydesk_8.0.4-1_arm64.deb`, `anydesk-8.0.4-arm64/`, `anydesk-8.0.4-arm64 (2)/`, `anydesk-8.0.4-arm64.tar.gz` (remote-desktop software installers), `com.blackmagicdesign.resolve.desktop` (a DaVinci Resolve desktop-launcher file), and `urwiki-20251120-protected_titles.sql.gz` (confirmed via `zcat | head` to be a standard MediaWiki dump fragment — Urdu Wikipedia's `protected_titles` table). **VERDICT: all IRRELEVANT** — OS/software utilities and an unrelated Wikipedia dump, no connection to CHIP.

---

## Summary table

| Folder/file | Type | Size | New/Dup/Irrelevant | Recommended action |
|---|---|---|---|---|
| `AJK` (top-level) | Raw PDFs + LlamaParse scraper + venv | 38M (2,312 files) | Duplicate (data) | Skip; keep only if raw-PDF provenance matters |
| `PITB-DSS` (top-level) | Raw PDFs ×4yr + scraper + venv | 449M (9,719 files) | Duplicate (data) | Skip |
| `DHIS-20260707...` | Raw PDF mirror | 225M (112 files) | Duplicate | Skip |
| `DHIS_Scrap` | Scraper + raw + extracted + venv | 272M (2,638 files) | Duplicate (data); code reusable | Skip data; salvage `LlamaParsing.py` pattern only |
| `NIH-20260707...` | Raw PDF mirror | 405M (177 files) | Duplicate | Skip |
| `NIH_Scrap` | Scraper + raw + extracted + venv | 559M (2,863 files) | Duplicate (data) | Skip |
| `WHO Bulletin-...` (+ "(2)") | Raw PDF mirrors ×2 | 64M + 64M | Duplicate | Skip both |
| `WHO_Scrap` | Scraper + raw + extracted + venv | 107M (2,588 files) | Duplicate (data) | Skip |
| `PCN-20260707...` | Empty scraper stub | 40K (3 files) | Irrelevant (no data) | Skip |
| `drive-download-20260708...` | Raw PDF mirror (PITB-DSS) | 305M (169 files) | Duplicate | Skip |
| `KPK Report 2017` (top-level) | Scraper + raw + extracted + venv | 203M (2,306 files) | Duplicate | Skip |
| `Punjab Health Week 2` (top-level) | Scraper + raw + extracted + venv | 42M (2,309 files) | Duplicate | Skip |
| `OneDrive_1_7-8-2026(1)` + `.zip` | Raw PDF mirrors + screenshots + empty zip | 179M + 220B | Duplicate + irrelevant | Skip |
| `CHIP (1)` + `.zip` | Empty dir + zipped early pipeline snapshot | 4K + 62M | Duplicate (data), old code | Human decision: keep zip for code archaeology or discard |
| `CHIP (2)` + `.zip` | Ingest/bronze pipeline, WHO/DHIS/NIH | 204M (1,579 files) | Duplicate (data), unique code stage | Human decision |
| `CHIP (3)` | Ingest/bronze pipeline + DB dump, WHO/DHIS/NIH | 221M (1,581 files) | Duplicate (data), unique code stage | Human decision |
| `CHIP_Clean` | **Most complete ETL pipeline, all 7 sources, Docker Postgres** | 135M (2,586 files) | Duplicate (data); **code is NEW vs CHIP_full** | **Needs human decision — likely worth pulling `run_pipeline.sh`/`ingest.py`/`parse_silver.py` into `CHIP_full` as the starting ETL codebase** |
| `DashBoard` | **Working frontend (Leaflet+charts) + Python backend + SQLite + GIS** | 287M (2,677 files) | Duplicate (bulletin data); **frontend/DB/GIS is NEW vs CHIP_full** | **Needs human decision — candidate seed for CHIP_full's real app + source of the only GIS boundaries found** |
| `weather` | **Climate data: 7 days global ECMWF GRIB1 (2t/2d/skt), N1280 ~9km** | 2.1G (23 files) | **NEW — CHIP_full has zero climate data** | **Copy into `CHIP_full` as a new climate source; clip to Pakistan; verify against intended Open-Meteo/ERA5 source in the architecture doc** |
| GIS (`DashBoard/data/geo/*.geojson`) | Province (7) + district (126) boundaries | 1.1M total | **NEW — CHIP_full has zero GIS data** | **Copy into `CHIP_full`; crosswalk `shapeID` → COD-AB p-code before using as canonical `dim_location`** |
| `chip_db_dump.sql` (+ `.gz`) | Postgres dump, 2,333 tables, WHO/DHIS/NIH only | 15.7M + 2.3M | New as artifact, silver-layer only | Keep as reference for target schema design; don't load as-is |
| `NAaaS` | Separate NRPU project — **required by ADR-013** as CHIP's news backbone | 39G (116,609 files) | Architecturally relevant, not a data copy | Human decision: confirm API access/ownership per ADR-013, don't copy the codebase |
| `YT_Scrapper` | YouTube Pakistani-news scraper + disaster KG pipeline | 1.6G (8,118 files) | Irrelevant to current scope | Skip (flag only if YouTube becomes an intended news channel) |
| `BaiduTester` | OCR-alternative spike (5 files) | 22M (12 files) | Irrelevant | Skip |
| `buddy` | Personal course recordings + DaVinci installer | 14G (10 files) | Irrelevant | Skip |
| `PPHI_DATA` | **PPHI Sindh facility performance reports, unparsed PDFs** | 1.7G (79 files) | **NEW health data, different genre (facility ops, not surveillance)** | Human decision: worth a dedicated extraction schema if facility-performance data is in scope |
| `Full_Report.pdf` | 2012 DEWS bulletin (illustrative sample per `Tasks.pdf`) | 1.7M | New but reference-only | Keep as documentation, not corpus |
| `Tasks.pdf` | Project charter / internship assessment brief | 101K | Context, not data | Keep in `docs/` for onboarding context |

---

## Bottom line for whoever acts on this

The two things flagged in **bold** above are the load-bearing gaps: **`weather/`** (climate data) and **`DashBoard/data/geo/`** (GIS boundaries) are the only sources of their kind anywhere on the Desktop, `CHIP_full` currently has neither, and both are small enough (2.1G, 1.1M) to just copy in. Everything else in the seven bulletin-source families is confirmed-duplicate by direct file-count reconciliation against `Data_sources_1` — safe to ignore for data purposes, though `CHIP_Clean`'s pipeline code and `DashBoard`'s frontend/backend are worth a deliberate human decision since `CHIP_full` has no code of its own yet.
