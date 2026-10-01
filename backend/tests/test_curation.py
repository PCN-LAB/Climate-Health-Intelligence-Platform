import json
import threading

import duckdb
import pytest

from app import config
from app.data import build
from curation import overrides as ov
from curation.ledger import Ledger, LedgerError, replay

ALICE = {"X-CHIP-Reviewer": "Alice Smith"}
BOB = {"X-CHIP-Reviewer": "Bob Jones"}
KEY = {"raw_string": "Hydera-bad", "source": "NIH", "province_context": "Sindh"}


def _q(sql, params=None):
    return build.get_conn("real").execute(sql, params or []).fetchall()


def _pcode(name, province):
    r = _q("SELECT pcode FROM districts_dim WHERE district_en = ? AND province_en = ?", [name, province])
    assert r, (name, province)
    return r[0][0]


def _propose(c, key=KEY, res=None, hdr=ALICE, **extra):
    body = {"kind": "district", "key": key,
            "resolution": res or {"pcode": _pcode("Hyderabad", "Sindh")},
            "evidence": {"source_file": "f", "table_idx": 0, "cell_row": 1, "cell_col": 0},
            "comment": "typo of Hyderabad", **extra}
    return c.post("/api/curation/proposals", json=body, headers=hdr)


def _malaria_label():
    """A category_raw actually present in the data that maps to Malaria."""
    r = _q("""SELECT category_raw FROM district_mapped WHERE canonical_category = 'Malaria'
              GROUP BY 1 ORDER BY count(*) DESC LIMIT 1""")
    assert r
    return r[0][0]


def _district_state():
    return _q("""SELECT district_raw, source, province, resolved_pcode, match_method, count(*)
                 FROM district_mapped GROUP BY ALL""")


# ------------------------------------------------------------- workflow

def test_precondition_key_is_unmatched(cur):
    assert _q("""SELECT count(*) FROM district_mapped WHERE district_raw='Hydera-bad' AND source='NIH'
                 AND province='Sindh' AND resolved_pcode IS NULL""")[0][0] > 0


def test_missing_reviewer_header_is_400(cur):
    assert cur.post("/api/curation/proposals", json={"kind": "district", "key": KEY,
                    "resolution": {"exclude": True}}).status_code == 400
    assert _propose(cur, hdr={"X-CHIP-Reviewer": "   "}).status_code == 400


def test_propose_self_approve_403_then_other_approves(cur):
    r = _propose(cur)
    assert r.status_code == 201, r.text
    p = r.json()
    assert p["status"] == "pending" and p["affected_rows"] > 0
    assert p["previous"]["match_method"] in ("unmatched", "ambiguous") or p["previous"]["matched_pcode"] is None
    pid = p["proposal_id"]
    for name in ("Alice Smith", "alice smith", "  ALICE   smith  "):
        r = cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers={"X-CHIP-Reviewer": name})
        assert r.status_code == 403, name
    assert not cur.paths[1].exists()  # nothing written by a refused approval
    r = cur.post(f"/api/curation/proposals/{pid}/approve", json={"comment": "ok"}, headers=BOB)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rebuild"]["ok"] is True and body["proposal"]["status"] == "approved"
    assert body["proposal"]["decided_by"] == "Bob Jones"
    text = cur.paths[1].read_text()
    assert "Hydera-bad" in text and "Bob Jones" in text and body["proposal"]["decided_at"] in text
    assert pid in text and "manual" in text
    # approving again -> 409
    assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).status_code == 409


def test_district_mapped_changes_only_for_that_key(cur):
    before = _district_state()
    pc = _pcode("Hyderabad", "Sindh")
    pid = _propose(cur).json()["proposal_id"]
    assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).json()["rebuild"]["ok"]
    after = _district_state()
    changed_before = {r for r in before if r not in set(after)}
    changed_after = {r for r in after if r not in set(before)}
    assert {(r[0], r[1], r[2]) for r in changed_before} == {("Hydera-bad", "NIH", "Sindh")}
    assert {(r[0], r[1], r[2]) for r in changed_after} == {("Hydera-bad", "NIH", "Sindh")}
    assert all(r[3] == pc and r[4] == "manual" for r in changed_after)


