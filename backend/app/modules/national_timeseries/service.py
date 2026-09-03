from app.data.build import get_conn
from app.problems import ApiProblem
from app.modules.timeseries.service import _week_start


def get_national_timeseries(category: str, mode: str = "real") -> dict:
    con = get_conn(mode)
    if not con.execute("SELECT 1 FROM categories_dim WHERE id = ?", [category]).fetchone():
        raise ApiProblem(400, "Unknown category", f"category={category}")

    rows = con.execute(
        """
        SELECT
          w.epiweek_id,
          SUM(CASE WHEN f.value_status IN ('reported','zero') THEN f.value ELSE 0 END) AS total_cases,
          count(*) FILTER (WHERE f.value_status IN ('reported','zero')) AS districts_reported,
          avg(cl.precip_sum_mm) AS precip_mean_mm
        FROM weeks_dim w
        CROSS JOIN districts_dim d
        LEFT JOIN fact_dw f ON f.pcode = d.pcode AND f.epiweek_id = w.epiweek_id AND f.category_id = ?
        LEFT JOIN climate_dim cl ON cl.pcode = d.pcode AND cl.epiweek_id = w.epiweek_id
        GROUP BY 1
        ORDER BY 1
        """,
        [category],
    ).fetchall()

    points = []
    for epiweek_id, total_cases, districts_reported, precip_mean in rows:
        points.append({
            "epiweek": epiweek_id,
            "week_start": _week_start(epiweek_id),
            "total_cases": int(total_cases or 0),
            "districts_reported": int(districts_reported or 0),
            "precip_mean_mm": round(precip_mean, 1) if precip_mean is not None else None,
        })

    return {"category": category, "points": points}
