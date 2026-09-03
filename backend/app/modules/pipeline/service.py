"""Pipeline Monitor — rank-censoring breakdown by category.

Exposes app/data/build.py's `fact_dw` (district x epiweek x canonical
category, all sources combined, tri-state `value_status`) and
`rank_censored_cells` (district x epiweek x canonical category, inferred
NIH top-N truncation, see docs/FINDING-rank-censoring.md) grouped by
category, so the Pipeline Monitor screen can show *which* categories are
most affected by rank-censoring rather than only the single global count
already in /api/quality's `rank_censoring` block.

Methodology mirrors docs/FINDING-rank-censoring.md's headline dengue
figure exactly: for each category,

    censoring_rate = rank_censored_cells / (rank_censored_cells + reported_cells + zero_cells)

`not_reported_cells` is deliberately excluded from the denominator — a
cell that is `not_reported` is a different epistemic state (the district
failed to report at all) from a cell that is rank-censored (the district
did report; the publication truncated the table), see the FINDING doc's
"why this matters" table. Mixing the two into one denominator would answer
a different, less precise question than "of the cells where we have *some*
positive evidence the category was in scope (an explicit row, or a
plausible top-N context), how many were truncated out of the published
table". `not_reported_cells` is still returned alongside the other three
raw counts so the frontend/analyst has the full picture, just not folded
into the rate.

Only categories with at least one cell across the four counts are
returned — a category that appears in the ontology's categories_dim but
was never observed at all (in-scope zero-evidence) would produce a
0/0 rate, which is "unknown", not "0% censored", and is correctly omitted
rather than fabricated as either.
"""
from __future__ import annotations

from app.data.build import get_conn


def get_censoring_by_category(mode: str = "real") -> dict:
    con = get_conn(mode)

    rows = con.execute(
        """
        WITH status_counts AS (
          SELECT
            category_id,
            count(*) FILTER (WHERE value_status = 'reported') AS reported_cells,
            count(*) FILTER (WHERE value_status = 'zero') AS zero_cells,
            count(*) FILTER (WHERE value_status = 'not_reported') AS not_reported_cells
          FROM fact_dw
          GROUP BY category_id
        ),
        rc_counts AS (
          SELECT category_id, count(*) AS rank_censored_cells
          FROM rank_censored_cells
          GROUP BY category_id
        )
        SELECT
          cd.id AS category_id,
          cd.label AS category_label,
          COALESCE(sc.reported_cells, 0) AS reported_cells,
          COALESCE(sc.zero_cells, 0) AS zero_cells,
          COALESCE(sc.not_reported_cells, 0) AS not_reported_cells,
          COALESCE(rc.rank_censored_cells, 0) AS rank_censored_cells
        FROM categories_dim cd
        LEFT JOIN status_counts sc ON sc.category_id = cd.id
        LEFT JOIN rc_counts rc ON rc.category_id = cd.id
        WHERE COALESCE(sc.reported_cells, 0) + COALESCE(sc.zero_cells, 0)
              + COALESCE(sc.not_reported_cells, 0) + COALESCE(rc.rank_censored_cells, 0) > 0
        """
    ).fetchall()

    items = []
    for category_id, category_label, reported, zero, not_reported, rank_censored in rows:
        denom = rank_censored + reported + zero
        censoring_rate = (rank_censored / denom) if denom > 0 else None
        items.append(
            {
                "category_id": category_id,
                "category_label": category_label,
                "reported_cells": reported,
                "zero_cells": zero,
                "not_reported_cells": not_reported,
                "rank_censored_cells": rank_censored,
                "censoring_rate": censoring_rate,
            }
        )

    # Sort by censoring_rate descending; categories with an undefined rate
    # (denom == 0 -- possible in principle, e.g. a category that only ever
    # shows up as not_reported) sink to the bottom rather than being
    # dropped, since their raw counts are still real and worth showing.
    items.sort(key=lambda it: (it["censoring_rate"] if it["censoring_rate"] is not None else -1), reverse=True)

    return {"mode": mode, "categories": items}