def test_other_province_context_not_affected(cur):
    """Same raw string + source under a different province_context must not move."""
    other = dict(KEY, province_context="Punjab")
    r = _propose(cur, key=other, res={"pcode": _pcode("Lahore", "Punjab")})
    assert r.json()["affected_rows"] == 0  # no such rows: key is the full 3-key
    sindh_before = _q("""SELECT count(*) FROM district_mapped WHERE district_raw='Hydera-bad'
                         AND province='Sindh' AND resolved_pcode IS NULL""")[0][0]
    pid = r.json()["proposal_id"]
    assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).json()["rebuild"]["ok"]
    assert _q("""SELECT count(*) FROM district_mapped WHERE district_raw='Hydera-bad'
                 AND province='Sindh' AND resolved_pcode IS NULL""")[0][0] == sindh_before


def test_merge_helper_three_key_and_null_province(tmp_path):
    """Explicit cross-province / NULL-province case on a miniature crosswalk."""
    base = tmp_path / "base.csv"
    base.write_text(
        "raw_string,source,province_context,frequency,matched_pcode,matched_name,match_method,match_score,needs_review,note\n"
        "Foo,NIH,Sindh,1,,,unmatched,,False,\n"
        "Foo,NIH,Punjab,1,,,unmatched,,False,\n"
        "Foo,NIH,,1,,,unmatched,,False,\n")
    ovf = tmp_path / "ov.csv"
    ovf.write_text(
        "raw_string,source,province_context,frequency,matched_pcode,matched_name,match_method,match_score,needs_review,note,proposal_id,approved_by,approved_at\n"
        "Foo,NIH,Sindh,2,PK701,Badin,manual,,False,p1,p1,Bob,2026-01-01T00:00:00Z\n"
        "Foo,NIH,,2,,,manual-excluded,,False,p2,p2,Bob,2026-01-01T00:00:00Z\n"
        "New,NIH,Sindh,2,PK702,Dadu,manual,,False,p3,p3,Bob,2026-01-01T00:00:00Z\n")
    con = duckdb.connect()
    rows = con.execute(f"SELECT raw_string, province_context, matched_pcode, match_method "
                       f"FROM ({ov.effective_crosswalk_sql(con, base, ovf)}) ORDER BY 1, 2 NULLS FIRST").fetchall()
    assert rows == [("Foo", None, None, "manual-excluded"), ("Foo", "Punjab", None, "unmatched"),
                    ("Foo", "Sindh", "PK701", "manual"), ("New", "Sindh", "PK702", "manual")]
    assert con.execute(f"SELECT count(*) FROM ({ov.effective_crosswalk_sql(con, base, tmp_path / 'none.csv')})"
                       ).fetchone()[0] == 3  # missing override file = no overrides


def test_exclude_gets_own_bucket_in_inspector(cur):
    k = {"raw_string": "Outside Punjab", "source": "PITB-DSS", "province_context": "Punjab"}
    doc = _q("""SELECT source_file, table_idx FROM district_mapped WHERE district_raw='Outside Punjab'
                GROUP BY ALL ORDER BY count(*) DESC LIMIT 1""")[0]
    r = _propose(cur, key=k, res={"exclude": True})
    pid = r.json()["proposal_id"]
    d = cur.get("/api/nlp/document", params={"source_file": doc[0], "table_idx": doc[1]}).json()
    pend = [a for a in d["cell_annotations"] if a["role"] == "district" and a["raw"] == "Outside Punjab"]
    assert pend and all(a["pending_proposal_id"] == pid and a["override"] is None for a in pend)
    unresolved_before = d["unmatched_district_rows"]
    assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).json()["rebuild"]["ok"]
    assert _q("""SELECT DISTINCT resolved_pcode, match_method FROM district_mapped
                 WHERE district_raw='Outside Punjab'""") == [(None, "manual-excluded")]
    d = cur.get("/api/nlp/document", params={"source_file": doc[0], "table_idx": doc[1]}).json()
    s = d["resolution_summary"]
    assert s["district_match_methods"]["manual-excluded"] >= 1
    assert "Outside Punjab" not in [u["raw"] for u in s["unresolved_district_strings"]]
    assert d["unmatched_district_rows"] < unresolved_before
    ann = [a for a in d["cell_annotations"] if a["role"] == "district" and a["raw"] == "Outside Punjab"]
    assert ann and all(a["match_method"] == "manual-excluded" and a["pending_proposal_id"] is None
                       and a["override"]["approved_by"] == "Bob Jones"
                       and a["override"]["proposal_id"] == pid for a in ann)


