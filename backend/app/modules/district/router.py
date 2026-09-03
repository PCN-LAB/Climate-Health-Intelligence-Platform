from typing import Literal

from fastapi import APIRouter, Query

from app.modules.district import service

router = APIRouter(tags=["district"])


@router.get("/api/district/{pcode}")
def district_endpoint(pcode: str, mode: Literal["real", "synthetic"] = Query("real")):
    return service.get_district(pcode, mode)
