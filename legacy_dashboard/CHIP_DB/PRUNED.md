# Pruned during consolidation (2026-08-17)

Removed from this copy because they were verified byte-identical duplicates.
**All originals remain intact at /home/usaid/Desktop/DashBoard/** — nothing is lost.

| Removed | Why | Canonical copy now lives at |
|---|---|---|
| `input/` (379 .md + .txt) | md5-verified: 379/379 identical to Data_sources_1, 0 unique | `CHIP_full/Data_sources_1/` |
| `bronze/{dhis,nih,who}/` (379 .md) | md5-verified: 379/379 identical, 0 unique | `CHIP_full/Data_sources_1/` |
| `chip_db_dump.sql` (2026-07-23, 2,687 tables) | promoted, not deleted | `CHIP_full/reference/chip_db_dump.sql` |
| `chip_db_dump.sql.gz` | gzip of the above | `CHIP_full/reference/` |

## Deliberately KEPT here

- `bronze/metadata.db` — the SQLite ingestion audit log from a real prior run
  (SHA-256 + timestamps per ingested file). Evidence of provenance; not reproducible.
- `chip_db.sqlite` (20 MB) — a **populated, queryable** silver database. This is the
  fastest way to inspect what the existing extractor actually produced.
- `parse_silver.py`, `ingest.py`, `filter_nih.py` — left in place as the historical
  snapshot; the authoritative copies are under `CHIP_full/pipeline/`.

## ⚠ Note on dump versions

Two dumps existed and they are NOT the same:
- 2026-07-09 — 2,333 tables (was on Desktop root, and in CHIP_Clean and CHIP (3))
- 2026-07-23 — **2,687 tables** (was here, in DashBoard/CHIP_DB) ← newer, richer

The newer one is now canonical at `reference/chip_db_dump.sql` (symlink); the older is
retained beside it as `chip_db_dump_2026-07-09_2333tbl.sql` for comparison.
