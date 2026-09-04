# Data Consolidation — Completion Report

**Date:** 2026-08-17 · **Scope:** finishing the consolidation started in a prior session (see
`docs/DIGEST-desktop-survey.md` and `docs/ORCHESTRATOR-FINDINGS.md` §F for the prior
analysis this builds on). All source folders on `/home/usaid/Desktop` outside `CHIP_full`
were treated as read-only; every copy below used `cp`/`cp -r`, nothing was moved or deleted.

---

## 1. Pipeline consolidation — verification results

Claims from `ORCHESTRATOR-FINDINGS.md` §F-H were checked with `md5sum`/`diff` against the
named authoritative source files.

| File in `CHIP_full/pipeline/` | Claimed source | Result |
|---|---|---|
| `bronze/ingest.py` | `CHIP_Clean/ingest.py`, 5,726 B | **CONFIRMED — byte-identical.** `md5sum` matches exactly (`8a05c334...`), size 5,726 B, dated 2026-07-09. |
| `acquisition/llamaparse.py` | Largest `LlamaParsing.py` variant, 9,022 B | **CONFIRMED — byte-identical.** `md5sum` `243102de...`, 9,022 B, matches the 7 identical copies found across `DHIS_Scrap`, `KPK Report 2017`, `AJK`, `Punjab Health Week 2`, and all four `PITB-DSS/HRS - Bulletin {2015..2018}` folders. |
| `silver/parse_silver.py` | `DashBoard/CHIP_DB/parse_silver.py`, 19,235 B, dated 2026-07-23 | **MISMATCH — same size, different MD5, deliberately modified, not older.** See below. |

### The `parse_silver.py` mismatch, explained

`CHIP_full/pipeline/silver/parse_silver.py` (md5 `06e206ac...`) is **not** byte-identical to
`DashBoard/CHIP_DB/parse_silver.py` (md5 `09ae0c4d...`), despite matching its size exactly
(19,235 B, 490 lines both). `diff` shows exactly three changes, all in the prior session's
favor, none of them a regression to an older build:

1. DB connection config (`host`/`port`/`database`/`user`/`password`) changed from hardcoded
   values (`"localhost"`, `5432`, `"admin"`, `"12345"`, ...) to `os.environ.get(...)` calls
   with the same values as defaults — makes the script configurable without changing
   behavior when unconfigured.
