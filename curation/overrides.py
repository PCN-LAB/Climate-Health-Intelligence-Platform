"""Override files (derived from the ledger) and the shared SQL merge helpers.

* `write_override_files(proposals, ...)` regenerates both override CSVs from
  replayed ledger state: pure, sorted, atomic -> byte-identical on re-run.
* `effective_crosswalk_sql(con, base, override)` /
  `effective_category_map_sql(con, base, override)` return a SELECT that yields
  the base mapping with approved overrides merged in. A missing/None override
  file means no overrides. build.py uses them; pipeline readers can too.
"""
from __future__ import annotations

import csv
import io
import os
import re
import tempfile
from pathlib import Path

CROSSWALK_COLS = ["raw_string", "source", "province_context", "frequency", "matched_pcode",
                  "matched_name", "match_method", "match_score", "needs_review", "note"]
CATEGORY_COLS = ["reported_label", "canonical_category", "category_kind", "skos_predicate",
                 "doid_id", "doid_label", "confirmation_status", "notes", "stratum"]
EXTRA_COLS = ["proposal_id", "approved_by", "approved_at"]
OUT_OF_SCOPE_CATEGORY = "Out of scope (manual)"


def normalize_expr(col: str) -> str:
    """SQL normalization of a category label (single source of truth;
    build.py's _normalize_expr is this function)."""
    return (
        f"lower(trim(regexp_replace(regexp_replace({col}, "
        "'[^a-zA-Z0-9]+', ' ', 'g'), '\\s+', ' ', 'g')))"
    )


def normalize_label(s: str) -> str:
    """Python twin of normalize_expr."""
    return re.sub(r"[^a-zA-Z0-9]+", " ", s or "").strip().lower()


def _q(path) -> str:
    return str(path).replace("'", "''")


def _exists(path) -> bool:
    return path is not None and Path(path).exists()


def _typed_override_select(con, base_path, override_path, cols: list[str]) -> str:
    """SELECT over the override CSV (read as text) cast to the base file's
    inferred column types, so the UNION with the base is type-consistent."""
    types = {r[0]: r[1] for r in con.execute(
        f"DESCRIBE SELECT * FROM read_csv_auto('{_q(base_path)}')").fetchall()}
    exprs = ", ".join(
        f'CAST(NULLIF("{c}", \'\') AS {types[c]}) AS "{c}"' for c in cols)
    return (f"SELECT {exprs} FROM read_csv('{_q(override_path)}', header=true, "
            f"all_varchar=true)")


def effective_crosswalk_sql(con, base_path, override_path) -> str:
    base = f"SELECT * FROM read_csv_auto('{_q(base_path)}')"
    if not _exists(override_path):
        return base
    ov = _typed_override_select(con, base_path, override_path, CROSSWALK_COLS)
    return (
        f"SELECT b.* FROM ({base}) b WHERE NOT EXISTS (SELECT 1 FROM ({ov}) o "
        "WHERE o.raw_string = b.raw_string AND o.source = b.source "
        "AND o.province_context IS NOT DISTINCT FROM b.province_context) "
        f"UNION ALL SELECT * FROM ({ov})"
    )


def effective_category_map_sql(con, base_path, override_path) -> str:
    base = f"SELECT * FROM read_csv_auto('{_q(base_path)}')"
    if not _exists(override_path):
        return base
    ov = _typed_override_select(con, base_path, override_path, CATEGORY_COLS)
    return (
        f"SELECT b.* FROM ({base}) b WHERE {normalize_expr('b.reported_label')} NOT IN "
        f"(SELECT {normalize_expr('o.reported_label')} FROM ({ov}) o) "
        f"UNION ALL SELECT * FROM ({ov})"
    )


# ---------------------------------------------------------------------------
# Override file generation (from replayed ledger state)
# ---------------------------------------------------------------------------

def district_key(key: dict) -> tuple:
    return (key["raw_string"], key["source"], key.get("province_context") or None)


def category_key(key: dict) -> str:
    return normalize_label(key["reported_label"])


def effective_overrides(proposals: dict[str, dict]) -> tuple[dict, dict]:
    """Latest approved proposal per key (ledger order; a newer approval for the
    same key supersedes the older). Returns (district_by_key, category_by_norm)."""
    d: dict = {}
    c: dict = {}
    approved = [p for p in proposals.values() if p["status"] == "approved"]
    approved.sort(key=lambda p: (p["decided_at"], p["proposal_id"]))
    for p in approved:
        if p["kind"] == "district":
            d[district_key(p["key"])] = p
        elif p["kind"] == "category":
            c[category_key(p["key"])] = p
    return d, c


def _district_row(p: dict) -> dict:
    k, r, dv = p["key"], p["resolution"], p["_derived"]
    excluded = bool(r.get("exclude"))
    return {
        "raw_string": k["raw_string"], "source": k["source"],
        "province_context": k.get("province_context") or "",
        "frequency": p.get("affected_rows", 0),
        "matched_pcode": "" if excluded else r["pcode"],
        "matched_name": "" if excluded else dv.get("matched_name", ""),
        "match_method": "manual-excluded" if excluded else "manual",
        "match_score": "", "needs_review": "False", "note": p["proposal_id"],
        "proposal_id": p["proposal_id"], "approved_by": p["decided_by"],
        "approved_at": p["decided_at"],
    }


def _category_row(p: dict) -> dict:
    k, r, dv = p["key"], p["resolution"], p["_derived"]
    if r.get("out_of_scope"):
        row = {"canonical_category": OUT_OF_SCOPE_CATEGORY, "category_kind": "OutOfScope",
               "skos_predicate": "", "doid_id": "", "doid_label": "",
               "confirmation_status": "", "stratum": ""}
    else:
        row = {c: dv.get(c) or "" for c in
               ("canonical_category", "category_kind", "skos_predicate", "doid_id",
                "doid_label", "confirmation_status", "stratum")}
        row["canonical_category"] = r["canonical_category"]
    row.update({"reported_label": k["reported_label"], "notes": p["proposal_id"],
                "proposal_id": p["proposal_id"], "approved_by": p["decided_by"],
                "approved_at": p["decided_at"]})
    return row


def _render(cols: list[str], rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=cols + EXTRA_COLS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({c: ("" if r.get(c) is None else r.get(c)) for c in cols + EXTRA_COLS})
    return buf.getvalue()


def _atomic_write(path: Path, text: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        if os.path.exists(tmp):
            os.unlink(tmp)
        raise


def write_override_files(proposals: dict[str, dict], crosswalk_path, category_path) -> None:
    """Rewrites both override files from replayed ledger state. A file is only
    written when it has rows, or already exists (so an approval-free ledger
    leaves no files behind, but a file never goes stale)."""
    d, c = effective_overrides(proposals)
    drows = [_district_row(d[k]) for k in sorted(d, key=lambda k: (k[0], k[1], k[2] or ""))]
    crows = [_category_row(c[k]) for k in sorted(c)]
    for path, cols, rows in ((Path(crosswalk_path), CROSSWALK_COLS, drows),
                             (Path(category_path), CATEGORY_COLS, crows)):
        if rows or path.exists():
            _atomic_write(path, _render(cols, rows))
