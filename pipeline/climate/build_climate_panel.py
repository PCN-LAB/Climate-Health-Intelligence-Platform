#!/usr/bin/env python3
"""
build_climate_panel.py — Aggregate the per-district daily ERA5 cache (written by
fetch_era5.py) into a district x epi-week climate panel for CHIP.

Epi-week convention: WHO/ISO, Monday-start, week 1 contains the year's first
Thursday (ADR-008: docs/architecture_v1/architecture/adr/008-epiweek-convention.md).
Implemented via the `epiweeks` PyPI package with system="iso", which is exactly
this convention. epiweek_id is rendered as "YYYY-Www" (e.g. "2024-W27"); epi_year
and epi_week are also emitted as separate integer columns per the task spec, and
epi_year is the ISO week-year (which can differ from the calendar year of
week_start_date at year boundaries — e.g. 2021-01-01 falls in ISO week 2020-W53).

Aggregation rules per district x epiweek:
  - precip_sum_mm         = SUM of precipitation_sum over the days present (never mean)
  - precip_days_gt1mm     = count of days with precipitation_sum > 1mm
  - temp_max_mean         = mean of temperature_2m_max
  - temp_min_mean         = mean of temperature_2m_min
  - temp_mean             = mean of temperature_2m_mean
  - rh_mean               = mean of relative_humidity_2m_mean
  - heat_stress_days_ge40c = count of days with temperature_2m_max >= 40C
  - days_covered          = count of daily records actually present that week
                             (<7 => partial week, e.g. at the edges of the fetch
                             window; NOT silently treated as a full week)

Lag / rolling features (computed per district, ordered by actual week_start_date,
never by string-sorting the epiweek label, so year boundaries are handled correctly):
  - precip_sum_mm_lag_1w .. _lag_26w
  - temp_mean_lag_1w .. _lag_26w
  - precip_sum_mm_roll4w_sum / _roll8w_sum / _roll12w_sum (rolling sum, current
    week inclusive)

Window extended from 4 to 26 weeks per docs/GROUNDING-AUDIT.md §5/§5b: published
dengue-rainfall lags run 8-15 weeks (mean ~9w), with a documented bimodal
structure (heavy rain 1-5w, moderate rain 10-20w — Bangkok DLNM study). A 4-week
cap cannot see any of this. 26 weeks covers both arms of the bimodal structure and
stays inside biological plausibility (container filling -> larval development ->
adult emergence -> extrinsic incubation -> human incubation -> care-seeking sums to
roughly 4-12 weeks) while stopping short of the ~52-week annual cycle where
correlation with a lagged predictor is pure seasonal confounding, not signal
(lag ~52w compares this monsoon to the *next* monsoon).

A gap check confirms each district's weekly series has no missing epiweeks before
lags are computed (lags are then a simple groupby+shift, which is only correct if
consecutive rows really are consecutive weeks).
"""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd
from epiweeks import Week

REPO_ROOT = Path(__file__).resolve().parents[2]
CACHE_DIR = REPO_ROOT / "pipeline" / "climate" / "cache"
GOLD_DIR = REPO_ROOT / "pipeline" / "gold"

HEAT_STRESS_THRESHOLD_C = 40.0
PRECIP_WET_DAY_THRESHOLD_MM = 1.0

LAG_WEEKS = list(range(1, 27))  # 1w .. 26w — see module docstring
ROLL_WEEKS = [4, 8, 12]


def load_daily_frame() -> pd.DataFrame:
    """Read every cached per-district JSON into one long daily dataframe."""
    rows = []
    cache_files = sorted(CACHE_DIR.glob("*.json"))
    cache_files = [p for p in cache_files if p.name != "_manifest.json"]
    if not cache_files:
        raise FileNotFoundError(
            f"No cached district files found in {CACHE_DIR}. Run fetch_era5.py first."
        )
    for path in cache_files:
        with open(path) as f:
            rec = json.load(f)
        daily = rec.get("daily", {})
        times = daily.get("time", [])
        if not times:
            continue
        n = len(times)
        df = pd.DataFrame({
            "pcode": rec["pcode"],
            "district_en": rec["district_en"],
            "province_en": rec["province_en"],
            "date": pd.to_datetime(times),
        })
        for var in ["precipitation_sum", "temperature_2m_max", "temperature_2m_min",
                    "temperature_2m_mean", "relative_humidity_2m_mean",
                    "et0_fao_evapotranspiration"]:
            series = daily.get(var)
            df[var] = series if series is not None and len(series) == n else pd.NA
        rows.append(df)
    daily_df = pd.concat(rows, ignore_index=True)
    return daily_df


def assign_epiweek(daily_df: pd.DataFrame) -> pd.DataFrame:
    def _week_info(d):
        w = Week.fromdate(d.date(), system="iso")
        return w.year, w.week, w.startdate()

    info = daily_df["date"].apply(_week_info)
    daily_df = daily_df.copy()
    daily_df["epi_year"] = info.apply(lambda t: t[0])
    daily_df["epi_week"] = info.apply(lambda t: t[1])
    daily_df["week_start_date"] = info.apply(lambda t: pd.Timestamp(t[2]))
    daily_df["epiweek_id"] = daily_df.apply(
        lambda r: f"{r['epi_year']}-W{r['epi_week']:02d}", axis=1
    )
    return daily_df


