#!/usr/bin/env python3
"""
fetch_era5.py — Resumable, polite fetcher for daily ERA5-reanalysis climate data
from the Open-Meteo Historical Weather (archive) API, one record per district
centroid, for the CHIP Pakistan climate-health platform.

WHY THIS SOURCE
----------------
The only climate data available locally (/home/usaid/Desktop/weather/) is 7 days
of global ECMWF GRIB with variables 2t/2d/skt and NO PRECIPITATION variable — it
cannot support the platform's flagship causal chain (heavy rainfall -> standing
water -> Aedes breeding -> dengue). Open-Meteo's ERA5 archive API is free, keyless,
daily-resolution, and available back to 1940, and precipitation_sum is directly
available. See pipeline/climate/README.md for the full rationale and licensing
terms (CC BY 4.0, attribution required, non-commercial free tier).

ENDPOINT (verified working from this machine)
-----------------------------------------------
GET https://archive-api.open-meteo.com/v1/archive
    ?latitude=<lat[,lat2,...]>&longitude=<lon[,lon2,...]>
    &start_date=YYYY-MM-DD&end_date=YYYY-MM-DD
    &daily=<comma-separated variable list>
    &timezone=Asia%2FKarachi

Multi-location batching: passing comma-separated latitude= and longitude= lists
returns a JSON ARRAY (one object per location, in the same order as the input
lists) instead of a single object. Verified empirically (see probe below and the
manual tests run before this script was written). Empirically, batches of ~10-15
locations over the full 2021-2026 date range complete in a few seconds; a batch of
20 locations triggered a 429 ("Minutely API request limit exceeded") during manual
testing, most likely because Open-Meteo weights quota consumption by the number of
locations x variables x days requested, not just HTTP request count (their pricing
FAQ confirms wide/long requests "can increase the number of API calls" counted
against quota). This script therefore uses a conservative batch size and adds
delay + exponential backoff.

RESUMABILITY
------------
Each district's full daily time series is cached as its own JSON file under
CACHE_DIR/<pcode>.json. Before building request batches, any pcode that already
has a valid, complete cache file is skipped entirely — no wasted API calls on
rerun. A batch is only written to cache once the whole HTTP response for that
batch has been parsed successfully, so a crash mid-run leaves at most one
in-flight batch (<= BATCH_SIZE districts) to redo, never re-fetches completed work.

POLITENESS
----------
- Sequential (not parallel) batches, with DELAY_BETWEEN_CALLS between requests.
- Exponential backoff on HTTP 429 / 5xx (starts at BASE_BACKOFF_SEC, doubles, caps
  at MAX_BACKOFF_SEC), up to MAX_RETRIES attempts per batch before giving up and
  logging a failure (no fabricated data).
- Clear descriptive User-Agent with contact info.

USAGE
-----
    .venv/bin/python pipeline/climate/fetch_era5.py
Safe to Ctrl-C and rerun; already-cached districts are skipped.
"""

from __future__ import annotations

import json
import sys
import time
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd
import requests

# --------------------------------------------------------------------------- #
# Config
# --------------------------------------------------------------------------- #

REPO_ROOT = Path(__file__).resolve().parents[2]
GAZETTEER_PATH = REPO_ROOT / "geo" / "district_gazetteer.csv"
CACHE_DIR = REPO_ROOT / "pipeline" / "climate" / "cache"
LOG_PATH = REPO_ROOT / "pipeline" / "climate" / "logs" / "fetch_log.jsonl"
MANIFEST_PATH = REPO_ROOT / "pipeline" / "climate" / "cache" / "_manifest.json"

API_URL = "https://archive-api.open-meteo.com/v1/archive"
TIMEZONE = "Asia/Karachi"

START_DATE = "2021-01-01"
END_DATE = "2026-07-31"

REQUESTED_DAILY_VARS = [
    "precipitation_sum",
    "temperature_2m_max",
    "temperature_2m_min",
    "temperature_2m_mean",
    "relative_humidity_2m_mean",
    "et0_fao_evapotranspiration",
]

BATCH_SIZE = 10          # locations per HTTP request (tested safe; 20 triggered 429)
DELAY_BETWEEN_CALLS = 2.0  # seconds, politeness delay between successful batches
BASE_BACKOFF_SEC = 30.0
MAX_BACKOFF_SEC = 300.0
MAX_RETRIES = 6

USER_AGENT = (
    "CHIP-Pakistan-Climate-Health-Research/1.0 "
    "(non-commercial research platform; contact: rajamuhammadali04@gmail.com)"
)


# --------------------------------------------------------------------------- #
# Logging helper
# --------------------------------------------------------------------------- #

def log_event(event: dict) -> None:
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    event = {"ts": datetime.now(timezone.utc).isoformat(), **event}
    with open(LOG_PATH, "a") as f:
        f.write(json.dumps(event) + "\n")


# --------------------------------------------------------------------------- #
# Stats tracked across the run, used to write the manifest at the end
# --------------------------------------------------------------------------- #

