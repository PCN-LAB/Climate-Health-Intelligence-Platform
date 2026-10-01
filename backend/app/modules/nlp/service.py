"""NLP Inspector — bulletin-extraction inspection tooling.

Exposes app/data/build.py's `district_mapped` table (built in _build_one,
see its docstring) grouped by the source bulletin table it came from
(`source_file` + `table_idx`; `table_no` is display-only and not unique), so a user can pick one real extracted table
and see exactly what the pipeline pulled out of it: every district_raw /
category_raw string, whether it matched the district crosswalk / category
ontology map, and the resulting resolved_pcode / canonical_category —
NULL where the pipeline could not resolve it. Nothing here is fabricated:
every row returned is a real row of `district_mapped`.

**Synthetic mode**: the synthetic gold panel (pipeline/gold_synthetic/) is
machine-generated, not extracted from a bulletin — verified live, every
synthetic row carries the single placeholder `source_file =
'synthetic_generator_v1'` and `source = 'synthetic'` (not a real filename,
not a real table number within a real document). Presenting that as a
selectable "document" would imply provenance that doesn't exist, so both
endpoints below refuse mode='synthetic' outright with an explanatory
message rather than inventing a document to point at.
"""
from __future__ import annotations

from app.data.build import get_conn
from app.modules.curation import service as cur_svc
from app.problems import ApiProblem
from curation import overrides as _ov

SYNTHETIC_NOTE = (
    "Synthetic data is generated, not extracted from bulletins -- there are no "
    "source documents to inspect in mode=synthetic. Switch to mode=real to see "
    "actual bulletin-extraction provenance."
)


import json
from collections import Counter

_NONE = "\u2205"  # sentinel for NULL inside DISTINCT counts


def list_documents(mode: str = "real", q: str | None = None) -> dict:
    if mode == "synthetic":
        # Verified: the synthetic panel's source_file/table_no are a single
        # constant placeholder, not real per-document identifiers -- see
        # module docstring. Never fabricate a document list for it.
        return {"mode": mode, "items": [], "total": 0, "note": SYNTHETIC_NOTE}

    con = get_conn(mode)

    where = ""
    params: list = []
    if q:
        where = "WHERE source_file ILIKE ? OR table_caption ILIKE ? OR source ILIKE ?"
        like = f"%{q}%"
        params = [like, like, like]

    rows = con.execute(
        f"""
        SELECT
          source_file, table_idx, table_no,
          any_value(table_caption) AS table_caption,
          any_value(source) AS source,
          any_value(publication_date) AS publication_date,
          count(*) AS total_rows,
          count(*) FILTER (WHERE resolved_pcode IS NULL AND coalesce(match_method, '') <> 'manual-excluded') AS unmatched_district_rows,
          count(*) FILTER (WHERE category_id IS NULL) AS unmapped_category_rows,
          min(epiweek_id) AS min_epiweek,
          max(epiweek_id) AS max_epiweek
        FROM district_mapped
        {where}
        GROUP BY source_file, table_idx, table_no
        ORDER BY max_epiweek DESC NULLS LAST, source_file, table_idx
        """,
        params,
    ).fetchall()

    keys = ["source_file", "table_idx", "table_no", "table_caption", "source",
            "publication_date", "total_rows", "unmatched_district_rows",
            "unmapped_category_rows", "min_epiweek", "max_epiweek"]
    items = [dict(zip(keys, r)) for r in rows]
    return {"mode": mode, "items": items, "total": len(items), "note": None}


def _grid(con, source_file: str, table_idx: int) -> dict | None:
    r = con.execute(
        """SELECT n_rows, n_cols, n_header_rows, orientation, grid_json, spans_json
           FROM source_tables WHERE source_file = ? AND table_idx = ?""",
        [source_file, table_idx],
    ).fetchone()
    if r is None:
        return None
    return {
        "n_rows": r[0],
        "n_cols": r[1],
        "n_header_rows": r[2],
        "orientation": r[3],
        "cells": json.loads(r[4]),
        "spans": json.loads(r[5]) if r[5] else [],
    }


