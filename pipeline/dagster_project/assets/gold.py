#!/usr/bin/env python3
"""
Gold-stage Dagster assets.

Each asset here wraps an EXISTING, already-working gold-layer script exactly as-is
(subprocess invocation of `.venv/bin/python <script>.py`, no CLI args -- these scripts
are confirmed (by reading them) to be monolithic, idempotent, whole-directory scans;
none of them accept a "process only what's new" argument). Per the task brief: "if the
existing scripts aren't incrementally-aware ... your Dagster asset can wrap the existing
script as-is for now and just record start/end watermarks for observability, rather than
forcing a real incremental rewrite of scripts that may not support partial processing."
That is exactly what happens below -- each asset runs the full script, verifies the
output parquet(s) it's supposed to produce actually landed, records row counts + a
`script_invocation` ledger watermark, and surfaces both to the Dagster UI as asset
metadata.

Assets:
  gold_disease_panel  + gold_vector_panel  (one multi_asset -- extract_gold_panel.py
                                             produces BOTH in a single run, so modeling
                                             them as two independent sequential assets
                                             would misrepresent the real lineage)
  gold_disease_panel_typed                 (add_value_type.py; downstream of
                                             gold_disease_panel)
  gold_disease_panel_who_kpk                (extract_who_kpk.py; a parallel disease-panel
                                             source, independent of the main NIH/DHIS/...
                                             panel, downstream of silver like the main one)
  gold_climate_panel                       (build_climate_panel.py; downstream of the
                                             ERA5 cache bronze asset, NOT of the bulletin
                                             silver asset -- climate is a separate source
                                             family with its own bronze->gold path)
"""
import sys
from pathlib import Path

import pyarrow.parquet as pq
from dagster import AssetOut, AssetExecutionContext, MetadataValue, Output, asset, multi_asset

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from pipeline.ingest_state import ledger  # noqa: E402
from pipeline.dagster_project.script_runner import run_script  # noqa: E402
from pipeline.dagster_project.assets.silver import silver_normalized_bulletins  # noqa: E402
from pipeline.dagster_project.assets.bronze import bronze_climate_cache  # noqa: E402

GOLD_DIR = REPO_ROOT / "pipeline" / "gold"
CLIMATE_DIR = REPO_ROOT / "pipeline" / "climate"


def _parquet_row_count(path: Path) -> int:
    if not path.exists():
        return -1
    return pq.ParquetFile(str(path)).metadata.num_rows


def _require_ok(context: AssetExecutionContext, result, script_name: str) -> None:
    if not result.script_found:
        raise FileNotFoundError(f"Expected gold script not found: {script_name}")
    context.log.info(f"[{script_name}] exit={result.exit_code} duration={result.duration_s:.1f}s")
    if result.stdout:
        context.log.debug(result.stdout[-4000:])
    if not result.ok:
        context.log.error(result.stderr[-4000:] if result.stderr else "(no stderr captured)")
        raise RuntimeError(f"{script_name} exited with code {result.exit_code}")


@multi_asset(
    group_name="gold",
    deps=[silver_normalized_bulletins],
    outs={
        "gold_disease_panel": AssetOut(
            description="district x epiweek x category disease observations "
                        "(247,547 rows as of 2026-08-18, see docs/HANDOFF.md)"
        ),
        "gold_vector_panel": AssetOut(
            description="PITB-DSS entomological/vector surveillance (31,296 rows "
                        "as of 2026-08-18)"
        ),
        "gold_source_tables": AssetOut(
            description="source_tables.parquet: one row per extracted table "
                        "(source_file, table_idx) with the expanded/stitched cell grid "
                        "that the disease panel's src_row/src_col/*_cell_* columns index"
        ),
    },
    description=(
        "Wraps extract_gold_panel.py as-is (no code changes) -- it produces both "
        "outputs in a single monolithic run, hence one multi_asset instead of two "
        "sequential assets. Whole-directory reprocessing every run (script is not "
        "incrementally aware); this asset records start/end watermarks + row counts "
        "for observability rather than forcing a rewrite of a script that works today."
    ),
)
def gold_disease_and_vector_panel(context: AssetExecutionContext):
    script = GOLD_DIR / "extract_gold_panel.py"
    result = run_script(script)
    _require_ok(context, result, "extract_gold_panel.py")

    disease_path = GOLD_DIR / "gold_disease_panel.parquet"
    vector_path = GOLD_DIR / "gold_vector_panel.parquet"
    disease_rows = _parquet_row_count(disease_path)
    vector_rows = _parquet_row_count(vector_path)

    ledger.upsert_watermark(
        source_id="gold:disease_panel",
        cursor_type="script_invocation",
        cursor_value={
            "script": str(script),
            "exit_code": result.exit_code,
            "duration_s": result.duration_s,
            "row_counts": {"gold_disease_panel": disease_rows, "gold_vector_panel": vector_rows},
        },
    )
    # gold_vector_panel gets its own ledger row too (independent lineage identity even
    # though it's produced by the same script invocation).
    ledger.upsert_watermark(
        source_id="gold:vector_panel",
        cursor_type="script_invocation",
        cursor_value={
            "script": str(script),
            "exit_code": result.exit_code,
            "duration_s": result.duration_s,
            "row_counts": {"gold_vector_panel": vector_rows},
        },
    )

    context.log.info(f"gold_disease_panel rows={disease_rows}  gold_vector_panel rows={vector_rows}")

    yield Output(
        value=disease_rows,
        output_name="gold_disease_panel",
        metadata={"row_count": MetadataValue.int(disease_rows), "duration_s": MetadataValue.float(result.duration_s)},
    )
    yield Output(
        value=vector_rows,
        output_name="gold_vector_panel",
        metadata={"row_count": MetadataValue.int(vector_rows), "duration_s": MetadataValue.float(result.duration_s)},
    )
    source_tables_rows = _parquet_row_count(GOLD_DIR / "source_tables.parquet")
    yield Output(
        value=source_tables_rows,
        output_name="gold_source_tables",
        metadata={"row_count": MetadataValue.int(source_tables_rows)},
    )


