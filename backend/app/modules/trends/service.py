from app.data.build import get_conn
from app.problems import ApiProblem

# Allow-list mapping query-string metric names to climate_dim columns
# (app/data/build.py's CREATE TABLE climate_dim). This is the ONLY thing
# ever interpolated into the SQL string below, and only after a dict
# membership check -- never build column identifiers straight from the
# query string (see backend/app/modules/trends/router.py's Query(...) doc
# and the task brief this module was written against).
ALLOWED_METRICS = {
    "precip_sum_mm": "precip_sum_mm",
    "precip_days_gt1mm": "precip_days_gt1mm",
    "temp_max_mean": "temp_max_mean",
    "temp_min_mean": "temp_min_mean",
    "temp_mean": "temp_mean",
    "rh_mean": "rh_mean",
    "et0_mean": "et0_mean",
    "heat_stress_days_ge40c": "heat_stress_days_ge40c",
    "precip_sum_mm_roll4w_sum": "precip_sum_mm_roll4w_sum",
    "precip_sum_mm_lag_1w": "precip_sum_mm_lag_1w",
    "temp_mean_lag_1w": "temp_mean_lag_1w",
    "precip_sum_mm_lag_2w": "precip_sum_mm_lag_2w",
    "temp_mean_lag_2w": "temp_mean_lag_2w",
    "precip_sum_mm_lag_3w": "precip_sum_mm_lag_3w",
    "temp_mean_lag_3w": "temp_mean_lag_3w",
    "precip_sum_mm_lag_4w": "precip_sum_mm_lag_4w",
    "temp_mean_lag_4w": "temp_mean_lag_4w",
}

# Comparisons are evaluated in Python against the fetched float, never
# formatted into SQL -- so `op`/`value` need no escaping either.
_OPS = {
    "gt": lambda a, b: a > b,
    "gte": lambda a, b: a >= b,
    "lt": lambda a, b: a < b,
    "lte": lambda a, b: a <= b,
}


def get_climate_threshold(
    metric: str, op: str, value: float, epiweek: str, category: str, mode: str = "real"
) -> dict:
    if metric not in ALLOWED_METRICS:
        raise ApiProblem(400, "Unknown metric", f"metric={metric}; allowed={sorted(ALLOWED_METRICS)}")
    if op not in _OPS:
        raise ApiProblem(400, "Unknown operator", f"op={op}; allowed={sorted(_OPS)}")

    con = get_conn(mode)

    week_row = con.execute("SELECT epiweek_id FROM weeks_dim WHERE epiweek_id = ?", [epiweek]).fetchone()
    if not week_row:
        raise ApiProblem(400, "Unknown epiweek", f"epiweek={epiweek}")
    c_row = con.execute("SELECT id FROM categories_dim WHERE id = ?", [category]).fetchone()
    if not c_row:
        raise ApiProblem(400, "Unknown category", f"category={category}")

    column = ALLOWED_METRICS[metric]

    # Every district, left-joined to that one epiweek's climate reading and
    # that one (category, epiweek)'s disease fact + rank-censoring bound --
    # same three-table join shape /api/map and /api/timeseries already use,
    # so a rank-censored or not-reported district surfaces its real status
    # instead of being silently dropped or coerced to zero (docs/
    # FINDING-rank-censoring.md).
    rows = con.execute(
        f"""
        SELECT
          d.pcode, d.district_en, d.province_en,
          cl.{column} AS metric_value,
          f.value, f.value_status, rc.upper_bound
        FROM districts_dim d
        LEFT JOIN climate_dim cl ON cl.pcode = d.pcode AND cl.epiweek_id = ?
        LEFT JOIN fact_dw f ON f.pcode = d.pcode AND f.epiweek_id = ? AND f.category_id = ?
        LEFT JOIN rank_censored_cells rc ON rc.pcode = d.pcode AND rc.epiweek_id = ? AND rc.category_id = ?
        ORDER BY d.district_en
        """,
        [epiweek, epiweek, category, epiweek, category],
    ).fetchall()

    cmp = _OPS[op]
    districts = []
    for pcode, district, province, metric_value, disease_value, value_status, upper_bound in rows:
        meets_condition = metric_value is not None and cmp(metric_value, value)

        if value_status is None:
            if upper_bound is not None:
                disease = {"value": None, "value_status": "rank_censored", "upper_bound": upper_bound}
            else:
                disease = {"value": None, "value_status": "not_reported"}
        else:
            disease = {"value": disease_value, "value_status": value_status}

        districts.append(
            {
                "pcode": pcode,
                "district": district,
                "province": province,
                "metric_value": metric_value,
                "meets_condition": meets_condition,
                **disease,
            }
        )

    # Districts meeting the condition surface first (strongest reading
    # first within that group); districts with no climate reading for this
    # week (before the climate panel's 2020-W53 start, see HANDOFF.md §4
    # item 5) sort last within their group rather than being dropped.
    districts.sort(
        key=lambda r: (
            0 if r["meets_condition"] else 1,
            0 if r["metric_value"] is not None else 1,
            -(r["metric_value"] or 0),
            r["district"],
        )
    )

    return {
        "metric": metric,
        "op": op,
        "value": value,
        "epiweek": epiweek,
        "category": category,
        "districts": districts,
    }
