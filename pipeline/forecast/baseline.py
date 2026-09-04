"""L1 — seasonal-naive baseline (decision-doc §2.6 / subsystem-05 L1).

"Same epi-week last year + historical dispersion." Trivial, always
computed, no censoring-awareness needed since it is not model-based — it
only ever looks at cells that were actually reported (or zero), exactly as
an operator reading last year's bulletin would.

For every (district, category, epi_week-of-year) it uses the *available*
(reported/zero) history: same epi-week one year prior if present, else the
mean over whatever prior years of that same epi-week ARE available; the
dispersion is the std-dev across those same-epi-week historical values
(floored at a small value so a single-year history doesn't produce a
zero-width interval).
"""
from __future__ import annotations

import numpy as np
import pandas as pd


def fit_seasonal_naive(panel: pd.DataFrame) -> pd.DataFrame:
    """`panel` must have columns district_raw, epi_year, epi_week, value,
    value_status, and be restricted to ONE category already. Only rows with
    value_status in {reported, zero} are used (rank_censored/not_reported
    carry no trustworthy point value for a non-model baseline).

    Returns a small lookup table: (district_raw, epi_week) -> mean, std,
    n_years — the seasonal-naive "model" for that district-category.
    """
    usable = panel[panel["value_status"].isin(["reported", "zero"])]
    grp = usable.groupby(["district_raw", "epi_week"])["value"]
    out = grp.agg(mean="mean", std="std", n_years="count").reset_index()
    out["std"] = out["std"].fillna(0.0)
    out["std"] = out["std"].clip(lower=0.5)   # floor: never claim zero uncertainty
    return out


def predict_seasonal_naive(lookup: pd.DataFrame, district_raw, epi_week):
    """Point + dispersion prediction for one (district, epi_week)."""
    row = lookup[(lookup.district_raw == district_raw) & (lookup.epi_week == epi_week)]
    if len(row) == 0:
        return {"mean": np.nan, "std": np.nan, "n_years": 0}
    r = row.iloc[0]
    return {"mean": float(r["mean"]), "std": float(r["std"]), "n_years": int(r["n_years"])}
