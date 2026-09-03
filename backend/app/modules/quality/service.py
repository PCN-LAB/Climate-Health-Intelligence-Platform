from app.data.build import get_conn


def get_quality(mode: str = "real") -> dict:
    # Every rollup below is computed generically off whichever mode's
    # tables get_conn(mode) resolves to (see app/data/build.py) -- nothing
    # here hardcodes an assumption that not_reported/rank_censored rows
    # exist. Against mode='synthetic' (a complete, gap-free dataset with no
    # not_reported/rank_censored rows by construction) the same queries
    # naturally report ~100% 'reported'/'zero' coverage and
    # rank_censored_cells=0 -- this is the demo's main "proof point", see
    # docs/HANDOFF.md.
    con = get_conn(mode)

    total_rows = con.execute("SELECT count(*) FROM raw_disease").fetchone()[0]
    by_status = con.execute("SELECT value_status, n FROM quality_value_status ORDER BY n DESC").fetchall()
    by_value_type = con.execute("SELECT value_type, n FROM quality_value_type ORDER BY n DESC").fetchall()

    unmatched = con.execute(
        "SELECT district_raw, source, province, n FROM quality_unmatched_districts"
    ).fetchall()
    unmatched_total_rows = sum(r[3] for r in unmatched)
    unmatched_distinct_strings = len({r[0] for r in unmatched})

    unmapped = con.execute(
        "SELECT category_raw, n FROM quality_unmapped_categories LIMIT 20"
    ).fetchall()
    unmapped_total_rows = con.execute(
        "SELECT sum(n) FROM quality_unmapped_categories"
    ).fetchone()[0] or 0
    unmapped_distinct = con.execute(
        "SELECT count(*) FROM quality_unmapped_categories"
    ).fetchone()[0]

    category_total_distinct = con.execute(
        "SELECT count(distinct category_raw) FROM raw_disease"
    ).fetchone()[0]
    # Distinct category_raw *surface forms from the panel* that resolved to
    # a canonical category — not cat_map's own row count (which is the
    # ontology's normalized-key vocabulary size, a different number).
    category_mapped_distinct = con.execute(
        "SELECT count(distinct category_raw) FROM district_mapped WHERE category_id IS NOT NULL"
    ).fetchone()[0]

    coverage = con.execute(
        "SELECT source, min_week, max_week, n_weeks, n_rows FROM quality_epiweek_coverage ORDER BY source"
    ).fetchall()

    climate_total_cells = con.execute("SELECT count(*) FROM fact_dw").fetchone()[0]
    climate_joined = con.execute(
        """
        SELECT count(*) FROM fact_dw f
        JOIN climate_dim c ON c.pcode = f.pcode AND c.epiweek_id = f.epiweek_id
        """
    ).fetchone()[0]

    rc = con.execute(
        "SELECT present_cells, not_reported_cells, rank_censored_cells, nih_tables_considered FROM quality_rank_censoring"
    ).fetchone()

    return {
        "mode": mode,
        "rows_total": total_rows,
        "rows_by_value_status": {s: n for s, n in by_status},
        "rows_by_value_type": {
            "breakdown": {t: n for t, n in by_value_type},
            "note": (
                "value_type distinguishes case counts from percentages/rates that "
                "otherwise share the same `value` column with no unit marker (e.g. "
                "'Malaria | SPR' slide-positivity-rate, 0-43.75, and 'Malaria HW1 (%)' "
                "alongside genuine case counts) — see pipeline/gold/add_value_type.py. "
                "Only value_type='count' rows are ever aggregated into /api/map, "
                "/api/timeseries, /api/district, /api/top or /api/national-timeseries; "
                "rate_pct/ratio rows are excluded from those endpoints entirely for "
                "this MVP rather than risk landing on the same choropleth scale as "
                "counts."
            ),
        },
        "sources": {
            "note": (
                "Only the main NIH/DHIS/PITB-DSS/AJK/Punjab-Health-Week panel "
                "(gold_disease_panel_typed.parquet, 2015-W03 to 2026-W20) is loaded "
                "into the endpoints below. A recovered WHO DEWS + KPK-2017 panel "
                "(gold_disease_panel_who_kpk_typed.parquet, +11,832 rows) exists on "
                "disk but is deliberately NOT loaded here: it covers epi_year 2012-2014 "
                "and KPK-2017 only, has zero overlap with the climate panel's "
                "2020-W53-2026-W31 coverage and almost none with the main panel's own "
                "range, and is mostly province/aggregate grain (8,283 province / 2,752 "
                "district / 797 aggregate). Mixing it into /api/map or "
                "/api/national-timeseries without a visible source split would let "
                "someone build a climate-health comparison over years climate data "
                "doesn't exist for. See epiweek_coverage_by_source below for what IS "
                "loaded, per source."
            ),
        },
        "district_matching": {
            "unmatched_distinct_strings": unmatched_distinct_strings,
            "unmatched_rows": unmatched_total_rows,
            "unmatched_list": [
                {"district_raw": r[0], "source": r[1], "province": r[2], "rows": r[3]} for r in unmatched
            ],
            "note": (
                "district_raw -> pcode resolved via geo/district_crosswalk.csv on "
                "(raw_string, source, province_context). Rows whose crosswalk "
                "match_method is 'unmatched' (35 distinct raw strings) are excluded "
                "from /api/map, /api/district and /api/top — never silently folded "
                "into a real district — but counted here. Several of these raw "
                "strings are not districts at all (e.g. 'Typhoid', 'SARI') — a "
                "pre-existing upstream orientation-parsing issue in the KP NIH "
                "tables, not a crosswalk gap; see docs/HANDOFF.md known problem #3."
            ),
        },
        "category_mapping": {
            "distinct_category_raw_total": category_total_distinct,
            "distinct_category_raw_mapped": category_mapped_distinct,
            "unmapped_distinct_strings": unmapped_distinct,
            "unmapped_rows": int(unmapped_total_rows),
            "unmapped_top20": [{"category_raw": r[0], "rows": r[1]} for r in unmapped],
            "note": (
                "category_raw -> canonical_category resolved via "
                "ontology/surveillance_category_map.csv after whitespace/"
                "punctuation-insensitive normalization (so 'AD (Non- Cholera)' / "
                "'AD (non- cholera)' / 'AD (Non-Cholera)' collapse to one match). "
                "Multiple raw labels mapping to the same canonical category for the "
                "same district-week are SUMMED, not averaged or first-wins. Rows "
                "with no mapping are excluded from category-keyed endpoints and "
                "counted here rather than hidden."
            ),
        },
        "epiweek_coverage_by_source": [
            {"source": r[0], "min_week": r[1], "max_week": r[2], "n_weeks": r[3], "n_rows": r[4]}
            for r in coverage
        ],
        "climate_join": {
            "fact_cells_total": climate_total_cells,
            "fact_cells_with_climate": climate_joined,
            "coverage_rate": round(climate_joined / climate_total_cells, 4) if climate_total_cells else None,
            "note": (
                "gold_climate_panel.parquet starts 2020-W53 while "
                "gold_disease_panel.parquet starts 2015-W03; cells before "
                "2020-W53 legitimately have no climate join (returned as null, "
                "never 0, in /api/timeseries)."
            ),
        },
        "rank_censoring": {
            "present_cells": rc[0],
            "not_reported_cells": rc[1],
            "rank_censored_cells": rc[2],
            "nih_tables_considered": rc[3],
            "note": (
                "NIH IDSR district tables publish only the top-N "
                "('most frequently reported') categories per (source_file, "
                "table_no) - 79% of the 517 NIH district tables have exactly 10 "
                "categories. A (district, epiweek, category) cell absent from "
                "such a table is inferred as 'rank_censored' (the district did "
                "report; the publication truncated the table) rather than "
                "'not_reported' (no data at all), with an upper_bound equal to "
                "the smallest reported value in that table. See "
                "docs/FINDING-rank-censoring.md. present_cells = cells with an "
                "explicit reported/zero/not_reported row after the two joins "
                "above; rank_censored_cells are additional inferred cells not "
                "counted in present_cells."
            ),
        },
    }
