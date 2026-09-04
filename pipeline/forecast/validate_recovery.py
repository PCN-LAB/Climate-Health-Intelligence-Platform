"""Ground-truth recovery validation (decision-doc §2.5 step 3(b) / §2.4
point 3) — THE key deliverable of the synthetic-data phase.

For each fitted L2 model, join its corrected estimate (E[X|covariates] =
mu at that row, from the censored-NB fit) for every rank_censored cell back
against `synthetic_censoring_ground_truth.parquet`'s withheld true value —
the ONLY place in this codebase that file is read. Report correlation and
RMSE between the corrected estimate and the true value, restricted to
rank_censored cells, contrasted against the naive "treat rank_censored as
zero" approach (the literal real-world failure mode flagged in
docs/FINDING-rank-censoring.md: `COALESCE(value, 0)`).

This file must never be imported by fit_models.py / features.py /
censored_nb.py — the ground truth stays out of the training path.
"""
from __future__ import annotations

import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from scipy.stats import pearsonr, spearmanr

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.forecast import config
from pipeline.forecast.fit_models import (
    load_climate, load_gazetteer, prepare_disease_data,
)
from pipeline.forecast.features import build_feature_matrix


def rmse(a, b):
    return float(np.sqrt(np.mean((a - b) ** 2)))


def validate_one(disease_key: str, panel_all: pd.DataFrame, climate: pd.DataFrame,
                  gaz: pd.DataFrame, ground_truth: pd.DataFrame) -> dict:
    print(f"\n=== {disease_key} recovery validation ===")
    bundle = joblib.load(config.MODELS_DIR / f"{disease_key}_l2.joblib")
    model = bundle["model"]

    data = prepare_disease_data(disease_key, panel_all, climate, gaz)
    lag_windows = config.LAG_WINDOWS[disease_key]
    fm = build_feature_matrix(data, data, lag_windows)
    mu_hat = model.predict_mean(fm["X"], fm["log_pop_offset"])
    data = data.assign(mu_hat=mu_hat)

    cat = config.DISEASE_CATEGORY[disease_key]
    gt_cat = ground_truth[
        (ground_truth["category_raw"] == cat)
        & (ground_truth["censor_reason"] == "rank_censored")
    ]

    joined = data.merge(
        gt_cat[["district_raw", "epiweek_id", "true_value"]],
        on=["district_raw", "epiweek_id"], how="inner",
    )
    joined = joined[joined["value_status"] == "rank_censored"]
    n = len(joined)
    if n == 0:
        print("  no rank_censored rows in the climate-joinable window — skipping")
        return {"disease": disease_key, "n_censored_validated": 0}

    true_val = joined["true_value"].to_numpy(dtype=float)
    model_est = joined["mu_hat"].to_numpy(dtype=float)
    naive_zero = np.zeros_like(true_val)

    pear_model, _ = pearsonr(model_est, true_val) if n > 1 else (np.nan, np.nan)
    spear_model, _ = spearmanr(model_est, true_val) if n > 1 else (np.nan, np.nan)
    rmse_model = rmse(model_est, true_val)
    rmse_naive = rmse(naive_zero, true_val)
    # naive-zero's "correlation" with anything is undefined (constant vector);
    # report NaN rather than a fabricated number.
    mean_true = float(true_val.mean())

    result = {
        "disease": disease_key,
        "n_censored_validated": n,
        "mean_true_value_censored_cells": mean_true,
        "censored_aware_model": {
            "pearson_r": float(pear_model), "spearman_r": float(spear_model),
            "rmse": rmse_model,
        },
        "naive_treat_as_zero": {
            "pearson_r": None, "spearman_r": None, "rmse": rmse_naive,
        },
        "rmse_improvement_pct": (
            100.0 * (rmse_naive - rmse_model) / rmse_naive if rmse_naive > 0 else None
        ),
    }
    print(f"  n_censored_validated={n} mean_true={mean_true:.2f}")
    print(f"  censored-aware model:  RMSE={rmse_model:.3f}  "
          f"Pearson r={pear_model:.3f}  Spearman r={spear_model:.3f}")
    print(f"  naive (treat as zero): RMSE={rmse_naive:.3f}  (r undefined, constant 0)")
    if result["rmse_improvement_pct"] is not None:
        print(f"  RMSE improvement over naive-zero: {result['rmse_improvement_pct']:.1f}%")
    return result


def main():
    print(f"loading ANSWER KEY (validation-only): {config.CENSORING_GROUND_TRUTH}")
    ground_truth = pd.read_parquet(config.CENSORING_GROUND_TRUTH)
    panel_all = pd.read_parquet(config.DISTORTED_DISEASE_PANEL)
    climate = load_climate()
    gaz = load_gazetteer()

    results = []
    for disease_key in config.DISEASE_CATEGORY:
        card_path = config.MODELS_DIR / f"{disease_key}_l2.joblib"
        if not card_path.exists():
            print(f"\n=== {disease_key}: no fitted model found, skipping "
                  f"(run fit_models.py first) ===")
            continue
        results.append(validate_one(disease_key, panel_all, climate, gaz, ground_truth))

    out_path = config.MODELS_DIR / "recovery_validation_report.json"
    with open(out_path, "w") as fh:
        json.dump(results, fh, indent=2, default=str)
    print(f"\nwrote {out_path}")
    return results


if __name__ == "__main__":
    main()
