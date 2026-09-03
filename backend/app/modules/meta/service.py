from app import config
from app.data.build import get_conn


def get_meta(mode: str = "real") -> dict:
    con = get_conn(mode)
    categories = con.execute(
        "SELECT id, label, kind FROM categories_dim ORDER BY label"
    ).fetchall()
    week_rows = con.execute(
        "SELECT epiweek_id, has_disease, has_climate FROM weeks_dim ORDER BY 1"
    ).fetchall()
    weeks = [r[0] for r in week_rows]
    provinces = con.execute(
        "SELECT pcode, name FROM provinces_dim ORDER BY name"
    ).fetchall()

    # -- default_epiweek: newest week with GOOD coverage, not merely ANY data.
    # Fixes the "map opens on 10 Azad Kashmir districts" bug (spec Issue D2):
    # MAX(epiweek WHERE reported) picks the newest week with any reported
    # value at all, which can be a near-empty straggler. default_epiweek_dim
    # (built in app/data/build.py) instead picks the newest week whose
    # distinct-reporting-district count is >= 50% of that source's own
    # across-all-weeks median -- computed per source, with 'ALL' as the
    # combined/no-filter default used here.
    default_rows = dict(
        con.execute("SELECT source, default_epiweek FROM default_epiweek_dim").fetchall()
    )
    default_epiweek = default_rows.get("ALL") or (weeks[-1] if weeks else None)

    # -- per-source dimension (spec Issue C.2): bounds, geographic scope,
    # per-source default_epiweek. `source=` becomes a first-class filter on
    # /api/map, /api/timeseries, /api/top (see those services) -- this is
    # what populates a "Data Source" selector in the UI.
    bounds = {
        r[0]: {"min_week": r[1], "max_week": r[2], "n_districts": r[3], "n_cells": r[4]}
        for r in con.execute(
            "SELECT source, min_week, max_week, n_districts, n_cells FROM source_bounds"
        ).fetchall()
    }
    scope_rows = con.execute(
        "SELECT source, province, n_districts FROM source_scope ORDER BY source, n_districts DESC"
    ).fetchall()
    scope_by_source: dict[str, list[dict]] = {}
    for source, province, n in scope_rows:
        scope_by_source.setdefault(source, []).append({"province": province, "n_districts": n})

    sources = []
    for source, b in sorted(bounds.items()):
        provs = scope_by_source.get(source, [])
        n_provinces = len(provs)
        if n_provinces == 1:
            scope_label = f"{provs[0]['province']} Province"
        elif n_provinces >= 4:
            scope_label = "National"
        elif n_provinces == 0:
            scope_label = "Unknown"
        else:
            scope_label = "Multi-province (" + ", ".join(p["province"] for p in provs) + ")"
        sources.append({
            "id": source,
            "min_week": b["min_week"],
            "max_week": b["max_week"],
            "n_districts": b["n_districts"],
            "provinces": provs,
            "scope_label": scope_label,
            "default_epiweek": default_rows.get(source),
        })

    # -- disease vs climate extent, kept explicitly distinct (spec Issue C.1)
    extent_row = con.execute(
        "SELECT disease_min_week, disease_max_week, climate_min_week, climate_max_week FROM coverage_extents"
    ).fetchone()
    coverage_extents = {
        "disease_min_week": extent_row[0],
        "disease_max_week": extent_row[1],
        "climate_min_week": extent_row[2],
        "climate_max_week": extent_row[3],
    }

    # -- reporting gaps (spec Issue C.4): contiguous runs of weeks with NO
    # disease data at all (any source), bounded within the overall
    # disease-week span, so the UI can draw a visible break on the
    # timeline (e.g. the real PITB-DSS-end -> NIH-IDSR-start gap,
    # 2018-W26 -> 2021-W25). Short (<4 week) gaps are real but not worth
    # flagging as a structural break, so only runs of 4+ consecutive
    # no-disease weeks are reported.
    reporting_gaps = _find_reporting_gaps(week_rows)

    weeks_sources = dict(
        con.execute("SELECT epiweek_id, sources_available FROM weeks_sources").fetchall()
    )
    weeks_detail = [
        {
            "epiweek": r[0],
            "has_disease": bool(r[1]),
            "has_climate": bool(r[2]),
            "sources_available": weeks_sources.get(r[0], []),
        }
        for r in week_rows
    ]

    return {
        "categories": [{"id": c[0], "label": c[1], "kind": c[2]} for c in categories],
        "weeks": weeks,
        "weeks_detail": weeks_detail,
        "provinces": [{"pcode": p[0], "name": p[1]} for p in provinces],
        "boundary_vintage": config.BOUNDARY_VINTAGE,
        # newest epi-week with GOOD reporting coverage across all sources
        # combined -- clients should open here. See default_epiweek_dim.
        "default_epiweek": default_epiweek,
        "sources": sources,
        "coverage_extents": coverage_extents,
        "reporting_gaps": reporting_gaps,
    }


def _find_reporting_gaps(week_rows: list[tuple]) -> list[dict]:
    """week_rows is weeks_dim ordered by epiweek_id: (epiweek_id, has_disease,
    has_climate). Returns contiguous no-disease-data runs of 4+ weeks,
    bounded to [first week with disease data, last week with disease data]
    so trailing climate-only weeks past the newest bulletin (or leading
    ones before the first) don't get reported as a "gap" -- they're just
    the edge of the disease series, not a hole inside it."""
    disease_indices = [i for i, r in enumerate(week_rows) if r[1]]
    if not disease_indices:
        return []
    lo, hi = disease_indices[0], disease_indices[-1]
    gaps = []
    run_start = None
    for i in range(lo, hi + 1):
        has_disease = week_rows[i][1]
        if not has_disease and run_start is None:
            run_start = i
        elif has_disease and run_start is not None:
            if i - run_start >= 4:
                gaps.append({
                    "start_week": week_rows[run_start][0],
                    "end_week": week_rows[i - 1][0],
                    "n_weeks": i - run_start,
                })
            run_start = None
    if run_start is not None and (hi + 1 - run_start) >= 4:
        gaps.append({
            "start_week": week_rows[run_start][0],
            "end_week": week_rows[hi][0],
            "n_weeks": hi + 1 - run_start,
        })
    return gaps
