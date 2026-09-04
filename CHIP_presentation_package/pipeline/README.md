# CHIP pipeline — file inventory and provenance

This directory consolidates the CHIP data pipeline scripts that were scattered across
multiple prototype folders on Desktop. Each file below was copied (not moved) from its
source location; the originals remain untouched at the paths listed.

## Files

### `acquisition/llamaparse.py`

CLI tool that uploads a document (PDF/DOC/PPT/TXT) to the LlamaCloud parsing API and
writes the resulting markdown and plain-text output to `MD/` and `TXT/` subfolders,
renaming the output to a `WeekNumber-DDMM-YYYY` stem parsed from bulletin-style input
filenames (e.g. `weekly-epidemiological-bulletin-52-01012014` -> `52-0101-2014`). Supports
both single-file and `--batch` directory mode; batch mode reads a hot-reloadable
`keys.txt` file of API keys and dispatches one document per key concurrently via a thread
pool, requeuing and retrying (with growing backoff) any document whose parse fails.

- **Source:** `/home/usaid/Desktop/DHIS_Scrap/LlamaParsing.py`
- **Size / mtime:** 9022 bytes, 2026-07-07 16:50:46
- **md5:** `243102de933f0849e982f0466aaf1ec4`
- This is the most-evolved of three variants found on disk (identical byte-for-byte
  across 7 source folders: `DHIS_Scrap`, `KPK Report 2017`, `AJK`, `Punjab Health Week 2`,
  and all three `PITB-DSS/HRS - Bulletin *` folders). The other two variants are kept
  under `reference/llamaparse_variants/` for comparison — see below.
- **Edits made:** none.

### `bronze/ingest.py`

Scans an `input/<SOURCE>/MD/` directory tree, SHA-256-hashes every file, and copies new
(not-yet-seen) files into a mirrored `bronze/<source>/md/` layout, chmod'ing each copied
file read-only (0o444) to make the Bronze layer immutable. Every ingested file is logged
(source, filename, path, hash, size, timestamp) into a SQLite audit database at
`bronze/metadata.db`, and re-running the script is idempotent — files already recorded by
hash are skipped. Source subfolders under `input/` are discovered dynamically (`os.listdir`)
rather than hardcoded, so adding a new source only requires adding a new `input/<NAME>/MD/`
folder.

- **Source:** `/home/usaid/Desktop/CHIP_Clean/ingest.py`
- **Size / mtime:** 5726 bytes, 2026-07-09 14:22:00
- **md5:** `8a05c334addcc4d97c9c210c1878082d`
- Chosen as the newest of the `ingest.py` copies found (a Jul 8 copy also exists at
  `DashBoard/CHIP_DB/ingest.py` — older, not used).
- **Edits made:** none.

### `silver/parse_silver.py`

Reads Bronze-layer markdown files per source, extracts HTML `<table>` blocks, and
reconstructs them into logical tables: it stitches tables that were split across a page
break (when the gap between them is only page-noise and column counts/headers match),
detects and unpivots wide monthly tables (>=3 month-name columns) into long/tidy rows, and
derives `year` / `week_number` / `month` metadata from filename patterns (WHO
`WW-DDMM-YYYY.md`, NIH `Week-WW-YYYY.md` / `Weekly Report-WW-YYYY.md`, monthly and annual
report names) with a content-scan fallback. Each distinct table shape is fingerprinted by
its sorted, cleaned column-name signature and resolved through a `table_registry` Postgres
table to a stable table name (`tbl_<source>_<heading>`); new rows are inserted with all
data columns typed as `TEXT`, alongside `source_file`/`year`/`week_number`/`month`
metadata columns.

