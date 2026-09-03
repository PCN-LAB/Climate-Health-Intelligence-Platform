from app.data.build import get_conn
from app.problems import ApiProblem


def get_district(pcode: str, mode: str = "real") -> dict:
    con = get_conn(mode)

    d = con.execute(
        "SELECT pcode, district_en, province_en FROM districts_dim WHERE pcode = ?", [pcode]
    ).fetchone()
    if not d:
        raise ApiProblem(404, "Unknown district", f"pcode={pcode}")

    latest_row = con.execute(
        "SELECT max(epiweek_id) FROM fact_dw WHERE pcode = ?", [pcode]
    ).fetchone()
    latest_epiweek = latest_row[0] if latest_row and latest_row[0] else con.execute(
        "SELECT max(epiweek_id) FROM weeks_dim"
    ).fetchone()[0]

    snapshot = con.execute(
        """
        SELECT c.id, c.label, f.value, f.value_status, rc.upper_bound
        FROM categories_dim c
        LEFT JOIN fact_dw f ON f.pcode = ? AND f.category_id = c.id AND f.epiweek_id = ?
        LEFT JOIN rank_censored_cells rc ON rc.pcode = ? AND rc.category_id = c.id AND rc.epiweek_id = ?
        ORDER BY c.label
        """,
        [pcode, latest_epiweek, pcode, latest_epiweek],
    ).fetchall()

    categories = []
    for cid, label, value, value_status, upper_bound in snapshot:
        if value_status is None:
            if upper_bound is not None:
                categories.append({
                    "id": cid, "label": label, "value": None,
                    "value_status": "rank_censored", "upper_bound": upper_bound,
                })
            else:
                categories.append({"id": cid, "label": label, "value": None, "value_status": "not_reported"})
        else:
            categories.append({"id": cid, "label": label, "value": value, "value_status": value_status})

    # Data-quality rollup: every (category, week) cell for this district,
    # across the full weeks range — cell-level, matching API-CONTRACT.md's
    # "categories.length * weeks.length cells total" definition. Extended
    # (additively) with a rank_censored count — see
    # docs/FINDING-rank-censoring.md; the three contractual keys
    # (reported/zero/not_reported) are always present and unaffected.
    quality_rows = con.execute(
        """
        WITH grid AS (
          SELECT c.id AS category_id, w.epiweek_id
          FROM categories_dim c CROSS JOIN weeks_dim w
        )
        SELECT
          CASE
            WHEN f.value_status IS NOT NULL THEN f.value_status
            WHEN rc.upper_bound IS NOT NULL THEN 'rank_censored'
            ELSE 'not_reported'
          END AS status,
          count(*) AS n
        FROM grid g
        LEFT JOIN fact_dw f ON f.pcode = ? AND f.category_id = g.category_id AND f.epiweek_id = g.epiweek_id
        LEFT JOIN rank_censored_cells rc ON rc.pcode = ? AND rc.category_id = g.category_id AND rc.epiweek_id = g.epiweek_id
        GROUP BY 1
        """,
        [pcode, pcode],
    ).fetchall()

    quality = {"reported": 0, "zero": 0, "not_reported": 0, "rank_censored": 0}
    for status, n in quality_rows:
        quality[status] = n

    return {
        "pcode": d[0],
        "district": d[1],
        "province": d[2],
        "latest_epiweek": latest_epiweek,
        "categories": categories,
        "quality": quality,
    }
