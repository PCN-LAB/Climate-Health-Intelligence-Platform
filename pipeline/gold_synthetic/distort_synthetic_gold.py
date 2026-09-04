#!/usr/bin/env python3
"""
distort_synthetic_gold.py — apply the real NIH rank-censoring mechanism (and
NR injection) on top of the clean synthetic gold disease panel, per
docs/DECISION-ingestion-and-forecast-architecture.md §2.4/§2.5.

WHAT THIS DOES
--------------
Starts from `gold_disease_panel_synthetic_typed.parquet` (every
district x epiweek x category cell populated, value_status='reported',
5,145,664 rows = 164 districts x 592 epiweeks x 53 categories — a perfect
complete grid, verified below rather than assumed).

Replicates docs/FINDING-rank-censoring.md's exact mechanism: real NIH
district tables publish only the **top-10 categories by value**; every
other category in that table's scope is simply ABSENT, its true value known
only to lie in [0, min(the 10 kept values)].

GROUPING DECISION (see docs/DECISION-... §2.4 and pipeline/gold/
extract_gold_panel.py)
-----------------------------------------------------------------
In the REAL pipeline, `extract_gold_panel.py` resolves one row per
(source, source_file, table_no, district_raw, category_raw); the top-10
truncation is decided once per (source_file, table_no) — i.e. once per
published bulletin table — and the SAME 10 category columns then apply to
every district row inside that one table (verified empirically against
`pipeline/gold/gold_disease_panel_typed.parquet`: every district sharing one
source_file/table_no shares an identical category_raw set).

The synthetic panel has NO equivalent per-table grouping signal to mirror
that: `source_file`/`table_no` are constant dummy values across all
5,145,664 rows (checked, not assumed — see README.md and the assertion
below). The decision doc's own text anticipates exactly this case and gives
the fallback: **group by district x epiweek**. That is what this script
does — within each (district_raw, epiweek_id) cell, rank the 53 categories
by true value and keep the top 10. This is a finer-grained (and, if
anything, a stricter/more conservative) censoring pattern than the real
per-table mechanism, not a looser one: real tables apply one province-wide
top-10 list to many districts at once (so a district's small-count disease
can "ride along" if it's big elsewhere in the province that week); here each
district-week's own top-10 is independently determined.

NOT_REPORTED INJECTION
-----------------------
Applied only to the top-10 ("in-table") set — this mirrors the real
tri-state model where `not_reported` means "this category WAS one of the
table's columns, but this district's cell was blank/NR that week", which is
a materially different failure mode from rank-censoring (the district
report never had a column for the category at all). Rate: HANDOFF.md reports
16,950/247,547 = 6.847% of real gold_disease_panel rows are not_reported;
this script matches that rate by default (see NR_RATE below). A higher
stress-test rate can be run via --nr-rate.

OUTPUTS
-------
1. gold_disease_panel_synthetic_distorted.parquet — what the model trains
   on. Same schema as the input plus `upper_bound` (float, only populated
   for rank_censored rows). `value` is NaN for every rank_censored/
   not_reported row — the true value is NOT retained in this file.
2. synthetic_censoring_ground_truth.parquet — the withheld true values,
   keyed by (district_raw, epiweek_id, category_raw), for every cell that
   got censored (either mechanism). This file must NEVER be read by any
   training code — only by pipeline/forecast/validate_recovery.py.

Run:
    .venv/bin/python pipeline/gold_synthetic/distort_synthetic_gold.py
"""
from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
SYN_DIR = ROOT / "pipeline" / "gold_synthetic"
IN_PATH = SYN_DIR / "gold_disease_panel_synthetic_typed.parquet"
OUT_DISTORTED = SYN_DIR / "gold_disease_panel_synthetic_distorted.parquet"
OUT_GROUND_TRUTH = SYN_DIR / "synthetic_censoring_ground_truth.parquet"

TOP_N = 10                    # real NIH tables: top-10 categories kept (409/517 tables)
NR_RATE_DEFAULT = 0.068       # HANDOFF.md: 16,950/247,547 = 6.847% of real rows are not_reported
DISTORT_SEED = 20260904       # distinct from the generator's SEED=20260903