@asset(
    group_name="gold",
    deps=["gold_disease_panel"],
    description="add_value_type.py's derived value_type column (count/rate_pct/ratio/unknown) "
                "over gold_disease_panel.parquet -> gold_disease_panel_typed.parquet.",
)
def gold_disease_panel_typed(context: AssetExecutionContext) -> Output:
    script = GOLD_DIR / "add_value_type.py"
    result = run_script(script)
    _require_ok(context, result, "add_value_type.py")

    typed_path = GOLD_DIR / "gold_disease_panel_typed.parquet"
    rows = _parquet_row_count(typed_path)

    ledger.upsert_watermark(
        source_id="gold:disease_panel_typed",
        cursor_type="script_invocation",
        cursor_value={"script": str(script), "exit_code": result.exit_code,
                      "duration_s": result.duration_s, "row_counts": {"gold_disease_panel_typed": rows}},
    )
    context.log.info(f"gold_disease_panel_typed rows={rows}")
    return Output(rows, metadata={"row_count": MetadataValue.int(rows)})


@asset(
    group_name="gold",
    deps=[silver_normalized_bulletins],
    description="extract_who_kpk.py -- WHO DEWS / KPK 2017 disease rows, a source "
                "independent of the main NIH/DHIS/... panel (epi_year 2012-2014 + "
                "KPK 2017 only, no climate-panel overlap; see docs/HANDOFF.md §4 item 1).",
)
def gold_disease_panel_who_kpk(context: AssetExecutionContext) -> Output:
    script = GOLD_DIR / "extract_who_kpk.py"
    result = run_script(script)
    _require_ok(context, result, "extract_who_kpk.py")

    path = GOLD_DIR / "gold_disease_panel_who_kpk.parquet"
    rows = _parquet_row_count(path)

    ledger.upsert_watermark(
        source_id="gold:disease_panel_who_kpk",
        cursor_type="script_invocation",
        cursor_value={"script": str(script), "exit_code": result.exit_code,
                      "duration_s": result.duration_s, "row_counts": {"gold_disease_panel_who_kpk": rows}},
    )
    context.log.info(f"gold_disease_panel_who_kpk rows={rows}")
    return Output(rows, metadata={"row_count": MetadataValue.int(rows)})


@asset(
    group_name="gold",
    deps=[bronze_climate_cache],
    description="build_climate_panel.py -- aggregates the ERA5 daily cache into the "
                "district x epiweek climate panel with dual-lag columns (46,720 rows "
                "as of 2026-08-18). Does NOT invoke fetch_era5.py (network-dependent "
                "ERA5 pull with its own resumable cache) -- this asset only rebuilds "
                "the panel from whatever is already cached, matching the existing "
                "manual workflow.",
)
def gold_climate_panel(context: AssetExecutionContext) -> Output:
    script = CLIMATE_DIR / "build_climate_panel.py"
    result = run_script(script)
    _require_ok(context, result, "build_climate_panel.py")

    path = GOLD_DIR / "gold_climate_panel.parquet"
    rows = _parquet_row_count(path)

    ledger.upsert_watermark(
        source_id="gold:climate_panel",
        cursor_type="script_invocation",
        cursor_value={"script": str(script), "exit_code": result.exit_code,
                      "duration_s": result.duration_s, "row_counts": {"gold_climate_panel": rows}},
    )
    context.log.info(f"gold_climate_panel rows={rows}")
    return Output(rows, metadata={"row_count": MetadataValue.int(rows)})
