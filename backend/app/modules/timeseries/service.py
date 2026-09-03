from app.data.build import get_conn
from app.problems import ApiProblem


def get_timeseries(pcode: str, category: str, source: str | None = None, mode: str = "real") -> dict:
    con = get_conn(mode)

    d_row = con.execute("SELECT pcode FROM districts_dim WHERE pcode = ?", [pcode]).fetchone()
    if not d_row:
        raise ApiProblem(404, "Unknown pcode/category", f"pcode={pcode} category={category}")
    c_row = con.execute("SELECT id FROM categories_dim WHERE id = ?", [category]).fetchone()
    if not c_row:
        raise ApiProblem(404, "Unknown pcode/category", f"pcode={pcode} category={category}")
    if source:
        known_source = con.execute("SELECT 1 FROM source_bounds WHERE source = ?", [source]).fetchone()
        if not known_source:
            raise ApiProblem(400, "Unknown source", f"source={source}")

    # Same source-grain-vs-combined split as /api/map: a source filter
    # queries fact_dws (district x epiweek x category x source) instead of
    # fact_dw (all sources combined), so filtering happens before any
    # aggregation across sources. Rank-censoring is an NIH-only artefact
    # (see docs/FINDING-rank-censoring.md), so it's only considered when no
    # source filter is active or the filter IS 'NIH'.
    apply_rank_censoring = source is None or source == "NIH"
    fact_table = "fact_dws" if source else "fact_dw"
    source_filter_sql = "AND f.source = ?" if source else ""
    fact_params = [pcode, category] + ([source] if source else [])

    rows = con.execute(
        f"""
        SELECT
          w.epiweek_id,
          f.value, f.value_status, f.is_cumulative, f.cumulative_start_week, f.cumulative_end_week,
          rc.upper_bound,
          cl.precip_sum_mm, cl.temp_mean
        FROM weeks_dim w
        LEFT JOIN {fact_table} f ON f.pcode = ? AND f.epiweek_id = w.epiweek_id AND f.category_id = ? {source_filter_sql}
        LEFT JOIN rank_censored_cells rc ON rc.pcode = ? AND rc.epiweek_id = w.epiweek_id AND rc.category_id = ?
          AND {str(apply_rank_censoring).upper()}
        LEFT JOIN climate_dim cl ON cl.pcode = ? AND cl.epiweek_id = w.epiweek_id
        ORDER BY w.epiweek_id
        """,
        fact_params + [pcode, category, pcode],
    ).fetchall()

    points = []
    for epiweek_id, value, value_status, is_cumulative, cum_start, cum_end, upper_bound, precip, temp in rows:
        if value_status is None:
            if upper_bound is not None:
                point = {
                    "epiweek": epiweek_id, "week_start": _week_start(epiweek_id),
                    "value": None, "value_status": "rank_censored", "upper_bound": upper_bound,
                }
            else:
                point = {
                    "epiweek": epiweek_id, "week_start": _week_start(epiweek_id),
                    "value": None, "value_status": "not_reported",
                }
        else:
            point = {
                "epiweek": epiweek_id, "week_start": _week_start(epiweek_id),
                "value": value, "value_status": value_status,
            }
        point["is_cumulative"] = bool(is_cumulative) if is_cumulative is not None else False
        point["cumulative_start_week"] = cum_start
        point["cumulative_end_week"] = cum_end
        # Climate is independently complete/incomplete: null (never 0) before
        # the climate panel's own coverage starts (2020-W53), present after,
        # regardless of whether the disease side reported that week.
        point["precip_sum_mm"] = precip
        point["temp_mean"] = temp
        points.append(point)

    return {"pcode": pcode, "category": category, "source": source, "points": points}


def _week_start(epiweek_id: str) -> str:
    """ISO Monday date for an epi-week id like '2026-W05', computed with the
    same ISO-8601 week rule the gold panels use (Jan 4th is always in
    week 1)."""
    import datetime

    year_s, week_s = epiweek_id.split("-W")
    year, week = int(year_s), int(week_s)
    jan4 = datetime.date(year, 1, 4)
    week1_monday = jan4 - datetime.timedelta(days=jan4.isoweekday() - 1)
    monday = week1_monday + datetime.timedelta(weeks=week - 1)
    return monday.isoformat()