def test_conflict_and_validation_codes(cur):
    pid = _propose(cur).json()["proposal_id"]
    assert _propose(cur, hdr=BOB).status_code == 409          # second pending on same key
    assert cur.post(f"/api/curation/proposals/{pid}/reject", json={}, headers=BOB).status_code == 400
    assert cur.post(f"/api/curation/proposals/{pid}/reject", json={"comment": "  "}, headers=BOB).status_code == 400
    assert cur.post(f"/api/curation/proposals/{pid}/withdraw", headers=BOB).status_code == 403
    r = cur.post(f"/api/curation/proposals/{pid}/reject", json={"comment": "wrong"}, headers=BOB)
    assert r.status_code == 200 and r.json()["status"] == "rejected" and r.json()["decision_comment"] == "wrong"
    assert _propose(cur, hdr=BOB).status_code == 201           # key is free again after the decision
    # withdraw by proposer
    pid2 = cur.get("/api/curation/proposals?status=pending").json()[0]["proposal_id"]
    assert cur.post(f"/api/curation/proposals/{pid2}/withdraw", headers=BOB).json()["status"] == "withdrawn"
    assert cur.post("/api/curation/proposals/nope/approve", json={}, headers=BOB).status_code == 404
    assert len(cur.get("/api/curation/proposals?status=all").json()) == 2


def test_province_mismatch_and_unknown_targets(cur):
    lahore = _pcode("Lahore", "Punjab")
    r = _propose(cur, res={"pcode": lahore})
    assert r.status_code == 422 and "province_mismatch_ack" in json.dumps(r.json())
    assert _propose(cur, res={"pcode": lahore}, province_mismatch_ack=True).status_code == 201
    assert _propose(cur, key=dict(KEY, raw_string="zzz"), res={"pcode": "PK9999"}).status_code == 422
    c = {"kind": "category", "key": {"reported_label": "Whatever"},
         "resolution": {"canonical_category": "No Such Category"}}
    assert cur.post("/api/curation/proposals", json=c, headers=ALICE).status_code == 422
    c["resolution"] = {"canonical_category": "Dengue", "out_of_scope": True}
    assert cur.post("/api/curation/proposals", json=c, headers=ALICE).status_code == 422


def test_pickers(cur):
    d = cur.get("/api/curation/districts").json()
    assert set(d[0]) == {"pcode", "name", "province_pcode", "province_name"} and len(d) >= 160
    c = cur.get("/api/curation/categories").json()
    assert set(c[0]) == {"canonical_category", "category_id", "category_kind"}
    assert "Dengue" in [x["canonical_category"] for x in c]


# ------------------------------------------------------------- categories

def test_category_override_changes_canonical(cur):
    label = _malaria_label()
    norm = ov.normalize_label(label)
    sql = f"SELECT DISTINCT canonical_category FROM district_mapped WHERE {ov.normalize_expr('category_raw')} = ?"
    assert _q(sql, [norm]) == [("Malaria",)]
    other_sql = (f"SELECT {ov.normalize_expr('category_raw')} AS n, canonical_category, count(*) "
                 f"FROM district_mapped WHERE {ov.normalize_expr('category_raw')} <> '{norm}' "
                 "GROUP BY ALL ORDER BY ALL")
    other_before = _q(other_sql)
    r = cur.post("/api/curation/proposals", headers=ALICE, json={
        "kind": "category", "key": {"reported_label": label},
        "resolution": {"canonical_category": "Dengue"}, "comment": "test"})
    assert r.status_code == 201 and r.json()["previous"] == {"canonical_category": "Malaria"}
    assert r.json()["affected_rows"] > 0
    pid = r.json()["proposal_id"]
    assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).json()["rebuild"]["ok"]
    assert _q(sql, [norm]) == [("Dengue",)]
    assert label in cur.paths[2].read_text() and "Bob Jones" in cur.paths[2].read_text()
    # every other normalized label keeps its canonical category
    assert _q(other_sql) == other_before


