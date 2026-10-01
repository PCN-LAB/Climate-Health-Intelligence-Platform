"""Builds the CHIP serving dataset once, at process startup, as a set of
DuckDB tables/views inside a single in-memory connection. Every module's
service.py queries this connection with SQL — nothing here holds a pandas
frame per-request, and nothing downstream re-does the joins below.

**Demo mode.** This module builds TWO independent in-memory DuckDB
databases, one for `mode=real` (the actual gappy surveillance data) and
one for `mode=synthetic` (a complete, gap-free stand-in with the identical
schema, produced by a separate pipeline worker). Both databases define the
exact same table names (`districts_dim`, `fact_dw`, ...) so every query
below and in every module's service.py is written once and reused
unchanged for either mode — only which connection it runs against differs.
`get_conn(mode)` returns a cursor on the right one. The synthetic parquet
files may not exist yet (the worker may still be running): if so, the
synthetic build is skipped with a warning and `mode=synthetic` requests
4xx with a clear message (see `_check_mode`) rather than the app crashing
or silently falling back to real data. Real mode is built unconditionally
and must always succeed standalone.

This module is deliberately the one place that knows about:
  - the three joins described in the task brief (district_raw -> pcode,
    category_raw -> canonical category, disease x climate on pcode+epiweek)
  - the tri-state value_status semantics (reported / zero / not_reported)
  - the NIH rank-censoring correction (see docs/FINDING-rank-censoring.md)
  - the count vs rate_pct/ratio unit split (see pipeline/gold/add_value_type.py) —
    every aggregate in fact_dw and the rank-censoring tables is filtered to
    value_type='count'; percentage/rate rows (e.g. "Malaria HW1 (%)",
    "Malaria | SPR") are never summed into a case-count total or placed on
    the same choropleth scale as counts. They are excluded from the served
    endpoints entirely for this MVP (not exposed as a separate metric),
    counted in /api/quality's value_type breakdown.

Everything else (routers/services) only ever reads the tables built here:
  districts_dim (carries population/population_census_year/population_source,
                  see geo/district_gazetteer.csv + docs/POPULATION-SOURCES.md),
  categories_dim, weeks_dim (has_disease/has_climate flags), provinces_dim,
  fact_dw             (district x epiweek x canonical category, ALL sources
                        combined, aggregated -- unchanged shape/behaviour)
  fact_dws            (district x epiweek x canonical category x SOURCE,
                        same resolution logic as fact_dw one grain finer --
                        what `source=` filters query against, spec Issue C)
  weeks_sources       (epiweek -> sources_available array)
  coverage_extents    (disease vs climate week extents, kept distinct)
  source_bounds / source_scope (per-source week range + geographic scope)
  default_epiweek_dim (per-source, plus 'ALL', newest-week-with-good-
                        coverage default -- see weekly_coverage/
                        source_median_coverage, spec Issue C/D2 fix)
  rank_censored_cells (district x epiweek x canonical category, inferred)
  climate_dim         (pcode x epiweek -> climate fields)
  quality_*           (precomputed data-quality rollups for /api/quality)
"""
from __future__ import annotations

import logging
import threading
import time

import duckdb

from app import config
from app.problems import ApiProblem
from curation import overrides as _ov

logger = logging.getLogger("chip.data.build")

VALID_MODES = ("real", "synthetic")

# Keyed by mode ("real" / "synthetic"); "real" is always present once
# build_database() has run, "synthetic" only if its gold parquet files
# existed at startup and built without error.
_DBS: dict[str, duckdb.DuckDBPyConnection] = {}
_STATS: dict[str, dict] = {}
# Guards reads/swaps of _DBS/_STATS (rebuild_real swaps in a freshly built real
# DB while requests are being served). _REBUILD_LOCK serializes rebuilds.
_LOCK = threading.RLock()
_REBUILD_LOCK = threading.Lock()


def _check_mode(mode: str) -> None:
    """Raises a clear 4xx ApiProblem for an invalid or not-yet-available
    mode. Called by get_conn()/get_stats() so every consumer gets the same
    behaviour without repeating this check."""
    if mode not in VALID_MODES:
        raise ApiProblem(400, "Invalid mode", f"mode must be one of {VALID_MODES}, got {mode!r}")
    with _LOCK:
        present = mode in _DBS
    if not present:
        if mode == "synthetic":
            raise ApiProblem(
                400,
                "Synthetic dataset not available",
                "The synthetic gold parquet files have not been built yet -- expected "
                f"{config.DISEASE_PANEL_SYNTHETIC} and {config.CLIMATE_PANEL_SYNTHETIC}. "
                "Use mode=real, or retry once the synthetic pipeline worker finishes.",
            )
        raise RuntimeError("Database not built yet — call build_database() at startup.")


def get_db(mode: str = "real") -> duckdb.DuckDBPyConnection:
    """Returns the shared build-time connection for one mode. Only use this
    at startup (app/data/build.py itself) — NOT from request-handling code,
    since FastAPI runs sync `def` route handlers in a thread pool and a
    single DuckDBPyConnection is not safe to share across concurrent
    threads (concurrent queries on one connection object can interleave
    and return wrong results for either caller). Request code must use
    get_conn()."""
    _check_mode(mode)
    with _LOCK:
        return _DBS[mode]


