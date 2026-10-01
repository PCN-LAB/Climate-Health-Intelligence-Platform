"""Manual-resolution workflow (docs/CURATION-CONTRACT.md): propose -> approve by a
*different* reviewer -> override files rewritten from the ledger -> real DB rebuilt.

Identity is a free-text header (no auth); the four-eyes check is a convention."""
from __future__ import annotations

import csv
import logging
import time

from app import config
from app.data import build
from app.problems import ApiProblem
from curation import overrides as ov
from curation.ledger import Ledger, LedgerError, new_id, norm_name, replay

logger = logging.getLogger("chip.curation")


def _ledger() -> Ledger:
    return Ledger(config.CURATION_LEDGER)


def _public(p: dict) -> dict:
    return {k: v for k, v in p.items() if not k.startswith("_")}


def _replay(events: list[dict]) -> dict[str, dict]:
    try:
        return replay(events)
    except LedgerError as e:
        raise ApiProblem(500, "Ledger is inconsistent", str(e))


def _read_state() -> dict[str, dict]:
    try:
        return _replay(_ledger().read_events())
    except LedgerError as e:
        raise ApiProblem(500, "Ledger unreadable", str(e))


# ---------------------------------------------------------------- pickers

def list_districts() -> list[dict]:
    con = build.get_conn("real")
    rows = con.execute(
        """SELECT d.pcode, d.district_en, d.province_pcode, p.name
           FROM districts_dim d LEFT JOIN provinces_dim p ON p.pcode = d.province_pcode
           ORDER BY d.pcode""").fetchall()
    return [{"pcode": r[0], "name": r[1], "province_pcode": r[2], "province_name": r[3]} for r in rows]


def list_categories() -> list[dict]:
    con = build.get_conn("real")
    rows = con.execute(
        "SELECT label, id, category_kind_detail FROM categories_dim ORDER BY label").fetchall()
    return [{"canonical_category": r[0], "category_id": r[1], "category_kind": r[2]} for r in rows]


def list_proposals(status: str = "pending") -> list[dict]:
    props = list(_read_state().values())
    if status != "all":
        props = [p for p in props if p["status"] == status]
    return [_public(p) for p in reversed(props)]


# ---------------------------------------------------------------- propose

def _bad(detail: str, status: int = 422):
    raise ApiProblem(status, "Invalid proposal" if status == 422 else "Conflict", detail)


def _blank(v) -> bool:
    return v is None or not str(v).strip()


def _expected_provinces(con, province_context: str | None) -> set[str]:
    """Province pcodes a province_context string is known to denote: from the
    base crosswalk's own (non-manual, matched) rows with that context, plus a
    direct name match against the gazetteer. Empty set = no expectation."""
    if _blank(province_context):
        return set()
    out = {r[0] for r in con.execute(
        """SELECT DISTINCT d.province_pcode FROM raw_crosswalk c
           JOIN districts_dim d ON d.pcode = c.matched_pcode
           WHERE c.province_context = ?
             AND c.match_method NOT IN ('manual', 'manual-excluded', 'unmatched', 'ambiguous')""",
        [province_context]).fetchall()}
    out |= {r[0] for r in con.execute(
        "SELECT DISTINCT province_pcode FROM districts_dim WHERE lower(province_en) = lower(?)",
        [province_context.strip()]).fetchall()}
    return out


def _category_exemplar(canonical: str) -> dict:
    with open(config.CATEGORY_MAP, newline="", encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if r["canonical_category"] == canonical]
    rows.sort(key=lambda r: (r["skos_predicate"] != "exactMatch", r["reported_label"]))
    return rows[0] if rows else {}