def _attach_candidates(con, base: str, p: list, out: list[dict]) -> None:
    """For conflicted cells only: one candidate per distinct resolution, with
    its row count. Candidates are None on non-conflicted annotations."""
    by_key = {(a["row"], a["col"], a["role"]): a for a in out if a["conflict"]}
    if not by_key:
        return
    names = dict(con.execute("SELECT pcode, district_en FROM districts_dim").fetchall())
    specs = {
        "district": (
            "district_cell_row", "district_cell_col",
            "district_raw, resolved_pcode, match_method",
            lambda r: {"raw": r[0], "resolved_pcode": r[1], "district_name": names.get(r[1]),
                       "match_method": r[2]},
        ),
        "category": (
            "category_cell_row", "category_cell_col",
            "category_raw, category_prefix, canonical_category, category_id",
            lambda r: {"raw": r[0], "prefix": r[1], "canonical_category": r[2], "category_id": r[3]},
        ),
        "value": (
            "src_row", "src_col", "CAST(value AS DOUBLE), value_status",
            lambda r: {"value": r[0], "value_status": r[1]},
        ),
    }
    for role, (rc, cc, cols, mk) in specs.items():
        for r in con.execute(
            f"""SELECT {rc}, {cc}, {cols}, count(*) {base} AND {rc} IS NOT NULL AND {cc} IS NOT NULL
            GROUP BY ALL ORDER BY 1, 2, count(*) DESC""", p).fetchall():
            a = by_key.get((r[0], r[1], role))
            if a is None:
                continue
            cand = mk(r[2:-1])
            cand["n_rows"] = r[-1]
            if a["candidates"] is None:
                a["candidates"] = []
            a["candidates"].append(cand)


def _annotations(con, source_file: str, table_idx: int) -> list[dict]:
    """One annotation per (row, col, role), aggregated in SQL from the stored
    coordinates only. Any disagreement among the rows pointing at one cell sets
    conflict=true and nulls the disputed resolution fields (never picks one)."""
    base = "FROM district_mapped WHERE source_file = ? AND table_idx = ?"
    p = [source_file, table_idx]
    out: list[dict] = []

    for (row, col, raw, nraw, prov, nprov, npc, pc, nmm, mm, n) in con.execute(
        f"""
        SELECT district_cell_row, district_cell_col,
          any_value(district_raw), count(DISTINCT district_raw),
          any_value(province), count(DISTINCT coalesce(province, '{_NONE}')),
          count(DISTINCT coalesce(resolved_pcode, '{_NONE}')), any_value(resolved_pcode),
          count(DISTINCT coalesce(match_method, '{_NONE}')), any_value(match_method),
          count(*)
        {base} AND district_cell_row IS NOT NULL AND district_cell_col IS NOT NULL
        GROUP BY 1, 2
        """, p).fetchall():
        conflict = npc > 1 or nraw > 1 or nmm > 1
        out.append({
            "row": row, "col": col, "role": "district",
            "raw": raw, "province": prov if nprov == 1 else None,
            "resolved_pcode": None if conflict else pc,
            "district_name": None, "match_method": None if conflict else mm,
            "resolved": (not conflict) and (pc is not None or mm == "manual-excluded"),
            "conflict": conflict, "n_rows": n, "candidates": None,
            "key": None, "keys": None, "pending_proposal_id": None, "override": None,
        })
    names = dict(con.execute("SELECT pcode, district_en FROM districts_dim").fetchall())
    for a in out:
        if a["resolved_pcode"]:
            a["district_name"] = names.get(a["resolved_pcode"])

    for (row, col, raw, nraw, pref, npref, ncat, cat, cid, n) in con.execute(
        f"""
        SELECT category_cell_row, category_cell_col,
          any_value(category_raw), count(DISTINCT category_raw),
          any_value(category_prefix), count(DISTINCT coalesce(category_prefix, '{_NONE}')),
          count(DISTINCT coalesce(category_id, '{_NONE}')), any_value(canonical_category),
          any_value(category_id), count(*)
        {base} AND category_cell_row IS NOT NULL AND category_cell_col IS NOT NULL
        GROUP BY 1, 2
        """, p).fetchall():
        conflict = ncat > 1 or nraw > 1 or npref > 1
        oos = (not conflict) and cat == _ov.OUT_OF_SCOPE_CATEGORY  # manual out-of-scope override
        out.append({
            "row": row, "col": col, "role": "category",
            "raw": raw, "prefix": pref if npref == 1 else None,
            "canonical_category": None if conflict else cat,
            "category_id": None if conflict else cid,
            "resolved": (not conflict) and (cid is not None or oos),
            "conflict": conflict, "n_rows": n, "candidates": None,
            "key": None, "pending_proposal_id": None, "override": None,
        })

    for (row, col, nv, v, nst, st, nvt, vt, nep, ep, nres, res, n) in con.execute(
        f"""
        SELECT src_row, src_col,
          count(DISTINCT coalesce(CAST(value AS VARCHAR), '{_NONE}')), any_value(value),
          count(DISTINCT value_status), any_value(value_status),
          count(DISTINCT coalesce(value_type, '{_NONE}')), any_value(value_type),
          count(DISTINCT coalesce(epiweek_id, '{_NONE}')), any_value(epiweek_id),
          count(DISTINCT (resolved_pcode IS NOT NULL AND category_id IS NOT NULL)),
          bool_and(resolved_pcode IS NOT NULL AND category_id IS NOT NULL),
          count(*)
        {base} AND src_row IS NOT NULL AND src_col IS NOT NULL
        GROUP BY 1, 2
        """, p).fetchall():
        conflict = nv > 1 or nst > 1 or nvt > 1 or nres > 1
        out.append({
            "row": row, "col": col, "role": "value",
            "value": None if conflict else v,
            "value_status": None if nst > 1 else st,
            "value_type": None if nvt > 1 else vt,
            "epiweek_id": ep if nep == 1 else None,
            "resolved": bool(res) and not conflict,
            "conflict": conflict, "n_rows": n, "candidates": None,
        })
    _attach_candidates(con, base, p, out)
    out.sort(key=lambda a: (a["row"], a["col"], a["role"]))
    return out


