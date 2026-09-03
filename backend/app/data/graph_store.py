"""Opens the persistent, on-disk Oxigraph store built by
`pipeline/kg/build_graph_store.py` and holds one shared read-only handle
for the whole process, mirroring app/data/build.py's role for DuckDB.

Why read-only-on-disk instead of loading N-Triples in memory at startup:
the full ABox is 6.14M triples / 864 MB. rdflib measured >900s to load it
(pipeline/kg/KG-REPORT.md §5) and Oxigraph's own in-memory bulk_load still
costs ~6-14s (measured directly, see the build script) -- acceptable once,
not on every `uvicorn` restart of a backend that otherwise boots in ~1s.
`pyoxigraph.Store.read_only(path)` opens the pre-built store in a few
milliseconds (measured: ~6ms) because it is already indexed on disk; nothing
is loaded into memory until a query touches it.

Degrades gracefully: if the store directory does not exist (build script
never run), `get_store()` raises ApiProblem(503, ...) with the exact build
command, and every other backend endpoint (map/timeseries/district/...)
keeps working -- this module is intentionally isolated from
app/data/build.py so a missing graph store can never break the rest of the
API.

**Demo mode.** A second, independent store is opened for `mode=synthetic`
from `pipeline/kg/out_synthetic/` (see config.KG_NT_FILE_SYNTHETIC /
KG_OUT_DIR_SYNTHETIC), sharing the SAME tbox file as the real store. Unlike
the real store, the synthetic side ships only an N-Triples export (no
pre-built persistent Oxigraph store) per the synthetic-data-worker
contract, so it's bulk-loaded into an in-memory `ox.Store()` once at
startup if present (a one-time cost, same order of magnitude as
`pipeline/kg/build_graph_store.py`'s own bulk load — acceptable once, not
worth blocking real mode over). If it's absent (the worker may still be
generating it) this logs a warning and leaves mode='synthetic' unavailable;
`get_store(mode='synthetic')` then raises a clear ApiProblem(400, ...)
rather than crashing or silently falling back to the real store. If a
future worker instead ships a pre-built persistent store at
`pipeline/kg/out_synthetic/oxigraph_store/` (mirroring the real layout),
that's opened read-only instead, same as the real side.

Everything below that previously referenced "the" store now defaults to
whichever mode is current via a context-local set by `set_mode()` (called
once per request by app/modules/graph/service.py's public entry points) --
existing call sites of `query()`/`get_store()` with no explicit mode
argument are unaffected and automatically operate on the right store.
"""
from __future__ import annotations

import contextvars
import logging
import threading
import time

import pyoxigraph as ox

from app import config
from app.problems import ApiProblem

logger = logging.getLogger("chip.data.graph_store")

VALID_MODES = ("real", "synthetic")

STORE_DIR = config.KG_OUT_DIR / "oxigraph_store"
STORE_DIR_SYNTHETIC = config.KG_OUT_DIR_SYNTHETIC / "oxigraph_store"
NT_FILE_SYNTHETIC = config.KG_NT_FILE_SYNTHETIC
TBOX_FILE = config.KG_TBOX_FILE
BUILD_CMD = ".venv/bin/python pipeline/kg/build_graph_store.py"

# Which mode graph_store.query()/get_store() operate on when called without
# an explicit `mode=` argument -- set once per request by
# app/modules/graph/service.py's public entry points via set_mode(), so the
# ~30 internal call sites in that module didn't need `mode` threaded through
# every function signature individually.
_CURRENT_MODE: contextvars.ContextVar[str] = contextvars.ContextVar("chip_graph_mode", default="real")

PREFIXES = {
    "chip": "https://chip.pcn.nu.edu.pk/ns/",
    "rdf": "http://www.w3.org/1999/02/22-rdf-syntax-ns#",
    "rdfs": "http://www.w3.org/2000/01/rdf-schema#",
    "owl": "http://www.w3.org/2002/07/owl#",
    "xsd": "http://www.w3.org/2001/XMLSchema#",
    "skos": "http://www.w3.org/2004/02/skos/core#",
    "sosa": "http://www.w3.org/ns/sosa/",
    "ssn": "http://www.w3.org/ns/ssn/",
    "time": "http://www.w3.org/2006/time#",
    "geo": "http://www.w3.org/2003/01/geo/wgs84_pos#",
    "doid": "http://purl.obolibrary.org/obo/DOID_",
    "envo": "http://purl.obolibrary.org/obo/ENVO_",
    "dc": "http://purl.org/dc/terms/",
}
CHIP = PREFIXES["chip"]

# Keyed by mode ("real" / "synthetic").
_STORES: dict[str, ox.Store] = {}
_STORE_ATTEMPTED: dict[str, bool] = {"real": False, "synthetic": False}
_LOCK = threading.Lock()
_STATS: dict[str, dict] = {}


