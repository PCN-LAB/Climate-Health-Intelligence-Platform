"""Feature building: the dual-lag cross-basis fix (decision-doc §2.2/§2.3).

Tooling note (decision-doc §2.3): neither `pydlnm` nor `crossbasis` is
installed in `.venv` (verified: `.venv/bin/pip show pydlnm crossbasis` both
report "not found"). This module implements the cross-basis manually:

  - a natural cubic spline basis (via `patsy.dmatrix("cr(x, df=k) - 1")`)
    evaluated over the LAG axis (lag = 0..L weeks) for each climate variable
    independently,
  - the per-row cross-basis feature is that basis matrix contracted against
    the row's own lag_0..lag_L exposure values (a matrix-vector product),
    giving a smooth "distributed-lag" term.

This is a *simplified* DLNM: smooth (spline) in the LAG dimension, linear in
the EXPOSURE-RESPONSE dimension (a full DLNM cross-basis is 2-D — smooth in
both lag and exposure value). Given the time budget and that `pydlnm`/
`crossbasis` are unavailable, this is the defensible reduced form: it still
delivers the one thing decision-doc §2.2 is explicit must not be violated —
precipitation and temperature get separate, disease-specific lag windows,
never a shared one. See the report for this deliverable for the explicit
call-out of this simplification.
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from patsy import dmatrix

from pipeline.forecast.config import (
    CLIMATE_VAR_BASE_COL, CLIMATE_VAR_LAG_COL, SPLINE_DF,
    N_SEASONAL_HARMONICS, EPIWEEK_PERIOD,
)


def natural_cubic_lag_basis(lag_max: int, df: int) -> np.ndarray:
    """Basis matrix of shape (lag_max+1, df), one row per lag 0..lag_max."""
    lags = np.arange(0, lag_max + 1)
    basis = dmatrix(f"cr(x, df={df}) - 1", {"x": lags}, return_type="dataframe")
    return basis.to_numpy()


def climate_lag_matrix(climate_df: pd.DataFrame, var: str, lag_max: int) -> np.ndarray:
    """(n_rows, lag_max+1) matrix of a climate variable's lag_0..lag_max
    values, lag_0 being the current-week (unlagged) column."""
    base_col = CLIMATE_VAR_BASE_COL[var]
    cols = [base_col] + [
        CLIMATE_VAR_LAG_COL[var].format(k=k) for k in range(1, lag_max + 1)
    ]
    missing = [c for c in cols if c not in climate_df.columns]
    if missing:
        raise KeyError(f"climate panel missing expected lag columns: {missing}")
    return climate_df[cols].to_numpy(dtype=float)


def build_crossbasis_term(climate_df: pd.DataFrame, var: str, lag_max: int):
    """Returns (feature_matrix[n_rows, spline_df], column_names)."""
    df_spline = SPLINE_DF.get(lag_max, min(5, lag_max + 1))
    basis = natural_cubic_lag_basis(lag_max, df_spline)      # (lag_max+1, df_spline)
    lag_vals = climate_lag_matrix(climate_df, var, lag_max)  # (n_rows, lag_max+1)
    feats = lag_vals @ basis                                  # (n_rows, df_spline)
    names = [f"cb_{var}_L{lag_max}_{i+1}" for i in range(df_spline)]
    return feats, names


def build_seasonal_harmonics(epi_week: np.ndarray, n_harmonics: int = N_SEASONAL_HARMONICS):
    """Cyclic sin/cos harmonics of epi-week-of-year. Returns
    (feature_matrix[n_rows, 2*n_harmonics], column_names)."""
    epi_week = epi_week.astype(float)
    feats = []
    names = []
    for h in range(1, n_harmonics + 1):
        angle = 2 * np.pi * h * epi_week / EPIWEEK_PERIOD
        feats.append(np.sin(angle))
        feats.append(np.cos(angle))
        names += [f"seasonal_sin{h}", f"seasonal_cos{h}"]
    return np.column_stack(feats), names


def build_province_dummies(province: pd.Series):
    """Reference-coded province dummies (drops the alphabetically-first
    province as reference). Stands in for the decision-doc's
    `district_effect_d` term — see fit_models.py module docstring for why
    province (7 levels) rather than full per-district (164 levels) fixed
    effects were used: a deliberate, explicitly-noted scope/performance
    trade-off given the custom-MLE parameter budget."""
    dummies = pd.get_dummies(province, prefix="province", drop_first=True)
    return dummies.to_numpy(dtype=float), list(dummies.columns)


def build_feature_matrix(panel: pd.DataFrame, climate: pd.DataFrame, lag_windows: dict):
    """Assemble the full design matrix for one disease.

    `panel` and `climate` must already be joined 1:1 on (pcode, epiweek_id)
    and row-aligned (same index order) by the caller.

    Returns dict with X (n_rows, n_features), feature_names, log_pop offset
    (n_rows,), and the individual named blocks for introspection / model
    cards.
    """
    blocks = []
    names = []
    lag_config_used = {}

    for var in ("precip", "temp"):
        lag_max = lag_windows.get(var)
        if lag_max is None:
            continue
        feats, feat_names = build_crossbasis_term(climate, var, lag_max)
        blocks.append(feats)
        names += feat_names
        lag_config_used[var] = lag_max

    seasonal_feats, seasonal_names = build_seasonal_harmonics(panel["epi_week"].to_numpy())
    blocks.append(seasonal_feats)
    names += seasonal_names

    X_cont = np.column_stack(blocks)
    # standardize the cross-basis/seasonal (continuous) columns only, for
    # optimizer conditioning; keep means/scales explicit rather than
    # silently rescaling.
    means = X_cont.mean(axis=0)
    scales = X_cont.std(axis=0)
    scales[scales == 0] = 1.0
    X_cont_std = (X_cont - means) / scales

    prov_feats, prov_names = build_province_dummies(panel["province"])

    # Explicit intercept column. Its absence was an identifiability bug
    # found during validation: with no constant term, the baseline log-rate
    # for the reference province had to be absorbed into the (mean-zero-ish)
    # spline/seasonal terms, which under heavy censoring (few/no observed
    # rows for some provinces) pushed some province-dummy coefficients to
    # extreme magnitudes (-15..-17 observed for dengue) and made held-out
    # predictions for the reference category explode. An intercept gives
    # every term a stable anchor to deviate from.
    intercept = np.ones((X_cont_std.shape[0], 1))
    names = ["intercept"] + names + prov_names
    X_std = np.column_stack([intercept, X_cont_std, prov_feats])
    n_cont = X_cont_std.shape[1]   # count of standardized columns (excludes intercept + province dummies)

    log_pop = np.log(panel["population"].to_numpy(dtype=float))

    return {
        "X": X_std,
        "feature_names": names,
        "log_pop_offset": log_pop,
        "lag_config_used": lag_config_used,
        "standardization": {"means": means.tolist(), "scales": scales.tolist(),
                             "n_cont": n_cont, "cont_offset": 1},
    }