def aggregate_weekly(daily_df: pd.DataFrame) -> pd.DataFrame:
    def agg_group(g: pd.DataFrame) -> pd.Series:
        precip = g["precipitation_sum"].dropna()
        tmax = g["temperature_2m_max"].dropna()
        tmin = g["temperature_2m_min"].dropna()
        tmean = g["temperature_2m_mean"].dropna()
        rh = g["relative_humidity_2m_mean"].dropna()
        et0 = g["et0_fao_evapotranspiration"].dropna()
        return pd.Series({
            "days_covered": len(g),
            "precip_sum_mm": precip.sum() if len(precip) else pd.NA,
            "precip_days_gt1mm": int((precip > PRECIP_WET_DAY_THRESHOLD_MM).sum()),
            "temp_max_mean": tmax.mean() if len(tmax) else pd.NA,
            "temp_min_mean": tmin.mean() if len(tmin) else pd.NA,
            "temp_mean": tmean.mean() if len(tmean) else pd.NA,
            "rh_mean": rh.mean() if len(rh) else pd.NA,
            "et0_mean": et0.mean() if len(et0) else pd.NA,
            "heat_stress_days_ge40c": int((tmax >= HEAT_STRESS_THRESHOLD_C).sum()),
        })

    group_cols = ["pcode", "district_en", "province_en", "epiweek_id", "epi_year",
                  "epi_week", "week_start_date"]
    weekly = (
        daily_df.groupby(group_cols, as_index=False, sort=False)
        .apply(agg_group, include_groups=False)
    )
    weekly = weekly.sort_values(["pcode", "week_start_date"]).reset_index(drop=True)
    return weekly


def check_no_gaps(weekly: pd.DataFrame) -> list[str]:
    """Return list of pcodes with non-consecutive epiweeks (7-day gaps expected)."""
    bad = []
    for pcode, g in weekly.groupby("pcode"):
        g = g.sort_values("week_start_date")
        diffs = g["week_start_date"].diff().dropna()
        if not (diffs == pd.Timedelta(days=7)).all():
            bad.append(pcode)
    return bad


def add_lags(weekly: pd.DataFrame) -> pd.DataFrame:
    weekly = weekly.sort_values(["pcode", "week_start_date"]).reset_index(drop=True)
    grouped = weekly.groupby("pcode", sort=False)
    for lag in LAG_WEEKS:
        weekly[f"precip_sum_mm_lag_{lag}w"] = grouped["precip_sum_mm"].shift(lag)
        weekly[f"temp_mean_lag_{lag}w"] = grouped["temp_mean"].shift(lag)
    # rolling N-week sums of precipitation, current week inclusive, per district
    for w in ROLL_WEEKS:
        weekly[f"precip_sum_mm_roll{w}w_sum"] = (
            grouped["precip_sum_mm"]
            .rolling(window=w, min_periods=1)
            .sum()
            .reset_index(level=0, drop=True)
        )
    return weekly


def main() -> int:
    print("Loading cached daily data...")
    daily_df = load_daily_frame()
    n_districts = daily_df["pcode"].nunique()
    print(f"{len(daily_df)} daily rows across {n_districts} districts.")

    daily_df = assign_epiweek(daily_df)

    print("Aggregating to epiweek...")
    weekly = aggregate_weekly(daily_df)
    print(f"{len(weekly)} district-epiweek rows.")

    bad_gaps = check_no_gaps(weekly)
    if bad_gaps:
        print(f"WARNING: {len(bad_gaps)} districts have non-consecutive epiweeks "
              f"(lags may be misaligned across the gap): {bad_gaps[:10]}")
    else:
        print("Gap check OK: every district has a fully consecutive weekly series.")

    print("Computing lag / rolling features...")
    weekly = add_lags(weekly)

    # column order
    lag_cols = []
    for lag in LAG_WEEKS:
        lag_cols += [f"precip_sum_mm_lag_{lag}w", f"temp_mean_lag_{lag}w"]
    roll_cols = [f"precip_sum_mm_roll{w}w_sum" for w in ROLL_WEEKS]
    cols = [
        "pcode", "district_en", "province_en", "epiweek_id", "epi_year", "epi_week",
        "week_start_date", "days_covered",
        "precip_sum_mm", "precip_days_gt1mm", "temp_max_mean", "temp_min_mean",
        "temp_mean", "rh_mean", "et0_mean", "heat_stress_days_ge40c",
    ] + roll_cols + lag_cols
    weekly = weekly[cols]

    GOLD_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = GOLD_DIR / "gold_climate_panel.csv"
    parquet_path = GOLD_DIR / "gold_climate_panel.parquet"
    weekly.to_csv(csv_path, index=False)
    weekly.to_parquet(parquet_path, index=False)
    print(f"Wrote {csv_path} and {parquet_path} ({len(weekly)} rows, "
          f"{weekly['pcode'].nunique()} districts).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
