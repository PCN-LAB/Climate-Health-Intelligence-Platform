#!/usr/bin/env python3
"""
Forecast-retraining Dagster asset + weekly schedule.

Per the task brief: `pipeline/forecast/retrain_weekly.py` is being built by a separate,
parallel worker and "MAY NOT EXIST YET when you start." This asset must therefore:
  - invoke it via subprocess at the exact path `.venv/bin/python pipeline/forecast/
    retrain_weekly.py` (no required args, exit 0 on success -- per that worker's spec),
  - treat "file not found" as a clear, logged warning that does NOT fail the asset (so
    materializing the whole graph before that script lands doesn't break bronze/silver/
    gold), and
  - sit downstream of the gold panel assets in the lineage graph (disease, vector,
    climate -- the model's declared inputs per docs/DECISION-ingestion-and-forecast-
    architecture.md §2.3/§2.8, which reads the canonical district x epiweek x category
    shape off the gold fact tables).

This file does NOT build or modify anything under pipeline/forecast/ -- that is
explicitly out of scope (task brief: "Do not build or modify anything under
pipeline/forecast/ yourself -- that's the other worker's scope entirely").
"""
import sys
from pathlib import Path

from dagster import (
    AssetExecutionContext,
    MaterializeResult,
    MetadataValue,
    ScheduleDefinition,
    asset,
    define_asset_job,
)

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from pipeline.ingest_state import ledger  # noqa: E402
from pipeline.dagster_project.script_runner import run_script  # noqa: E402

RETRAIN_SCRIPT = REPO_ROOT / "pipeline" / "forecast" / "retrain_weekly.py"


@asset(
    group_name="forecast",
    deps=["gold_disease_panel", "gold_vector_panel", "gold_climate_panel"],
    description=(
        "Invokes pipeline/forecast/retrain_weekly.py (owned by a separate worker; may "
        "not exist yet -- handled gracefully, see module docstring). Downstream of all "
        "three gold panel assets per the model's declared district x epiweek x category "
        "input contract (decision doc §2.8)."
    ),
)
def forecast_retrain_weekly(context: AssetExecutionContext) -> MaterializeResult:
    result = run_script(RETRAIN_SCRIPT, timeout=3600)

    if not result.script_found:
        msg = (
            f"pipeline/forecast/retrain_weekly.py not found at {RETRAIN_SCRIPT} -- "
            "this is expected until the parallel worker building it lands the file. "
            "Skipping forecast retraining this run; the asset graph continues "
            "normally. Re-materialize this asset once the script exists."
        )
        context.log.warning(msg)
        ledger.upsert_watermark(
            source_id="forecast:retrain_weekly",
            cursor_type="script_invocation",
            cursor_value={"script": str(RETRAIN_SCRIPT), "exit_code": None},
            notes={"status": "skipped_script_not_found"},
        )
        return MaterializeResult(metadata={"status": MetadataValue.text("skipped: script not found")})

    if not result.ok:
        context.log.error(
            f"retrain_weekly.py exited with code {result.exit_code}\n"
            f"stderr (tail): {(result.stderr or '')[-4000:]}"
        )
        ledger.upsert_watermark(
            source_id="forecast:retrain_weekly",
            cursor_type="script_invocation",
            cursor_value={"script": str(RETRAIN_SCRIPT), "exit_code": result.exit_code,
                          "duration_s": result.duration_s},
            notes={"status": "failed"},
        )
        raise RuntimeError(f"retrain_weekly.py exited with code {result.exit_code}")

    ledger.upsert_watermark(
        source_id="forecast:retrain_weekly",
        cursor_type="script_invocation",
        cursor_value={"script": str(RETRAIN_SCRIPT), "exit_code": 0, "duration_s": result.duration_s},
        notes={"status": "ok"},
    )
    context.log.info(f"retrain_weekly.py completed OK in {result.duration_s:.1f}s")
    return MaterializeResult(
        metadata={"status": MetadataValue.text("ok"), "duration_s": MetadataValue.float(result.duration_s)}
    )


forecast_retrain_job = define_asset_job(
    name="forecast_retrain_job",
    selection=[forecast_retrain_weekly],
)

# Weekly cadence: disease transmission / surveillance reporting is weekly-grain (per
# decision doc §2.1 -- "no decision-value in scoring faster"); Monday 03:00 gives the
# rest of the graph (bronze/silver/gold) a head start if ever chained in one schedule.
# This definition existing and being materializable on demand is what the task brief
# requires -- it does not need a live cron daemon running in this session.
weekly_forecast_schedule = ScheduleDefinition(
    name="weekly_forecast_retrain_schedule",
    job=forecast_retrain_job,
    cron_schedule="0 3 * * 1",
)