def test_category_out_of_scope(cur):
    label = _malaria_label()
    r = cur.post("/api/curation/proposals", headers=ALICE, json={
        "kind": "category", "key": {"reported_label": label}, "resolution": {"out_of_scope": True}})
    pid = r.json()["proposal_id"]
    assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).json()["rebuild"]["ok"]
    assert _q(f"""SELECT DISTINCT category_id, category_kind FROM district_mapped
                  WHERE {ov.normalize_expr('category_raw')} = '{ov.normalize_label(label)}'""") == [(None, "OutOfScope")]


# ------------------------------------------------------------- rebuild failure / replay

def test_failed_rebuild_keeps_old_db_and_ledger(cur, monkeypatch):
    stats_before = build.get_stats("real")
    pid = _propose(cur).json()["proposal_id"]
    monkeypatch.setattr(build, "_build_one", lambda *a, **k: (_ for _ in ()).throw(RuntimeError("boom")))
    r = cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB)
    assert r.status_code == 200
    rb = r.json()["rebuild"]
    assert rb["ok"] is False and "boom" in rb["error"] and r.json()["proposal"]["status"] == "approved"
    assert build.get_stats("real") is stats_before or build.get_stats("real") == stats_before
    assert _q("""SELECT count(*) FROM district_mapped WHERE district_raw='Hydera-bad'
                 AND resolved_pcode IS NULL""")[0][0] > 0
    events = [json.loads(l) for l in cur.paths[0].read_text().splitlines()]
    assert [e["type"] for e in events] == ["proposed", "approved"]
    monkeypatch.undo()  # also restores config paths; re-point them for the retry
    monkeypatch.setattr(config, "CURATION_LEDGER", cur.paths[0])
    monkeypatch.setattr(config, "CROSSWALK_OVERRIDES", cur.paths[1])
    monkeypatch.setattr(config, "CATEGORY_OVERRIDES", cur.paths[2])
    assert build.rebuild_real()["after"]  # next successful rebuild picks the approval up
    assert _q("""SELECT count(*) FROM district_mapped WHERE district_raw='Hydera-bad'
                 AND province='Sindh' AND resolved_pcode IS NULL""")[0][0] == 0


def test_replay_regenerates_identical_override_files(cur):
    p1 = _propose(cur).json()["proposal_id"]
    p2 = cur.post("/api/curation/proposals", headers=ALICE, json={
        "kind": "category", "key": {"reported_label": _malaria_label()},
        "resolution": {"canonical_category": "Dengue"}}).json()["proposal_id"]
    for pid in (p1, p2):
        assert cur.post(f"/api/curation/proposals/{pid}/approve", json={}, headers=BOB).status_code == 200
    xw, cat = cur.paths[1], cur.paths[2]
    a, b = xw.read_bytes(), cat.read_bytes()
    xw.unlink(); cat.unlink()
    ov.write_override_files(replay(Ledger(cur.paths[0]).read_events()), xw, cat)
    assert xw.read_bytes() == a and cat.read_bytes() == b


