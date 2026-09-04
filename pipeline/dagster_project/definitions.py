#!/usr/bin/env python3
"""
pipeline/dagster_project/definitions.py — the single Dagster Definitions object for
CHIP's ingestion/orchestration rebuild (docs/DECISION-ingestion-and-forecast-
architecture.md §1). Load with:

    .venv/bin/dagster asset materialize --select '*' -f pipeline/dagster_project/definitions.py
    .venv/bin/dagster dev -f pipeline/dagster_project/definitions.py

Asset graph (lineage):

    bronze_bulletin_sources ─┐
                             ├─> silver_normalized_bulletins ─┬─> gold_disease_panel ──> gold_disease_panel_typed ─┐
                             │                                ├─> gold_vector_panel                                ├─> forecast_retrain_weekly
                             │                                └─> gold_disease_panel_who_kpk                       │
    bronze_climate_cache ────┴───────────────────────────────────> gold_climate_panel ─────────────────────────────┘

(gold_disease_panel + gold_vector_panel come from one multi_asset -- extract_gold_panel.py
produces both in a single script run; gold_disease_panel_who_kpk is a parallel WHO/KPK
source with the same bronze/silver upstream but no relationship to the main NIH/DHIS
panel; gold_climate_panel has its own bronze->gold path parallel to the bulletin one,
since climate (ERA5 cache) is a structurally different source family.)

forecast_retrain_weekly is scheduled weekly (see assets/forecast.py) and also
materializable on demand.
"""
from dagster import Definitions

from pipeline.dagster_project.assets.bronze import bronze_bulletin_sources, bronze_climate_cache
from pipeline.dagster_project.assets.silver import silver_normalized_bulletins
from pipeline.dagster_project.assets.gold import (
    gold_disease_and_vector_panel,
    gold_disease_panel_typed,
    gold_disease_panel_who_kpk,
    gold_climate_panel,
)
from pipeline.dagster_project.assets.forecast import (
    forecast_retrain_weekly,
    forecast_retrain_job,
    weekly_forecast_schedule,
)

defs = Definitions(
    assets=[
        bronze_bulletin_sources,
        bronze_climate_cache,
        silver_normalized_bulletins,
        gold_disease_and_vector_panel,
        gold_disease_panel_typed,
        gold_disease_panel_who_kpk,
        gold_climate_panel,
        forecast_retrain_weekly,
    ],
    jobs=[forecast_retrain_job],
    schedules=[weekly_forecast_schedule],
)