def propose(reviewer: str, body: dict) -> dict:
    kind = body["kind"]
    key, res = body.get("key") or {}, body.get("resolution") or {}
    con = build.get_conn("real")
    derived: dict = {}

    if kind == "district":
        if _blank(key.get("raw_string")) or _blank(key.get("source")):
            _bad("district key needs raw_string and source (province_context may be null)")
        key = {"raw_string": key["raw_string"], "source": key["source"],
               "province_context": None if _blank(key.get("province_context")) else key["province_context"]}
        if bool(res.get("exclude")) == (not _blank(res.get("pcode"))):
            _bad("resolution must be exactly one of {pcode} or {exclude: true}")
        if res.get("exclude"):
            res = {"exclude": True}
        else:
            pcode = str(res["pcode"]).strip()
            row = con.execute(
                "SELECT district_en, province_pcode FROM districts_dim WHERE pcode = ?", [pcode]).fetchone()
            if row is None:
                _bad(f"pcode {pcode!r} is not in the district gazetteer")
            res = {"pcode": pcode}
            derived["matched_name"] = row[0]
            expected = _expected_provinces(con, key["province_context"])
            if expected and row[1] not in expected and not body.get("province_mismatch_ack"):
                _bad(f"pcode {pcode} is in province {row[1]}, but the table's province context "
                     f"{key['province_context']!r} corresponds to {sorted(expected)}; resend with "
                     "province_mismatch_ack=true to confirm")
        r = con.execute(
            """SELECT count(*), any_value(resolved_pcode), any_value(match_method) FROM district_mapped
               WHERE district_raw = ? AND source = ? AND province IS NOT DISTINCT FROM ?""",
            [key["raw_string"], key["source"], key["province_context"]]).fetchone()
        affected = r[0]
        previous = {"matched_pcode": r[1], "match_method": r[2]} if affected else None
    else:
        if _blank(key.get("reported_label")):
            _bad("category key needs reported_label")
        key = {"reported_label": key["reported_label"].strip()}
        if bool(res.get("out_of_scope")) == (not _blank(res.get("canonical_category"))):
            _bad("resolution must be exactly one of {canonical_category} or {out_of_scope: true}")
        if res.get("out_of_scope"):
            res = {"out_of_scope": True}
        else:
            cat = res["canonical_category"]
            if not con.execute("SELECT 1 FROM categories_dim WHERE label = ?", [cat]).fetchone():
                _bad(f"canonical_category {cat!r} is not an existing category")
            res = {"canonical_category": cat}
            ex = _category_exemplar(cat)
            for c in ("category_kind", "skos_predicate", "doid_id", "doid_label",
                      "confirmation_status", "stratum"):
                derived[c] = ex.get(c) or ""
            derived["canonical_category"] = cat
        norm = ov.normalize_label(key["reported_label"])
        r = con.execute("SELECT canonical_category FROM cat_map WHERE norm = ?", [norm]).fetchone()
        previous = {"canonical_category": r[0]} if r else None
        affected = con.execute(
            f"SELECT count(*) FROM district_mapped WHERE {ov.normalize_expr('category_raw')} = ?",
            [norm]).fetchone()[0]

    ev_in = body.get("evidence") or {}
    evidence = {k: ev_in.get(k) for k in ("source_file", "table_idx", "cell_row", "cell_col")}
    payload = {"kind": kind, "key": key, "resolution": res, "evidence": evidence,
               "previous": previous, "affected_rows": affected, "derived": derived,
               "province_mismatch_ack": bool(body.get("province_mismatch_ack"))}

    led = _ledger()
    pid = new_id("prop-")
    with led.locked():
        props = _replay(led.read_events())
        for p in props.values():
            if p["status"] == "pending" and p["kind"] == kind and _same_key(kind, p["key"], key):
                _bad(f"proposal {p['proposal_id']} is already pending for this key", 409)
        led.append(pid, "proposed", reviewer, body.get("comment"), payload)
        props = _replay(led.read_events())
    return _public(props[pid])


def _same_key(kind: str, a: dict, b: dict) -> bool:
    if kind == "district":
        return ov.district_key(a) == ov.district_key(b)
    return ov.category_key(a) == ov.category_key(b)


