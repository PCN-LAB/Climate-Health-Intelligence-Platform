# News Corpus — Provenance

**Copied:** 2026-08-17 · **Origin:** `/home/usaid/Desktop/YT_Scrapper/` (read-only source, untouched)
**Destination:** `CHIP_full/Data_sources_2/news/`

This corpus was flagged "irrelevant to CHIP's current data scope" in the initial Desktop
survey (`docs/DIGEST-desktop-survey.md`, §F). That verdict was wrong for the purposes of
this consolidation: `geonews.db` is a large, real, dated, keyword-relevant Urdu/English
Pakistani-TV-news transcript corpus that could plausibly stand in for, or supplement, the
NAaaS news-ingestion path (ADR-013) if NAaaS API access is not available. It is copied here
as raw data + code, without any claim about which (if either) becomes CHIP's news source —
that's the same kind of human/coordination decision ADR-013 already flags for NAaaS.

## What was copied

| Item | Origin | Size | Notes |
|---|---|---|---|
| `geonews.db` | `YT_Scrapper/geonews.db` | 697,708,544 B (666M) | Populated corpus |
| `natural_disasters_llm.db` | `YT_Scrapper/natural_disasters_llm.db` | 352,256 B (344K) | Schema reference only — see below |
| `db_manager.py` | `YT_Scrapper/db_manager.py` | 13,326 B | DB access layer |
| `config.py` | `YT_Scrapper/config.py` | 3,920 B | Scraper config |
| `scraper_utils.py` | `YT_Scrapper/scraper_utils.py` | 13,877 B | Shared scraper helpers |
| `kg_pipeline/key_manager.py` | `YT_Scrapper/kg_pipeline/key_manager.py` | — | API-key round-robin manager |
| `kg_pipeline/disaster_llm_pipeline.py` | `YT_Scrapper/kg_pipeline/disaster_llm_pipeline.py` | — | LLM extraction pipeline (see "unfinished work" below) |
| `kg_pipeline/read_kg_data.py` | `YT_Scrapper/kg_pipeline/read_kg_data.py` | — | KG DB reader |
| `kg_pipeline/.env.template` | `YT_Scrapper/kg_pipeline/.env.template` | — | Template for LLM API keys (no real keys) |
| `kg_pipeline/exports/*.csv` | `YT_Scrapper/kg_pipeline/exports/` | header-only, 1 line each | Empty exports — see below |

**Deliberately NOT copied:**
- `kg_pipeline/api_keys.json` — contains **live Gemini API keys in plaintext**. Excluded as a
  secret; not requested by the task, and copying it would leak credentials into a
  consolidation folder. If the KG pipeline is ever re-run, generate a fresh `.env` from
  `.env.template` instead.
- `temp_subs/`, `.venv/`, `channel_headlines_scrapes/`, `archive/`, any cookies file
  (`clean_cookies.txt`), `__pycache__/`, `checkpoints.json`, `backfill_channels.py`,
  `monitor_new_uploads.py`, `simple_backfill.py`, `scrapers/` — per task instructions, these
  are scraper run-state/operational artifacts and browser session cookies, not durable data
  or reusable pipeline code.
- `geonews.db-shm` / `geonews.db-wal` — SQLite WAL sidecar files present at copy time (both
  effectively empty: `-wal` was 0 bytes, `-shm` was a stale mmap index); not meaningful
  outside the live, actively-written source DB.

## `geonews.db` — schema and contents (verified via Python `sqlite3`, 2026-08-17)

Tables: `headlines`, `pending_videos` (255 rows — video IDs queued but not yet scraped, not
counted below).

`headlines` schema:
```
video_id            TEXT (primary key)
channel              TEXT
title                 TEXT
upload_date          TEXT
original_transcript  TEXT   -- transcript in original spoken language (mixed Urdu/English)
english_translation  TEXT
urdu_translation      TEXT
scraped_at           TIMESTAMP DEFAULT CURRENT_TIMESTAMP
```

**Row count:** 10,807 (verified: `SELECT COUNT(*) FROM headlines` → 10807)

**Date range:** `2023-04-19` to `2026-07-24` (verified: `MIN(upload_date)`/`MAX(upload_date)`)

**Channel breakdown** (verified):
| Channel | Rows |
|---|---|
| GeoNews | 8,696 |
| ARYNews | 1,163 |
| DunyaNews | 943 |
| RohiTV | 2 |
| Abbtak | 2 |
| LahoreNews | 1 |

The task brief named GeoNews/ARYNews/DunyaNews as "the" channels; in practice the DB also
has trace amounts (5 rows total) from RohiTV/Abbtak/LahoreNews — negligible but present.

**Keyword relevance** (verified via `LIKE '%keyword%'` OR across `title`,
`original_transcript`, `english_translation`; case-sensitive substring match, so these are
lower-bound counts — no case-insensitive/stemmed pass was run):

| Keyword | Rows |
|---|---|
| rain | 8,563 |
| flood | 2,740 |
| monsoon | 672 |
| disease | 957 |
| dengue | 151 |
| malaria | 113 |
| epidemic | 61 |
| outbreak | 35 |
| heatwave | 15 |

All nine counts match the figures supplied in the task brief exactly — independently
reproduced, not merely copied from the brief.

## `natural_disasters_llm.db` — schema reference, NOT a populated dataset

Tables (verified via Python `sqlite3`, 2026-08-17):

| Table | Row count | Columns |
|---|---|---|
| `disaster_events` | **0** | `event_id, video_id, channel, title, upload_date, disaster_type, event_date, primary_location, impact_json, summary, native_quote, extracted_at` |
| `disaster_locations` | **0** | `location_id, location_name, location_type` |
| `kg_relationships` | **0** | `rel_id, event_id, source_entity, relation_type, target_entity` |
| `sqlite_sequence` | 0 | `name, seq` |
| `processed_tracking` | **2,051** | `video_id, status, processed_at` |

**This is unfinished work, not a completed asset.** `processed_tracking` has 2,051 rows,
meaning the LLM extraction pipeline (`kg_pipeline/disaster_llm_pipeline.py`) was run against
2,051 videos/transcripts from `geonews.db` — but every downstream knowledge-graph table
(`disaster_events`, `disaster_locations`, `kg_relationships`) has **zero** rows, and the
corresponding CSV exports in `kg_pipeline/exports/` are header-only (1 line each, no data
rows). The extraction pipeline ran and tracked what it processed, but never persisted any
extracted results — either it errored out silently on write, the write step was never
implemented/wired up, or results were written elsewhere and not committed to this DB. This
DB's value to CHIP right now is purely as a **schema reference** for what a disaster-event
knowledge-graph table shape could look like (event/location/relationship triple structure),
not as source data. Do not treat `processed_tracking`'s 2,051 count as "2,051 extracted
events" — it is a work-queue/checkpoint table, not a results table.

## Sizes

```
666M   geonews.db
344K   natural_disasters_llm.db
~50K   code + CSVs (db_manager.py, config.py, scraper_utils.py, kg_pipeline/*)
------
666M   total (Data_sources_2/news/)
```
