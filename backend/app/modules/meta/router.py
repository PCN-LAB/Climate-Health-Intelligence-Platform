from typing import Literal

from fastapi import APIRouter, Query

from app.modules.meta import service

router = APIRouter(tags=["meta"])


@router.get("/api/meta")
def meta(mode: Literal["real", "synthetic"] = Query("real")):
    return service.get_meta(mode)