def test_concurrent_approvals_serialize(cur):
    k2 = dict(KEY, raw_string="N-Feroze", province_context="Sindh")
    p1 = _propose(cur).json()["proposal_id"]
    p2 = _propose(cur, key=k2, res={"pcode": _pcode("Naushahro Feroze", "Sindh")}).json()["proposal_id"]
    out = []
    ts = [threading.Thread(target=lambda p=p: out.append(
        cur.post(f"/api/curation/proposals/{p}/approve", json={}, headers=BOB))) for p in (p1, p2)]
    [t.start() for t in ts]; [t.join() for t in ts]
    assert [r.status_code for r in out] == [200, 200] and all(r.json()["rebuild"]["ok"] for r in out)
    assert _q("""SELECT count(*) FROM district_mapped WHERE district_raw IN ('Hydera-bad','N-Feroze')
                 AND province='Sindh' AND resolved_pcode IS NULL""")[0][0] == 0


# ------------------------------------------------------------- ledger unit tests

def test_ledger_concurrent_appends_do_not_interleave(tmp_path):
    led = Ledger(tmp_path / "l.jsonl")

    def work(i):
        for j in range(40):
            with led.__class__(led.path).locked() as L:
                L.append(f"p{i}-{j}", "proposed", "x", "c" * 3000, {"kind": "district", "key": {}})
    ts = [threading.Thread(target=work, args=(i,)) for i in range(6)]
    [t.start() for t in ts]; [t.join() for t in ts]
    ev = led.read_events()
    assert len(ev) == 240 and len({e["event_id"] for e in ev}) == 240


def _prop(pid="p"):
    return {"event_id": "e", "proposal_id": pid, "type": "proposed", "at": "t", "by": "Alice",
            "payload": {"kind": "district", "key": {}, "resolution": {}}}


def test_replay_rejects_impossible_sequences():
    ev = lambda t, by="Bob", pid="p": {"event_id": "e", "proposal_id": pid, "type": t, "at": "t", "by": by}
    with pytest.raises(LedgerError):
        replay([ev("approved")])                                   # unknown proposal
    with pytest.raises(LedgerError):
        replay([_prop(), ev("rejected"), ev("approved")])          # approving a non-pending proposal
    with pytest.raises(LedgerError):
        replay([_prop(), ev("approved", by=" alice ")])            # self-approval
    with pytest.raises(LedgerError):
        replay([_prop(), ev("withdrawn", by="Bob")])               # withdraw by non-proposer
    with pytest.raises(LedgerError):
        replay([_prop(), _prop()])                                 # duplicate proposal id
    assert replay([_prop(), ev("approved")])["p"]["status"] == "approved"


def test_ledger_append_requires_lock(tmp_path):
    with pytest.raises(LedgerError):
        Ledger(tmp_path / "x.jsonl").append("p", "proposed", "a")


# ------------------------------------------------------------- v1.1 annotation keys

def _doc(c, f, i):
    return c.get("/api/nlp/document", params={"source_file": f, "table_idx": i}).json()


def test_multi_key_district_cells_count(cur):
    n = _q("""SELECT count(*) FROM (SELECT 1 FROM district_mapped WHERE district_cell_row IS NOT NULL
              GROUP BY source_file, table_idx, district_cell_row, district_cell_col
              HAVING count(DISTINCT (district_raw, source, coalesce(province, '~'))) > 1)""")[0][0]
    print("district cells with >1 key:", n)
    assert n == 0


