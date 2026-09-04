"""Static config for the forecast layer: disease scope, lag windows,
canonical file paths.

Lag windows are copied verbatim from
docs/architecture_v1/architecture/subsystems/05-analytics-forecasting-alerting.md
§2.2's table (reproduced in decision-doc §2.2) — the dual-lag fix this whole
module exists to demonstrate: precipitation and temperature NEVER share one
lag window, and each disease gets its own biology-informed window.
"""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
GOLD_SYNTHETIC_DIR = ROOT / "pipeline" / "gold_synthetic"
GOLD_DIR = ROOT / "pipeline" / "gold"
GEO_DIR = ROOT / "geo"
FORECAST_DIR = ROOT / "pipeline" / "forecast"
MODELS_DIR = FORECAST_DIR / "models"

DISTORTED_DISEASE_PANEL = GOLD_SYNTHETIC_DIR / "gold_disease_panel_synthetic_distorted.parquet"
CENSORING_GROUND_TRUTH = GOLD_SYNTHETIC_DIR / "synthetic_censoring_ground_truth.parquet"
CLIMATE_PANEL_SYNTHETIC = GOLD_SYNTHETIC_DIR / "gold_climate_panel_synthetic.parquet"
DISTRICT_GAZETTEER = GEO_DIR / "district_gazetteer.csv"

# category_raw string in the gold disease panel that stands in for each
# named disease. Chosen as the closest available canonical surveillance
# category (see pipeline/forecast/README-mapping note in fit_models.py
# docstring for why each was picked).
DISEASE_CATEGORY = {
    "dengue": "Dengue",
    "malaria": "Malaria",
    "cholera": "AWD",           # "AWD (Acute Watery Diarrhoea / Suspected Cholera)"
    "ari": "ALRI <5 years",     # "SARI" was tried first but is rank_censored in
                                # 100% of the climate-joinable window (never
                                # cracks any district-week's top-10 in the
                                # synthetic DGP — baseline median 5, near the
                                # bottom of 53 categories), which makes the
                                # censored likelihood fully unidentified (no
                                # observed row ever anchors mu). "ALRI <5
                                # years" (Acute Lower Respiratory Infection,
                                # under-5s — a standard ARI-surveillance
                                # category) has 33% reported in the same
                                # window and gives a genuinely fittable,
                                # non-degenerate model. Noted explicitly in
                                # the deliverable-3 report.
}

# Disease-specific climate lag windows (max lag, inclusive, in weeks).
# `None` means that climate variable is NOT used for that disease — the
# literal dual-lag-bug fix: precip and temp windows are independent and
# never assumed equal.
LAG_WINDOWS = {
    "dengue":  {"precip": 12, "temp": 12},
    "malaria": {"precip": 12, "temp": 12},
    "cholera": {"precip": 4,  "temp": 4},
    "ari":     {"precip": None, "temp": 3},
}

# Natural-cubic-spline degrees of freedom for the lag-response basis, per
# variable window. Kept small for short windows (few lag points available)
# to avoid an over-parameterized/near-singular basis.
SPLINE_DF = {
    12: 5,
    4: 3,
    3: 3,
}

CLIMATE_VAR_BASE_COL = {"precip": "precip_sum_mm", "temp": "temp_mean"}
CLIMATE_VAR_LAG_COL = {"precip": "precip_sum_mm_lag_{k}w", "temp": "temp_mean_lag_{k}w"}

N_SEASONAL_HARMONICS = 2   # sin/cos pairs for week-of-year cyclic seasonality
EPIWEEK_PERIOD = 52.1775   # mean weeks/year (365.25/7), for cyclic seasonal terms

RNG_SEED = 20260904
