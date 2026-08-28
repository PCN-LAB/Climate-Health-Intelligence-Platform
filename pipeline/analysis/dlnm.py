#!/usr/bin/env python3
"""
dlnm.py — Distributed lag non-linear model (DLNM) of dengue/malaria case
counts against precipitation and temperature, lag 0-26 weeks, replacing the
naive per-lag Spearman correlation in the KG (CORRELATES_WITH "precipitation,
2-week lag rho=+0.208"). See docs/GROUNDING-AUDIT.md §5/§5b for the full
reasoning this implements, and docs/FINDING-rank-censoring.md for why the
dengue outcome is 86-91% interval-censored.

MODEL
-----
Cross-basis construction follows Gasparrini's DLNM formulation (Gasparrini,
Armstrong & Kenward 2010, "Distributed lag non-linear models", Statistics in
Medicine 29(21):2224-2234; Gasparrini 2011, J. Stat. Softw. 43(8), the `dlnm`
R package). There is no maintained Python equivalent of R's `dlnm`, so the
cross-basis is built by hand here:

  1. For each district-week, an exposure HISTORY is extracted: the value of
     the climate variable at lag 0 (same week) through lag L=26 weeks, i.e.
     Q[t, l] for l = 0..26 (26w chosen — see build_climate_panel.py docstring
     and GROUNDING-AUDIT.md §5b: covers both arms of the published bimodal
     rainfall-lag structure, stays inside biological plausibility, stops
     short of the ~52-week annual cycle where lagged correlation is pure
     seasonal confounding).
  2. An EXPOSURE basis B_e is a natural cubic spline (patsy's mgcv-style
     `cr()`, knots at quantiles of the pooled exposure distribution across
     all lags) with ve degrees of freedom.
  3. A LAG basis B_l is a natural cubic spline over lag = 0..26 (knots at
     quantiles of the integer lag sequence) with vl degrees of freedom.
  4. The CROSS-BASIS is the tensor product, summed over the lag dimension:
         CB[t, (j,k)] = sum_l  B_e(Q[t,l])[j] * B_l(l)[k]      j=1..ve, k=1..vl
     i.e. CB has ve*vl columns per exposure variable. This is exactly
     dlnm::crossbasis()'s construction (a "cb" object) — see the dlnm
     vignette (Gasparrini 2011) eq. 2-3.
  5. ve=4, vl=4 for precipitation (primary exposure; matches Gasparrini's
     usual default of ~3-5 df per dimension for a moderate-length series).
     ve=3, vl=3 for temperature (secondary/control exposure — included
     because the literature reports a fast, short-lag temperature effect
     that would otherwise confound the precipitation surface).

SEASONALITY AND TREND (the single most important control per the task brief)
------------------------------------------------------------------------
Dengue and rainfall both cycle annually; without deseasonalising, any lag
near a multiple of 52 weeks would show spurious "association". Controlled
with:
  - 2 harmonics (sin/cos of 1x and 2x annual frequency, 4 columns) on
    day-of-year — the standard Fourier approach to seasonal control in
    environmental time-series regression (Bhaskaran et al. 2013, Int J
    Epidemiol 42(4):1187-1195, "Time series regression studies in
    environmental epidemiology").
  - A natural cubic spline (df=4) of continuous time (weeks since series
    start) for the long-term secular trend (reporting-system changes,
    multi-year drift) independent of the annual cycle.

FAMILY
------
Quasi-Poisson-equivalent: statsmodels GLM with a Poisson family, but fit
with a cluster-robust ("sandwich") covariance clustered by district (pcode).
This simultaneously (a) accounts for the fact that count variance among
weekly dengue counts is far larger than the Poisson mean (measured
variance/mean ~ 460 on the complete-case sample — see DLNM-REPORT.md), by
using a robust covariance estimator that does not assume the Poisson
variance is correct, and (b) accounts for repeated observations within the
same district (161 clusters) rather than treating all district-weeks as
independent. This is the standard "district as a grouping" per the task
brief, chosen over district fixed effects because 160+ dummy columns would
consume nearly all residual degrees of freedom on an N as small as ours
after censoring (see below), and over a full mixed-effects Poisson model
because statsmodels has no maintained GLMM-Poisson-with-crossbasis path;
cluster-robust GLM is the standard, well-supported middle ground used
throughout the applied DLNM literature when a full multilevel model isn't
tractable.

CENSORING
---------
Two models are fit and clearly labelled:
  1. BASELINE (complete-case): fit only on value_status in ('reported',
     'zero'). Explicitly a range-truncated sample — dengue only appears
     when it was large enough to rank in the NIH top-10 that week — and is
     reported as biased, not as ground truth.
  2. CENSORED-LIKELIHOOD: uses rows with value_status in ('reported',
     'zero', 'rank_censored'), maximising
         sum_{reported/zero} log Poisson(y; mu)
       + sum_{rank_censored} log P(Y <= upper_bound_v2 | mu)
     i.e. a right-censored count likelihood (Tobit-style for counts) that
     uses the interval [0, upper_bound_v2] rather than discarding censored
     rows. See censored_fact.py's module docstring for why upper_bound_v2
     (a per-table category-total threshold, computed in this package) is
     used instead of the degenerate backend-mirrored upper_bound (always 0
     — measured on all 522 NIH tables). Cites (per the task brief):
       - BMC Public Health 2014 comparison of under-reporting-correction
         methods: https://link.springer.com/article/10.1186/1471-2458-14-147
       - censored/truncated surveillance regression:
         https://pubmed.ncbi.nlm.nih.gov/7787003/
     If this does not converge, that is reported honestly rather than
     silently falling back to the baseline (see DLNM-REPORT.md).

Run: .venv/bin/python pipeline/analysis/dlnm.py
Outputs: pipeline/analysis/DLNM-REPORT.md, dlnm_results.json,
         dlnm_lag_response_dengue.png, dlnm_lag_response_malaria.png
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
import statsmodels.api as sm
from patsy import build_design_matrices, dmatrix
from scipy import stats as sstats
from scipy.optimize import minimize

sys.path.insert(0, str(Path(__file__).resolve().parent))
from censored_fact import get_category_panel  # noqa: E402

REPO_ROOT = Path(__file__).resolve().parents[2]
GOLD_DIR = REPO_ROOT / "pipeline" / "gold"
OUT_DIR = Path(__file__).resolve().parent

MAX_LAG = 26
LAGS = np.arange(0, MAX_LAG + 1)

PRECIP_VE, PRECIP_VL = 4, 4
TEMP_VE, TEMP_VL = 3, 3
SEASONAL_HARMONICS = 2
TREND_DF = 4

# Exposure levels tested against the published Bangkok DLNM bimodal
# structure: "moderate" 20-50mm, "heavy" >70mm (weekly precip sum, mm).
# The dry reference and the "90th pct" level are computed from the pooled
# empirical distribution of the actual exposure history per-category (see
# `exposure_grid_for` below) rather than hardcoded, so the label matches
# the number actually used.
FIXED_EXPOSURE_MM = {
    "moderate_rain (35mm, cf. 20-50mm bimodal arm)": 35.0,
    "heavy_rain (85mm, cf. >70mm bimodal arm)": 85.0,
}


def exposure_grid_for(precip_Q: np.ndarray) -> dict:
    flat = precip_Q.reshape(-1)
    p5 = float(np.nanpercentile(flat, 5))
    p90 = float(np.nanpercentile(flat, 90))
    grid = {f"dry_ref ({p5:.1f}mm, empirical 5th pct)": p5}
    grid.update(FIXED_EXPOSURE_MM)
    grid[f"90th_pct_within_sample ({p90:.1f}mm)"] = p90
    return grid


def load_climate() -> pd.DataFrame:
    clim = pd.read_parquet(GOLD_DIR / "gold_climate_panel.parquet")
    return clim


def lag_matrix(df: pd.DataFrame, var: str) -> np.ndarray:
    """Return an (n, MAX_LAG+1) matrix Q[t, l] = value of `var` at lag l
    weeks before the row's week (l=0 is the current week's own value)."""
    cols = [var] + [f"{var}_lag_{l}w" for l in range(1, MAX_LAG + 1)]
    return df[cols].to_numpy(dtype=float)


def _constant_complement(k: int) -> np.ndarray:
    """(k, k-1) orthonormal basis for {v in R^k : ones_k . v = 0}.

    IDENTIFIABILITY NOTE (why this exists): patsy's `cr()` natural cubic
    spline basis (mgcv's 'cr' smoother) is a full representation of the
    spline space and satisfies a partition-of-unity identity: for ANY input
    x, the df columns of cr(x, df) - 1 sum to exactly 1 (verified
    empirically here: row sums constant to float precision regardless of
    x). That means the basis's column space contains the constant function,
    so fitting it alongside a separate intercept (or, for a cross-basis,
    alongside other spline blocks that share the same property) is exactly
    rank-deficient by one direction per such spline — confirmed by measuring
    matrix_rank on this project's design matrix (rank 26/34 before this
    fix). This is the same "identifiability constraint" mgcv/GAM software
    applies automatically to every smooth term; patsy has no equivalent, so
    it is implemented by hand here: project the constant direction
    (ones_k) out of the basis via its orthogonal complement, once, and
    reuse the same projection for both fitting and prediction so the two
    stay consistent."""
    return np.linalg.svd(np.ones((1, k)), full_matrices=True)[2][1:].T  # (k, k-1)


def build_cross_basis(Q: np.ndarray, ve: int, vl: int, name: str):
    """Tensor-product cross-basis per Gasparrini (2010/2011) — see module
    docstring. Each marginal basis (exposure, lag) has its constant
    direction projected out first (see `_constant_complement`), so the
    resulting cross-basis has (ve-1)*(vl-1) columns and is identifiable
    alongside the model intercept, seasonal terms and trend spline.
    Returns (CB matrix (n, (ve-1)*(vl-1)), exposure design_info, Z_exposure,
    lag design_info, Z_lag, reduced lag basis matrix) for reuse in
    prediction via `crossbasis_row_at`."""
    n, nlag = Q.shape
    flat = Q.reshape(-1)
    exposure_dm = dmatrix(f"cr(x, df={ve}) - 1", {"x": flat})
    exposure_info = exposure_dm.design_info
    Ze = _constant_complement(ve)
    Be = (np.asarray(exposure_dm) @ Ze).reshape(n, nlag, ve - 1)

    lag_dm = dmatrix(f"cr(x, df={vl}) - 1", {"x": LAGS.astype(float)})
    lag_info = lag_dm.design_info
    Zl = _constant_complement(vl)
    Bl = np.asarray(lag_dm) @ Zl  # (nlag, vl-1)

    CB = np.einsum("tlj,lk->tjk", Be, Bl).reshape(n, (ve - 1) * (vl - 1))
    col_names = [f"{name}_cb_e{j}_l{k}" for j in range(ve - 1) for k in range(vl - 1)]
    return CB, exposure_info, Ze, lag_info, Zl, col_names


def crossbasis_row_at(exposure_value: float, lag: int, exposure_info, Ze, lag_info, Zl, ve: int, vl: int) -> np.ndarray:
    """CB row for a single (exposure value, lag) pair — used to build
    prediction contrasts for the lag-response curve. Applies the same
    constant-direction projection (Ze, Zl) used when fitting."""
    be = np.asarray(build_design_matrices([exposure_info], {"x": np.array([exposure_value])})[0])[0] @ Ze  # (ve-1,)
    bl = np.asarray(build_design_matrices([lag_info], {"x": np.array([float(lag)])})[0])[0] @ Zl  # (vl-1,)
    return np.outer(be, bl).reshape((ve - 1) * (vl - 1))


def build_seasonal_trend(week_start: pd.Series) -> tuple[np.ndarray, list[str], np.ndarray, list[str]]:
    doy = week_start.dt.dayofyear.to_numpy(dtype=float)
    angle = 2 * np.pi * doy / 365.25
    harm_cols = []
    harm = []
    for k in range(1, SEASONAL_HARMONICS + 1):
        harm.append(np.sin(k * angle))
        harm_cols.append(f"season_sin{k}")
        harm.append(np.cos(k * angle))
        harm_cols.append(f"season_cos{k}")
    harm = np.column_stack(harm)
    # Fourier harmonics are orthogonal to the constant function over a full
    # cycle by construction, so (unlike the cr() spline blocks) they do not
    # need the same projection to stay identifiable against the intercept.

    t0 = week_start.min()
    weeks_since_start = (week_start - t0).dt.days.to_numpy(dtype=float) / 7.0
    trend_dm = dmatrix(f"cr(x, df={TREND_DF}) - 1", {"x": weeks_since_start})
    Zt = _constant_complement(TREND_DF)
    trend = np.asarray(trend_dm) @ Zt  # df -> df-1, same identifiability fix as the cross-basis
    trend_cols = [f"trend_{i}" for i in range(TREND_DF - 1)]
    return harm, harm_cols, trend, trend_cols


def assemble_design(df: pd.DataFrame):
    """Build the full design matrix (intercept + seasonal + trend +
    precip cross-basis + temp cross-basis) for a merged disease+climate
    dataframe. Returns X (n, p) with column names, and the cross-basis
    metadata needed for prediction."""
    precip_Q = lag_matrix(df, "precip_sum_mm")
    temp_Q = lag_matrix(df, "temp_mean")

    precip_CB, precip_e_info, precip_Ze, precip_l_info, precip_Zl, precip_cols = build_cross_basis(
        precip_Q, PRECIP_VE, PRECIP_VL, "precip"
    )
    temp_CB, temp_e_info, temp_Ze, temp_l_info, temp_Zl, temp_cols = build_cross_basis(
        temp_Q, TEMP_VE, TEMP_VL, "temp"
    )

    harm, harm_cols, trend, trend_cols = build_seasonal_trend(df["week_start_date"])

    X = np.column_stack([
        np.ones(len(df)),
        harm,
        trend,
        precip_CB,
        temp_CB,
    ])
    col_names = ["intercept"] + harm_cols + trend_cols + precip_cols + temp_cols

    meta = {
        "precip_e_info": precip_e_info, "precip_Ze": precip_Ze,
        "precip_l_info": precip_l_info, "precip_Zl": precip_Zl,
        "temp_e_info": temp_e_info, "temp_Ze": temp_Ze,
        "temp_l_info": temp_l_info, "temp_Zl": temp_Zl,
        "n_precip_cb": len(precip_cols), "n_temp_cb": len(temp_cols),
        "precip_col_offset": 1 + len(harm_cols) + len(trend_cols),
        "temp_col_offset": 1 + len(harm_cols) + len(trend_cols) + len(precip_cols),
    }
    return X, col_names, meta, precip_Q


def fit_baseline_glm(X: np.ndarray, y: np.ndarray, groups: np.ndarray):
    """Quasi-Poisson-equivalent: Poisson GLM with cluster-robust (sandwich)
    covariance clustered by district. See module docstring FAMILY section."""
    model = sm.GLM(y, X, family=sm.families.Poisson())
    res = model.fit(cov_type="cluster", cov_kwds={"groups": groups})
    pearson_chi2 = np.sum((y - res.fittedvalues) ** 2 / res.fittedvalues)
    dispersion = pearson_chi2 / res.df_resid
    return res, dispersion


def fit_negbin_glm(X: np.ndarray, y: np.ndarray):
    """Negative-binomial GLM as a robustness check against the Poisson
    baseline (compare AIC / dispersion)."""
    import statsmodels.discrete.discrete_model as dm
    try:
        nb = dm.NegativeBinomial(y, X)
        with warnings.catch_warnings():
            # the alpha line-search probes extreme values en route to the
            # optimum and raises benign overflow/divide-by-zero RuntimeWarnings
            # along the way; only the final fit's own convergence flag matters.
            warnings.simplefilter("ignore", category=RuntimeWarning)
            res = nb.fit(disp=0, maxiter=200)
        return res
    except Exception as e:  # pragma: no cover - honest failure path
        warnings.warn(f"NegativeBinomial fit failed: {e}")
        return None


def fit_censored_poisson(X: np.ndarray, y: np.ndarray, is_censored: np.ndarray,
                          upper_bound: np.ndarray, beta0: np.ndarray):
    """Custom censored-Poisson MLE (Tobit-style for counts). See module
    docstring CENSORING section.

    Likelihood:
      reported/zero rows (is_censored=False): Poisson pmf(y; mu)
      rank_censored rows (is_censored=True):   Poisson cdf(upper_bound; mu)
        i.e. P(true value <= upper_bound), the honest contribution of an
        interval-censored [0, upper_bound] observation.
    """
    Xc = X
    yc = y.copy()
    cens = is_censored
    obs = ~cens
    ub = upper_bound

    def nll(beta):
        eta = np.clip(Xc @ beta, -30, 30)  # guard against overflow in exp
        mu = np.exp(eta)
        ll = np.empty(len(mu))
        ll[obs] = sstats.poisson.logpmf(yc[obs], mu[obs])
        ll[cens] = sstats.poisson.logcdf(ub[cens], mu[cens])
        if not np.all(np.isfinite(ll)):
            return 1e12
        return -np.sum(ll)

    def grad(beta):
        # analytic gradient: d(-loglik)/d(beta) = -X^T @ g, where for
        # observed rows g_i = y_i - mu_i (standard Poisson score), and for
        # censored rows g_i = -mu_i * exp(logpmf(ub;mu) - logcdf(ub;mu))
        # via d/dmu logCDF(ub;mu) = -pmf(ub;mu)/CDF(ub;mu) (telescoping-sum
        # identity for the Poisson CDF) and the chain rule d(mu)/d(eta)=mu.
        eta = np.clip(Xc @ beta, -30, 30)
        mu = np.exp(eta)
        g = np.empty(len(mu))
        g[obs] = yc[obs] - mu[obs]
        logpmf_c = sstats.poisson.logpmf(ub[cens], mu[cens])
        logcdf_c = sstats.poisson.logcdf(ub[cens], mu[cens])
        g[cens] = -mu[cens] * np.exp(np.clip(logpmf_c - logcdf_c, -30, 30))
        return -(Xc.T @ g)

    res = minimize(nll, beta0, jac=grad, method="L-BFGS-B",
                    options={"maxiter": 2000, "maxfun": 50000, "ftol": 1e-12, "gtol": 1e-8})
    return res


def robust_hessian_cov(X: np.ndarray, beta: np.ndarray, y: np.ndarray,
                        is_censored: np.ndarray, upper_bound: np.ndarray,
                        groups: np.ndarray):
    """Cluster-robust (sandwich) covariance for the censored-Poisson MLE,
    using the ANALYTIC per-row score (see the `grad` closure in
    `fit_censored_poisson` for the derivation: g_i = y_i-mu_i for observed
    rows, g_i = -mu_i*exp(logpmf(ub;mu)-logcdf(ub;mu)) for censored rows;
    per-row score contribution is score_i = g_i * X_i). "Bread" is the
    outer-product-of-gradients (BHHH) approximation to the information
    matrix; "meat" sums scores within district before squaring, matching
    the cluster-robust choice used for the baseline GLM (see FAMILY section
    of the module docstring) — same reasoning, same estimator family,
    applied to a custom likelihood instead of statsmodels' built-in one."""
    n, p = X.shape
    obs = ~is_censored
    eta = np.clip(X @ beta, -30, 30)
    mu = np.exp(eta)
    g = np.empty(n)
    g[obs] = y[obs] - mu[obs]
    logpmf_c = sstats.poisson.logpmf(upper_bound[is_censored], mu[is_censored])
    logcdf_c = sstats.poisson.logcdf(upper_bound[is_censored], mu[is_censored])
    g[is_censored] = -mu[is_censored] * np.exp(np.clip(logpmf_c - logcdf_c, -30, 30))
    scores = g[:, None] * X  # (n, p)

    bread = scores.T @ scores
    try:
        bread_inv = np.linalg.inv(bread)
    except np.linalg.LinAlgError:
        bread_inv = np.linalg.pinv(bread)

    df_scores = pd.DataFrame(scores)
    df_scores["g"] = groups
    cluster_sums = df_scores.groupby("g").sum().to_numpy()
    meat = cluster_sums.T @ cluster_sums
    cov = bread_inv @ meat @ bread_inv
    return cov


