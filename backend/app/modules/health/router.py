from typing import Literal

from fastapi import APIRouter, Query

from app.modules.health import service

router = APIRouter(tags=["health"])


@router.get("/api/health")
def health(mode: Literal["real", "synthetic"] = Query("real")):
    return service.get_health(mode)