- **Source:** `/home/usaid/Desktop/DashBoard/CHIP_DB/parse_silver.py`
- **Size / mtime:** 19235 bytes, 2026-07-23 13:16:14 (the newest copy found on disk;
  older copies exist at `CHIP_Clean/parse_silver.py` (2026-07-09), and inside
  `CHIP (2)/CHIP/parse_silver.py` and `CHIP (3)/CHIP/parse_silver.py` (2026-07-08, both
  identical to each other, md5 `7c8deea0693fb298827ca7b97d4521d1`) — none of these were used.
- **md5 (source, pre-edit):** `09ae0c4df8fbfed3834af2a5a5c44944`
- **Edits made** (see "Environment variables introduced" below for full detail):
  1. `BASE_DIR` changed from the hardcoded `/home/ibtasaam/PCN/Data cleaning/CHIP` to
     `os.environ.get("CHIP_BASE", <CHIP_full dir, derived from __file__>)`.
  2. Each `DB_PARAMS` value changed from a hardcoded literal to
     `os.environ.get("CHIP_DB_*", <same literal as before, kept as default>)`.
  3. The `sources` list in `process_silver_layer` extended from
     `["dhis", "nih", "who"]` to
     `["dhis", "nih", "who", "pitb", "ajk", "kpk", "punjab_health_week"]`.
  4. Nothing else was changed. The table-stitching logic, the month-unpivot logic, and
     the `clean_cell` NR/N/A/-/empty -> NULL handling are untouched, byte-for-byte, from
     the source file.

### `silver/filter_nih.py`

Diagnostic/reporting script with no side effects: it counts NIH bronze `md`/`txt` files
on disk, counts NIH rows logged in the Bronze `metadata.db` SQLite ingestion log, and
greps the Postgres SQL dump (`chip_db_dump.sql`, expected alongside this script) for
`CREATE TABLE public.tbl_nih_*` statements. It prints a summary table of these three
counts plus a sample of 10 NIH table names and a ready-to-run SQL query
(`... WHERE table_name LIKE 'tbl_nih_%'`) for listing all NIH tables.

- **Source:** `/home/usaid/Desktop/DashBoard/CHIP_DB/filter_nih.py`
- **Size / mtime:** 2000 bytes, 2026-07-23 13:16:28
- **md5:** `5886cb69d062128f9449b101905e6ebd`
- **Edits made:** none.

## legacy_dashboard/, geo/, reference/

These are not documented file-by-file here (that requirement was scoped to the four
pipeline scripts above), but their provenance is:

- `legacy_dashboard/` — full copy of `/home/usaid/Desktop/DashBoard/`, excluding
  `MD_With_Data/`, and any `node_modules/`, `.git/`, `venv/`, `__pycache__/` directories.
  1537 files, verified byte-identical to source via `diff -rq`.
- `geo/pakistan_districts.geojson`, `geo/pakistan_provinces.geojson` — copied from
  `/home/usaid/Desktop/DashBoard/data/geo/`.
- `reference/chip_db_dump.sql` — copied from `/home/usaid/Desktop/chip_db_dump.sql`
  (15,731,541 bytes, mtime 2026-07-09 13:21:37, md5 `0df3466ec839445e8cc7828cfe719812`).
- `reference/llamaparse_variants/who_nih_variant.py` — copied from
  `/home/usaid/Desktop/NIH_Scrap/LlamaParsing.py` (7822 bytes, mtime 2026-07-07 14:17:40,
  md5 `e4a23a60439e1e1d257ea4345664413f`; byte-identical copy also exists at
  `WHO_Scrap/LlamaParsing.py`).
- `reference/llamaparse_variants/pcn_variant.py` — copied from
  `"/home/usaid/Desktop/PCN-20260707T081951Z-3-001/PCN/LlamaParsing.py"` (8020 bytes,
  mtime 2026-07-06 22:39:16, md5 `472f57eaca9cdb0be67774e7531ecb8b`; byte-identical copy
  also exists at `WHO Bulletin-20260707T082018Z-3-001/LlamaParsing.py`).
- `reference/scrap_helpers/noway.py` — copied from
  `/home/usaid/Desktop/NIH_Scrap/noway.py` (1682 bytes, mtime 2026-07-07 16:16:07, md5
  `4bc86c48119088b57e2c8ba6c30dd557`). One-off script that copies a hardcoded list of
  NIH bulletin filenames that failed to parse from `bulletins/` into a `retry/` folder.
- `reference/scrap_helpers/huh.py` — copied from `/home/usaid/Desktop/NIH_Scrap/huh.py`
  (376 bytes, mtime 2026-07-07 16:08:26, md5 `cd8e9879d00d2dd8da637b825c02921b`). One-off
  script that lists NIH bulletin input files under `bulletins/` for which no matching
  `.md` output exists yet under `out/MD/`.

## Environment variables introduced

All introduced in `silver/parse_silver.py` only, all optional (behaviour is unchanged
from the original hardcoded values when unset):

| Variable | Default (same as prior hardcoded value) |
|---|---|
| `CHIP_BASE` | `CHIP_full/` directory, computed as three `dirname()` calls up from `silver/parse_silver.py` |
| `CHIP_DB_HOST` | `localhost` |
| `CHIP_DB_PORT` | `5432` |
| `CHIP_DB_NAME` | `chip_db` |
| `CHIP_DB_USER` | `admin` |
| `CHIP_DB_PASSWORD` | `12345` |

## Known limitations

These are factual observations about the current code, carried over unchanged from the
source files — no fix is proposed or implied here; they are noted as-is for whoever
reviews the architecture next.

- **`NR` / `N/A` / `-` / empty string collapse to SQL NULL.** In `parse_silver.py`'s
  `clean_cell()` (inside `parse_html_table`), any cell whose cleaned text uppercases to
  `"NR"`, `"N/A"`, `"-"`, `""`, or `"COL-1"` is converted to `None` before being written to
  Postgres. This means "not reported" (NR), "not applicable" (N/A), a blank cell, and a
  genuinely missing/unrecorded value are all stored identically as SQL `NULL` — the
  distinction between these categories is not preserved anywhere downstream.
- **All data columns are created as `TEXT`.** In `write_table_to_postgres()`, every
  dynamic column derived from a table's headers is declared as `TEXT` in the
  `CREATE TABLE` statement (only `id`, `year`, `week_number`, `month` have non-TEXT
  types). There is no numeric, date, or boolean typing of ingested data values at the
  Silver layer.
- **Table names come from a header-signature registry, not a fixed schema.** Each
  logical table's name is derived by fingerprinting its sorted, cleaned column names
  (the `signature`) and looking that signature up in (or inserting it into) a
  `table_registry` Postgres table, which maps signatures to generated names like
  `tbl_<source>_<heading>`. Any table whose columns differ even slightly from a
  previously seen table (different column set, different order after cleaning, an extra
  column) gets registered as a new, distinct table. In the existing dump copied to
  `reference/chip_db_dump.sql`, this produced 2,333 separate `CREATE TABLE` statements
  (verified by `grep -c '^CREATE TABLE public\.' reference/chip_db_dump.sql`) rather than
  a small number of canonical, star-schema-style fact/dimension tables.

## How to run the pipeline end to end

Postgres must be reachable for the Silver step; the Bronze step only needs a local
filesystem and SQLite (bundled with Python).

```bash
# 0. From the CHIP_full directory
cd /home/usaid/Desktop/CHIP_full

# 1. (Optional) Acquire raw documents via LlamaCloud, per source.
#    Requires LLAMA_CLOUD_API_KEY (or --api-key) and, for --batch mode, a keys.txt
#    file of one or more API keys in the current directory (or pass --keys-file).
python3 pipeline/acquisition/llamaparse.py --batch /path/to/raw/pdfs \
    -o pipeline/bronze/input/<SOURCE_NAME>

# 2. Ingest raw MD files into the immutable Bronze layer.
#    ingest.py expects input/<SOURCE>/MD/*.md relative to its own directory, i.e.
#    pipeline/bronze/input/<SOURCE>/MD/*.md, and writes to pipeline/bronze/bronze/<source>/md/
#    plus an audit log at pipeline/bronze/bronze/metadata.db.
python3 pipeline/bronze/ingest.py

# 3. (Optional) Sanity-check NIH ingestion counts before running Silver.
#    filter_nih.py looks for bronze/nih/{md,txt} and chip_db_dump.sql next to itself,
#    so run it from pipeline/silver/ once those exist there, or adjust paths.
python3 pipeline/silver/filter_nih.py

# 4. Build the Silver layer in Postgres. Point it at a reachable Postgres instance
#    (defaults shown match the original hardcoded values; override any as needed):
export CHIP_DB_HOST=localhost
export CHIP_DB_PORT=5432
export CHIP_DB_NAME=chip_db
export CHIP_DB_USER=admin
export CHIP_DB_PASSWORD=12345
# CHIP_BASE defaults to this CHIP_full directory; override only if bronze/ data
# lives somewhere else, e.g.:
# export CHIP_BASE=/path/to/dir/containing/bronze
python3 pipeline/silver/parse_silver.py            # process all sources
python3 pipeline/silver/parse_silver.py --source=nih  # or restrict to one source
```

Notes on the wiring above, observed directly from the code (not assumptions):

- `ingest.py`'s `BASE_DIR` is `os.path.dirname(os.path.abspath(__file__))`, i.e. it
  always operates relative to its own location (`pipeline/bronze/`), reading from
  `pipeline/bronze/input/` and writing to `pipeline/bronze/bronze/`.
- `parse_silver.py`'s `BASE_DIR` (after the edit made in this pass) defaults to the
  `CHIP_full/` root and reads from `<CHIP_BASE>/bronze/<source>/md/`. For the two
  scripts to chain together without manual file moves, either set `CHIP_BASE` to
  `pipeline/bronze/` when running step 4, or relocate/symlink
  `pipeline/bronze/bronze/` to `<CHIP_full>/bronze/` — the two scripts were not written
  to share a bronze path by default, and no such linkage was added here per the "change
  nothing else" instruction.
- `filter_nih.py` resolves all its paths (`bronze/nih`, `bronze/metadata.db`,
  `chip_db_dump.sql`) relative to its own directory, so it expects to be run from
  a location where `bronze/` and `chip_db_dump.sql` are siblings.
