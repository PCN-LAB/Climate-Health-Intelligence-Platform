"""Curation tests must never touch the real ledger / override files: every test
gets tmp paths via the config module (the env-var-overridable paths)."""
import pytest
from fastapi.testclient import TestClient

from app import config
from app.data import build


@pytest.fixture(scope="session")
def real_db():
    mp = pytest.MonkeyPatch()
    missing = "/nonexistent-chip-test/none.csv"
    mp.setattr(config, "CROSSWALK_OVERRIDES", __import__("pathlib").Path(missing))
    mp.setattr(config, "CATEGORY_OVERRIDES", __import__("pathlib").Path(missing))
    build.rebuild_real()
    yield
    mp.undo()


@pytest.fixture()
def cur(tmp_path, monkeypatch, real_db):
    led = tmp_path / "ledger" / "resolution_ledger.jsonl"
    xw = tmp_path / "geo" / "district_crosswalk_overrides.csv"
    cat = tmp_path / "ontology" / "category_map_overrides.csv"
    monkeypatch.setattr(config, "CURATION_LEDGER", led)
    monkeypatch.setattr(config, "CROSSWALK_OVERRIDES", xw)
    monkeypatch.setattr(config, "CATEGORY_OVERRIDES", cat)
    for p in (led, xw, cat):
        assert str(p).startswith(str(tmp_path))
    from app.main import app
    client = TestClient(app)
    client.paths = (led, xw, cat)
    yield client
    if xw.exists() or cat.exists():  # leave the shared in-memory DB clean for the next test
        for p in (xw, cat):
            p.unlink(missing_ok=True)
        build.rebuild_real()