@dataclass
class RunStats:
    api_calls_made: int = 0
    retries: int = 0
    batches_succeeded: int = 0
    batches_failed: int = 0
    districts_fetched_this_run: int = 0
    districts_skipped_cached: int = 0
    districts_failed: list = field(default_factory=list)
    variables_requested: list = field(default_factory=list)
    variables_available: list = field(default_factory=list)
    started_at: str = ""
    finished_at: str = ""


# --------------------------------------------------------------------------- #
# Probe: determine which requested daily variables the API actually returns
# --------------------------------------------------------------------------- #

def probe_variables(session: requests.Session) -> list[str]:
    """Ask the API for all requested variables on a tiny single-location,
    3-day window; return the subset the API actually echoes back in
    daily_units (i.e. the ones it accepted), dropping any it silently
    rejects. Uses Lahore (31.55, 74.34) as the probe point, matching the
    endpoint verified working in the task brief."""
    params = {
        "latitude": 31.55,
        "longitude": 74.34,
        "start_date": "2024-07-01",
        "end_date": "2024-07-03",
        "daily": ",".join(REQUESTED_DAILY_VARS),
        "timezone": TIMEZONE,
    }
    resp = session.get(API_URL, params=params, timeout=60)
    resp.raise_for_status()
    data = resp.json()
    daily_units = data.get("daily_units", {})
    available = [v for v in REQUESTED_DAILY_VARS if v in daily_units]
    dropped = [v for v in REQUESTED_DAILY_VARS if v not in daily_units]
    print(f"[probe] available: {available}")
    if dropped:
        print(f"[probe] DROPPED (not returned by API): {dropped}")
    log_event({
        "event": "probe",
        "requested": REQUESTED_DAILY_VARS,
        "available": available,
        "dropped": dropped,
    })
    return available


# --------------------------------------------------------------------------- #
# Gazetteer loading
# --------------------------------------------------------------------------- #