def _decorate_curation(ann: list[dict], con, source_file: str, table_idx: int) -> None:
    """Adds `key` (the exact curation key the server matches on), pending_proposal_id
    and override. District keys are the crosswalk join's own (district_raw, source,
    province) per row; category keys are the stored category_raw verbatim."""
    ctx = cur_svc.annotation_context()
    dkeys: dict = {}
    for r, c, raw, src, prov, n in con.execute(
        """SELECT district_cell_row, district_cell_col, district_raw, source, province, count(*)
           FROM district_mapped WHERE source_file = ? AND table_idx = ?
             AND district_cell_row IS NOT NULL AND district_cell_col IS NOT NULL
           GROUP BY ALL ORDER BY 1, 2, 6 DESC, 3, 4, 5""", [source_file, table_idx]).fetchall():
        dkeys.setdefault((r, c), []).append(
            {"raw_string": raw, "source": src, "province_context": prov, "n_rows": n})
    for a in ann:
        if a["role"] == "district":
            ks = dkeys.get((a["row"], a["col"]), [])
            if len(ks) == 1:
                a["key"] = {k: ks[0][k] for k in ("raw_string", "source", "province_context")}
            elif len(ks) > 1:
                a["keys"] = ks
            for k in ([a["key"]] if a["key"] else ks):
                kt = _ov.district_key(k)
                if a["pending_proposal_id"] is None:
                    a["pending_proposal_id"] = ctx["pending_district"].get(kt)
                if a["match_method"] in ("manual", "manual-excluded") and a["override"] is None:
                    a["override"] = ctx["approved_district"].get(kt)
        elif a["role"] == "category":
            if a["conflict"] or a["raw"] is None:
                continue
            a["key"] = {"reported_label": a["raw"]}
            k = _ov.normalize_label(a["raw"])
            a["pending_proposal_id"] = ctx["pending_category"].get(k)
            a["override"] = ctx["approved_category"].get(k)