def lag_response_table(coef: np.ndarray, cov: np.ndarray, col_offset: int, n_cb: int,
                        e_info, Ze, l_info, Zl, ve: int, vl: int, ref_pct_value: float,
                        exposure_values: dict) -> pd.DataFrame:
    """RR(lag, exposure) relative to a reference exposure level, with 95% CI
    via the delta method on the cross-basis sub-block of (coef, cov)."""
    beta_sub = coef[col_offset: col_offset + n_cb]
    cov_sub = cov[col_offset: col_offset + n_cb, col_offset: col_offset + n_cb]

    rows = []
    for label, exp_val in exposure_values.items():
        for lag in LAGS:
            v_exp = crossbasis_row_at(exp_val, lag, e_info, Ze, l_info, Zl, ve, vl)
            v_ref = crossbasis_row_at(ref_pct_value, lag, e_info, Ze, l_info, Zl, ve, vl)
            contrast = v_exp - v_ref
            log_rr = contrast @ beta_sub
            var_log_rr = contrast @ cov_sub @ contrast.T
            se = np.sqrt(max(var_log_rr, 0))
            rows.append({
                "exposure_level": label,
                "exposure_value": exp_val,
                "lag_weeks": int(lag),
                "log_rr": log_rr,
                "rr": np.exp(log_rr),
                "rr_lo95": np.exp(log_rr - 1.96 * se),
                "rr_hi95": np.exp(log_rr + 1.96 * se),
                "se_log_rr": se,
            })
    return pd.DataFrame(rows)


