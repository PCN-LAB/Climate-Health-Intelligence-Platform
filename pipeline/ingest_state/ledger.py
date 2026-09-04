#!/usr/bin/env python3
"""
pipeline/ingest_state/ledger.py — the ingestion watermark ledger.

WHY THIS EXISTS (decision doc §1.2 / §1.5)
-------------------------------------------
docs/DECISION-ingestion-and-forecast-architecture.md §1.2 calls for "a lightweight
ingestion ledger/watermark, even for today's still-manual sources: a table (source_id,
last_ingested_at, last_record_id or equivalent cursor) that every adapter reads and
updates." This module is that table. It is deliberately storage-agnostic about *what*
a cursor means, because CHIP's existing sources are not a uniform shape:

  - The bulletin sources (NIH, DHIS, WHO, PITB-DSS, AJK, KPK, Punjab Health Week) are
    NOT a database with an incrementing id -- they are individual dated Markdown files
    dropped into `Data_sources_1/<SOURCE>/{MD,out/MD}/`. "New since last run" for these
    means "files whose (path, mtime, size) triple wasn't seen at the last watermark",
    i.e. a **file-set cursor**, not an offset. This is exactly the file-driven case the
    decision doc anticipates (§1.2: "likely file-mtime-based or file-path-set-based for
    these file-driven sources ... not an offset-based cursor").
  - The climate source (ERA5 cache, `pipeline/climate/cache/*.json`) is the same shape:
    one cached file per district, refreshed by `fetch_era5.py`'s own resumable cache
    logic. Same file-set cursor treatment.
  - The gold-layer scripts (`extract_gold_panel.py`, `build_climate_panel.py`, etc.) are
    monolithic, no-argument, idempotent whole-directory scans -- confirmed by reading
    them (see pipeline/dagster_project/README-DECISIONS.md for the full reasoning).
    They are not incrementally aware and reprocess everything every run. For these, a
    **cursor is not meaningful** in the offset sense; the ledger instead records a
    **script_invocation** watermark: did the wrapped script run, when, with what exit
    code, and what row count did it produce. This still satisfies "did source X run,
    and when" (ADR-002 A3's stated authority question) without inventing a fake
    incremental cursor for a script that has no notion of partial processing.

Schema (DuckDB table `ingestion_ledger`)
-----------------------------------------
    source_id          VARCHAR PRIMARY KEY   -- e.g. 'bronze:NIH', 'gold:disease_panel'
    last_ingested_at   TIMESTAMP             -- wall-clock watermark: "as of when is this
                                                 source's data reflected downstream"
    cursor_type        VARCHAR               -- 'file_set' | 'script_invocation'
    cursor_value       VARCHAR (JSON)        -- shape depends on cursor_type, see below
    notes              VARCHAR (JSON)        -- free-form per-run observability (row
                                                 counts, new/changed file counts, exit
                                                 code, duration) -- NOT used for
                                                 incremental-processing decisions, purely
                                                 for humans/the Dagster UI
    updated_at         TIMESTAMP             -- when this ledger row was last written
                                                 (distinct from last_ingested_at so a
                                                 no-op run can still prove it *checked*)

cursor_value shapes
--------------------
  file_set:
      {"file_count": int, "max_mtime_epoch": float,
       "files": {"<relpath>": {"mtime": float, "size": int}, ...}}
  script_invocation:
      {"script": "<path invoked>", "exit_code": int, "duration_s": float,
       "row_counts": {"<output_name>": int, ...}}

This module has zero dependencies beyond duckdb (already a project convention per
docs/HANDOFF.md) and the stdlib. It is imported by the Dagster assets in
pipeline/dagster_project/assets/, but is intentionally standalone / importable outside
Dagster too (e.g. from a notebook or a future non-Dagster adapter).
"""
from __future__ import annotations

import json
import os
import random
import time
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import duckdb

LEDGER_DIR = Path(__file__).resolve().parent
LEDGER_PATH = LEDGER_DIR / "ledger.db"

# DuckDB is single-writer (decision doc §1.4's "one specific technical gap to keep in
# mind"). The Dagster asset graph runs independent bronze/gold assets as separate
# subprocesses under the multiprocess executor, so two assets can legitimately try to
# open this ledger at the same instant (observed in testing: bronze_bulletin_sources
# and bronze_climate_cache racing on startup). Ledger writes are single small upserts
# lasting milliseconds, so a short bounded retry-with-backoff is the correct minimal
# fix here (exactly the scale of fix §1.4 anticipates -- not a queue, not a migration
# off DuckDB, just tolerate a few-hundred-ms lock contention window).
_MAX_CONNECT_RETRIES = 20
_RETRY_BASE_DELAY_S = 0.1

