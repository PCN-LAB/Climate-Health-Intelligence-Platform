from app.data.build import get_conn
from app.problems import ApiProblem


def get_map(category: str, epiweek: str, source: str | None = None, mode: str = "real") -> dict:
    con = get_conn(mode)

    week_row = con.execute("SELECT epiweek_id FROM weeks_dim WHERE epiweek_id = ?", [epiweek]).fetchone()
    if not week_row:
        raise ApiProblem(400, "Unknown epiweek", f"epiweek={epiweek}")

    cats = [c.strip() for c in (category or "").split(",") if c.strip()]
    if not cats:
        raise ApiProblem(400, "Missing category", "category is required")

    placeholders = ",".join(["?"] * len(cats))
    valid_cats = con.execute(f"SELECT id FROM categories_dim WHERE id IN ({placeholders})", cats).fetchall()
    if not valid_cats:
        raise ApiProblem(400, "Unknown category", f"category={category}")

    if source:
        known_source = con.execute("SELECT 1 FROM source_bounds WHERE source = ?", [source]).fetchone()
        if not known_source:
            raise ApiProblem(400, "Unknown source", f"source={source}")

    # Rank-censoring is an artefact of NIH's own top-N table truncation (see
    # docs/FINDING-rank-censoring.md) -- it has no meaning for a different
    # source's data, so only join it when no source filter is active (the
    # all-sources-combined view) or the filter IS 'NIH'.
    apply_rank_censoring = source is None or source == "NIH"

    fact_table = "fact_dws" if source else "fact_dw"
    source_filter_sql = "AND f.source = ?" if source else ""

    if len(cats) == 1:
        cat = cats[0]
        params = [epiweek, cat] + ([source] if source else []) + [epiweek, cat]
        rows = con.execute(
            f"""
            SELECT
              d.pcode, d.district_en, d.province_en, d.population,
              f.value, f.value_status, f.is_cumulative, f.cumulative_start_week, f.cumulative_end_week,
              rc.upper_bound
            FROM districts_dim d
            LEFT JOIN {fact_table} f ON f.pcode = d.pcode AND f.epiweek_id = ? AND f.category_id = ? {source_filter_sql}
            LEFT JOIN rank_censored_cells rc ON rc.pcode = d.pcode AND rc.epiweek_id = ? AND rc.category_id = ?
              AND {str(apply_rank_censoring).upper()}
            ORDER BY d.district_en
            """,
            params,
        ).fetchall()
    else:
        # Multi-category aggregation: sum positive values, resolve combined
        # status. Filtering by source happens INSIDE agg_facts, before the
        # SUM/bool_or aggregation -- a source filter never mixes another
        # source's numbers into the total.
        src_where = "AND source = ?" if source else ""
        params = (
            [epiweek] + cats + ([source] if source else [])
            + [epiweek] + cats
        )
        rows = con.execute(
            f"""
            WITH agg_facts AS (
              SELECT
                pcode,
                SUM(value) FILTER (WHERE value_status IN ('reported', 'zero')) AS sum_val,
                bool_or(value_status = 'reported') AS has_reported,
                bool_or(value_status = 'zero') AS has_zero,
                bool_or(value_status = 'not_reported') AS has_nr,
                bool_or(is_cumulative) AS is_cumulative,
                min(cumulative_start_week) AS cumulative_start_week,
                max(cumulative_end_week) AS cumulative_end_week
              FROM {fact_table}
              WHERE epiweek_id = ? AND category_id IN ({placeholders}) {src_where}
              GROUP BY pcode
            ),
            agg_rc AS (
              -- rank_censored_cells is inherently NIH-only (see
              -- app/data/build.py) so it never needs its own source filter;
              -- whether it's even considered is gated by apply_rank_censoring
              -- in the outer SELECT below.
              SELECT pcode, MAX(upper_bound) AS max_ub
              FROM rank_censored_cells
              WHERE epiweek_id = ? AND category_id IN ({placeholders})
              GROUP BY pcode
            )
            SELECT
              d.pcode, d.district_en, d.province_en, d.population,
              CASE
                WHEN f.has_reported AND COALESCE(f.sum_val, 0) > 0 THEN f.sum_val
                WHEN f.has_reported OR f.has_zero THEN 0.0
                ELSE NULL
              END AS value,
              CASE
                WHEN f.has_reported AND COALESCE(f.sum_val, 0) > 0 THEN 'reported'
                WHEN f.has_reported OR f.has_zero THEN 'zero'
                WHEN rc.max_ub IS NOT NULL THEN 'rank_censored'
                ELSE 'not_reported'
              END AS value_status,
              f.is_cumulative, f.cumulative_start_week, f.cumulative_end_week,
              CASE WHEN {str(apply_rank_censoring).lower()} THEN rc.max_ub ELSE NULL END AS upper_bound
            FROM districts_dim d
            LEFT JOIN agg_facts f ON f.pcode = d.pcode
            LEFT JOIN agg_rc rc ON rc.pcode = d.pcode
            ORDER BY d.district_en
            """,
            params,
        ).fetchall()

    features = []
    any_cumulative = False
    cum_starts, cum_ends = [], []
    for pcode, district, province, population, value, value_status, is_cumulative, cum_start, cum_end, upper_bound in rows:
        rate_per_100k = None
        if value is not None and population:
            rate_per_100k = round(value / population * 100000, 2)

        if value_status is None:
            if upper_bound is not None:
                feat = {
                    "pcode": pcode, "district": district, "province": province,
                    "value": None, "value_status": "rank_censored",
                    "upper_bound": upper_bound,
                    "population": population, "rate_per_100k": None,
                }
            else:
                feat = {
                    "pcode": pcode, "district": district, "province": province,
                    "value": None, "value_status": "not_reported",
                    "population": population, "rate_per_100k": None,
                }
        else:
            feat = {
                "pcode": pcode, "district": district, "province": province,
                "value": value, "value_status": value_status,
                "population": population, "rate_per_100k": rate_per_100k,
            }
        feat["is_cumulative"] = bool(is_cumulative) if is_cumulative is not None else False
        feat["cumulative_start_week"] = cum_start
        feat["cumulative_end_week"] = cum_end
        if feat["is_cumulative"]:
            any_cumulative = True
            if cum_start is not None:
                cum_starts.append(cum_start)
            if cum_end is not None:
                cum_ends.append(cum_end)
        features.append(feat)

    scope_label, note = _provenance(con, source, any_cumulative, cum_starts, cum_ends)

    return {
        "epiweek": epiweek,
        "category": category,
        "source": source,
        "scope": scope_label,
        "note": note,
        "features": features,
    }


def _provenance(con, source, any_cumulative, cum_starts, cum_ends):
    """Builds the `scope` and `note` fields the UI header needs to render
    "[Source] . [Scope] . [Epiweek] . [Note]" (spec Issue E). `scope` is
    None (client falls back to "All sources / National") when no source
    filter is active; when a source IS given, its geographic footprint is
    looked up from source_scope (built in app/data/build.py)."""
    scope_label = "National"
    if source:
        provs = con.execute(
            "SELECT province, n_districts FROM source_scope WHERE source = ? ORDER BY n_districts DESC",
            [source],
        ).fetchall()
        if len(provs) == 1:
            scope_label = f"{provs[0][0]} Province"
        elif len(provs) >= 4:
            scope_label = "National"
        elif provs:
            scope_label = "Multi-province (" + ", ".join(p[0] for p in provs) + ")"
        else:
            scope_label = "Unknown"

    note = None
    if any_cumulative and cum_starts and cum_ends:
        note = f"Cumulative total (weeks {min(cum_starts)}-{max(cum_ends)})"
    elif any_cumulative:
        note = "Cumulative total (week range not recorded)"
    return scope_label, note
