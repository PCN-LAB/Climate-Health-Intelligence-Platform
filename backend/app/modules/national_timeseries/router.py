from typing import Literal

from fastapi import APIRouter, Query

from app.modules.national_timeseries import service

router = APIRouter(tags=["national-timeseries"])


@router.get("/api/national-timeseries")
def national_timeseries_endpoint(
    category: str = Query(...),
    mode: Literal["real", "synthetic"] = Query("real"),
):
    return service.get_national_timeseries(category, mode)
