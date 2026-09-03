from typing import Literal

from fastapi import APIRouter, Query

from app.modules.trends import service

router = APIRouter(tags=["trends"])


@router.get("/api/trends/climate-threshold")
def climate_threshold_endpoint(
    metric: str = Query(..., description="One of the climate_dim columns, e.g. 'precip_sum_mm' -- validated against an allow-list in service.py, never interpolated raw."),
    op: Literal["gt", "gte", "lt", "lte"] = Query(...),
    value: float = Query(..., description="Threshold to compare the metric against."),
    epiweek: str = Query(..., description="e.g. '2024-W21'"),
    category: str = Query(..., description="Disease/syndrome category id, e.g. 'dengue'."),
    mode: Literal["real", "synthetic"] = Query("real", description="'real' (default) is the actual gappy surveillance data; 'synthetic' is a complete, gap-free demo dataset."),
):
    return service.get_climate_threshold(metric, op, value, epiweek, category, mode)
