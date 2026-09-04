from fastapi import APIRouter, Query

from app.modules.forecast import service

router = APIRouter(tags=["forecast"])

# Deliberately NO `mode: Literal["real", "synthetic"] = Query(...)` parameter
# on any endpoint here, unlike every other app/modules/*/router.py — see
# service.py's module docstring. These models only exist in one trained
# flavor (synthetic-only) right now, so there is nothing for a real/
# synthetic toggle to switch between; silently obeying the app's global
# mode toggle would misrepresent that.


@router.get("/api/forecast/risk-scan")
def risk_scan_endpoint(
    district: str | None = Query(None, description="District pcode, e.g. 'PK101'. Defaults to the first district (alphabetical) if omitted."),
    epiweek: str | None = Query(None, description="e.g. '2026-W31'. Defaults to the latest week the synthetic climate panel covers if omitted."),
):
    return service.get_risk_scan(district, epiweek)


@router.get("/api/forecast/disease")
def disease_endpoint(
    category: str = Query(..., description="One of: dengue, malaria, cholera, ari."),
    epiweek: str | None = Query(None, description="e.g. '2026-W31'. Defaults to the latest week the synthetic climate panel covers if omitted."),
    horizon_weeks: int = Query(4, ge=1, le=8, description="How many weeks ahead (including the requested week) to project, capped by how much of the synthetic panel remains after `epiweek`."),
):
    return service.get_disease_forecast(category, epiweek, horizon_weeks)


@router.get("/api/forecast/validation")
def validation_endpoint():
    return service.get_validation_report()