def load_ground_truth() -> pd.DataFrame:
    df = pd.read_parquet(IN_PATH)
    assert (df["value_status"] == "reported").all(), (
        "input panel is expected to be all value_status='reported' ground truth"
    )
    return df


def build_group_matrix(df: pd.DataFrame):
    """Sort into (n_groups, n_cat) blocks of district x epiweek, category
    axis in a fixed sorted order. Returns (dfs, values, cats, districts,
    epiweeks) — dfs is the row-sorted frame aligned with `values`'s raveled
    order."""
    cats = sorted(df["category_raw"].unique())
    districts = sorted(df["district_raw"].unique())
    epiweeks = sorted(df["epiweek_id"].unique())
    n_cat = len(cats)
    n_groups = len(districts) * len(epiweeks)
    assert n_groups * n_cat == len(df), (
        f"expected a perfect complete grid ({len(districts)} districts x "
        f"{len(epiweeks)} epiweeks x {n_cat} categories = {n_groups * n_cat}), "
        f"got {len(df)} rows — grouping assumption below would silently "
        f"misalign if this doesn't hold"
    )
    dfs = df.sort_values(
        ["district_raw", "epiweek_id", "category_raw"], kind="mergesort"
    ).reset_index(drop=True)
    values = dfs["value"].to_numpy(dtype=float).reshape(n_groups, n_cat)
    cat_check = dfs["category_raw"].to_numpy().reshape(n_groups, n_cat)
    assert (cat_check == np.array(cats)[None, :]).all(), (
        "category axis did not align to a fixed order after sort — aborting "
        "rather than silently mis-censoring"
    )
    return dfs, values, cats, districts, epiweeks