def prepare_merged(category: str, clim: pd.DataFrame) -> pd.DataFrame:
    fact = get_category_panel(category)
    merged = fact.merge(clim, on=["pcode", "epiweek_id"], how="inner")
    # require full 26w lag history (drop early-series edge rows with no lookback)
    lag_check_cols = [f"precip_sum_mm_lag_{MAX_LAG}w", f"temp_mean_lag_{MAX_LAG}w"]
    merged = merged.dropna(subset=lag_check_cols).reset_index(drop=True)
    merged = merged.sort_values(["pcode", "week_start_date"]).reset_index(drop=True)
    return merged


def find_peaks(rr_table: pd.DataFrame) -> pd.DataFrame:
    """For each exposure_level, report the lag at max RR with its CI, plus
    any additional local maxima (candidate second mode of a bimodal
    structure)."""
    out = []
    for label, g in rr_table.groupby("exposure_level", sort=False):
        g = g.sort_values("lag_weeks").reset_index(drop=True)
        rr = g["rr"].to_numpy()
        peak_idx = int(np.argmax(rr))
        peaks = []
        for i in range(len(rr)):
            left_ok = i == 0 or rr[i] >= rr[i - 1]
            right_ok = i == len(rr) - 1 or rr[i] >= rr[i + 1]
            is_strict = (i == 0 or rr[i] > rr[i - 1]) or (i == len(rr) - 1 or rr[i] > rr[i + 1])
            if left_ok and right_ok and is_strict:
                peaks.append(i)
        out.append({
            "exposure_level": label,
            "peak_lag_weeks": int(g.loc[peak_idx, "lag_weeks"]),
            "peak_rr": float(g.loc[peak_idx, "rr"]),
            "peak_rr_lo95": float(g.loc[peak_idx, "rr_lo95"]),
            "peak_rr_hi95": float(g.loc[peak_idx, "rr_hi95"]),
            "local_maxima_lags": [int(g.loc[i, "lag_weeks"]) for i in peaks],
        })
    return pd.DataFrame(out)