def get_conn(mode: str = "real") -> duckdb.DuckDBPyConnection:
    """Returns a fresh cursor on the in-memory database for the given mode,
    safe to use from any thread concurrently (DuckDB cursors share the
    underlying tables but each has its own execution state). Call this once
    per request in every module's service.py, passing through whatever
    `mode` the request asked for. Raises ApiProblem(400, ...) if `mode` is
    invalid or is 'synthetic' but the synthetic dataset hasn't been built."""
    _check_mode(mode)
    # Snapshot the connection under the lock, so a concurrent swap is atomic
    # from the caller's view. The cursor shares the database instance, so an
    # in-flight request keeps working on the old DB after a swap.
    with _LOCK:
        db = _DBS[mode]
        return db.cursor()


def is_mode_ready(mode: str) -> bool:
    with _LOCK:
        return mode in _DBS


def get_stats(mode: str = "real") -> dict:
    _check_mode(mode)
    with _LOCK:
        return _STATS.get(mode, {})


# ---------------------------------------------------------------------------
# SQL fragments
# ---------------------------------------------------------------------------

# Single normalization shared with the curation override helpers.
_normalize_expr = _ov.normalize_expr


def _slug_expr(col: str) -> str:
    """canonical_category -> stable id string used as the API's category id
    (e.g. 'Dengue' -> 'dengue', 'AWD (Acute Watery Diarrhoea / Suspected
    Cholera)' -> 'awd-acute-watery-diarrhoea-suspected-cholera')."""
    return (
        f"trim(both '-' from regexp_replace(regexp_replace(lower({col}), "
        "'[^a-z0-9]+', '-', 'g'), '-+', '-', 'g'))"
    )


