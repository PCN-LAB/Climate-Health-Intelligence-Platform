"""Fit L1 (seasonal-naive) and L2 (censored NB-GLM, dual-lag cross-basis)
for the four diseases with defined lag windows (decision-doc §2.2/§2.6):
dengue, malaria, cholera, ARI.

Disease -> category_raw mapping (closest available canonical surveillance
category in the 53-category synthetic panel; the panel has no generic
"Cholera" or "ARI" category, only the surface forms NIH actually publishes):
    dengue  -> "Dengue"
    malaria -> "Malaria"
    cholera -> "AWD"   ("AWD (Acute Watery Diarrhoea / Suspected Cholera)")
    ari     -> "SARI"  ("SARI (Severe Acute Respiratory Infection/Illness)")

Trains on the DISTORTED synthetic panel only
(gold_disease_panel_synthetic_distorted.parquet) — never on the ground
truth. Climate features come from gold_climate_panel_synthetic.parquet,
which structurally bounds the usable history to ~292 weeks (2020-W53 to
2026-W20-ish overlap) even though the disease panel itself runs from
2015-W03 — same "climate-disease overlap is the short pole" constraint
noted in GROUNDING-AUDIT.md §5.

Saves, per disease, under pipeline/forecast/models/:
    <disease>_l2.joblib        -- the fitted CensoredNBGLM + feature config
    <disease>_l1.joblib        -- the seasonal-naive lookup table
    <disease>_model_card.json  -- decision-doc §2.6 model card
"""
from __future__ import annotations

import os
# Must precede numpy/scipy import: the censored-NB MLE calls BLAS-backed
# matrix ops thousands of times inside scipy.optimize's numerical-gradient
# loop; each call is tiny (46k rows x ~20 cols) but a multi-threaded BLAS
# still pays thread-spawn overhead per call, which dominated wall-clock time
# badly in testing (a single-disease fit went from ~90s to well over 5
# minutes with default multi-threading). Force single-threaded BLAS.
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import json
import sys
import time
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.forecast import config
from pipeline.forecast.features import build_feature_matrix
from pipeline.forecast.censored_nb import CensoredNBGLM
from pipeline.forecast.baseline import fit_seasonal_naive


def load_gazetteer() -> pd.DataFrame:
    gaz = pd.read_csv(config.DISTRICT_GAZETTEER)[["pcode", "district_en", "province_en", "population"]]
    med_by_prov = gaz.groupby("province_en")["population"].transform("median")
    gaz["population"] = gaz["population"].fillna(med_by_prov)
    gaz["population"] = gaz["population"].fillna(gaz["population"].median())
    return gaz


def load_climate() -> pd.DataFrame:
    clim = pd.read_parquet(config.CLIMATE_PANEL_SYNTHETIC)
    drop_cols = ["district_en", "province_en", "epi_year", "epi_week",
                 "week_start_date", "days_covered"]
    return clim.drop(columns=[c for c in drop_cols if c in clim.columns])


def prepare_disease_data(disease_key: str, panel_all: pd.DataFrame,
                          climate: pd.DataFrame, gaz: pd.DataFrame) -> pd.DataFrame:
    cat = config.DISEASE_CATEGORY[disease_key]
    panel = panel_all[panel_all["category_raw"] == cat].copy()
    if panel.empty:
        raise ValueError(f"no rows for category_raw={cat!r} in distorted panel")

    panel = panel.merge(
        gaz, left_on="district_raw", right_on="district_en", how="left", validate="many_to_one"
    )
    n_unmapped = panel["pcode"].isna().sum()
    if n_unmapped:
        raise AssertionError(f"{disease_key}: {n_unmapped} rows failed district->pcode mapping")

    merged = panel.merge(climate, on=["pcode", "epiweek_id"], how="inner")
    if merged.empty:
        raise ValueError(f"{disease_key}: no overlap between disease and climate panels")
    merged["epi_week"] = merged["epi_week"].astype(int)
    merged["province"] = merged["province_en"]
    return merged