def try_open() -> None:
    """Called once at app startup for mode='real'. Never raises -- logs and
    leaves the store unopened so the rest of the API is unaffected."""
    global _STORE_ATTEMPTED
    with _LOCK:
        _STORE_ATTEMPTED["real"] = True
        if not STORE_DIR.exists():
            logger.warning(
                "graph store not found at %s -- KG endpoints will return 503 until "
                "`%s` is run", STORE_DIR, BUILD_CMD,
            )
            return
        t0 = time.time()
        try:
            store = ox.Store.read_only(str(STORE_DIR))
            # cheap sanity probe, also warms the first-open page cache
            n = next(iter(store.query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")))["n"]
            elapsed = time.time() - t0
            _STORES["real"] = store
            _STATS["real"] = {"open_seconds": round(elapsed, 4), "triples": int(n.value)}
            logger.info("graph store opened read-only in %.4fs, %s triples", elapsed, n.value)
        except Exception:
            logger.exception("failed to open graph store at %s", STORE_DIR)


def try_open_synthetic() -> None:
    """Called once at app startup for mode='synthetic'. Never raises.

    Prefers a pre-built persistent store at STORE_DIR_SYNTHETIC (mirroring
    the real layout) if one exists; otherwise bulk-loads the synthetic
    N-Triples export + the shared tbox into a fresh in-memory store, since
    the synthetic-data-worker contract only promises the raw .nt file, not
    a pre-built on-disk store. If neither is present yet (worker still
    running), logs a warning and leaves mode='synthetic' unavailable --
    get_store(mode='synthetic') then raises a clear ApiProblem(400, ...)."""
    global _STORE_ATTEMPTED
    with _LOCK:
        _STORE_ATTEMPTED["synthetic"] = True

        if STORE_DIR_SYNTHETIC.exists():
            t0 = time.time()
            try:
                store = ox.Store.read_only(str(STORE_DIR_SYNTHETIC))
                n = next(iter(store.query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")))["n"]
                elapsed = time.time() - t0
                _STORES["synthetic"] = store
                _STATS["synthetic"] = {"open_seconds": round(elapsed, 4), "triples": int(n.value)}
                logger.info("synthetic graph store opened read-only in %.4fs, %s triples", elapsed, n.value)
            except Exception:
                logger.exception("failed to open pre-built synthetic graph store at %s", STORE_DIR_SYNTHETIC)
            return

        if not NT_FILE_SYNTHETIC.exists():
            logger.warning(
                "synthetic KG N-Triples export not found at %s -- KG endpoints will "
                "4xx for mode=synthetic until the synthetic data pipeline worker "
                "finishes. This is not an error.", NT_FILE_SYNTHETIC,
            )
            return
        if not TBOX_FILE.exists():
            logger.warning(
                "cannot build synthetic graph store: shared tbox file missing at %s",
                TBOX_FILE,
            )
            return

        t0 = time.time()
        try:
            store = ox.Store()  # in-memory: no pre-built persistent store shipped for synthetic
            store.bulk_load(path=str(NT_FILE_SYNTHETIC), format=ox.RdfFormat.N_TRIPLES)
            store.bulk_load(path=str(TBOX_FILE), format=ox.RdfFormat.TURTLE)
            n = next(iter(store.query("SELECT (COUNT(*) AS ?n) WHERE { ?s ?p ?o }")))["n"]
            elapsed = time.time() - t0
            _STORES["synthetic"] = store
            _STATS["synthetic"] = {"open_seconds": round(elapsed, 4), "triples": int(n.value), "built_in_memory": True}
            logger.info(
                "synthetic graph store bulk-loaded in-memory in %.2fs, %s triples (from %s)",
                elapsed, n.value, NT_FILE_SYNTHETIC,
            )
        except Exception:
            logger.exception("failed to build synthetic graph store from %s", NT_FILE_SYNTHETIC)


def set_mode(mode: str) -> str:
    """Sets which store subsequent no-argument query()/get_store() calls on
    this request (this context) operate on. Call once, at the top of every
    public function in app/modules/graph/service.py that takes a `mode`
    query param. Raises ApiProblem(400, ...) for an invalid mode string."""
    if mode not in VALID_MODES:
        raise ApiProblem(400, "Invalid mode", f"mode must be one of {VALID_MODES}, got {mode!r}")
    _CURRENT_MODE.set(mode)
    return mode


def get_mode() -> str:
    return _CURRENT_MODE.get()


def get_store(mode: str | None = None) -> ox.Store:
    if mode is None:
        mode = _CURRENT_MODE.get()
    if mode not in VALID_MODES:
        raise ApiProblem(400, "Invalid mode", f"mode must be one of {VALID_MODES}, got {mode!r}")

    if mode not in _STORES and not _STORE_ATTEMPTED[mode]:
        # defensive: try_open()/try_open_synthetic() should always run at
        # startup, but don't leave the API permanently broken if they
        # somehow didn't.
        (try_open if mode == "real" else try_open_synthetic)()

    if mode not in _STORES:
        if mode == "synthetic":
            raise ApiProblem(
                400,
                "Synthetic knowledge graph not available",
                f"Expected {NT_FILE_SYNTHETIC} (or a pre-built store at {STORE_DIR_SYNTHETIC}); "
                "neither exists yet. Use mode=real, or retry once the synthetic KG pipeline "
                "worker finishes.",
            )
        raise ApiProblem(
            503,
            "Knowledge graph store not available",
            f"Expected a pre-built Oxigraph store at {STORE_DIR}. Build it once with: {BUILD_CMD}",
        )
    return _STORES[mode]


def get_store_stats(mode: str | None = None) -> dict:
    if mode is None:
        mode = _CURRENT_MODE.get()
    return _STATS.get(mode, {})


def is_ready(mode: str | None = None) -> bool:
    if mode is None:
        mode = _CURRENT_MODE.get()
    return mode in _STORES


def query(sparql: str, mode: str | None = None, **kw):
    """Runs a SPARQL query against the store for `mode` (defaulting to
    whatever set_mode() last set for this request) with CHIP's prefixes
    pre-registered, so call sites can write bare `chip:Foo` etc."""
    store = get_store(mode)
    return store.query(sparql, prefixes=PREFIXES, **kw)


def local_name(iri_value: str) -> str:
    """`https://chip.pcn.nu.edu.pk/ns/Location/PK101` -> `Location/PK101`;
    falls back to the last path segment for any other namespace."""
    for prefix in (CHIP,):
        if iri_value.startswith(prefix):
            return iri_value[len(prefix):]
    if "#" in iri_value:
        return iri_value.rsplit("#", 1)[-1]
    return iri_value.rsplit("/", 1)[-1]