def _build_one(
    mode: str,
    disease_path: str,
    climate_path: str,
    gazetteer_path: str,
    crosswalk_path: str,
    catmap_path: str,
    crosswalk_override_path: str | None = None,
    catmap_override_path: str | None = None,
) -> tuple[duckdb.DuckDBPyConnection, dict]:
    """Builds one complete set of serving tables (districts_dim, fact_dw,
    ...) inside a fresh in-memory DuckDB connection, from the given source
    paths. Called once for mode='real' and, if the synthetic parquet files
    exist, once more for mode='synthetic' -- identical table names and SQL
    either way, only the underlying parquet files differ. Returns
    (connection, stats_dict); raises on any error (missing/malformed
    files) so the caller can decide how to react (real must propagate,
    synthetic is caught and skipped with a warning)."""
    t0 = time.time()
    con = duckdb.connect(database=":memory:")
    con.execute("SET enable_progress_bar = false")

    # -- raw sources -----------------------------------------------------
    # Cumulative-flag columns (is_cumulative/cumulative_start_week/
    # cumulative_end_week) are being added to gold_disease_panel_typed.parquet
    # by a sibling worker concurrently with this build. Read them
    # defensively: probe the parquet's own schema (not a hardcoded column
    # list) and only select them if present, else synthesize
    # is_cumulative=false / cumulative_start_week=NULL / cumulative_end_week=NULL
    # for every row so every downstream query can rely on the three columns
    # always existing, and log once rather than crash if the columns
    # haven't landed yet. See docs/HANDOFF.md and CLAUDE_TASK_SPECIFICATION.md
    # Issue B.
    _disease_schema_cols = {
        r[0] for r in con.execute(
            f"DESCRIBE SELECT * FROM read_parquet('{disease_path}') LIMIT 0"
        ).fetchall()
    }
    _cumulative_cols = {"is_cumulative", "cumulative_start_week", "cumulative_end_week"}
    has_cumulative_cols = _cumulative_cols.issubset(_disease_schema_cols)
    # Source-cell coordinates (pipeline/gold extractor). Synthetic parquet has no source
    # document, so any of these missing from the file are synthesized as NULL INTEGER
    # here instead of touching the synthetic generator.
    _coord_cols = ("table_idx", "src_row", "src_col", "district_cell_row",
                   "district_cell_col", "category_cell_row", "category_cell_col")
    _missing_coord = [c for c in _coord_cols if c not in _disease_schema_cols]
    _coord_sql = "".join(f", CAST(NULL AS INTEGER) AS {c}" for c in _missing_coord)
    if "category_prefix" not in _disease_schema_cols:
        _coord_sql += ", CAST(NULL AS VARCHAR) AS category_prefix"
    if has_cumulative_cols:
        con.execute(
            f"CREATE VIEW raw_disease AS SELECT *{_coord_sql} FROM read_parquet('{disease_path}')"
        )
    else:
        logger.warning(
            "gold_disease_panel_typed.parquet has no is_cumulative/"
            "cumulative_start_week/cumulative_end_week columns yet -- "
            "defaulting is_cumulative=false for every row until the pipeline "
            "worker lands them (spec Issue B). This is not an error."
        )
        con.execute(
            f"""
            CREATE VIEW raw_disease AS
            SELECT *, false AS is_cumulative,
              CAST(NULL AS INTEGER) AS cumulative_start_week,
              CAST(NULL AS INTEGER) AS cumulative_end_week{_coord_sql}
            FROM read_parquet('{disease_path}')
            """
        )
    con.execute(f"CREATE VIEW raw_climate AS SELECT * FROM read_parquet('{climate_path}')")
    con.execute(f"CREATE VIEW raw_gazetteer AS SELECT * FROM read_csv_auto('{gazetteer_path}')")
    # Approved manual overrides (curation/overrides.py) are merged over the base
    # mappings; a missing override file means no overrides.
    con.execute(
        "CREATE VIEW raw_crosswalk AS "
        + _ov.effective_crosswalk_sql(con, crosswalk_path, crosswalk_override_path)
    )
    con.execute(
        "CREATE VIEW raw_catmap AS "
        + _ov.effective_category_map_sql(con, catmap_path, catmap_override_path)
    )

    n_disease_raw = con.execute("SELECT count(*) FROM raw_disease").fetchone()[0]
    n_climate_raw = con.execute("SELECT count(*) FROM raw_climate").fetchone()[0]
    logger.info("loaded gold_disease_panel: %d rows", n_disease_raw)
    logger.info("loaded gold_climate_panel: %d rows", n_climate_raw)

    # -- source-table grid sidecar (NLP Inspector) -----------------------
    # Real mode only: the cell grids the district_mapped coordinates index
    # into. Synthetic has no source documents, so it gets an empty table of
    # the same schema (nothing reads it there).
    if mode == "real" and config.SOURCE_TABLES_REAL.exists():
        con.execute(
            f"CREATE TABLE source_tables AS SELECT * FROM read_parquet('{config.SOURCE_TABLES_REAL}')"
        )
        con.execute("CREATE INDEX idx_source_tables ON source_tables(source_file, table_idx)")
    else:
        con.execute(
            """CREATE TABLE source_tables (
              source VARCHAR, source_file VARCHAR, table_idx INTEGER, table_no INTEGER,
              table_caption VARCHAR, orientation VARCHAR, n_rows INTEGER, n_cols INTEGER,
              n_header_rows INTEGER, grid_json VARCHAR, spans_json VARCHAR)"""
        )

    # -- dimension: districts --------------------------------------------
    con.execute(
        """
        CREATE TABLE districts_dim AS
        SELECT
          pcode,
          district_en,
          province_en,
          province_pcode,
          centroid_lat,
          centroid_lon,
          boundary_vintage,
          population,
          population_census_year,
          population_source
        FROM raw_gazetteer
        """
    )
    con.execute("CREATE UNIQUE INDEX idx_districts_pcode ON districts_dim(pcode)")

    con.execute(
        """
        CREATE TABLE provinces_dim AS
        SELECT DISTINCT province_pcode AS pcode, province_en AS name
        FROM districts_dim
        ORDER BY 1
        """
    )

    # -- dimension: categories (normalized, deduped ontology map) --------
    norm_label = _normalize_expr("reported_label")
    con.execute(
        f"""
        CREATE TABLE cat_map AS
        SELECT norm, canonical_category, category_kind
        FROM (
          SELECT
            {norm_label} AS norm,
            reported_label,
            canonical_category,
            category_kind,
            skos_predicate,
            row_number() OVER (
              PARTITION BY {norm_label}
              ORDER BY (skos_predicate <> 'exactMatch'), canonical_category
            ) AS rn
          FROM raw_catmap
        )
        WHERE rn = 1
        """
    )
    # NOTE on the row_number() tie-break: the ontology map has exactly one
    # genuine duplicate reported_label ("Pneumonia (SARI)") mapped to two
    # different canonical categories (Pneumonia vs SARI) because the source
    # tables co-label the column and the true referent needs table context
    # we don't have at this grain. We deterministically prefer the
    # exactMatch-predicate row (Pneumonia) over the relatedMatch row (SARI)
    # rather than silently duplicating/dropping rows. Documented here and in
    # /api/quality.

    slug = _slug_expr("canonical_category")
    con.execute(
        f"""
        CREATE TABLE categories_dim AS
        SELECT DISTINCT
          {slug} AS id,
          canonical_category AS label,
          CASE WHEN category_kind = 'Disease' THEN 'disease' ELSE 'syndrome' END AS kind,
          category_kind AS category_kind_detail
        FROM cat_map
        WHERE category_kind != 'OutOfScope'
        ORDER BY 2
        """
    )
    # kind collapses the ontology's 4-way category_kind (Disease / Syndromic
    # / Exposure / Composite) to the 2-way {disease, syndrome} the frontend
    # type expects; category_kind_detail keeps the honest original value
    # available to anyone who queries this table directly (not currently
    # surfaced over the API contract's core shapes, kept for /api/quality
    # and future use).

    # -- district_raw -> pcode resolution ---------------------------------
    # Crosswalk is unique on (raw_string, source, province_context) but has
    # duplicate (raw_string, source) rows when province_context differs
    # (e.g. the same district name reported by two provinces' bulletins).
    # A naive join on raw_string alone fan-outs disease rows 1.9x. We join
    # on the full 3-key first, then fall back to (raw_string, source) with
    # a NULL province_context for the ~624 disease rows whose own
    # `province` field is NULL. See docs/HANDOFF.md known problem #3 for
    # the 35 genuinely unmatched strings this can't resolve.
    con.execute(
        """
        CREATE TABLE district_resolved AS
        SELECT
          d.*,
          COALESCE(c1.matched_pcode, c2.matched_pcode) AS resolved_pcode,
          COALESCE(c1.match_method, c2.match_method) AS match_method
        FROM raw_disease d
        LEFT JOIN raw_crosswalk c1
          ON d.district_raw = c1.raw_string AND d.source = c1.source AND d.province = c1.province_context
        LEFT JOIN raw_crosswalk c2
          ON d.district_raw = c2.raw_string AND d.source = c2.source
          AND c2.province_context IS NULL AND d.province IS NULL
        WHERE d.admin_level = 'district' AND d.is_total = false
        """
    )

    # -- category_raw -> canonical category --------------------------------
    norm_catraw = _normalize_expr("category_raw")
    con.execute(
        f"""
        CREATE TABLE district_mapped AS
        SELECT
          r.*,
          m.canonical_category,
          m.category_kind,
          cd.id AS category_id
        FROM district_resolved r
        LEFT JOIN cat_map m ON {norm_catraw.replace('category_raw', 'r.category_raw')} = m.norm
        LEFT JOIN categories_dim cd ON cd.label = m.canonical_category
        """
    )

    n_rate_pct_rows = con.execute(
        "SELECT count(*) FROM raw_disease WHERE value_type != 'count'"
    ).fetchone()[0]
    n_district_rows = con.execute("SELECT count(*) FROM district_resolved").fetchone()[0]
    n_unmatched_district = con.execute(
        "SELECT count(*) FROM district_resolved WHERE resolved_pcode IS NULL"
    ).fetchone()[0]
    n_unmapped_category = con.execute(
        "SELECT count(*) FROM district_mapped WHERE category_id IS NULL"
    ).fetchone()[0]
    logger.info(
        "district rows=%d unmatched_pcode=%d unmapped_category=%d",
        n_district_rows, n_unmatched_district, n_unmapped_category,
    )

    # -- fact table: district x epiweek x canonical category ---------------
    # Multiple raw category labels can map to the same canonical category
    # for the same (pcode, epiweek) — either spelling variants within one
    # source/table, or genuinely independent rows from two sources
    # (e.g. NIH and DHIS both publishing "Malaria" the same week). Per the
    # task brief we SUM their numeric values. Status is resolved as:
    #   any row reported/zero  -> 'reported' if sum>0 else 'zero'
    #   else any row not_reported -> 'not_reported'
    #   else (only 'unparsed' rows contribute) -> 'not_reported'
    #     (unparsed is rare — 161/245961 rows total — and carries no usable
    #     number; treated as an unknown rather than invented as a value.)
    # Excludes rows with no resolved pcode or no mapped category — those are
    # counted in /api/quality, never silently folded into a real district.
    con.execute(
        """
        CREATE TABLE fact_dw AS
        SELECT
          resolved_pcode AS pcode,
          epiweek_id,
          category_id,
          SUM(value) FILTER (WHERE value_status IN ('reported', 'zero')) AS sum_value,
          bool_or(value_status = 'reported') AS any_reported,
          bool_or(value_status = 'zero') AS any_zero,
          bool_or(value_status = 'not_reported') AS any_not_reported,
          count(*) AS n_contributing_rows,
          bool_or(is_cumulative) AS is_cumulative,
          min(cumulative_start_week) AS cumulative_start_week,
          max(cumulative_end_week) AS cumulative_end_week
        FROM district_mapped
        WHERE resolved_pcode IS NOT NULL
          AND category_id IS NOT NULL
          AND epiweek_id IS NOT NULL
          AND match_method != 'unmatched'
          AND value_type = 'count'
        GROUP BY 1, 2, 3
        """
    )
    con.execute(
        """
        ALTER TABLE fact_dw ADD COLUMN value_status VARCHAR;
        UPDATE fact_dw SET value_status = CASE
          WHEN (any_reported OR any_zero) AND COALESCE(sum_value, 0) > 0 THEN 'reported'
          WHEN (any_reported OR any_zero) THEN 'zero'
          WHEN any_not_reported THEN 'not_reported'
          ELSE 'not_reported'
        END
        """
    )
    con.execute(
        """
        ALTER TABLE fact_dw ADD COLUMN value DOUBLE;
        UPDATE fact_dw SET value = CASE WHEN value_status IN ('reported', 'zero') THEN COALESCE(sum_value, 0) ELSE NULL END
        """
    )
    con.execute(
        "CREATE INDEX idx_fact_dw ON fact_dw(pcode, epiweek_id, category_id)"
    )

    # -- fact table, SOURCE grain: district x epiweek x category x source --
    # Same resolution logic as fact_dw above, one extra grouping key
    # (source). This is what /api/map, /api/timeseries and /api/top filter
    # against when a `source=` query param is given (spec Issue C task 2) —
    # filtering happens here, BEFORE any cross-source aggregation, so a
    # source-filtered request never accidentally sums PITB-DSS and NIH
    # numbers together. fact_dw (above) stays exactly as it was — it is the
    # "all sources combined" view used when no source filter is given, and
    # nothing about its query shape changed.
    con.execute(
        """
        CREATE TABLE fact_dws AS
        SELECT
          resolved_pcode AS pcode,
          epiweek_id,
          category_id,
          source,
          SUM(value) FILTER (WHERE value_status IN ('reported', 'zero')) AS sum_value,
          bool_or(value_status = 'reported') AS any_reported,
          bool_or(value_status = 'zero') AS any_zero,
          bool_or(value_status = 'not_reported') AS any_not_reported,
          count(*) AS n_contributing_rows,
          bool_or(is_cumulative) AS is_cumulative,
          min(cumulative_start_week) AS cumulative_start_week,
          max(cumulative_end_week) AS cumulative_end_week
        FROM district_mapped
        WHERE resolved_pcode IS NOT NULL
          AND category_id IS NOT NULL
          AND epiweek_id IS NOT NULL
          AND match_method != 'unmatched'
          AND value_type = 'count'
        GROUP BY 1, 2, 3, 4
        """
    )
    con.execute(
        """
        ALTER TABLE fact_dws ADD COLUMN value_status VARCHAR;
        UPDATE fact_dws SET value_status = CASE
          WHEN (any_reported OR any_zero) AND COALESCE(sum_value, 0) > 0 THEN 'reported'
          WHEN (any_reported OR any_zero) THEN 'zero'
          WHEN any_not_reported THEN 'not_reported'
          ELSE 'not_reported'
        END
        """
    )
    con.execute(
        """
        ALTER TABLE fact_dws ADD COLUMN value DOUBLE;
        UPDATE fact_dws SET value = CASE WHEN value_status IN ('reported', 'zero') THEN COALESCE(sum_value, 0) ELSE NULL END
        """
    )
    con.execute(
        "CREATE INDEX idx_fact_dws ON fact_dws(pcode, epiweek_id, category_id, source)"
    )
    con.execute(
        "CREATE INDEX idx_fact_dws_source_week ON fact_dws(source, epiweek_id)"
    )

    # -- rank-censoring (NIH top-N truncation) ------------------------------
    # See docs/FINDING-rank-censoring.md. NIH IDSR district tables publish
    # only the top-N ("most frequently reported") categories per
    # (source_file, table_no); 79% of the 517 NIH district tables carry
    # exactly the top-10. A category absent from a specific table is NOT
    # evidence the district reported zero or failed to report — it may
    # simply not have ranked. We infer these cells and mark them distinctly
    # rather than leaving them indistinguishable from genuine not_reported.
    con.execute(
        """
        CREATE TABLE nih_table_coverage AS
        SELECT DISTINCT source_file, table_no, resolved_pcode AS pcode, epiweek_id
        FROM district_mapped
        WHERE source = 'NIH' AND resolved_pcode IS NOT NULL AND epiweek_id IS NOT NULL
          AND match_method != 'unmatched' AND value_type = 'count'
        """
    )
    con.execute(
        """
        CREATE TABLE nih_table_vocab AS
        SELECT DISTINCT source_file, table_no, category_id
        FROM district_mapped
        WHERE source = 'NIH' AND category_id IS NOT NULL AND resolved_pcode IS NOT NULL
          AND match_method != 'unmatched' AND value_type = 'count'
        """
    )
    con.execute(
        """
        CREATE TABLE nih_table_upper_bound AS
        SELECT source_file, table_no, min(value) AS upper_bound
        FROM district_mapped
        WHERE source = 'NIH' AND value_status IN ('reported', 'zero') AND resolved_pcode IS NOT NULL
          AND match_method != 'unmatched' AND value_type = 'count'
        GROUP BY 1, 2
        """
    )
    con.execute(
        """
        CREATE TABLE nih_global_vocab AS
        SELECT DISTINCT category_id
        FROM district_mapped
        WHERE source = 'NIH' AND category_id IS NOT NULL AND resolved_pcode IS NOT NULL
          AND match_method != 'unmatched' AND value_type = 'count'
        """
    )
    # Anti-join: (table, district-week, category-in-global-vocab) pairs
    # where that category does NOT appear in that specific table's vocab.
    con.execute(
        """
        CREATE TABLE rank_censored_candidates AS
        SELECT tc.pcode, tc.epiweek_id, v.category_id, tu.upper_bound
        FROM nih_table_coverage tc
        CROSS JOIN nih_global_vocab v
        LEFT JOIN nih_table_vocab tv
          ON tv.source_file = tc.source_file AND tv.table_no = tc.table_no AND tv.category_id = v.category_id
        JOIN nih_table_upper_bound tu
          ON tu.source_file = tc.source_file AND tu.table_no = tc.table_no
        WHERE tv.category_id IS NULL
        """
    )
    # Collapse to cell grain (multiple NIH tables can cover the same
    # district-week in rare cases) taking the tightest (smallest) bound,
    # then drop any cell that already has an explicit row in fact_dw from
    # any source — an explicit observation always wins over an inference.
    con.execute(
        """
        CREATE TABLE rank_censored_cells AS
        SELECT rc.pcode, rc.epiweek_id, rc.category_id, min(rc.upper_bound) AS upper_bound
        FROM rank_censored_candidates rc
        LEFT JOIN fact_dw f
          ON f.pcode = rc.pcode AND f.epiweek_id = rc.epiweek_id AND f.category_id = rc.category_id
        WHERE f.pcode IS NULL
        GROUP BY 1, 2, 3
        """
    )
    con.execute(
        "CREATE INDEX idx_rank_censored ON rank_censored_cells(pcode, epiweek_id, category_id)"
    )
    n_rank_censored = con.execute("SELECT count(*) FROM rank_censored_cells").fetchone()[0]
    logger.info("rank_censored_cells inferred: %d", n_rank_censored)

    # -- weeks dimension -----------------------------------------------------
    # Previously a naive union with no way to tell "this week has disease
    # data" from "this week only has climate data" apart — spec Issue C.
    # `has_disease`/`has_climate` keep the two extents visibly distinct.
    # `epiweek_id` MEMBERSHIP is still the broad raw_disease UNION
    # raw_climate union (unchanged from before this task, so `weeks` in
    # /api/meta and the /api/timeseries join keep the same week list they
    # always had). But `has_disease` itself is computed off fact_dws (the
    # servable, matched+mapped, count-typed rows /api/map etc. actually
    # query) rather than raw bronze presence — 16 early weeks have a stray
    # bronze row that never resolves to a real pcode/category (match_method
    # or category mapping failure), and flagging those "has_disease: true"
    # would tell the UI a week has real data when /api/map would in fact
    # return every district as not_reported for it.
    con.execute(
        """
        CREATE TABLE weeks_dim AS
        SELECT
          COALESCE(dw.epiweek_id, cw.epiweek_id) AS epiweek_id,
          fd.epiweek_id IS NOT NULL AS has_disease,
          cw.epiweek_id IS NOT NULL AS has_climate
        FROM (SELECT DISTINCT epiweek_id FROM raw_disease WHERE epiweek_id IS NOT NULL) dw
        FULL OUTER JOIN (SELECT DISTINCT epiweek_id FROM raw_climate WHERE epiweek_id IS NOT NULL) cw
          ON dw.epiweek_id = cw.epiweek_id
        LEFT JOIN (SELECT DISTINCT epiweek_id FROM fact_dws) fd
          ON fd.epiweek_id = COALESCE(dw.epiweek_id, cw.epiweek_id)
        ORDER BY 1
        """
    )

    # Per-week list of sources that actually contributed a servable disease
    # row (i.e. present in fact_dws — matched district, mapped category,
    # value_type='count' — the same rows /api/map etc. can return), not
    # merely present somewhere in the bronze/raw panel. This is what
    # /api/meta exposes as `sources_available` per week, and what the UI
    # timeline gap indicator (spec Issue C.4) is built from.
    con.execute(
        """
        CREATE TABLE weeks_sources AS
        SELECT epiweek_id, list_sort(array_agg(DISTINCT source)) AS sources_available
        FROM fact_dws
        GROUP BY 1
        """
    )

    # Disease-week extent vs climate-week extent, kept explicitly distinct
    # (spec Issue C: ERA5 climate starts 2020-W53, disease bulletins have a
    # real ~2.5-year reporting gap 2018-W26 -> 2021-W25 between PITB-DSS
    # ending and NIH-IDSR starting). Computed off fact_dws (servable rows)
    # for disease, not raw_disease, so this reflects what /api/map can
    # actually show, not bronze noise.
    con.execute(
        """
        CREATE TABLE coverage_extents AS
        SELECT
          (SELECT min(epiweek_id) FROM fact_dws) AS disease_min_week,
          (SELECT max(epiweek_id) FROM fact_dws) AS disease_max_week,
          (SELECT min(epiweek_id) FROM raw_climate WHERE epiweek_id IS NOT NULL) AS climate_min_week,
          (SELECT max(epiweek_id) FROM raw_climate WHERE epiweek_id IS NOT NULL) AS climate_max_week
        """
    )

    # -- per-source dimension (spec Issue C.2) --------------------------------
    # min/max week and district/cell counts per source, off fact_dws.
    con.execute(
        """
        CREATE TABLE source_bounds AS
        SELECT source, min(epiweek_id) AS min_week, max(epiweek_id) AS max_week,
               count(DISTINCT pcode) AS n_districts, count(*) AS n_cells
        FROM fact_dws
        GROUP BY 1
        """
    )
    # Geographic scope per source: which provinces it actually reports in,
    # and how many districts per province -- lets /api/meta and /api/map's
    # provenance banner (spec Issue E) say "PITB-DSS . Punjab Province" or
    # "NIH-IDSR . National" honestly rather than assuming every source is
    # national.
    con.execute(
        """
        CREATE TABLE source_scope AS
        SELECT f.source, d.province_en AS province, count(DISTINCT f.pcode) AS n_districts
        FROM fact_dws f JOIN districts_dim d ON d.pcode = f.pcode
        GROUP BY 1, 2
        ORDER BY 1, 3 DESC
        """
    )

    # -- default_epiweek, per source AND overall ('ALL') ----------------------
    # Task 1 / D2: MAX(epiweek WHERE any reported value) picks the newest
    # week with ANY data, which can be a near-empty straggler week (measured:
    # 2026-W20 had 10 reporting districts, all Azad Kashmir, while 2026-W12
    # had 82 across three provinces). Rule instead: the newest week whose
    # distinct-reporting-district count is >= 50% of that source's own
    # across-all-weeks median reporting-district count. Explicit, not a
    # magic constant, and computed per source (plus a combined 'ALL'
    # pseudo-source for the no-source-filter default) so it's ready for the
    # `source=` filter added below.
    con.execute(
        """
        CREATE TABLE weekly_coverage AS
        SELECT source, epiweek_id, count(DISTINCT pcode) AS n_districts
        FROM fact_dws
        WHERE value_status IN ('reported', 'zero')
        GROUP BY 1, 2
        UNION ALL
        SELECT 'ALL' AS source, epiweek_id, count(DISTINCT pcode) AS n_districts
        FROM fact_dw
        WHERE value_status IN ('reported', 'zero')
        GROUP BY epiweek_id
        """
    )
    con.execute(
        """
        CREATE TABLE source_median_coverage AS
        SELECT source, median(n_districts) AS median_districts
        FROM weekly_coverage
        GROUP BY 1
        """
    )
    con.execute(
        """
        CREATE TABLE default_epiweek_dim AS
        SELECT w.source, max(w.epiweek_id) AS default_epiweek
        FROM weekly_coverage w
        JOIN source_median_coverage m ON m.source = w.source
        WHERE w.n_districts >= 0.5 * m.median_districts
        GROUP BY 1
        """
    )
    _default_epiweek_rows = con.execute(
        "SELECT source, default_epiweek FROM default_epiweek_dim ORDER BY source"
    ).fetchall()
    logger.info("default_epiweek per source: %s", dict(_default_epiweek_rows))

    # -- climate dimension ---------------------------------------------------
    con.execute(
        """
        CREATE TABLE climate_dim AS
        SELECT
          pcode, epiweek_id, week_start_date,
          precip_sum_mm, precip_days_gt1mm, temp_max_mean, temp_min_mean,
          temp_mean, rh_mean, et0_mean, heat_stress_days_ge40c,
          precip_sum_mm_roll4w_sum,
          precip_sum_mm_lag_1w, temp_mean_lag_1w,
          precip_sum_mm_lag_2w, temp_mean_lag_2w,
          precip_sum_mm_lag_3w, temp_mean_lag_3w,
          precip_sum_mm_lag_4w, temp_mean_lag_4w
        FROM raw_climate
        """
    )
    con.execute("CREATE INDEX idx_climate ON climate_dim(pcode, epiweek_id)")

    n_climate_joinable = con.execute(
        """
        SELECT count(*) FROM fact_dw f
        JOIN climate_dim c ON c.pcode = f.pcode AND c.epiweek_id = f.epiweek_id
        """
    ).fetchone()[0]

    # -- quality rollups (precomputed once; /api/quality just reads these) -
    con.execute(
        """
        CREATE TABLE quality_value_status AS
        SELECT value_status, count(*) AS n FROM raw_disease GROUP BY 1
        """
    )
    con.execute(
        """
        CREATE TABLE quality_value_type AS
        SELECT value_type, count(*) AS n FROM raw_disease GROUP BY 1
        """
    )
    con.execute(
        """
        CREATE TABLE quality_unmatched_districts AS
        SELECT district_raw, source, province, count(*) AS n
        FROM district_resolved
        WHERE resolved_pcode IS NULL
        GROUP BY 1, 2, 3
        ORDER BY n DESC
        """
    )
    con.execute(
        f"""
        CREATE TABLE quality_unmapped_categories AS
        SELECT category_raw, count(*) AS n
        FROM district_mapped
        WHERE category_id IS NULL
        GROUP BY 1
        ORDER BY n DESC
        """
    )
    con.execute(
        """
        CREATE TABLE quality_epiweek_coverage AS
        SELECT source, min(epiweek_id) AS min_week, max(epiweek_id) AS max_week, count(DISTINCT epiweek_id) AS n_weeks, count(*) AS n_rows
        FROM raw_disease
        WHERE epiweek_id IS NOT NULL
        GROUP BY 1
        """
    )
    con.execute(
        """
        CREATE TABLE quality_rank_censoring AS
        SELECT
          (SELECT count(*) FROM fact_dw) AS present_cells,
          (SELECT count(*) FROM fact_dw WHERE value_status = 'not_reported') AS not_reported_cells,
          (SELECT count(*) FROM rank_censored_cells) AS rank_censored_cells,
          (SELECT count(distinct source_file || '|' || table_no) FROM nih_table_coverage) AS nih_tables_considered
        """
    )

    elapsed = time.time() - t0
    stats = {
        "mode": mode,
        "disease_rows_loaded": n_disease_raw,
        "disease_rows_excluded_non_count": n_rate_pct_rows,
        "climate_rows_loaded": n_climate_raw,
        "district_rows_considered": n_district_rows,
        "district_rows_unmatched_pcode": n_unmatched_district,
        "district_rows_unmapped_category": n_unmapped_category,
        "fact_cells": con.execute("SELECT count(*) FROM fact_dw").fetchone()[0],
        "rank_censored_cells": n_rank_censored,
        "climate_join_matches": n_climate_joinable,
        "districts_loaded": con.execute("SELECT count(*) FROM districts_dim").fetchone()[0],
        "districts_with_population": con.execute(
            "SELECT count(*) FROM districts_dim WHERE population IS NOT NULL"
        ).fetchone()[0],
        "categories_loaded": con.execute("SELECT count(*) FROM categories_dim").fetchone()[0],
        "weeks_loaded": con.execute("SELECT count(*) FROM weeks_dim").fetchone()[0],
        "cumulative_columns_present_in_source": has_cumulative_cols,
        "default_epiweek_by_source": dict(_default_epiweek_rows),
        "build_seconds": round(elapsed, 2),
    }
    logger.info("[%s] database build complete in %.2fs: %s", mode, elapsed, stats)

    return con, stats