def run_disease(category: str, clim: pd.DataFrame, attempt_censored: bool) -> dict:
    print(f"\n=== {category} ===")
    merged = prepare_merged(category, clim)
    n_total = len(merged)
    n_districts = merged["pcode"].nunique()
    vc = merged["value_status"].value_counts().to_dict()
    print(f"joined rows with full 26w lag history: {n_total}, districts={n_districts}")
    print("value_status:", vc)

    X, col_names, meta, precip_Q = assemble_design(merged)
    print(f"design matrix: {X.shape}")

    complete = merged["value_status"].isin(["reported", "zero"]).to_numpy()
    n_complete = int(complete.sum())
    y_complete = merged.loc[complete, "value"].to_numpy(dtype=float)
    X_complete = X[complete]
    groups_complete = merged.loc[complete, "pcode"].to_numpy()

    baseline_res, dispersion = fit_baseline_glm(X_complete, y_complete, groups_complete)
    nb_res = fit_negbin_glm(X_complete, y_complete)

    result = {
        "category": category,
        "n_joined_full_lag_history": n_total,
        "n_districts": n_districts,
        "value_status_counts": vc,
        "date_range": [str(merged["week_start_date"].min().date()),
                        str(merged["week_start_date"].max().date())],
        "design_matrix_shape": list(X.shape),
        "column_names": col_names,
        "baseline_complete_case": {
            "note": "Fit ONLY on value_status in (reported, zero). This is a "
                    "complete-case analysis over a range-truncated sample: "
                    "dengue/malaria only has a row here when the value was "
                    "large enough to make the source table's top-N. Estimates "
                    "below are BIASED (see docs/FINDING-rank-censoring.md) and "
                    "are not presented as the platform's unbiased effect size.",
            "n_obs": n_complete,
            "n_districts": int(merged.loc[complete, "pcode"].nunique()),
            "pearson_dispersion": float(dispersion),
            "family": "Poisson GLM, cluster-robust (sandwich) SE clustered by district (pcode) "
                      "-- quasi-Poisson-equivalent, see module docstring",
            "aic": float(baseline_res.aic),
            "deviance": float(baseline_res.deviance),
            "coef": {n: float(c) for n, c in zip(col_names, baseline_res.params)},
            "coef_se_cluster_robust": {n: float(s) for n, s in zip(col_names, baseline_res.bse)},
        },
    }
    if nb_res is not None:
        result["baseline_complete_case"]["negbin_robustness_check"] = {
            "converged": bool(nb_res.mle_retvals.get("converged", False)),
            "aic": float(nb_res.aic),
            "alpha": float(nb_res.params[-1]) if hasattr(nb_res, "params") else None,
            "note": "Negative-binomial GLM fit on the same complete-case data as a "
                    "robustness check against the Poisson dispersion assumption; "
                    "compare AIC to baseline_complete_case.aic (lower is better fit). "
                    "A large alpha and large AIC gap both corroborate the measured "
                    "Poisson pearson_dispersion far above 1.",
        }

    # --- lag-response surface from the baseline model ---
    precip_offset = meta["precip_col_offset"]
    n_precip_cb = meta["n_precip_cb"]
    exposure_grid = exposure_grid_for(precip_Q)
    dry_ref_label = [k for k in exposure_grid if k.startswith("dry_ref")][0]
    rr_table = lag_response_table(
        baseline_res.params, np.asarray(baseline_res.cov_params()),
        precip_offset, n_precip_cb,
        meta["precip_e_info"], meta["precip_Ze"], meta["precip_l_info"], meta["precip_Zl"],
        PRECIP_VE, PRECIP_VL,
        ref_pct_value=exposure_grid[dry_ref_label],
        exposure_values={k: v for k, v in exposure_grid.items() if not k.startswith("dry_ref")},
    )
    peaks = find_peaks(rr_table)
    result["baseline_complete_case"]["lag_response_surface_precip"] = rr_table.to_dict(orient="records")
    result["baseline_complete_case"]["peak_lag_by_exposure_level"] = peaks.to_dict(orient="records")

    # --- censored-likelihood model ---
    if attempt_censored:
        cens_mask = merged["value_status"].isin(["reported", "zero", "rank_censored"]).to_numpy()
        sub = merged.loc[cens_mask].reset_index(drop=True)
        X_cens = X[cens_mask]
        y_cens = np.where(sub["value_status"].isin(["reported", "zero"]), sub["value"], 0.0).astype(float)
        is_censored = (sub["value_status"] == "rank_censored").to_numpy()
        ub = sub["upper_bound_v2"].fillna(0.0).to_numpy(dtype=float)
        groups_cens = sub["pcode"].to_numpy()

        n_cens_dropped_no_bound = int((sub["value_status"].eq("rank_censored") & sub["upper_bound_v2"].isna()).sum())
        print(f"censored-likelihood N={len(sub)} (reported/zero={int((~is_censored).sum())}, "
              f"rank_censored={int(is_censored.sum())}, missing upper_bound_v2={n_cens_dropped_no_bound})")

        beta0 = np.zeros(X_cens.shape[1])
        beta0[0] = np.log(max(y_complete.mean(), 0.1))
        opt = fit_censored_poisson(X_cens, y_cens, is_censored, ub, beta0)
        print(f"censored MLE converged={opt.success}, nll={opt.fun:.2f}, message={opt.message}")

        cens_block = {
            "note": "Uses value_status in (reported, zero, rank_censored). "
                    "rank_censored rows contribute P(Y <= upper_bound_v2 | mu) to the "
                    "likelihood instead of being dropped -- an honest interval-censored "
                    "(Tobit-style) Poisson likelihood. See censored_fact.py docstring for "
                    "upper_bound_v2 and why the backend-mirrored upper_bound (always 0) "
                    "could not be used.",
            "n_obs": int(len(sub)),
            "n_reported_or_zero": int((~is_censored).sum()),
            "n_rank_censored": int(is_censored.sum()),
            "converged": bool(opt.success),
            "optimizer_message": str(opt.message),
            "neg_log_likelihood": float(opt.fun),
        }
        if opt.success:
            cov_cens = robust_hessian_cov(X_cens, opt.x, y_cens, is_censored, ub, groups_cens)
            se_cens = np.sqrt(np.clip(np.diag(cov_cens), 0, None))
            cens_block["coef"] = {n: float(c) for n, c in zip(col_names, opt.x)}
            cens_block["coef_se_cluster_robust"] = {n: float(s) for n, s in zip(col_names, se_cens)}
            rr_table_cens = lag_response_table(
                opt.x, cov_cens, precip_offset, n_precip_cb,
                meta["precip_e_info"], meta["precip_Ze"], meta["precip_l_info"], meta["precip_Zl"],
                PRECIP_VE, PRECIP_VL,
                ref_pct_value=exposure_grid[dry_ref_label],
                exposure_values={k: v for k, v in exposure_grid.items() if not k.startswith("dry_ref")},
            )
            cens_block["lag_response_surface_precip"] = rr_table_cens.to_dict(orient="records")
            cens_block["peak_lag_by_exposure_level"] = find_peaks(rr_table_cens).to_dict(orient="records")
        else:
            cens_block["honest_failure_note"] = (
                "Optimizer did not converge -- reporting this honestly per the task "
                "brief rather than presenting unconverged coefficients as a result."
            )
        result["censored_likelihood"] = cens_block
    else:
        result["censored_likelihood"] = {
            "attempted": False,
            "note": "Not attempted: rank-censoring for this category is negligible "
                    "(see value_status_counts) -- the complete-case baseline already "
                    "covers effectively the whole panel, so a censored-likelihood "
                    "correction would not change the estimate materially.",
        }

    return result, merged, X, meta, baseline_res