def _summary(ann: list[dict]) -> dict:
    dist = [a for a in ann if a["role"] == "district"]
    cat = [a for a in ann if a["role"] == "category"]
    val = [a for a in ann if a["role"] == "value"]
    methods = Counter(
        "conflict" if a["conflict"] else (
            a["match_method"] if (a["resolved_pcode"] or a["match_method"] == "manual-excluded")
            else "unmatched")
        for a in dist
    )
    bad_d = Counter(a["raw"] for a in dist
                    if not a["resolved"] and not a["conflict"] and a["match_method"] != "manual-excluded")
    bad_c = Counter(a["raw"] for a in cat if not a["resolved"] and not a["conflict"])
    return {
        "district_match_methods": dict(methods),
        "category": {
            "mapped": sum(1 for a in cat if a["resolved"]),
            "unmapped": sum(1 for a in cat if not a["resolved"] and not a["conflict"]),
        },
        "value_status": dict(Counter(a["value_status"] or "conflict" for a in val)),
        "unresolved_district_strings": [
            {"raw": k, "n_cells": n} for k, n in sorted(bad_d.items(), key=lambda x: (-x[1], x[0]))
        ],
        "unmapped_category_strings": [
            {"raw": k, "n_cells": n} for k, n in sorted(bad_c.items(), key=lambda x: (-x[1], x[0]))
        ],
        "conflicts": sum(1 for a in ann if a["conflict"]),
    }


def get_document(source_file: str, table_idx: int, mode: str = "real") -> dict:
    if mode == "synthetic":
        raise ApiProblem(400, "No source documents in synthetic mode", SYNTHETIC_NOTE)

    con = get_conn(mode)

    meta = con.execute(
        """
        SELECT
          any_value(table_caption), any_value(source), any_value(publication_date),
          count(*),
          count(*) FILTER (WHERE resolved_pcode IS NULL AND coalesce(match_method, '') <> 'manual-excluded'),
          count(*) FILTER (WHERE category_id IS NULL),
          min(epiweek_id), max(epiweek_id), any_value(table_no)
        FROM district_mapped
        WHERE source_file = ? AND table_idx = ?
        """,
        [source_file, table_idx],
    ).fetchone()

    if meta is None or meta[3] == 0:
        raise ApiProblem(
            404,
            "Unknown document",
            f"No district_mapped rows for source_file={source_file!r}, table_idx={table_idx!r} in mode={mode!r}",
        )

    row_records = con.execute(
        """
        SELECT
          district_raw, province, resolved_pcode, match_method,
          category_raw, canonical_category, category_id,
          value, value_status, orientation, epiweek_id,
          table_idx, src_row, src_col, district_cell_row, district_cell_col,
          category_cell_row, category_cell_col, category_prefix, value_type
        FROM district_mapped
        WHERE source_file = ? AND table_idx = ?
        ORDER BY epiweek_id, district_raw, category_raw, src_row, src_col
        """,
        [source_file, table_idx],
    ).fetchall()
    keys = ["district_raw", "province", "resolved_pcode", "match_method",
            "category_raw", "canonical_category", "category_id",
            "value", "value_status", "orientation", "epiweek_id",
            "table_idx", "src_row", "src_col", "district_cell_row", "district_cell_col",
            "category_cell_row", "category_cell_col", "category_prefix", "value_type"]
    rows = [dict(zip(keys, r)) for r in row_records]

    ann = _annotations(con, source_file, table_idx)
    _decorate_curation(ann, con, source_file, table_idx)

    return {
        "mode": mode,
        "source_file": source_file,
        "table_idx": table_idx,
        "table_no": meta[8],
        "table_caption": meta[0],
        "source": meta[1],
        "publication_date": meta[2],
        "total_rows": meta[3],
        "unmatched_district_rows": meta[4],
        "unmapped_category_rows": meta[5],
        "min_epiweek": meta[6],
        "max_epiweek": meta[7],
        "rows": rows,
        "grid": _grid(con, source_file, table_idx),
        "cell_annotations": ann,
        "resolution_summary": _summary(ann),
    }