def _build_real() -> tuple[duckdb.DuckDBPyConnection, dict]:
    """Real-mode build, with approved curation overrides (config paths read at
    call time so tests can redirect them)."""
    return _build_one(
        "real",
        str(config.DISEASE_PANEL_REAL),
        str(config.CLIMATE_PANEL_REAL),
        str(config.DISTRICT_GAZETTEER),
        str(config.DISTRICT_CROSSWALK),
        str(config.CATEGORY_MAP),
        str(config.CROSSWALK_OVERRIDES),
        str(config.CATEGORY_OVERRIDES),
    )


def rebuild_real() -> dict:
    """Rebuilds ONLY the real-mode DB (picking up the current override files),
    then atomically swaps it in. The new DB is built completely first; if the
    build raises, the old DB keeps serving and the exception propagates.
    Returns {"before": stats, "after": stats, "seconds": float}."""
    with _REBUILD_LOCK:
        t0 = time.time()
        with _LOCK:
            before = dict(_STATS.get("real", {}))
        con, stats = _build_real()          # may raise: nothing swapped yet
        with _LOCK:
            _DBS["real"] = con
            _STATS["real"] = stats
        return {"before": before, "after": stats, "seconds": round(time.time() - t0, 2)}


def build_database() -> None:
    """Builds both the real and (if available) synthetic serving datasets
    at process startup. Real must always succeed -- any error there
    propagates and fails app startup, same as before this module supported
    two modes. Synthetic is best-effort: if its gold parquet files don't
    exist yet (a sibling worker may still be generating them) or the build
    otherwise fails, this logs a warning and leaves mode='synthetic'
    unavailable -- get_conn(mode='synthetic') will then raise a clear
    ApiProblem(400, ...) rather than the app crashing or silently falling
    back to real data."""
    t0 = time.time()

    con_real, stats_real = _build_real()
    with _LOCK:
        _DBS["real"] = con_real
        _STATS["real"] = stats_real

    if not config.DISEASE_PANEL_SYNTHETIC.exists() or not config.CLIMATE_PANEL_SYNTHETIC.exists():
        logger.warning(
            "synthetic gold parquet files not found (expected %s and %s) -- "
            "mode=synthetic will 4xx until the synthetic data pipeline worker "
            "finishes. This is not an error.",
            config.DISEASE_PANEL_SYNTHETIC, config.CLIMATE_PANEL_SYNTHETIC,
        )
    else:
        try:
            con_syn, stats_syn = _build_one(
                "synthetic",
                str(config.DISEASE_PANEL_SYNTHETIC),
                str(config.CLIMATE_PANEL_SYNTHETIC),
                str(config.DISTRICT_GAZETTEER),
                str(config.DISTRICT_CROSSWALK_SYNTHETIC),
                str(config.CATEGORY_MAP),
            )
            with _LOCK:
                _DBS["synthetic"] = con_syn
                _STATS["synthetic"] = stats_syn
        except Exception:
            logger.exception(
                "failed to build synthetic dataset from %s / %s -- "
                "mode=synthetic will 4xx until this is fixed",
                config.DISEASE_PANEL_SYNTHETIC, config.CLIMATE_PANEL_SYNTHETIC,
            )

    logger.info(
        "dataset build complete in %.2fs total (modes ready: %s)",
        time.time() - t0, sorted(_DBS.keys()),
    )
