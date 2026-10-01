"""Conflict candidates in the NLP Inspector annotation aggregation."""
import duckdb

from app.modules.nlp.service import _annotations


def _con():
    con = duckdb.connect()
    con.execute("CREATE TABLE districts_dim (pcode VARCHAR, district_en VARCHAR)")
    con.execute("INSERT INTO districts_dim VALUES ('PK0605','Multan'),('PK0901','Multan')")
    con.execute("""CREATE TABLE district_mapped (
        source_file VARCHAR, table_idx INTEGER, district_raw VARCHAR, province VARCHAR,
        resolved_pcode VARCHAR, match_method VARCHAR, category_raw VARCHAR,
        category_prefix VARCHAR, canonical_category VARCHAR, category_id VARCHAR,
        value DOUBLE, value_status VARCHAR, value_type VARCHAR, epiweek_id VARCHAR,
        src_row INTEGER, src_col INTEGER, district_cell_row INTEGER, district_cell_col INTEGER,
        category_cell_row INTEGER, category_cell_col INTEGER)""")
    rows = []
    for i in range(8):
        pc = "PK0605" if i < 6 else "PK0901"
        # all rows share one value cell (2,1) and one district cell (2,0) -> district conflict only
        rows.append(("f", 0, "Multan", "Punjab", pc, "exact", "TB", None, "Tuberculosis", "C1",
                     5.0, "reported", "count", "2026-W20", 2, 1, 2, 0, 0, 1))
    con.executemany("INSERT INTO district_mapped VALUES (" + ",".join("?" * 20) + ")", rows)
    return con


def test_district_conflict_candidates():
    ann = _annotations(_con(), "f", 0)
    d = next(a for a in ann if a["role"] == "district")
    assert d["conflict"] and d["resolved_pcode"] is None and not d["resolved"]
    cands = {c["resolved_pcode"]: c for c in d["candidates"]}
    assert cands["PK0605"]["n_rows"] == 6 and cands["PK0901"]["n_rows"] == 2
    assert cands["PK0605"]["district_name"] == "Multan"
    assert d["candidates"][0]["n_rows"] == 6  # sorted by count desc
    assert set(d["candidates"][0]) == {"raw", "resolved_pcode", "district_name", "match_method", "n_rows"}


def test_non_conflicted_have_null_candidates():
    ann = _annotations(_con(), "f", 0)
    for a in ann:
        if a["role"] != "district":
            assert not a["conflict"] and a["candidates"] is None


def test_value_conflict_candidates():
    con = _con()
    con.execute("UPDATE district_mapped SET value = 9, value_status='zero' WHERE resolved_pcode='PK0901'")
    v = next(a for a in _annotations(con, "f", 0) if a["role"] == "value")
    assert v["conflict"] and v["value"] is None
    assert {(c["value"], c["value_status"], c["n_rows"]) for c in v["candidates"]} == {
        (5.0, "reported", 6), (9.0, "zero", 2)}
