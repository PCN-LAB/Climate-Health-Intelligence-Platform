"""SYNTHETIC-DATA VARIANT of build_graph_store.py -- same logic, pointed at
out_synthetic/ instead of out/.

Builds a persistent, on-disk Oxigraph store from the CHIP knowledge graph
N-Triples/Turtle exports, so the backend never has to bulk-load 864 MB of
triples into memory at process startup.

Run ONCE (or whenever the KG is rebuilt):

    cd /home/usaid/Desktop/CHIP_full
    .venv/bin/python pipeline/kg/build_graph_store.py

Output: pipeline/kg/out/oxigraph_store/  (a RocksDB-backed directory,
opened read-only by the backend via `pyoxigraph.Store.read_only(path)` —
see backend/app/data/graph_store.py).

Why persistent-on-disk instead of loading N-Triples at API startup:
loading the full 5.89M-triple ABox into an in-memory rdflib graph measured
at >900s and stalled an earlier agent (see pipeline/kg/KG-REPORT.md §5).
Oxigraph loads the same data in ~6s, but re-doing that on every `uvicorn`
restart is still 6s of dead time on every boot for a backend that
currently starts in ~1s. Building the store once and opening it read-only
is O(disk open) at API startup, not O(triples).
"""
from __future__ import annotations

import shutil
import time
from pathlib import Path

import pyoxigraph as ox

HERE = Path(__file__).resolve().parent
OUT_DIR = HERE / "out_synthetic"
NT_FILE = OUT_DIR / "chip-kg-full.nt"
TTL_FILE = OUT_DIR / "chip-tbox.ttl"
STORE_DIR = OUT_DIR / "oxigraph_store"


def main() -> None:
    if not NT_FILE.exists():
        raise SystemExit(f"missing {NT_FILE} — run pipeline/kg/build_kg_synthetic.py first")
    if not TTL_FILE.exists():
        raise SystemExit(f"missing {TTL_FILE} — run pipeline/kg/build_kg_synthetic.py first")

    if STORE_DIR.exists():
        print(f"removing existing store at {STORE_DIR}")
        shutil.rmtree(STORE_DIR)
    STORE_DIR.mkdir(parents=True, exist_ok=True)

    t0 = time.time()
    store = ox.Store(path=str(STORE_DIR))

    print(f"bulk-loading ABox: {NT_FILE} ({NT_FILE.stat().st_size / 1e6:.0f} MB)")
    t1 = time.time()
    store.bulk_load(path=str(NT_FILE), format=ox.RdfFormat.N_TRIPLES)
    print(f"  ABox loaded in {time.time() - t1:.1f}s")

    print(f"bulk-loading TBox: {TTL_FILE}")
    t2 = time.time()
    # TBox carries the skos:*Match -> DOID/ENVO mappings needed for
    # DOID-mediated queries — see KG-REPORT.md §5 / the task brief.
    store.bulk_load(path=str(TTL_FILE), format=ox.RdfFormat.TURTLE)
    print(f"  TBox loaded in {time.time() - t2:.1f}s")

    print("flushing + optimizing store...")
    t3 = time.time()
    store.flush()
    store.optimize()
    print(f"  flush+optimize in {time.time() - t3:.1f}s")

    n = store.query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")
    total = next(iter(n))["n"].value
    elapsed = time.time() - t0
    print(f"done in {elapsed:.1f}s total. store contains {total} triples at {STORE_DIR}")


if __name__ == "__main__":
    main()