_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS ingestion_ledger (
    source_id         VARCHAR PRIMARY KEY,
    last_ingested_at  TIMESTAMP,
    cursor_type       VARCHAR,
    cursor_value      VARCHAR,
    notes             VARCHAR,
    updated_at        TIMESTAMP
);
"""


def get_conn() -> duckdb.DuckDBPyConnection:
    """One short-lived connection per call site. DuckDB is single-writer (decision doc
    §1.4) -- callers should not hold this open across long-running work; open, do the
    read/write, close. Fine for this ledger's access pattern (a handful of upserts per
    Dagster asset run, never concurrent)."""
    LEDGER_DIR.mkdir(parents=True, exist_ok=True)
    last_err: Exception | None = None
    for attempt in range(_MAX_CONNECT_RETRIES):
        try:
            conn = duckdb.connect(str(LEDGER_PATH))
            conn.execute(_SCHEMA_SQL)
            return conn
        except duckdb.IOException as e:
            last_err = e
            time.sleep(_RETRY_BASE_DELAY_S * (1.5 ** attempt) + random.uniform(0, 0.05))
    raise last_err  # pragma: no cover - only reached if contention never clears


def get_watermark(source_id: str) -> dict[str, Any] | None:
    conn = get_conn()
    try:
        row = conn.execute(
            "SELECT source_id, last_ingested_at, cursor_type, cursor_value, notes, updated_at "
            "FROM ingestion_ledger WHERE source_id = ?",
            [source_id],
        ).fetchone()
    finally:
        conn.close()
    if row is None:
        return None
    return {
        "source_id": row[0],
        "last_ingested_at": row[1],
        "cursor_type": row[2],
        "cursor_value": json.loads(row[3]) if row[3] else None,
        "notes": json.loads(row[4]) if row[4] else None,
        "updated_at": row[5],
    }


def upsert_watermark(
    source_id: str,
    cursor_type: str,
    cursor_value: dict[str, Any],
    notes: dict[str, Any] | None = None,
    last_ingested_at: datetime | None = None,
) -> None:
    now = datetime.now(timezone.utc)
    last_ingested_at = last_ingested_at or now
    conn = get_conn()
    try:
        conn.execute(
            """
            INSERT INTO ingestion_ledger
                (source_id, last_ingested_at, cursor_type, cursor_value, notes, updated_at)
            VALUES (?, ?, ?, ?, ?, ?)
            ON CONFLICT (source_id) DO UPDATE SET
                last_ingested_at = excluded.last_ingested_at,
                cursor_type      = excluded.cursor_type,
                cursor_value     = excluded.cursor_value,
                notes            = excluded.notes,
                updated_at       = excluded.updated_at
            """,
            [
                source_id,
                last_ingested_at,
                cursor_type,
                json.dumps(cursor_value, default=str),
                json.dumps(notes, default=str) if notes is not None else None,
                now,
            ],
        )
    finally:
        conn.close()


def all_watermarks() -> list[dict[str, Any]]:
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT source_id, last_ingested_at, cursor_type, cursor_value, notes, updated_at "
            "FROM ingestion_ledger ORDER BY source_id"
        ).fetchall()
    finally:
        conn.close()
    out = []
    for row in rows:
        out.append({
            "source_id": row[0],
            "last_ingested_at": row[1],
            "cursor_type": row[2],
            "cursor_value": json.loads(row[3]) if row[3] else None,
            "notes": json.loads(row[4]) if row[4] else None,
            "updated_at": row[5],
        })
    return out


# --------------------------------------------------------------------------------
# file_set cursor helpers -- for the bulletin / ERA5-cache "bronze" sources
# --------------------------------------------------------------------------------

def scan_file_set(directories: list[Path | str], extensions: tuple[str, ...] | None = None) -> dict[str, Any]:
    """Build a file_set cursor_value for one source by scanning one or more directories.
    Keyed by path relative to the repo root so the cursor is stable across machines/runs.
    """
    from pathlib import Path as _P
    repo_root = Path(__file__).resolve().parents[2]
    files: dict[str, dict[str, Any]] = {}
    max_mtime = 0.0
    for d in directories:
        d = _P(d)
        if not d.exists():
            continue
        for f in sorted(d.iterdir()):
            if not f.is_file():
                continue
            if f.name.startswith("."):
                continue
            if extensions and f.suffix.lower() not in extensions:
                continue
            st = f.stat()
            try:
                rel = str(f.relative_to(repo_root))
            except ValueError:
                rel = str(f)
            files[rel] = {"mtime": st.st_mtime, "size": st.st_size}
            max_mtime = max(max_mtime, st.st_mtime)
    return {"file_count": len(files), "max_mtime_epoch": max_mtime, "files": files}


def diff_file_sets(previous: dict[str, Any] | None, current: dict[str, Any]) -> dict[str, Any]:
    """Compare a freshly-scanned file_set against the previously stored one; returns
    counts of new / modified / removed files (the "what's new since last watermark"
    the decision doc's bounded-batch-drain pattern calls for)."""
    prev_files = (previous or {}).get("files", {}) if previous else {}
    cur_files = current.get("files", {})
    new = [p for p in cur_files if p not in prev_files]
    removed = [p for p in prev_files if p not in cur_files]
    modified = [
        p for p in cur_files
        if p in prev_files and (
            cur_files[p]["mtime"] != prev_files[p]["mtime"]
            or cur_files[p]["size"] != prev_files[p]["size"]
        )
    ]
    return {
        "new_count": len(new),
        "modified_count": len(modified),
        "removed_count": len(removed),
        "new_files": new[:50],       # cap for readability in the ledger/UI
        "modified_files": modified[:50],
        "removed_files": removed[:50],
    }


def time_script(fn, *args, **kwargs) -> tuple[Any, float]:
    """Small helper: run fn, return (result, duration_seconds)."""
    t0 = time.monotonic()
    result = fn(*args, **kwargs)
    return result, time.monotonic() - t0
