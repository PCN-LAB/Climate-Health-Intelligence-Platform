"""Forecast serving layer (decision-doc DECISION-ingestion-and-forecast-architecture.md
§2.7 "Serving both dashboard functionalities off the same artifacts").

This module does NOT train or refit anything -- it loads the already-fitted
L1 (seasonal-naive) and L2 (censored NB-GLM, dual-lag cross-basis) artifacts
from pipeline/forecast/models/ and evaluates them at a requested
(district, epiweek), reusing pipeline/forecast's own feature-building and
prediction code so inference exactly matches how each model was trained.

CRITICAL, non-negotiable design constraint (see the task brief this module
was written against): every model here was fit ONLY on
`gold_disease_panel_synthetic_distorted.parquet` -- there is no real-data
flavor yet. `data_vintage.mode == "synthetic (distorted)"` on every model
card. This module therefore:
  - never reads `mode=real|synthetic` from the request (unlike every other
    `app/modules/*` service) -- there is only one trained flavor to serve,
    and silently branching on the app's global demo-mode toggle here would
    misrepresent these numbers as validated against real data when the
    toggle happens to say "real".
  - always feeds the model the SAME synthetic climate panel it was trained
    on (`pipeline/forecast/config.CLIMATE_PANEL_SYNTHETIC`), never the real
    climate panel -- using real climate readings with a synthetic-fit model
    would not be more "real", it would just be an untested input distribution.
  - echoes each disease's `data_vintage` straight from its model card in
    every response, so the frontend can badge honestly without hardcoding
    the synthetic-only fact a second place it could drift out of sync.

Inference feature-building deliberately does NOT call
`pipeline.forecast.features.build_feature_matrix` directly -- that function
recomputes standardization (mean/std) AND province-dummy columns from
whatever rows are passed to it, which is correct for a training call (many
thousands of rows spanning all provinces) but silently wrong for a single
(district, epiweek) inference row: a 1-row input would standardize by
subtracting itself (producing all-zero features) and `pd.get_dummies` on a
single province would produce 0 or 1 dummy columns instead of the 6 the
model was actually fit on. Instead this module:
  - reuses `build_crossbasis_term` / `build_seasonal_harmonics` UNCHANGED
    (these two are already purely row-wise -- safe to call on 1 row), and
  - reuses the model's OWN stored `standardization` (means/scales, fit-time
    constants) and OWN stored `feature_names` (to recover the exact
    province-dummy column order/reference level) rather than recomputing
    either from the inference-time input.
  - reuses `CensoredNBGLM.predict_mean` (-> `_mu_from_linpred`) verbatim for
    the actual prediction -- never reimplemented.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

from app import config as app_config
from app.problems import ApiProblem

_REPO_ROOT = str(app_config.REPO_ROOT)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from pipeline.forecast import config as fcfg  # noqa: E402
from pipeline.forecast.features import build_crossbasis_term, build_seasonal_harmonics  # noqa: E402
from pipeline.forecast.baseline import predict_seasonal_naive  # noqa: E402

DISEASES: list[str] = list(fcfg.DISEASE_CATEGORY.keys())  # ["dengue", "malaria", "cholera", "ari"]
DEFAULT_HORIZON_WEEKS = 4


def _finite_or_none(x) -> float | None:
    """NaN/inf are not valid JSON -- every numeric value that can come from
    a model prediction, a std-dev over a thin sample, or a ratio with a
    zero/missing denominator MUST be sanitized before it reaches a response
    body, or it either breaks JSON parsing client-side or (worse) is
    silently coerced by some serializers into a value that looks like real
    data. Never skip this on a field just because it "usually" has a value."""
    if x is None:
        return None
    try:
        xf = float(x)
    except (TypeError, ValueError):
        return None
    return xf if np.isfinite(xf) else None


class _State:
    loaded: bool = False
    l2: dict = {}
    l1: dict = {}
    cards: dict = {}
    validation: list = []
    gaz: pd.DataFrame | None = None
    climate: pd.DataFrame | None = None
    epiweeks: list[str] = []
    districts: list[dict] = []


_state = _State()


def _load() -> None:
    """Lazy-loaded, cached module-level singleton -- first forecast request
    pays the (sub-second) cost of reading 8 joblib files + 2 small CSV/
    parquet files; every request after that reuses the in-memory copy.
    Deliberately not wired into app/main.py's startup event: the forecast
    screen is one of several, and there is no reason to slow down every
    other endpoint's cold start for artifacts most sessions may never
    touch."""
    if _state.loaded:
        return

    for d in DISEASES:
        _state.l2[d] = joblib.load(fcfg.MODELS_DIR / f"{d}_l2.joblib")
        _state.l1[d] = joblib.load(fcfg.MODELS_DIR / f"{d}_l1.joblib")
        with open(fcfg.MODELS_DIR / f"{d}_model_card.json") as fh:
            _state.cards[d] = json.load(fh)
    with open(fcfg.MODELS_DIR / "recovery_validation_report.json") as fh:
        _state.validation = json.load(fh)

    # Same gazetteer population fill-forward logic as fit_models.py's
    # load_gazetteer() -- kept identical so population offsets at inference
    # time match what the model was fit against (median-by-province, then
    # overall median, never a bare NaN feeding log()).
    gaz = pd.read_csv(fcfg.DISTRICT_GAZETTEER)[["pcode", "district_en", "province_en", "population"]].copy()
    med_by_prov = gaz.groupby("province_en")["population"].transform("median")
    gaz["population"] = gaz["population"].fillna(med_by_prov)
    gaz["population"] = gaz["population"].fillna(gaz["population"].median())
    _state.districts = [
        {"pcode": pcode, "district": row["district_en"], "province": row["province_en"]}
        for pcode, row in gaz.set_index("pcode").sort_values("district_en").iterrows()
    ]
    _state.gaz = gaz.set_index("pcode")

    # The SAME synthetic climate panel every model was trained on -- see
    # module docstring. Not dropping any columns here (unlike fit_models.py's
    # load_climate(), which drops district_en/province_en/epi_week/etc.
    # before merging into the training panel): inference needs epi_week
    # (seasonal harmonics) straight off this row, and province/population
    # come from the gazetteer above rather than climate at all.
    clim = pd.read_parquet(fcfg.CLIMATE_PANEL_SYNTHETIC)
    _state.climate = clim.set_index(["pcode", "epiweek_id"]).sort_index()
    # Lexicographic sort is chronological here: "YYYY-Www" always has a
    # 4-digit year dominating the comparison, so e.g. "2020-W53" < "2021-W01"
    # sorts correctly despite the week number resetting -- verified against
    # the actual panel (2020-W53 .. 2026-W31, one partial year at each end).
    _state.epiweeks = sorted(clim["epiweek_id"].unique().tolist())
    _state.loaded = True


def _validation_row(disease: str) -> dict | None:
    return next((v for v in _state.validation if v.get("disease") == disease), None)


def _build_feature_row(disease: str, pcode: str, epiweek_id: str):
    """Returns (X, offset, epi_week_int) for one (disease, district, week) —
    a (1, n_features) design-matrix row built to EXACTLY match the column
    order/standardization the disease's L2 model was fit on. See module
    docstring for why this does not call build_feature_matrix directly."""
    bundle = _state.l2[disease]
    feature_names: list[str] = bundle["feature_names"]
    lag_config: dict = bundle["lag_config_used"]
    std = bundle["standardization"]
    means = np.array(std["means"], dtype=float)
    scales = np.array(std["scales"], dtype=float)

    try:
        clim_row = _state.climate.loc[(pcode, epiweek_id)]
    except KeyError:
        raise ApiProblem(
            404, "No climate reading for this district/week",
            f"pcode={pcode} epiweek={epiweek_id} in {fcfg.CLIMATE_PANEL_SYNTHETIC.name}",
        )
    if isinstance(clim_row, pd.DataFrame):  # defensive: panel is a 1-row-per-cell full grid
        clim_row = clim_row.iloc[0]

    gaz_row = _state.gaz.loc[pcode]
    province_en = gaz_row["province_en"]
    population = float(gaz_row["population"])

    climate_df = clim_row.to_frame().T  # 1-row DataFrame with the original column names

    blocks = []
    for var in ("precip", "temp"):
        lag_max = lag_config.get(var)
        if lag_max is None:
            continue
        feats, _names = build_crossbasis_term(climate_df, var, lag_max)
        blocks.append(feats)
    epi_week_int = int(clim_row["epi_week"])
    seasonal_feats, _names = build_seasonal_harmonics(np.array([float(epi_week_int)]))
    blocks.append(seasonal_feats)

    X_cont = np.column_stack(blocks)
    if X_cont.shape[1] != std["n_cont"]:
        raise ApiProblem(
            500, "Feature-shape mismatch",
            f"{disease}: built {X_cont.shape[1]} continuous features, model expects {std['n_cont']}",
        )
    X_cont_std = (X_cont - means) / scales

    province_names = [n[len("province_"):] for n in feature_names if n.startswith("province_")]
    prov_vec = np.array([[1.0 if p == province_en else 0.0 for p in province_names]])

    X = np.column_stack([np.ones((1, 1)), X_cont_std, prov_vec])
    if X.shape[1] != len(feature_names):
        raise ApiProblem(
            500, "Feature-shape mismatch",
            f"{disease}: assembled {X.shape[1]} features, model expects {len(feature_names)}",
        )
    offset = np.array([np.log(population)])
    return X, offset, epi_week_int


def _predict_one(disease: str, pcode: str, epiweek_id: str, district_en: str) -> dict:
    bundle = _state.l2[disease]
    model = bundle["model"]
    card = _state.cards[disease]

    X, offset, epi_week_int = _build_feature_row(disease, pcode, epiweek_id)
    mu = _finite_or_none(model.predict_mean(X, offset)[0])

    l1 = predict_seasonal_naive(_state.l1[disease], district_en, epi_week_int)
    l1_mean = _finite_or_none(l1["mean"])
    l1_std = _finite_or_none(l1["std"])

    val = _validation_row(disease)
    fallback_reference = _finite_or_none(val["mean_true_value_censored_cells"]) if val else None

    if l1_mean is not None and l1_mean > 0:
        reference, reference_source = l1_mean, "district_seasonal_history"
    elif fallback_reference is not None and fallback_reference > 0:
        reference, reference_source = fallback_reference, "disease_typical_level"
    else:
        reference, reference_source = None, None

    risk_ratio = (mu / reference) if (mu is not None and reference) else None

    return {
        "disease": disease,
        "category_raw": card["category_raw"],
        "l2_predicted_mean": mu,
        "l1_baseline": {"mean": l1_mean, "std": l1_std, "n_years": int(l1["n_years"])},
        "relative_risk_ratio": _finite_or_none(risk_ratio),
        "risk_reference_source": reference_source,
        "data_vintage": card["data_vintage"],
    }


def get_risk_scan(district: str | None, epiweek: str | None) -> dict:
    """Functionality 1 (decision-doc §2.7): today's (or any chosen) week's
    climate reading for one district, evaluated against all 4 diseases'
    currently-served models, ranked by relative risk (highest first).
    `relative_risk_ratio` = L2's predicted mean / a reference "typical"
    level for that disease -- the district's own L1 seasonal-naive history
    when available (sparse: most district/week/disease combos have none,
    since L1 only ever sees reported/zero rows), else the disease's overall
    mean true value among validated rank-censored cells (from
    recovery_validation_report.json) as a cross-disease-comparable fallback
    scale. Ranking on raw predicted counts would conflate a disease's
    typical scale (malaria's baseline ~150/week vs cholera's ~0.06) with
    actual elevation above normal, which is the wrong question for "which
    diseases are at risk right now"."""
    _load()
    pcode = district or _state.districts[0]["pcode"]
    if pcode not in _state.gaz.index:
        raise ApiProblem(400, "Unknown district pcode", f"district={district!r}")
    ew = epiweek or _state.epiweeks[-1]
    if ew not in _state.epiweeks:
        raise ApiProblem(
            400, "Unknown epiweek",
            f"epiweek={epiweek!r}; must be one of the {len(_state.epiweeks)} weeks the synthetic "
            f"climate panel covers ({_state.epiweeks[0]}..{_state.epiweeks[-1]})",
        )

    gaz_row = _state.gaz.loc[pcode]
    district_en = gaz_row["district_en"]
    district_info = {"pcode": pcode, "district": district_en, "province": gaz_row["province_en"]}

    results = [_predict_one(d, pcode, ew, district_en) for d in DISEASES]

    def sort_key(r: dict):
        if r["relative_risk_ratio"] is not None:
            return (0, -r["relative_risk_ratio"])
        if r["l2_predicted_mean"] is not None:
            return (1, -r["l2_predicted_mean"])
        return (2, 0.0)

    results.sort(key=sort_key)
    for i, r in enumerate(results):
        r["risk_rank"] = i + 1

    return {
        "district": district_info,
        "epiweek": ew,
        "diseases": results,
        "available_districts": _state.districts,
        "available_epiweeks": _state.epiweeks,
    }