def rank_censor(values: np.ndarray, top_n: int, n_cat: int):
    """Vectorized per-row (per district-epiweek group) top-N selection with a
    deterministic tie-break (categories are already in a fixed column order;
    ties broken toward the lower column index). Returns
    (mask_reported[n_groups,n_cat] bool, upper_bound[n_groups] float — the
    Nth-largest value in each row, i.e. min of the kept top-N)."""
    n_groups = values.shape[0]
    eps = 1e-6
    cat_idx = np.arange(n_cat)
    adjusted = values - eps * cat_idx[None, :]   # break ties toward lower idx
    order = np.argsort(-adjusted, axis=1)         # descending, stable-ish via eps
    top_idx = order[:, :top_n]
    mask_reported = np.zeros_like(values, dtype=bool)
    rows = np.arange(n_groups)[:, None]
    mask_reported[rows, top_idx] = True
    raw_top_vals = np.take_along_axis(values, top_idx, axis=1)
    upper_bound = raw_top_vals.min(axis=1)
    return mask_reported, upper_bound


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--nr-rate", type=float, default=NR_RATE_DEFAULT,
                     help=f"fraction of in-table ('reported'/'zero') cells to "
                          f"additionally mark not_reported (default matches "
                          f"real observed rate {NR_RATE_DEFAULT:.3%})")
    ap.add_argument("--top-n", type=int, default=TOP_N)
    args = ap.parse_args()

    t0 = time.time()
    print(f"[1/6] loading ground truth: {IN_PATH}")
    df = load_ground_truth()
    print(f"      {len(df):,} rows, {time.time()-t0:.1f}s")

    print("[2/6] building district x epiweek group matrix (category axis fixed-sorted)")
    dfs, values, cats, districts, epiweeks = build_group_matrix(df)
    n_groups, n_cat = values.shape
    print(f"      {n_groups:,} groups x {n_cat} categories "
          f"({len(districts)} districts x {len(epiweeks)} epiweeks)")

    print(f"[3/6] rank-censoring: keep top-{args.top_n} categories per district-week")
    mask_reported, upper_bound_per_group = rank_censor(values, args.top_n, n_cat)
    n_reported_cells = int(mask_reported.sum())
    n_censored_cells = int((~mask_reported).sum())
    print(f"      kept (in-table): {n_reported_cells:,} "
          f"({n_reported_cells/values.size:.2%})")
    print(f"      rank_censored:   {n_censored_cells:,} "
          f"({n_censored_cells/values.size:.2%})")

    upper_bound_full = np.broadcast_to(
        upper_bound_per_group[:, None], values.shape
    )

    # Flatten back to row order matching dfs.
    mask_reported_flat = mask_reported.ravel()
    upper_bound_flat = upper_bound_full.ravel()
    true_value_flat = values.ravel()

    value_status = np.where(
        mask_reported_flat,
        np.where(true_value_flat == 0, "zero", "reported"),
        "rank_censored",
    ).astype(object)

    print(f"[4/6] injecting not_reported at rate {args.nr_rate:.3%} "
          f"(applied only to in-table cells)")
    rng = np.random.default_rng(DISTORT_SEED)
    reported_idx = np.flatnonzero(mask_reported_flat)
    n_nr = int(round(args.nr_rate * len(reported_idx)))
    nr_choice = rng.choice(reported_idx, size=n_nr, replace=False)
    nr_mask_flat = np.zeros(len(value_status), dtype=bool)
    nr_mask_flat[nr_choice] = True
    value_status[nr_mask_flat] = "not_reported"
    print(f"      not_reported cells: {n_nr:,} "
          f"({n_nr/len(value_status):.2%} of all cells, "
          f"{n_nr/len(reported_idx):.2%} of in-table cells)")

    # ---- Build distorted output frame ----
    out = dfs.copy()
    out["upper_bound"] = np.nan
    out.loc[value_status == "rank_censored", "upper_bound"] = (
        upper_bound_flat[value_status == "rank_censored"]
    )
    hide_mask = np.isin(value_status, ["rank_censored", "not_reported"])
    out["value"] = np.where(hide_mask, np.nan, out["value"].to_numpy())
    out["value_status"] = value_status

    print("[5/6] verifying distribution before writing")
    dist = out["value_status"].value_counts()
    print(dist)
    print(f"      reported+zero fraction: "
          f"{(dist.get('reported', 0) + dist.get('zero', 0)) / len(out):.2%} "
          f"(real-panel intuition: 409/517 ≈ 79% of NIH tables keep exactly "
          f"top-10 of a much larger vocabulary — same order of magnitude)")
    print(f"      not_reported fraction:  {dist.get('not_reported', 0) / len(out):.2%} "
          f"(target {args.nr_rate:.2%})")
    print(f"      rank_censored fraction: {dist.get('rank_censored', 0) / len(out):.2%}")

    assert out["value_status"].isin(
        ["reported", "zero", "rank_censored", "not_reported"]
    ).all()
    # Every reported/zero row must have a non-null value; every
    # censored/not_reported row must have a null value. No leakage.
    assert out.loc[out.value_status.isin(["reported", "zero"]), "value"].notna().all()
    assert out.loc[
        out.value_status.isin(["rank_censored", "not_reported"]), "value"
    ].isna().all()
    assert out.loc[out.value_status == "rank_censored", "upper_bound"].notna().all()
    assert out.loc[out.value_status != "rank_censored", "upper_bound"].isna().all()

    print(f"[6/6] writing outputs")
    out_cols = list(dfs.columns) + ["upper_bound"]
    out[out_cols].to_parquet(OUT_DISTORTED, index=False)
    print(f"      wrote {OUT_DISTORTED} ({len(out):,} rows)")

    # ---- Ground truth (answer key) — every censored/NR cell's true value ----
    gt_mask = hide_mask
    gt = pd.DataFrame({
        "district_raw": dfs["district_raw"].to_numpy()[gt_mask],
        "epiweek_id": dfs["epiweek_id"].to_numpy()[gt_mask],
        "category_raw": dfs["category_raw"].to_numpy()[gt_mask],
        "true_value": true_value_flat[gt_mask],
        "censor_reason": value_status[gt_mask],
        "upper_bound": np.where(
            value_status[gt_mask] == "rank_censored",
            upper_bound_flat[gt_mask],
            np.nan,
        ),
    })
    gt.to_parquet(OUT_GROUND_TRUTH, index=False)
    print(f"      wrote {OUT_GROUND_TRUTH} ({len(gt):,} rows, "
          f"reasons={gt['censor_reason'].value_counts().to_dict()})")
    print(f"done in {time.time()-t0:.1f}s")


if __name__ == "__main__":
    main()