def test_category_cell_key_roundtrip_changes_exactly_that_cell(cur):
    f, i, row, col = _q("""SELECT source_file, table_idx, category_cell_row, category_cell_col
        FROM district_mapped WHERE source = 'PITB-DSS' AND category_prefix IS NOT NULL AND category_id IS NOT NULL
        GROUP BY ALL ORDER BY count(*) DESC LIMIT 1""")[0]
    ann = next(a for a in _doc(cur, f, i)["cell_annotations"]
               if a["role"] == "category" and (a["row"], a["col"]) == (row, col))
    assert ann["prefix"] and ann["key"] == {"reported_label": ann["raw"]}
    cell = "source_file = ? AND table_idx = ? AND category_cell_row = ? AND category_cell_col = ?"
    target = "Dengue" if ann["canonical_category"] != "Dengue" else "Malaria"
    snap = "SELECT source_file, table_idx, src_row, src_col, district_raw, canonical_category FROM district_mapped"
    before = set(_q(snap))
    r = cur.post("/api/curation/proposals", headers=ALICE, json={
        "kind": "category", "key": ann["key"], "resolution": {"canonical_category": target}})
    assert r.status_code == 201
    assert cur.post(f"/api/curation/proposals/{r.json()['proposal_id']}/approve", json={},
                    headers=BOB).json()["rebuild"]["ok"]
    changed = set(_q(snap)) - before
    norm = ov.normalize_label(ann["raw"])
    expected = set(_q(f"""SELECT source_file, table_idx, src_row, src_col, district_raw, '{target}'
                          FROM district_mapped WHERE {ov.normalize_expr('category_raw')} = '{norm}'"""))
    assert changed == expected and changed
    mine = set(_q(f"SELECT source_file, table_idx, src_row, src_col, district_raw, '{target}' "
                  f"FROM district_mapped WHERE {cell}", [f, i, row, col]))
    assert mine <= changed
    a2 = next(a for a in _doc(cur, f, i)["cell_annotations"]
              if a["role"] == "category" and (a["row"], a["col"]) == (row, col))
    assert a2["canonical_category"] == target and a2["override"]["approved_by"] == "Bob Jones"


def test_district_annotation_key_matches_crosswalk_join(cur):
    f, i = _q("""SELECT source_file, table_idx FROM district_mapped WHERE district_raw = 'Hydera-bad'
                 LIMIT 1""")[0]
    ann = [a for a in _doc(cur, f, i)["cell_annotations"] if a["role"] == "district" and a["raw"] == "Hydera-bad"]
    assert ann and all(a["key"] == KEY and a["keys"] is None for a in ann)
    r = _propose(cur, key=ann[0]["key"], res={"exclude": True})
    assert r.status_code == 201 and r.json()["affected_rows"] > 0
    assert cur.post(f"/api/curation/proposals/{r.json()['proposal_id']}/approve", json={}, headers=BOB).status_code == 200
    a = next(a for a in _doc(cur, f, i)["cell_annotations"] if a["role"] == "district" and a["raw"] == "Hydera-bad")
    assert a["resolved"] is True and a["match_method"] == "manual-excluded" and a["resolved_pcode"] is None
    assert a["override"]["approved_by"] == "Bob Jones"
    vals = [x for x in _doc(cur, f, i)["cell_annotations"] if x["role"] == "value" and x["resolved"]]
    # value cells of excluded rows are not resolved data
    rows_ex = {(r[0], r[1]) for r in _q("""SELECT src_row, src_col FROM district_mapped
                                          WHERE district_raw='Hydera-bad' AND source_file=? AND table_idx=?""", [f, i])}
    assert not any((v["row"], v["col"]) in rows_ex for v in vals)


def test_category_out_of_scope_annotation_shape(cur):
    f, i, row, col = _q("""SELECT source_file, table_idx, category_cell_row, category_cell_col
        FROM district_mapped WHERE category_id IS NOT NULL GROUP BY ALL ORDER BY count(*) DESC LIMIT 1""")[0]
    ann = next(a for a in _doc(cur, f, i)["cell_annotations"]
               if a["role"] == "category" and (a["row"], a["col"]) == (row, col))
    r = cur.post("/api/curation/proposals", headers=ALICE, json={
        "kind": "category", "key": ann["key"], "resolution": {"out_of_scope": True}})
    assert cur.post(f"/api/curation/proposals/{r.json()['proposal_id']}/approve", json={}, headers=BOB).status_code == 200
    d = _doc(cur, f, i)
    a = next(a for a in d["cell_annotations"] if a["role"] == "category" and (a["row"], a["col"]) == (row, col))
    assert a["resolved"] is True and a["category_id"] is None and a["canonical_category"] == ov.OUT_OF_SCOPE_CATEGORY
    assert a["override"]["proposal_id"] == r.json()["proposal_id"]
    assert not any(x["resolved"] for x in d["cell_annotations"] if x["role"] == "value"
                   and x["row"] == row)  # (value cells in this category column/row are not resolved)