def plot_lag_response(rr_table: pd.DataFrame, category: str, model_label: str, out_path: Path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    fig, ax = plt.subplots(figsize=(9, 5.5))
    def _color_for(label: str):
        if label.startswith("moderate_rain"):
            return "#1f77b4"
        if label.startswith("heavy_rain"):
            return "#d62728"
        if label.startswith("90th_pct"):
            return "#2ca02c"
        return None
    for label, g in rr_table.groupby("exposure_level", sort=False):
        g = g.sort_values("lag_weeks")
        c = _color_for(label)
        ax.plot(g["lag_weeks"], g["rr"], label=label, color=c, linewidth=2)
        ax.fill_between(g["lag_weeks"], g["rr_lo95"], g["rr_hi95"], color=c, alpha=0.15)
    ax.axhline(1.0, color="gray", linestyle="--", linewidth=1)
    ax.set_xlabel("Lag (weeks)")
    ax.set_ylabel("Relative risk vs. dry reference (5th pct precipitation)")
    ax.set_title(f"{category}: precipitation lag-response curve ({model_label})")
    ax.legend(fontsize=8, loc="best")
    ax.set_xlim(0, MAX_LAG)
    fig.tight_layout()
    fig.savefig(out_path, dpi=150)
    plt.close(fig)
    print(f"wrote {out_path}")


def main() -> int:
    clim = load_climate()
    print(f"climate panel: {clim.shape}")

    all_results = {}

    dengue_result, dengue_merged, dengue_X, dengue_meta, dengue_baseline = run_disease(
        "Dengue", clim, attempt_censored=True
    )
    all_results["dengue"] = dengue_result
    plot_lag_response(
        pd.DataFrame(dengue_result["baseline_complete_case"]["lag_response_surface_precip"]),
        "Dengue", "baseline complete-case",
        OUT_DIR / "dlnm_lag_response_dengue_baseline.png",
    )
    if dengue_result["censored_likelihood"].get("converged"):
        plot_lag_response(
            pd.DataFrame(dengue_result["censored_likelihood"]["lag_response_surface_precip"]),
            "Dengue", "censored-likelihood",
            OUT_DIR / "dlnm_lag_response_dengue_censored.png",
        )

    malaria_result, malaria_merged, malaria_X, malaria_meta, malaria_baseline = run_disease(
        "Malaria", clim, attempt_censored=False
    )
    all_results["malaria"] = malaria_result
    plot_lag_response(
        pd.DataFrame(malaria_result["baseline_complete_case"]["lag_response_surface_precip"]),
        "Malaria", "baseline (near-complete-case, <0.1% censored)",
        OUT_DIR / "dlnm_lag_response_malaria.png",
    )

    results_path = OUT_DIR / "dlnm_results.json"
    with open(results_path, "w") as f:
        json.dump({
            "model_spec": {
                "cross_basis": "tensor-product natural cubic spline (Gasparrini DLNM formulation)",
                "precip_exposure_df": PRECIP_VE, "precip_lag_df": PRECIP_VL,
                "temp_exposure_df": TEMP_VE, "temp_lag_df": TEMP_VL,
                "max_lag_weeks": MAX_LAG,
                "seasonal_control": f"{SEASONAL_HARMONICS} Fourier harmonics of day-of-year",
                "trend_control": f"natural cubic spline, df={TREND_DF}, of weeks-since-series-start",
                "family": "Poisson GLM, cluster-robust SE by district (quasi-Poisson-equivalent)",
                "district_handling": "cluster-robust sandwich covariance by pcode (not fixed effects; "
                                      "see dlnm.py module docstring FAMILY section for rationale)",
            },
            "results": all_results,
        }, f, indent=2, default=str)
    print(f"wrote {results_path}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
