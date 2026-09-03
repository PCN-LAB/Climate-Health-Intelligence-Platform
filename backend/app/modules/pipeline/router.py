from typing import Literal

from fastapi import APIRouter, Query

from app.modules.pipeline import service

router = APIRouter(tags=["pipeline"])


@router.get("/api/pipeline/censoring-by-category")
def censoring_by_category_endpoint(mode: Literal["real", "synthetic"] = Query("real")):
    return service.get_censoring_by_category(mode)