def fit_one_disease(disease_key: str, panel_all: pd.DataFrame,
                     climate: pd.DataFrame, gaz: pd.DataFrame) -> dict:
    t0 = time.time()
    print(f"\n=== {disease_key} ({config.DISEASE_CATEGORY[disease_key]}) ===")
    data = prepare_disease_data(disease_key, panel_all, climate, gaz)
    n_rows = len(data)
    n_reported = int((data.value_status.isin(["reported", "zero"])).sum())
    n_censored = int((data.value_status == "rank_censored").sum())
    n_nr = int((data.value_status == "not_reported").sum())
    print(f"  rows={n_rows} reported/zero={n_reported} "
          f"({n_reported/n_rows:.1%}) rank_censored={n_censored} "
          f"({n_censored/n_rows:.1%}) not_reported={n_nr} ({n_nr/n_rows:.1%})")

    lag_windows = config.LAG_WINDOWS[disease_key]
    fm = build_feature_matrix(data, data, lag_windows)   # climate cols already merged into `data`
    X = fm["X"]
    offset = fm["log_pop_offset"]
    y = data["value"].to_numpy(dtype=float)
    status = data["value_status"].to_numpy()
    upper_bound = data["upper_bound"].to_numpy(dtype=float)

    # ---- L1: seasonal-naive, always computed, never skipped ----
    l1_lookup = fit_seasonal_naive(data)

    # ---- L2: censored NB-GLM ----
    model = CensoredNBGLM()
    model.fit(X, offset, y, status, upper_bound, feature_names=fm["feature_names"])
    print(f"  L2 fit: success={model.fit_result_['success']} "
          f"alpha={model.alpha_:.4f} nll={model.fit_result_['nll']:.1f} "
          f"({time.time()-t0:.1f}s)")

    config.MODELS_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(
        {"model": model, "standardization": fm["standardization"],
         "lag_config_used": fm["lag_config_used"], "feature_names": fm["feature_names"]},
        config.MODELS_DIR / f"{disease_key}_l2.joblib",
    )
    joblib.dump(l1_lookup, config.MODELS_DIR / f"{disease_key}_l1.joblib")

    card = {
        "disease": disease_key,
        "category_raw": config.DISEASE_CATEGORY[disease_key],
        "fit_timestamp_utc": pd.Timestamp.utcnow().isoformat(),
        "data_vintage": {
            "disease_panel": str(config.DISTORTED_DISEASE_PANEL.name),
            "climate_panel": str(config.CLIMATE_PANEL_SYNTHETIC.name),
            "mode": "synthetic (distorted)",
        },
        "feature_config": {
            "lag_windows_weeks": lag_windows,
            "spline_df": {v: config.SPLINE_DF.get(l, None)
                          for v, l in lag_windows.items() if l is not None},
            "seasonal_harmonics": config.N_SEASONAL_HARMONICS,
            "district_effect_proxy": "province fixed effect (7 levels) — "
                                      "see features.py docstring for why not "
                                      "full per-district (164) effects",
            "ridge_lambda": model.ridge_lambda_,
        },
        "coverage_at_fit_time": {
            "n_rows": n_rows,
            "n_reported_or_zero": n_reported,
            "n_rank_censored": n_censored,
            "n_not_reported": n_nr,
            "reported_frac": n_reported / n_rows,
            "rank_censored_frac": n_censored / n_rows,
        },
        "l2_fit": model.fit_result_,
        "l2_alpha": model.alpha_,
    }
    with open(config.MODELS_DIR / f"{disease_key}_model_card.json", "w") as fh:
        json.dump(card, fh, indent=2, default=str)

    return {"disease": disease_key, "card": card, "n_rows": n_rows}


def fit_all(diseases=None) -> list[dict]:
    diseases = diseases or list(config.DISEASE_CATEGORY.keys())
    print(f"loading distorted panel: {config.DISTORTED_DISEASE_PANEL}")
    panel_all = pd.read_parquet(config.DISTORTED_DISEASE_PANEL)
    climate = load_climate()
    gaz = load_gazetteer()

    results = []
    for d in diseases:
        try:
            results.append(fit_one_disease(d, panel_all, climate, gaz))
        except Exception as exc:
            print(f"  FAILED to fit {d}: {exc}")
            results.append({"disease": d, "error": str(exc)})
    return results


if __name__ == "__main__":
    fit_all()