def get_disease_forecast(category: str, epiweek: str | None, horizon_weeks: int = DEFAULT_HORIZON_WEEKS) -> dict:
    """Functionality 2 (decision-doc §2.7): one disease's currently-served
    model, projected across every district and a short horizon.

    Horizon note (see task brief's "use your judgment" call on multi-week
    projection): this DOES serve weeks_ahead = 0..horizon_weeks-1, because
    the synthetic climate panel already contains "future" weeks relative to
    any `epiweek` that isn't its own last row -- projecting forward here
    only means evaluating the already-fitted model at a later row of the
    SAME historical synthetic panel, never forecasting climate itself
    (which this project explicitly does not attempt). If `epiweek` is at or
    near the panel's last available week, fewer than `horizon_weeks` rows
    exist and `horizon_weeks_available` reports the true (possibly smaller)
    count -- never silently padded or extrapolated."""
    _load()
    if category not in DISEASES:
        raise ApiProblem(400, "Unknown disease category", f"category={category!r}; allowed={DISEASES}")
    ew0 = epiweek or _state.epiweeks[-1]
    if ew0 not in _state.epiweeks:
        raise ApiProblem(
            400, "Unknown epiweek",
            f"epiweek={epiweek!r}; must be one of the {len(_state.epiweeks)} weeks the synthetic "
            f"climate panel covers ({_state.epiweeks[0]}..{_state.epiweeks[-1]})",
        )

    start_idx = _state.epiweeks.index(ew0)
    horizon_eps = _state.epiweeks[start_idx: start_idx + max(1, horizon_weeks)]

    card = _state.cards[category]

    districts_out = []
    for d in _state.districts:
        pcode = d["pcode"]
        district_en = _state.gaz.loc[pcode, "district_en"]
        weekly = []
        for h, ew in enumerate(horizon_eps):
            X, offset, epi_week_int = _build_feature_row(category, pcode, ew)
            mu = _finite_or_none(_state.l2[category]["model"].predict_mean(X, offset)[0])
            l1 = predict_seasonal_naive(_state.l1[category], district_en, epi_week_int)
            weekly.append({
                "epiweek": ew,
                "weeks_ahead": h,
                "l2_predicted_mean": mu,
                "l1_baseline_mean": _finite_or_none(l1["mean"]),
            })
        districts_out.append({
            "pcode": pcode, "district": d["district"], "province": d["province"],
            "forecast": weekly,
        })

    return {
        "disease": category,
        "category_raw": card["category_raw"],
        "epiweek": ew0,
        "horizon_weeks_requested": horizon_weeks,
        "horizon_weeks_available": len(horizon_eps),
        "data_vintage": card["data_vintage"],
        "districts": districts_out,
        "available_districts": _state.districts,
        "available_epiweeks": _state.epiweeks,
    }


def get_validation_report() -> dict:
    """Surfaces recovery_validation_report.json (decision-doc §2.4/§2.5's
    ground-truth recovery experiment) close to as-is -- this is a real,
    defensible methodology-validation result (the censoring-aware model's
    corrected estimate vs. a withheld synthetic answer key, compared
    against a naive treat-rank-censored-as-zero baseline), not internal QA
    to bury. `rmse_improvement_pct` is negative for malaria in the current
    run (naive-as-zero beats the censoring-aware correction there) --
    passed through unedited; a validation report that only surfaced the
    wins would defeat its own purpose."""
    _load()
    return {
        "methodology_note": (
            "Ground-truth recovery validation: the synthetic distortion pipeline reproduces the "
            "real NIH top-10-per-table rank-censoring mechanism and withholds each cell's true value "
            "out-of-band as an answer key. This report compares the censoring-aware NB-GLM's "
            "corrected point estimate for censored cells against that withheld ground truth, versus "
            "a naive baseline that treats every rank-censored cell as zero. Computed entirely on "
            "synthetic (distorted) data -- see /api/forecast/validation callers' data_vintage note."
        ),
        "results": _state.validation,
    }