2. `BASE_DIR` changed from a hardcoded absolute path
   (`/home/ibtasaam/PCN/Data cleaning/CHIP`, clearly the original author's machine) to a
   computed relative path (`os.path.dirname(...)` chain) with an `os.environ.get("CHIP_BASE", ...)`
   override — makes the script portable off the original author's machine.
3. The `sources` list was expanded from `["dhis", "nih", "who"]` (the DashBoard original) to
   `["dhis", "nih", "who", "pitb", "ajk", "kpk", "punjab_health_week"]` — directly closes
   the gap flagged in `ORCHESTRATOR-FINDINGS.md` §F-H point 7 ("Only three sources are wired
   ... PITB, AJK, KPK and Punjab Health Week are unreferenced despite their data being
   present").

**Verdict: this is an intentional, correct adaptation of the newest (`2026-07-23`) build —
not a copy of an older file, and not an error.** Per the task's constraint not to "fix" by
copying an older file, no action was taken; this finding is recorded here as the honest
result of the verification rather than silently treated as a pass. If exact byte-parity with
the DashBoard original is ever wanted for some reason, it is at
`/home/usaid/Desktop/DashBoard/CHIP_DB/parse_silver.py` (untouched, read-only).

Also verified while checking this file: `silver/filter_nih.py` is byte-identical
(md5 `5886cb69...`) to `DashBoard/CHIP_DB/filter_nih.py`, confirming the "exists nowhere
else" claim — it's a straight, correctly-placed copy. `reference/llamaparse_variants/{who_nih_variant.py,pcn_variant.py}`
were also independently re-verified against their claimed originals
(`WHO_Scrap`/`NIH_Scrap`/`WHO Bulletin.../PCN` LlamaParsing.py, 7,822 B and 8,020 B) and
match exactly.

---

## 2. News corpus — `Data_sources_2/news/` (666M)

Copied from `/home/usaid/Desktop/YT_Scrapper/`, previously (wrongly) marked irrelevant in
the initial survey. Full detail in `Data_sources_2/news/PROVENANCE.md`; headline facts,
independently re-verified via Python `sqlite3` (not just taken on faith):

- **`geonews.db`** (697,708,544 B / 666M): `headlines` table, 10,807 rows confirmed, columns
  `video_id, channel, title, upload_date, original_transcript, english_translation,
  urdu_translation, scraped_at`. Date range confirmed **2023-04-19 to 2026-07-24**. Channel
  breakdown confirmed: GeoNews 8,696, ARYNews 1,163, DunyaNews 943, plus negligible trace
  amounts (5 rows total) from RohiTV/Abbtak/LahoreNews not mentioned in the task brief.
  Keyword counts independently reproduced and matched exactly: flood 2,740, rain 8,563,
  monsoon 672, dengue 151, malaria 113, disease 957, epidemic 61, heatwave 15, outbreak 35.
- **`natural_disasters_llm.db`** (352,256 B / 344K): confirmed schema-only —
  `disaster_events`, `disaster_locations`, `kg_relationships` all have **0 rows**;
  `processed_tracking` has **2,051 rows**. This means the LLM extraction pipeline
  (`kg_pipeline/disaster_llm_pipeline.py`) processed 2,051 videos but never persisted a
  single extracted event, location, or relationship — **unfinished work**, documented
  explicitly as such in the PROVENANCE.md so it isn't mistaken for "2,051 extracted
  disaster events."
- **Code copied:** `kg_pipeline/{key_manager.py, disaster_llm_pipeline.py, read_kg_data.py,
  .env.template, exports/*.csv}` (CSVs confirmed header-only, 1 line each — no data),
  `db_manager.py`, `config.py`, `scraper_utils.py`.
- **Deliberately excluded:** `kg_pipeline/api_keys.json` (contains **live plaintext Gemini
  API keys** — a secret, not requested, not copied to avoid leaking credentials);
  `temp_subs/`, `.venv/`, `channel_headlines_scrapes/`, `archive/`, cookies file
  (`clean_cookies.txt`), `__pycache__/`, and operational/run-state scripts
  (`checkpoints.json`, `backfill_channels.py`, `monitor_new_uploads.py`,
  `simple_backfill.py`, `scrapers/`) per task instructions.

---

## 3. Climate reference sample — `Data_sources_2/climate_sample/` (301M)

Copied from `/home/usaid/Desktop/weather/` (2.1G source, only ~14% copied — one file per
variable). Full detail in `Data_sources_2/climate_sample/PROVENANCE.md`. Key facts:

- 3 files copied (2025-01-01 date, one per variable): `2t` (2m air temp), `2d` (2m
  dewpoint), `skt` (skin temp) — each 104,858,032 B, GRIB edition 1, ECMWF operational
  analysis (`ec.oper.an.sfc`), N1280 grid (~9km, global).
- Confirmed via `webread` script: sourced from **NCAR GDEX dataset `d113001`**, which is
  **not ERA5** (ERA5 is a separate, coarser ~31km reanalysis product; this is the
  higher-resolution operational HRES analysis).
- `summary_stats.json` and `webread` copied whole (small, useful as reference/re-pull
  instructions).
- **Explicitly documented limitations in the PROVENANCE.md:**
  1. Only 7 days exist in the full source (2025-01-01..07); this sample keeps only day 1.
  2. Global extent — wasteful, since Pakistan is only ~60–78°E, 23–38°N of the global grid.
  3. **No precipitation variable at all** — only temperature-family fields (2t/2d/skt) exist
     in this dataset. This is fatal for CHIP's flagship explainability path (rainfall →
     standing water → dengue), which needs precipitation and cannot get it from this data no
     matter how it's processed.
- **Orchestrator decision recorded:** primary climate source for CHIP is the **Open-Meteo
  ERA5 archive API**, not this GDEX pull. This `climate_sample/` directory is retained
  *solely* as a GRIB1 format reference, not as ingestible pipeline data.

---

## 4. PPHI_DATA — `Data_sources_2/pphi/` (1.7G)

Inspected, sampled, and copied whole (79 files, byte-for-byte via `cp -r`). Full detail in
`Data_sources_2/pphi/PROVENANCE.md`. Findings:

- **Decision: relevant and NOT a duplicate.** Filename search against `Data_sources_1`
  found zero PPHI matches — this organization (People's Primary Healthcare Initiative,
  Sindh) is entirely new to the corpus.
- Sampled `Annual Report 2025.pdf` and `Monthly Progress Report (June-25).pdf`: content is
  **facility-performance and MNCH service-delivery reporting** (facility counts, OPD patient
  volumes, malnutrition case counts, disease/symptom counts like Diarrhea 76,790 and
  Dysentery for June 2025) — a different genre and grain than the IDSR/DEWS surveillance
  bulletins already in `Data_sources_1`. Would need its own extraction schema
  (facility-metric grain, not district×epiweek×disease) if brought into the active pipeline.
- No extraction has been run against it (no MD/TXT output exists) — copied as raw PDFs only,
  matching how it was found.
- One notable outlier flagged in the provenance doc: `PPHI Sindh_Annual Report 2024.pdf` is
  1.2G by itself (172 pages, Illustrator/PDF-library-produced — image-heavy), accounting for
  most of the 1.7G total.

---

## 5. Unique pipeline code check — `CHIP (3)` and `CHIP_Clean`

Checked both folders (excluding `.venv`, `__pycache__`, and data files) for any code file
absent from both `CHIP_full/pipeline/` and `CHIP_full/reference/`.

| Folder | Code files found | Already covered? |
|---|---|---|
| `CHIP (3)/CHIP/` | `ingest.py`, `parse_silver.py` | Yes — both are the older builds already superseded by the authoritative copies (§1) |
| `CHIP_Clean/` | `ingest.py`, `parse_silver.py`, **`run_pipeline.sh`** | `ingest.py`/`parse_silver.py` covered; **`run_pipeline.sh` was missing** |

Also checked (and confirmed already covered, not copied again): `chip_db_dump.sql` in both
folders — `CHIP_Clean/chip_db_dump.sql` and `CHIP (3)/CHIP/chip_db_dump.sql` are both
byte-identical (md5 `0df3466e...`) to `CHIP_full/reference/chip_db_dump_2026-07-09_2333tbl.sql`,
already present.

**Found and copied:** `CHIP_Clean/run_pipeline.sh` → `CHIP_full/reference/CHIP_Clean/run_pipeline.sh`
(preserving origin folder name per instructions; copy verified byte-identical via `diff`).
This is the real ops runbook for the pipeline: recreates a Python venv, starts/reuses a
Docker Postgres container (`chip_postgres`, dev credentials `admin`/`12345` — hardcoded, fine
for local Docker only, do not reuse as shared credentials), restores `chip_db_dump.sql` if
not already loaded, then runs `ingest.py` followed by `parse_silver.py`. It was referenced
in the original survey (`DIGEST-desktop-survey.md` §B) but had not yet been pulled into
`CHIP_full` before this session.

---

## What was deliberately NOT copied, and why

| Item | Reason |
|---|---|
| 18 of 21 GRIB files in `weather/` (days 2 through 7, all 3 variables) | Task explicitly asked for one file per variable as a format reference, not the full week — and the whole sample is superseded by the Open-Meteo ERA5 decision anyway. |
| `kg_pipeline/api_keys.json` (YT_Scrapper) | Contains live plaintext API keys — a secret; not requested, and copying it would leak credentials into the consolidated tree. |
| `YT_Scrapper/{temp_subs, .venv, channel_headlines_scrapes, archive}`, cookies file | Explicitly excluded per task instructions — run-state/session artifacts, not durable data or reusable code. |
| Full `NAaaS` (39G) | Out of scope for this task; per `ORCHESTRATOR-FINDINGS.md` and the survey, integrating it is a human/coordination decision (API access, ownership), not a file-copy task. |
| Duplicate bulletin-source folders (`AJK`, `PITB-DSS`, `DHIS_Scrap`, `NIH_Scrap`, `WHO_Scrap`, `KPK Report 2017`, `Punjab Health Week 2`, and their raw-PDF-mirror siblings) | Already confirmed duplicate of `Data_sources_1` content in the prior survey; out of scope for this session's tasks. |
| `CHIP (1)`/`CHIP (2)` full snapshots, `DashBoard` frontend/backend/GIS | Not in this session's task list (GIS/`DashBoard` frontend consolidation was flagged as a separate human decision in the prior findings, not assigned here). |
| `buddy`, `BaiduTester`, `PCN` stub, loose installer/wiki files | Confirmed irrelevant in the prior survey; not re-examined here as out of scope. |

---

## Final sizes

```
Data_sources_2/climate_sample/   301M   (3 GRIB files + summary_stats.json + webread + PROVENANCE.md)
Data_sources_2/news/             666M   (geonews.db 666M + natural_disasters_llm.db 344K + code + PROVENANCE.md)
Data_sources_2/pphi/             1.7G   (79 PDFs/misc + PROVENANCE.md)
------------------------------------------
Data_sources_2/ total            2.6G

reference/CHIP_Clean/            5.3K   (run_pipeline.sh, newly added)

CHIP_full/ total                 3.4G   (was ~61M Data_sources_1 + docs/geo/pipeline/reference/legacy_dashboard before this session)
```

Disk free before this session: 271G. Disk free after: 268G (consistent with ~2.9G net new
data written). No source folder outside `CHIP_full` was modified, moved, or deleted.

## Surprises worth flagging to a human

1. **`parse_silver.py` is not byte-identical to its claimed source** — it's a deliberately
   improved version (env-configurable DB creds/paths, all 7 sources wired instead of 3).
   Good outcome, but the ORCHESTRATOR-FINDINGS.md §F-H table technically overstates it as a
   straight copy; worth a note there if that doc is revised.
2. **`natural_disasters_llm.db`'s LLM extraction pipeline ran (2,051 videos processed) but
   wrote zero results anywhere** — worth investigating if the news/disaster-KG angle is ever
   pursued, since the code exists and appears to have executed, but something in its
   persistence step silently didn't work.
3. **`kg_pipeline/api_keys.json` contains live API keys** sitting in a personal-project
   folder — not a CHIP_full concern since it wasn't copied, but worth mentioning since it's
   sitting in plaintext on disk.
4. **`PPHI Sindh_Annual Report 2024.pdf` is 1.2G for a single 172-page PDF** — almost
   certainly an image/graphics-heavy design export; if PPHI is ever brought into an
   extraction pipeline, this one file alone may need special handling (downsampling,
   splitting, or skipping) rather than being run through the same LlamaParse flow as the
   text-heavy IDSR bulletins.
