from typing import Literal

from fastapi import APIRouter, Query

from app.modules.timeseries import service

router = APIRouter(tags=["timeseries"])


@router.get("/api/timeseries")
def timeseries_endpoint(
    pcode: str = Query(...),
    category: str = Query(...),
    source: str | None = Query(None, description="Filter to one source (e.g. 'PITB-DSS', 'NIH'); omit for all sources combined."),
    mode: Literal["real", "synthetic"] = Query("real", description="'real' (default) is the actual gappy surveillance data; 'synthetic' is a complete, gap-free demo dataset."),
):
    return service.get_timeseries(pcode, category, source, mode)
