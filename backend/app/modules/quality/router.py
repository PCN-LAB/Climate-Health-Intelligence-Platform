from typing import Literal

from fastapi import APIRouter, Query

from app.modules.quality import service

router = APIRouter(tags=["quality"])


@router.get("/api/quality")
def quality_endpoint(mode: Literal["real", "synthetic"] = Query("real")):
    return service.get_quality(mode)
