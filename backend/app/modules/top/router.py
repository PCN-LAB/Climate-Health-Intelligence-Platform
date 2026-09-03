from typing import Literal

from fastapi import APIRouter, Query

from app.modules.top import service

router = APIRouter(tags=["top"])


@router.get("/api/top")
def top_endpoint(
    category: str = Query(...),
    epiweek: str = Query(...),
    limit: int = Query(10),
    source: str | None = Query(None, description="Filter to one source (e.g. 'PITB-DSS', 'NIH'); omit for all sources combined."),
    mode: Literal["real", "synthetic"] = Query("real", description="'real' (default) is the actual gappy surveillance data; 'synthetic' is a complete, gap-free demo dataset."),
):
    return service.get_top(category, epiweek, limit, source, mode)