def load_districts() -> pd.DataFrame:
    if not GAZETTEER_PATH.exists():
        raise FileNotFoundError(
            f"Gazetteer not found at {GAZETTEER_PATH}. "
            "Run the geo fallback (representative_point on pakistan_districts.geojson) "
            "or wait for the concurrent gazetteer worker."
        )
    df = pd.read_csv(GAZETTEER_PATH)
    required = {"pcode", "district_en", "province_en", "centroid_lat", "centroid_lon"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Gazetteer missing required columns: {missing}")
    df = df.sort_values("pcode").reset_index(drop=True)
    return df


def cache_path(pcode: str) -> Path:
    return CACHE_DIR / f"{pcode}.json"


def is_cached(pcode: str) -> bool:
    p = cache_path(pcode)
    if not p.exists():
        return False
    try:
        with open(p) as f:
            d = json.load(f)
        return bool(d.get("daily", {}).get("time"))
    except Exception:
        return False


# --------------------------------------------------------------------------- #
# Fetch one batch (list of district rows) with retry/backoff
# --------------------------------------------------------------------------- #

def fetch_batch(
    session: requests.Session,
    districts: list[dict],
    daily_vars: list[str],
    stats: RunStats,
) -> bool:
    """Fetch a batch of districts in one multi-location API call. On success,
    write one cache JSON per district and return True. On persistent failure
    after retries, log the failure (no fabricated data) and return False."""
    lats = ",".join(f"{d['centroid_lat']:.6f}" for d in districts)
    lons = ",".join(f"{d['centroid_lon']:.6f}" for d in districts)
    params = {
        "latitude": lats,
        "longitude": lons,
        "start_date": START_DATE,
        "end_date": END_DATE,
        "daily": ",".join(daily_vars),
        "timezone": TIMEZONE,
    }
    pcodes = [d["pcode"] for d in districts]

    backoff = BASE_BACKOFF_SEC
    for attempt in range(1, MAX_RETRIES + 1):
        stats.api_calls_made += 1
        try:
            resp = session.get(API_URL, params=params, timeout=120)
        except requests.exceptions.RequestException as e:
            log_event({
                "event": "request_exception", "pcodes": pcodes,
                "attempt": attempt, "error": str(e),
            })
            if attempt == MAX_RETRIES:
                stats.batches_failed += 1
                stats.districts_failed.extend(pcodes)
                return False
            time.sleep(min(backoff, MAX_BACKOFF_SEC))
            backoff *= 2
            stats.retries += 1
            continue

        if resp.status_code == 200:
            try:
                payload = resp.json()
            except ValueError:
                log_event({"event": "bad_json", "pcodes": pcodes, "attempt": attempt})
                stats.batches_failed += 1
                stats.districts_failed.extend(pcodes)
                return False

            # single-location requests return one object, not a list
            locations = payload if isinstance(payload, list) else [payload]
            if len(locations) != len(districts):
                log_event({
                    "event": "shape_mismatch", "pcodes": pcodes,
                    "expected": len(districts), "got": len(locations),
                })
                stats.batches_failed += 1
                stats.districts_failed.extend(pcodes)
                return False

            CACHE_DIR.mkdir(parents=True, exist_ok=True)
            for district, loc in zip(districts, locations):
                record = {
                    "pcode": district["pcode"],
                    "district_en": district["district_en"],
                    "province_en": district["province_en"],
                    "requested_lat": district["centroid_lat"],
                    "requested_lon": district["centroid_lon"],
                    "api_lat": loc.get("latitude"),
                    "api_lon": loc.get("longitude"),
                    "elevation_m": loc.get("elevation"),
                    "timezone": loc.get("timezone"),
                    "start_date": START_DATE,
                    "end_date": END_DATE,
                    "daily_units": loc.get("daily_units", {}),
                    "daily": loc.get("daily", {}),
                    "fetched_at": datetime.now(timezone.utc).isoformat(),
                    "source_url": API_URL,
                    "source_params_daily": daily_vars,
                }
                with open(cache_path(district["pcode"]), "w") as f:
                    json.dump(record, f)
                stats.districts_fetched_this_run += 1

            stats.batches_succeeded += 1
            log_event({
                "event": "batch_success", "pcodes": pcodes,
                "attempt": attempt, "n_locations": len(locations),
            })
            return True

        if resp.status_code == 429 or 500 <= resp.status_code < 600:
            log_event({
                "event": "retryable_http_error", "pcodes": pcodes,
                "status": resp.status_code, "attempt": attempt,
                "body": resp.text[:500],
            })
            if attempt == MAX_RETRIES:
                stats.batches_failed += 1
                stats.districts_failed.extend(pcodes)
                print(f"  [FAIL] batch {pcodes[:3]}... gave up after {attempt} attempts "
                      f"(last status {resp.status_code})")
                return False
            sleep_for = min(backoff, MAX_BACKOFF_SEC)
            print(f"  [retry] HTTP {resp.status_code} on batch {pcodes[:3]}..., "
                  f"backing off {sleep_for:.0f}s (attempt {attempt}/{MAX_RETRIES})")
            time.sleep(sleep_for)
            backoff *= 2
            stats.retries += 1
            continue

        # non-retryable error (4xx other than 429)
        log_event({
            "event": "fatal_http_error", "pcodes": pcodes,
            "status": resp.status_code, "attempt": attempt, "body": resp.text[:500],
        })
        stats.batches_failed += 1
        stats.districts_failed.extend(pcodes)
        print(f"  [FAIL] batch {pcodes[:3]}... HTTP {resp.status_code} (non-retryable)")
        return False

    return False


# --------------------------------------------------------------------------- #
# Main
# --------------------------------------------------------------------------- #

def main() -> int:
    stats = RunStats(started_at=datetime.now(timezone.utc).isoformat())
    stats.variables_requested = REQUESTED_DAILY_VARS

    session = requests.Session()
    session.headers.update({"User-Agent": USER_AGENT})

    print(f"Probing available daily variables at {API_URL} ...")
    daily_vars = probe_variables(session)
    stats.variables_available = daily_vars
    if not daily_vars:
        print("FATAL: no requested variables were accepted by the API.")
        return 1
    time.sleep(DELAY_BETWEEN_CALLS)

    districts_df = load_districts()
    all_districts = districts_df.to_dict("records")
    print(f"Loaded {len(all_districts)} districts from {GAZETTEER_PATH}")

    todo = [d for d in all_districts if not is_cached(d["pcode"])]
    stats.districts_skipped_cached = len(all_districts) - len(todo)
    print(f"{stats.districts_skipped_cached} already cached, {len(todo)} to fetch.")

    if not todo:
        print("Nothing to do — all districts already cached.")
    else:
        batches = [todo[i:i + BATCH_SIZE] for i in range(0, len(todo), BATCH_SIZE)]
        print(f"Fetching in {len(batches)} batches of up to {BATCH_SIZE} districts each.")
        for i, batch in enumerate(batches, 1):
            pcodes = [d["pcode"] for d in batch]
            print(f"[{i}/{len(batches)}] fetching {pcodes}")
            ok = fetch_batch(session, batch, daily_vars, stats)
            status = "OK" if ok else "FAILED"
            print(f"    -> {status}")
            if i < len(batches):
                time.sleep(DELAY_BETWEEN_CALLS)

    stats.finished_at = datetime.now(timezone.utc).isoformat()

    cached_now = [d["pcode"] for d in all_districts if is_cached(d["pcode"])]
    manifest = {
        "run_stats": stats.__dict__,
        "total_districts_in_gazetteer": len(all_districts),
        "total_districts_cached": len(cached_now),
        "districts_still_missing": sorted(
            set(d["pcode"] for d in all_districts) - set(cached_now)
        ),
        "start_date": START_DATE,
        "end_date": END_DATE,
        "api_url": API_URL,
        "timezone": TIMEZONE,
    }
    with open(MANIFEST_PATH, "w") as f:
        json.dump(manifest, f, indent=2)

    print()
    print(f"Done. {len(cached_now)}/{len(all_districts)} districts cached.")
    print(f"API calls made this run: {stats.api_calls_made}  retries: {stats.retries}")
    if manifest["districts_still_missing"]:
        print(f"MISSING (not fabricated, left absent): {manifest['districts_still_missing']}")
    print(f"Manifest written to {MANIFEST_PATH}")
    return 0 if not manifest["districts_still_missing"] else 2


if __name__ == "__main__":
    sys.exit(main())
