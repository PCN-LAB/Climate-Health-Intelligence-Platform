#!/usr/bin/env python3
"""
Bronze-stage Dagster assets.

CHIP's real "bronze" layer, as verified by reading the actual scripts (not just
HANDOFF.md's table), is `Data_sources_1/<SOURCE>/{MD,out/MD}/` -- read-only landed
bulletin files -- plus `pipeline/climate/cache/*.json` (ERA5 daily cache written by
`pipeline/climate/fetch_era5.py`). `pipeline/gold/extract_gold_panel.py` reads
DIRECTLY from `Data_sources_1/`; it does not consume anything `pipeline/bronze/
ingest.py` produces.

`pipeline/bronze/ingest.py` (the only script actually living under `pipeline/bronze/`)
is a *different*, disconnected design: it copies files from `pipeline/bronze/input/`
(a landing folder that does not exist on this machine) into `pipeline/bronze/<source>/
md/` with SHA-256 dedup, logged to its own `pipeline/bronze/metadata.db`. Nothing
downstream reads that copy -- it is a legacy/vestigial ingestion path from an earlier
design (confirmed: `pipeline/bronze/input/` and `pipeline/bronze/bronze/` do not exist
on disk, and `pipeline/silver/parse_silver.py`, the only consumer of that layout, needs
`psycopg2`/PostgreSQL, neither of which is installed here). We do NOT wrap ingest.py or
parse_silver.py as-is, because doing so would either no-op (empty input dir) or hard
fail (no Postgres) and would not reflect what the pipeline that actually produces the
247,547-row gold panel does.

Instead, these bronze assets do the honest equivalent for the *real* bronze layer: for
each source, take a `file_set` inventory (path, mtime, size) of what's actually on disk,
diff it against the ledger's last watermark to report what's new since last run (the
decision doc's "determine what's new since the ledger's last watermark" bounded-batch-
drain pattern), and record the watermark. No file copying happens -- there is exactly
one on-disk copy of these bulletins already (`Data_sources_1/`), and duplicating ~60MB
of already-read-only archival files into a second "bronze" copy would burn disk for
zero consumers, which matters on this machine (41GB free).
"""
import sys
from pathlib import Path

from dagster import AssetExecutionContext, MaterializeResult, MetadataValue, asset

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from pipeline.ingest_state import ledger  # noqa: E402
from pipeline.dagster_project.script_runner import import_module_from_path  # noqa: E402

GOLD_DIR = REPO_ROOT / "pipeline" / "gold"
CLIMATE_CACHE_DIR = REPO_ROOT / "pipeline" / "climate" / "cache"

# Load extract_gold_panel.py as a module (top-level code only -- constants + function
# defs, no main()) purely to read its SOURCE_MD_DIRS mapping, so this asset's notion of
# "the bulletin sources" can never silently drift from what the gold extractor actually
# scans.
_egp = import_module_from_path("chip_extract_gold_panel", GOLD_DIR / "extract_gold_panel.py")
SOURCE_MD_DIRS: dict[str, list[str]] = _egp.SOURCE_MD_DIRS


@asset(group_name="bronze", description=(
    "File-set inventory + ledger watermark for the bulletin bronze sources "
    "(NIH, DHIS, WHO, PITB-DSS, AJK, KPK, Punjab Health Week) that "
    "extract_gold_panel.py reads directly from Data_sources_1/. No copying -- "
    "this is a bounded-batch-drain scan + ledger update, per decision doc §1.2."
))
def bronze_bulletin_sources(context: AssetExecutionContext) -> MaterializeResult:
    total_files = 0
    total_new = 0
    total_modified = 0
    per_source = {}

    for source, dirs in SOURCE_MD_DIRS.items():
        source_id = f"bronze:{source}"
        previous = ledger.get_watermark(source_id)
        prev_cursor = previous["cursor_value"] if previous else None

        current_cursor = ledger.scan_file_set(dirs, extensions=(".md",))
        diff = ledger.diff_file_sets(prev_cursor, current_cursor)

        ledger.upsert_watermark(
            source_id=source_id,
            cursor_type="file_set",
            cursor_value=current_cursor,
            notes={
                "dirs_scanned": [str(d) for d in dirs],
                **diff,
            },
        )

        context.log.info(
            f"[bronze:{source}] {current_cursor['file_count']} files on disk "
            f"(+{diff['new_count']} new, ~{diff['modified_count']} modified since last "
            f"watermark)"
        )
        total_files += current_cursor["file_count"]
        total_new += diff["new_count"]
        total_modified += diff["modified_count"]
        per_source[source] = current_cursor["file_count"]

    return MaterializeResult(
        metadata={
            "total_files": MetadataValue.int(total_files),
            "new_files_since_last_watermark": MetadataValue.int(total_new),
            "modified_files_since_last_watermark": MetadataValue.int(total_modified),
            "files_per_source": MetadataValue.json(per_source),
        }
    )


@asset(group_name="bronze", description=(
    "File-set inventory + ledger watermark for the ERA5 daily-cache bronze layer "
    "(pipeline/climate/cache/*.json, written by fetch_era5.py). Same file-set-cursor "
    "treatment as the bulletin sources -- fetch_era5.py already has its own resumable "
    "on-disk cache, so this asset observes it rather than re-implementing caching."
))
def bronze_climate_cache(context: AssetExecutionContext) -> MaterializeResult:
    source_id = "bronze:climate_era5_cache"
    previous = ledger.get_watermark(source_id)
    prev_cursor = previous["cursor_value"] if previous else None

    current_cursor = ledger.scan_file_set([CLIMATE_CACHE_DIR], extensions=(".json",))
    diff = ledger.diff_file_sets(prev_cursor, current_cursor)

    ledger.upsert_watermark(
        source_id=source_id,
        cursor_type="file_set",
        cursor_value=current_cursor,
        notes={"dir_scanned": str(CLIMATE_CACHE_DIR), **diff},
    )
    context.log.info(
        f"[bronze:climate_era5_cache] {current_cursor['file_count']} cached district "
        f"files (+{diff['new_count']} new since last watermark)"
    )
    return MaterializeResult(
        metadata={
            "total_cache_files": MetadataValue.int(current_cursor["file_count"]),
            "new_files_since_last_watermark": MetadataValue.int(diff["new_count"]),
        }
    )
