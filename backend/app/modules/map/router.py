from typing import Literal

from fastapi import APIRouter, Query

from app.modules.map import service

router = APIRouter(tags=["map"])


@router.get("/api/map")
def map_endpoint(
    category: str = Query(...),
    epiweek: str = Query(...),
    source: str | None = Query(None, description="Filter to one source (e.g. 'PITB-DSS', 'NIH'); omit for all sources combined."),
    mode: Literal["real", "synthetic"] = Query("real", description="'real' (default) is the actual gappy surveillance data; 'synthetic' is a complete, gap-free demo dataset."),
):
    return service.get_map(category, epiweek, source, mode)