# ---------------------------------------------------------------- decisions

def _decide_checks(props: dict, pid: str) -> dict:
    p = props.get(pid)
    if p is None:
        raise ApiProblem(404, "Unknown proposal", pid)
    if p["status"] != "pending":
        raise ApiProblem(409, "Proposal is not pending", f"{pid} is {p['status']}")
    return p


def approve(reviewer: str, pid: str, comment: str | None) -> dict:
    led = _ledger()
    file_err = None
    with led.locked():
        props = _replay(led.read_events())
        p = _decide_checks(props, pid)
        if norm_name(reviewer) == norm_name(p["proposed_by"]):
            raise ApiProblem(403, "Approver must differ from proposer",
                             "A proposal must be approved by a different reviewer than the one who proposed it.")
        led.append(pid, "approved", reviewer, comment)
        props = _replay(led.read_events())
        try:
            ov.write_override_files(props, config.CROSSWALK_OVERRIDES, config.CATEGORY_OVERRIDES)
        except Exception as e:  # approval stays recorded; surface as rebuild failure
            logger.exception("override file write failed")
            file_err = f"override file write failed: {e}"
    t0 = time.time()
    stats = build.get_stats("real")
    if file_err:
        rebuild = {"ok": False, "seconds": 0.0, "error": file_err, "before": stats, "after": stats}
    else:
        try:
            r = build.rebuild_real()
            rebuild = {"ok": True, "seconds": r["seconds"], "before": r["before"], "after": r["after"]}
        except Exception as e:
            logger.exception("real DB rebuild failed; old DB keeps serving")
            now = build.get_stats("real")
            rebuild = {"ok": False, "seconds": round(time.time() - t0, 2),
                       "error": f"{type(e).__name__}: {e}", "before": stats, "after": now}
    return {"proposal": _public(props[pid]), "rebuild": rebuild}


def reject(reviewer: str, pid: str, comment: str | None) -> dict:
    if _blank(comment):
        raise ApiProblem(400, "Comment required", "Rejecting a proposal requires a comment.")
    led = _ledger()
    with led.locked():
        props = _replay(led.read_events())
        _decide_checks(props, pid)
        led.append(pid, "rejected", reviewer, comment)
        props = _replay(led.read_events())
    return _public(props[pid])


def withdraw(reviewer: str, pid: str) -> dict:
    led = _ledger()
    with led.locked():
        props = _replay(led.read_events())
        p = _decide_checks(props, pid)
        if norm_name(reviewer) != norm_name(p["proposed_by"]):
            raise ApiProblem(403, "Only the proposer can withdraw", pid)
        led.append(pid, "withdrawn", reviewer, None)
        props = _replay(led.read_events())
    return _public(props[pid])


# ---------------------------------------------------------------- inspector

def annotation_context() -> dict:
    """Pending and approved decisions keyed for the NLP Inspector. Never raises:
    a broken ledger just yields no decoration."""
    ctx = {"pending_district": {}, "pending_category": {},
           "approved_district": {}, "approved_category": {}}
    try:
        props = _read_state()
    except Exception:
        logger.warning("curation ledger unreadable; inspector shows no proposals", exc_info=True)
        return ctx
    for p in props.values():
        if p["status"] != "pending":
            continue
        if p["kind"] == "district":
            ctx["pending_district"][ov.district_key(p["key"])] = p["proposal_id"]
        else:
            ctx["pending_category"][ov.category_key(p["key"])] = p["proposal_id"]
    d, c = ov.effective_overrides(props)
    info = lambda p: {"proposal_id": p["proposal_id"], "approved_by": p["decided_by"],
                      "approved_at": p["decided_at"]}
    ctx["approved_district"] = {k: info(p) for k, p in d.items()}
    ctx["approved_category"] = {k: info(p) for k, p in c.items()}
    return ctx
