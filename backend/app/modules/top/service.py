from app import config
from app.data.build import get_conn
from app.problems import ApiProblem


def get_top(category: str, epiweek: str, limit: int, source: str | None = None, mode: str = "real") -> dict:
    con = get_conn(mode)

    cats = [c.strip() for c in (category or "").split(",") if c.strip()]
    if not cats:
        raise ApiProblem(400, "Missing category", "category is required")

    placeholders = ",".join(["?"] * len(cats))
    valid_cats = con.execute(f"SELECT id FROM categories_dim WHERE id IN ({placeholders})", cats).fetchall()
    if not valid_cats:
        raise ApiProblem(400, "Unknown category", f"category={category}")

    if not con.execute("SELECT 1 FROM weeks_dim WHERE epiweek_id = ?", [epiweek]).fetchone():
        raise ApiProblem(400, "Unknown epiweek", f"epiweek={epiweek}")

    if source:
        known_source = con.execute("SELECT 1 FROM source_bounds WHERE source = ?", [source]).fetchone()
        if not known_source:
            raise ApiProblem(400, "Unknown source", f"source={source}")

    limit = max(1, min(config.TOP_LIMIT_MAX, limit or config.TOP_LIMIT_DEFAULT))

    # A source filter queries fact_dws (source-grain) so a district's rank
    # reflects only that source's own reported values -- filtering happens
    # before the SUM, never mixing e.g. PITB-DSS and NIH counts for the
    # same district/week into one ranked total.
    fact_table = "fact_dws" if source else "fact_dw"
    source_filter_sql = "AND f.source = ?" if source else ""
    params = [epiweek] + cats + ([source] if source else []) + [limit]

    rows = con.execute(
        f"""
        SELECT d.pcode, d.district_en, SUM(f.value) AS value
        FROM {fact_table} f
        JOIN districts_dim d ON d.pcode = f.pcode
        WHERE f.epiweek_id = ? AND f.category_id IN ({placeholders}) AND f.value_status = 'reported' {source_filter_sql}
        GROUP BY d.pcode, d.district_en
        ORDER BY value DESC
        LIMIT ?
        """,
        params,
    ).fetchall()

    return {"items": [{"pcode": r[0], "district": r[1], "value": r[2]} for r in rows]}
