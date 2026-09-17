"""Knowledge-graph service: builds a small, cached "concept" projection of
the 6.14M-triple Oxigraph store (per-district/per-category/per-climate-
variable/per-system nodes, ~260 of them) and answers the five /api/graph*
endpoints against it, dropping into live SPARQL against the store only for
per-cell drill-down (a specific district+category+epi-week observation)
and single-node detail lookups.

Why a concept projection instead of querying the raw store per request:
the store holds ~760k typed individuals (330k RankCensoredObservation,
233k ClimateObs, 156k DiseaseObs, ...) -- a knowledge-graph *screen* needs
"Dengue", "Precipitation", "Peshawar", "PITB_DSS" as nodes, not one node
per weekly observation. The concept graph is the honest, small thing to
draw; individual observations are surfaced on demand (see
`attach_cell_detail` and `get_node_detail`) so the tri/four-state
epistemic detail (reported/zero/not_reported/rank_censored) is still
reachable, just not force-flattened into every response.

Built lazily on first request (not at app startup, to keep backend boot
fast) and cached in memory forever after -- the store is static, built
once by pipeline/kg/build_graph_store.py. Measured cold build ~5s (five
SPARQL aggregate queries over the full store); cached lookups after that
are in-memory dict/BFS operations, sub-millisecond to a few ms.
"""
from __future__ import annotations

import json
import logging
import re
import threading
import time

import pyoxigraph as ox

from app import config
from app.data import graph_store
from app.problems import ApiProblem

logger = logging.getLogger("chip.modules.graph")

CHIP = graph_store.CHIP
MAX_NODES = 300
FANOUT_CAP = 40

# ---------------------------------------------------------------------------
# Small static lookups (real, verified DOID/ENVO labels -- see
# docs/CHIP-ONTOLOGY-v2.md §5 and §1 for the OLS4 verification these came
# from). Used only to make external-concept node labels human-readable;
# falls back to the bare "DOID:<n>" / "ENVO:<n>" id when a term isn't in
# this small hand-curated set.
# ---------------------------------------------------------------------------
DOID_LABELS = {
    "12365": "malaria", "12205": "dengue disease", "13258": "typhoid fever",
    "8622": "measles", "11405": "diphtheria", "1116": "pertussis", "10264": "mumps",
    "12287": "Crimean-Congo hemorrhagic fever", "0050012": "chikungunya",
    "9111": "cutaneous leishmaniasis", "9065": "leishmaniasis", "11077": "brucellosis",
    "11260": "rabies", "3292": "mpox", "1498": "cholera", "13250": "diarrhea",
    "8469": "influenza", "4953": "poliomyelitis", "9471": "meningitis",
    "0050242": "primary amebic meningoencephalitis", "552": "pneumonia",
    "13521": "tetanus neonatorum", "11338": "tetanus", "7427": "anthrax disease",
    "399": "tuberculosis", "0050192": "Nipah virus encephalitis", "0060478": "Zika fever",
    "0080600": "COVID-19", "12549": "hepatitis A", "2043": "hepatitis B",
    "1883": "hepatitis C", "2047": "hepatitis D", "4411": "hepatitis E",
}
ENVO_LABELS = {
    "01000710": "flood", "1000745": "drought", "03501370": "stagnant water",
    "01000871": "puddle of water", "01001363": "volume of hydrological precipitation",
    "09200001": "temperature of air",
}

RELATION_LABELS = {
    "hasFeatureOfInterest": "located at", "observedProperty": "observes property",
    "phenomenonTime": "during epi-week", "hasResult": "result value",
    "madeBySensor": "reported by system", "usedProcedure": "used procedure",
    "resultTime": "publication time", "precedes": "precedes (epi-week spine)",
    "gapLocation": "gap location", "gapEpiWeek": "gap epi-week",
    "gapCategory": "gap category", "gapReason": "gap reason",
    "gapSourceSystem": "gap source system", "upperBound": "censoring upper bound",
    "censoringRank": "censoring rank (top-N)", "sourceFile": "source file",
    "sourceRow": "source row (audit trail)", "tableNo": "source table number",
    "vectorMeasure": "vector measure", "prefLabel": "preferred label",
    "altLabel": "alternate label", "label": "label", "reportedBy": "reported by system",
    "reportedAs": "reported as (surface form)", "adminLevel": "admin level",
    "province": "province", "boundaryVintage": "boundary vintage",
    "areaSqkm": "area (sq km)", "confirmationStatus": "confirmation status",
    "exactMatch": "SKOS exact match", "closeMatch": "SKOS close match",
    "broadMatch": "SKOS broad match", "narrowMatch": "SKOS narrow match",
    "relatedMatch": "SKOS related match", "comment": "comment",
    "hasBeginning": "epi-week begins", "hasEnd": "epi-week ends",
    "inXSDDate": "date", "lat": "latitude", "long": "longitude",
    "subClassOf": "subclass of", "range": "range", "domain": "domain",
}

ENTITY_CLASS_IDS = [
    ("Location", "Location"), ("EpiWeek", "Epi-week"),
    ("DiseaseCategory", "Disease category"), ("SyndromicCategory", "Syndromic category"),
    ("ExposureCategory", "Exposure category"), ("ClimateVariable", "Climate variable"),
    ("SurveillanceSystem", "Surveillance system"), ("DiseaseObs", "Disease observation"),
    ("ClimateObs", "Climate observation"),
    ("VectorObs", "Vector (entomological) observation"),
    ("ReportingGap", "Reporting gap (NR)"),
    ("RankCensoredObservation", "Rank-censored observation"),
]


def _local(iri_value: str) -> str:
    return graph_store.local_name(iri_value)


def _slug(label: str) -> str:
    """Matches backend/app/data/build.py's `_slug_expr` so a category id
    here (e.g. 'dengue') is the same string /api/map, /api/top etc. use."""
    s = re.sub(r"[^a-z0-9]+", "-", label.lower())
    s = re.sub(r"-+", "-", s).strip("-")
    return s


def _pretty_relation(local: str) -> str:
    return RELATION_LABELS.get(local, local)


def _lit(value) -> str:
    return value.value if hasattr(value, "value") else value


# ---------------------------------------------------------------------------
# edge_class classification -- shared by every endpoint so the renderer has
# one legend. See docs/KG-VIZ-SPEC.md §2: semantic | structural | temporal |
# causal | reporting.
# ---------------------------------------------------------------------------
_REPORTING_EDGE_TYPES = {"REPORTS", "MEASURES", "REPORTS_FOR"}
_SEMANTIC_EDGE_TYPES = {
    "MONITORS", "EXACTMATCH", "CLOSEMATCH", "BROADMATCH", "NARROWMATCH", "RELATEDMATCH",
    "SUBCLASS_OF", "INSTANCE_OF", "CONFIRMATION_STATUS", "SUBPROPERTY_OF",
}
_TEMPORAL_EDGE_TYPES = {"PRECEDES"}
_CAUSAL_EDGE_TYPES = {"INCREASES", "ENABLES", "CORRELATES_WITH"}


def _edge_class(etype: str) -> str:
    if etype in _REPORTING_EDGE_TYPES:
        return "reporting"
    if etype in _SEMANTIC_EDGE_TYPES:
        return "semantic"
    if etype in _TEMPORAL_EDGE_TYPES:
        return "temporal"
    if etype in _CAUSAL_EDGE_TYPES:
        return "causal"
    return "structural"  # SOSA links (hasFeatureOfInterest/observedProperty/...), domain/range, gap*, OBSERVED_IN


# ---------------------------------------------------------------------------
# /api/graph/meta
# ---------------------------------------------------------------------------

# Keyed by mode ("real"/"synthetic") -- each mode's store is a separate
# static artifact (see app/data/graph_store.py), so each gets its own cache
# entry built from its own store.
_META_CACHE: dict[str, dict] = {}
_META_LOCK = threading.Lock()


def get_meta(mode: str = "real") -> dict:
    # The store is a static, pre-built artifact (see pipeline/kg/build_graph_store.py)
    # -- these are two full-store aggregate scans (~1.5s combined, measured),
    # safe to compute once and cache for the process lifetime rather than
    # repaying that cost on every dashboard page load.
    graph_store.set_mode(mode)
    if mode in _META_CACHE:
        return _META_CACHE[mode]
    with _META_LOCK:
        if mode not in _META_CACHE:
            _META_CACHE[mode] = _compute_meta()
        return _META_CACHE[mode]


def _compute_meta() -> dict:
    t0 = time.time()
    rows = list(graph_store.query("SELECT ?type (COUNT(*) AS ?n) WHERE { ?s a ?type } GROUP BY ?type"))
    counts = {_local(_lit(r["type"])): int(_lit(r["n"])) for r in rows}
    entity_types = [{"id": cid, "label": label, "count": counts.get(cid, 0)} for cid, label in ENTITY_CLASS_IDS]
    total_entities = sum(e["count"] for e in entity_types)

    pred_rows = list(graph_store.query("SELECT ?p (COUNT(*) AS ?n) WHERE { ?s ?p ?o } GROUP BY ?p ORDER BY DESC(?n)"))
    relation_types = []
    for r in pred_rows:
        p = _lit(r["p"])
        local = p.rsplit("#", 1)[-1] if "#" in p else p.rsplit("/", 1)[-1]
        if local == "type":
            continue  # rdf:type is entity typing, already covered by entity_types
        relation_types.append({"id": local, "label": _pretty_relation(local), "count": int(_lit(r["n"]))})
    total_relations = sum(r["count"] for r in relation_types)

    return {
        "entity_types": entity_types,
        "relation_types": relation_types,
        "total_entities": total_entities,
        "total_relations": total_relations,
        "store": graph_store.get_store_stats(),
        "meta_query_seconds": round(time.time() - t0, 4),
    }


# ---------------------------------------------------------------------------
# Concept catalog: built once, cached forever (the store is static).
# ---------------------------------------------------------------------------

# Keyed by mode -- see _META_CACHE above.
_CATALOG: dict[str, dict] = {}
_CATALOG_LOCK = threading.Lock()
_CATALOG_BUILD_SECONDS: dict[str, float] = {}


def _new_node(node_id, label, ntype, attrs=None, subtype=None, count=None):
    return {"id": node_id, "label": label, "type": ntype, "subtype": subtype,
            "count": count, "attrs": attrs or {}}


def _new_edge(source, target, etype, label, evidence, epistemic_status, weight=None, attrs=None,
              edge_class=None):
    return {
        "source": source, "target": target, "type": etype,
        "edge_class": edge_class or _edge_class(etype),
        "label": label, "weight": weight, "evidence": evidence,
        "epistemic_status": epistemic_status, "attrs": attrs or {},
    }


# ---------------------------------------------------------------------------
# Pathway CORRELATES_WITH weights: read from a precomputed artifact (real
# censoring-aware MLE + cluster bootstrap, see
# pipeline/analysis/compute_pathway_edge_weights.py), not literals. Plain
# JSON read -- no numpy/scipy/pandas import in the request path, same
# "build once offline, backend just reads it" shape as the Oxigraph store
# and every gold parquet file this module already depends on.
# ---------------------------------------------------------------------------

_PATHWAY_WEIGHTS_CACHE: dict | None = None


def _load_pathway_edge_weights() -> dict:
    """Returns {} (never raises) if the artifact hasn't been generated yet --
    callers must degrade by omitting the edge, never by falling back to a
    stale hand-typed literal."""
    global _PATHWAY_WEIGHTS_CACHE
    if _PATHWAY_WEIGHTS_CACHE is not None:
        return _PATHWAY_WEIGHTS_CACHE
    path = config.PATHWAY_EDGE_WEIGHTS
    if not path.exists():
        logger.warning(
            "pathway edge weights artifact not found at %s -- run "
            "pipeline/analysis/compute_pathway_edge_weights.py; the pathway's "
            "CORRELATES_WITH edges will be omitted rather than shown stale", path,
        )
        _PATHWAY_WEIGHTS_CACHE = {}
        return _PATHWAY_WEIGHTS_CACHE
    _PATHWAY_WEIGHTS_CACHE = json.loads(path.read_text())
    return _PATHWAY_WEIGHTS_CACHE


def _correlates_with_edge(source_id: str, target_id: str, stats: dict) -> dict:
    """Builds one CORRELATES_WITH edge from a real computed statistic (one
    entry of pathway_edge_weights.json's "edges" dict) instead of a literal
    Spearman rho hand-typed in this file. The evidence string is assembled
    from the numbers themselves, so it cannot go stale the way the old
    hand-written prose did (service.py kept claiming rho=+0.208 after
    docs/FINDING-censored-correlation-recompute.md had already shown that
    figure was an artifact of dropping rank-censored weeks)."""
    beta1 = stats["beta1_standardized"]
    lo, hi = stats["ci95"]
    significant = stats["significant_at_0.05"]
    p_display = stats["p_bootstrap"] or f"= {stats['p_bootstrap_value']:.3g}"
    label = (
        f"{stats['predictor']}, {stats['lag_weeks']}-week lag "
        f"(censoring-aware standardized β={beta1:+.3f}, bootstrap p {p_display})"
    )
    sig_clause = (
        f"statistically distinguishable from zero (95% CI [{lo:+.3f}, {hi:+.3f}] excludes 0)"
        if significant else
        f"NOT statistically distinguishable from zero (95% CI [{lo:+.3f}, {hi:+.3f}] includes 0) -- "
        "shown for transparency, not as evidence of a real effect"
    )
    evidence = (
        f"hypothesized: statistical association, {stats['method']} "
        f"({stats['n_exact']} exact + {stats['n_censored']} rank-censored district-weeks across "
        f"{stats['n_districts']} districts). {sig_clause}. Supersedes an earlier naive Spearman "
        f"rho={stats['old_hardcoded_rho']:+.3f} that was computed by dropping rank-censored weeks "
        "instead of bounding them -- see docs/FINDING-censored-correlation-recompute.md and "
        f"docs/CAUSAL-CHAIN-TECHNIQUE.md §5. Computed by {stats['script']} "
        f"({stats['params']['n_boot']} cluster-bootstrap resamples, seed={stats['params']['seed']})."
    )
    return _new_edge(
        source_id, target_id, "CORRELATES_WITH", label, evidence, "hypothesized",
        weight=beta1,
        attrs={
            "lag_weeks": stats["lag_weeks"], "beta1_standardized": beta1, "ci95": [lo, hi],
            "significant_at_0.05": significant,
            "p_bootstrap": stats["p_bootstrap"] or stats["p_bootstrap_value"],
            "n_exact": stats["n_exact"], "n_censored": stats["n_censored"],
            "n_districts": stats["n_districts"], "method": stats["method"],
            "source_script": stats["script"], "old_hardcoded_rho": stats["old_hardcoded_rho"],
        },
    )


def _build_catalog() -> dict:
    t0 = time.time()
    nodes: dict[str, dict] = {}
    edges: list[dict] = []
    adj: dict[str, list[int]] = {}

    def add_node(n):
        nodes[n["id"]] = n
        adj.setdefault(n["id"], [])

    def add_edge(e):
        idx = len(edges)
        edges.append(e)
        adj.setdefault(e["source"], []).append(idx)
        adj.setdefault(e["target"], []).append(idx)

    # -- Locations (district + province grain) ----------------------------
    for r in graph_store.query(
        "SELECT ?loc ?label ?admin (SAMPLE(?prov) AS ?province) (SAMPLE(?lat) AS ?lat) (SAMPLE(?lon) AS ?lon) WHERE {"
        " ?loc a chip:Location ; skos:prefLabel ?label ; chip:adminLevel ?admin ."
        " OPTIONAL { ?loc chip:province ?prov } OPTIONAL { ?loc geo:lat ?lat ; geo:long ?lon }"
        "} GROUP BY ?loc ?label ?admin"
    ):
        iri_val = _lit(r["loc"])
        pcode = _local(iri_val).split("/", 1)[-1]
        node_id = f"loc:{pcode}"
        add_node(_new_node(node_id, _lit(r["label"]), "Location", attrs={
            "pcode": pcode, "admin_level": _lit(r["admin"]),
            "province": _lit(r["province"]) if r["province"] else None,
            "lat": float(_lit(r["lat"])) if r["lat"] else None,
            "lon": float(_lit(r["lon"])) if r["lon"] else None,
            "iri": iri_val,
        }))

    # -- Categories (Disease/Syndromic/Exposure) ---------------------------
    for r in graph_store.query(
        "SELECT ?c ?label ?kind WHERE { ?c a ?kind ; rdfs:label ?label ."
        " FILTER(?kind IN (chip:DiseaseCategory, chip:SyndromicCategory, chip:ExposureCategory)) }"
    ):
        iri_val = _lit(r["c"])
        local = _local(iri_val)
        node_id = f"cat:{_slug(_lit(r['label']))}"
        kind_local = _local(_lit(r["kind"]))
        add_node(_new_node(node_id, _lit(r["label"]), "SurveillanceCategory",
                            subtype=kind_local.replace("Category", ""),
                            attrs={"kind": kind_local, "local_name": local, "iri": iri_val}))

    # -- The class hierarchy behind the categories just added: chip:Class
    # nodes (SurveillanceCategory + its 3 subclasses) with real
    # rdfs:subClassOf edges, and an INSTANCE_OF edge from every category
    # individual up to its class -- this is what turns "cat:dengue" from a
    # dead-end node into something that visibly belongs to a typed
    # hierarchy (docs/KG-VIZ-SPEC.md §1's "no hierarchy" complaint). -------
    _CATEGORY_CLASSES = ["SurveillanceCategory", "DiseaseCategory", "SyndromicCategory", "ExposureCategory"]
    _class_counts = {c: 0 for c in _CATEGORY_CLASSES}
    for n in nodes.values():
        if n["type"] == "SurveillanceCategory":
            _class_counts[f"{n['subtype']}Category"] = _class_counts.get(f"{n['subtype']}Category", 0) + 1
    _class_counts["SurveillanceCategory"] = sum(v for k, v in _class_counts.items() if k != "SurveillanceCategory")
    _class_labels = {
        "SurveillanceCategory": "Surveillance category", "DiseaseCategory": "Disease category",
        "SyndromicCategory": "Syndromic category", "ExposureCategory": "Exposure category",
    }
    for c in _CATEGORY_CLASSES:
        add_node(_new_node(f"class:{c}", _class_labels[c], "Class", subtype="chip", count=_class_counts[c],
                            attrs={"local_name": c, "iri": f"{CHIP}{c}"}))
    for c in ("DiseaseCategory", "SyndromicCategory", "ExposureCategory"):
        add_edge(_new_edge(f"class:{c}", "class:SurveillanceCategory", "SUBCLASS_OF", "subclass of",
                            "TBox: rdfs:subClassOf (ontology-asserted)", "asserted"))
    for n in list(nodes.values()):
        if n["type"] == "SurveillanceCategory":
            cls_id = f"class:{n['attrs']['kind']}"
            add_edge(_new_edge(n["id"], cls_id, "INSTANCE_OF", "instance of", "TBox: rdf:type (ontology-asserted)", "asserted"))

    # -- chip:confirmationStatus -- category -> ConfirmationStatus individual
    # (chip:suspected/probable/confirmed), a small controlled vocabulary. --
    for r in graph_store.query("SELECT ?cat ?status WHERE { ?cat chip:confirmationStatus ?status }"):
        cat_local = _local(_lit(r["cat"]))
        cat_id = None
        for nid, n in nodes.items():
            if n["type"] == "SurveillanceCategory" and n["attrs"].get("local_name") == cat_local:
                cat_id = nid
                break
        if cat_id is None:
            continue
        status_local = _local(_lit(r["status"]))
        status_id = f"status:{status_local}"
        if status_id not in nodes:
            add_node(_new_node(status_id, status_local, "ConfirmationStatus",
                                attrs={"local_name": status_local, "iri": _lit(r["status"])}))
        add_edge(_new_edge(cat_id, status_id, "CONFIRMATION_STATUS", "confirmation status",
                            "chip:confirmationStatus (ontology-asserted)", "asserted"))

    # -- Climate variables ---------------------------------------------------
    for r in graph_store.query("SELECT ?c ?label WHERE { ?c a chip:ClimateVariable ; rdfs:label ?label }"):
        iri_val = _lit(r["c"])
        local = _local(iri_val)
        node_id = f"climate:{local}"
        add_node(_new_node(node_id, _lit(r["label"]), "ClimateVariable", attrs={"local_name": local, "iri": iri_val}))

    # -- Surveillance systems (organisations) -------------------------------
    for r in graph_store.query("SELECT ?s ?label WHERE { ?s a chip:SurveillanceSystem ; rdfs:label ?label }"):
        iri_val = _lit(r["s"])
        local = _local(iri_val)
        node_id = f"system:{local}"
        add_node(_new_node(node_id, _lit(r["label"]), "SurveillanceSystem", attrs={"local_name": local, "iri": iri_val}))

    # -- Environmental hazard classes (TBox concepts; ABox may have zero
    # individuals -- StandingWaterEvent does, see docstring below) ---------
    for r in graph_store.query(
        "SELECT ?c ?label WHERE { ?c a owl:Class ; rdfs:subClassOf* chip:HazardEvent ; rdfs:label ?label }"
    ):
        iri_val = _lit(r["c"])
        local = _local(iri_val)
        node_id = f"hazard:{local}"
        if node_id in nodes:
            continue
        n_individuals = int(_lit(next(iter(
            graph_store.query(f"SELECT (COUNT(*) AS ?n) WHERE {{ ?s a <{iri_val}> }}")
        ))["n"]))
        add_node(_new_node(node_id, _lit(r["label"]), "HazardEvent",
                            subtype=local.replace("Event", ""), count=n_individuals,
                            attrs={"local_name": local, "iri": iri_val, "n_individuals": n_individuals}))

    # -- Vector-surveillance concept: synthetic node grounded in the real
    # chip:VectorObs class (PITB-DSS entomological container surveillance,
    # the OBSERVED middle of the rainfall -> standing water -> Aedes
    # breeding -> dengue chain). Not a chip: IRI itself -- there is no
    # single TBox class for "a container survey", vectorMeasure is a
    # free-text literal per obs -- so this node has attrs.iri = None and
    # /api/graph/node/vector:AedesContainerSurveillance returns a computed
    # summary rather than a live SPARQL DESCRIBE. ------------------------
    vec_count = int(_lit(next(iter(graph_store.query("SELECT (COUNT(*) AS ?n) WHERE { ?o a chip:VectorObs }")))["n"]))
    vec_loc_rows = list(graph_store.query(
        "SELECT DISTINCT ?loc WHERE { ?o a chip:VectorObs ; sosa:hasFeatureOfInterest ?loc }"
    ))
    vec_locs = [_local(_lit(r["loc"])).split("/", 1)[-1] for r in vec_loc_rows]
    add_node(_new_node("vector:AedesContainerSurveillance", "Aedes container surveillance (PITB-DSS)",
                        "VectorMeasure", count=vec_count, attrs={
        "grounded_in_class": "chip:VectorObs", "n_observations": vec_count,
        "districts_covered": len(vec_locs), "iri": None,
    }))
    for pcode in vec_locs:
        loc_id = f"loc:{pcode}"
        if loc_id in nodes:
            add_edge(_new_edge(
                "vector:AedesContainerSurveillance", loc_id, "OBSERVED_IN",
                "entomological survey conducted in", "observed", "observed",
                attrs={"note": "district has >=1 PITB-DSS container-index reading"},
            ))

    # -- loc <-> category REPORTS edges (from real DiseaseObs) --------------
    for r in graph_store.query(
        "SELECT ?loc ?cat (COUNT(*) AS ?n) WHERE {"
        " ?o a chip:DiseaseObs ; sosa:hasFeatureOfInterest ?loc ; sosa:observedProperty ?cat"
        "} GROUP BY ?loc ?cat"
    ):
        pcode = _local(_lit(r["loc"])).split("/", 1)[-1]
        loc_id = f"loc:{pcode}"
        cat_local = _local(_lit(r["cat"]))
        cat_id = None
        for nid, n in nodes.items():
            if n["type"] == "SurveillanceCategory" and n["attrs"].get("local_name") == cat_local:
                cat_id = nid
                break
        if loc_id not in nodes or cat_id is None:
            continue
        add_edge(_new_edge(loc_id, cat_id, "REPORTS", "reports", "observed", "observed",
                            weight=int(_lit(r["n"])), attrs={"n_observations": int(_lit(r["n"]))}))

    # -- loc <-> climate variable MEASURES edges -----------------------------
    for r in graph_store.query(
        "SELECT ?loc ?var (COUNT(*) AS ?n) WHERE {"
        " ?o a chip:ClimateObs ; sosa:hasFeatureOfInterest ?loc ; sosa:observedProperty ?var"
        "} GROUP BY ?loc ?var"
    ):
        pcode = _local(_lit(r["loc"])).split("/", 1)[-1]
        loc_id = f"loc:{pcode}"
        var_id = f"climate:{_local(_lit(r['var']))}"
        if loc_id not in nodes or var_id not in nodes:
            continue
        add_edge(_new_edge(loc_id, var_id, "MEASURES", "measures", "observed", "observed",
                            weight=int(_lit(r["n"])), attrs={"n_observations": int(_lit(r["n"]))}))

    # -- system <-> location (who reports where) -----------------------------
    for r in graph_store.query(
        "SELECT DISTINCT ?sys ?loc WHERE { ?o sosa:madeBySensor ?sys ; sosa:hasFeatureOfInterest ?loc }"
    ):
        sys_id = f"system:{_local(_lit(r['sys']))}"
        pcode = _local(_lit(r["loc"])).split("/", 1)[-1]
        loc_id = f"loc:{pcode}"
        if sys_id not in nodes or loc_id not in nodes:
            continue
        add_edge(_new_edge(sys_id, loc_id, "REPORTS_FOR", "reports for", "observed", "observed"))

    # -- category <-> system (TBox-asserted coverage, chip:reportedBy) ------
    for r in graph_store.query("SELECT ?cat ?sys WHERE { ?cat chip:reportedBy ?sys }"):
        cat_local = _local(_lit(r["cat"]))
        cat_id = None
        for nid, n in nodes.items():
            if n["type"] == "SurveillanceCategory" and n["attrs"].get("local_name") == cat_local:
                cat_id = nid
                break
        sys_id = f"system:{_local(_lit(r['sys']))}"
        if cat_id is None or sys_id not in nodes:
            continue
        add_edge(_new_edge(sys_id, cat_id, "MONITORS", "monitors (ontology-asserted)", "asserted", "asserted"))

    # -- SKOS mappings: category/climate -> DOID/ENVO external concepts -----
    skos_preds = {
        "exactMatch": "SKOS exact match", "closeMatch": "SKOS close match",
        "broadMatch": "SKOS broad match", "narrowMatch": "SKOS narrow match",
        "relatedMatch": "SKOS related match",
    }
    for r in graph_store.query(
        "SELECT ?s ?pred ?ext WHERE { ?s ?pred ?ext ."
        " FILTER(?pred IN (skos:exactMatch, skos:closeMatch, skos:broadMatch, skos:narrowMatch, skos:relatedMatch)) }"
    ):
        s_iri = _lit(r["s"])
        s_local = _local(s_iri)
        src_id = None
        for nid, n in nodes.items():
            if n["attrs"].get("local_name") == s_local and n["type"] in ("SurveillanceCategory", "ClimateVariable", "HazardEvent"):
                src_id = nid
                break
        if src_id is None:
            continue
        ext_iri = _lit(r["ext"])
        pred_local = _local(_lit(r["pred"]))
        if "DOID_" in ext_iri:
            num = ext_iri.rsplit("DOID_", 1)[-1]
            ext_id = f"doid:{num}"
            ext_label = DOID_LABELS.get(num, f"DOID:{num}")
        elif "ENVO_" in ext_iri:
            num = ext_iri.rsplit("ENVO_", 1)[-1]
            ext_id = f"envo:{num}"
            ext_label = ENVO_LABELS.get(num, f"ENVO:{num}")
        elif "PATO_" in ext_iri:
            num = ext_iri.rsplit("PATO_", 1)[-1]
            ext_id = f"pato:{num}"
            ext_label = f"PATO:{num}"
        else:
            continue
        if ext_id not in nodes:
            add_node(_new_node(ext_id, ext_label, "ExternalConcept", attrs={"iri": ext_iri}))
        add_edge(_new_edge(src_id, ext_id, pred_local.upper(), skos_preds.get(pred_local, pred_local),
                            "asserted", "asserted"))

    # -- The flagship mixed observed/hypothesized causal chain --------------
    # rainfall -> standing water (hypothesized, TBox class w/ 0 ABox
    # individuals) -> Aedes container breeding (OBSERVED, PITB-DSS) ->
    # dengue (hypothesized mechanistically; ALSO a direct statistical
    # association at 2-4 week lag, quoted from docs/FINDING-rank-censoring.md
    # -- verified numbers, not invented here).
    precip = "climate:Precipitation"
    temp = "climate:AirTemperature"
    standing_water = "hazard:StandingWaterEvent"
    vector = "vector:AedesContainerSurveillance"
    dengue = "cat:dengue"
    if precip in nodes and standing_water in nodes:
        add_edge(_new_edge(
            precip, standing_water, "INCREASES", "heavy rainfall creates standing water (mechanistic)",
            "hypothesized: mechanistic — no chip:StandingWaterEvent individuals are asserted in the "
            "graph (0 ABox instances); the class itself, and its ENVO:03501370 'stagnant water' mapping, "
            "come from docs/CHIP-ONTOLOGY-v2.md §1.", "hypothesized",
        ))
    if standing_water in nodes:
        add_edge(_new_edge(
            standing_water, vector, "ENABLES", "standing water enables Aedes larval breeding (mechanistic)",
            "hypothesized: mechanistic step, standard vector ecology.", "hypothesized",
        ))
    if dengue in nodes:
        add_edge(_new_edge(
            vector, dengue, "INCREASES", "vector density raises dengue transmission risk (mechanistic)",
            "hypothesized: mechanistic, grounded by real entomological observation upstream "
            f"({vec_count:,} PITB-DSS container-index readings across {len(vec_locs)} districts) even "
            "though this specific edge (vector density -> transmission) is not itself measured in the graph.",
            "hypothesized",
        ))
        pathway_weights = _load_pathway_edge_weights().get("edges", {})
        precip_stats = pathway_weights.get("precipitation")
        temp_stats = pathway_weights.get("temperature")
        if precip_stats:
            add_edge(_correlates_with_edge(precip, dengue, precip_stats))
        if temp_stats:
            add_edge(_correlates_with_edge(temp, dengue, temp_stats))

    # -- EpiWeek nodes + the chip:precedes spine -----------------------------
    # 451 nodes, 450 edges -- the real time axis as a traversable path
    # (docs/KG-VIZ-SPEC.md §2: "for EpiWeek nodes, precedes/follows"). Kept
    # out of the default no-focus overview (see get_graph) since 451 nodes
    # would swamp it, but fully present and reachable via focus=week:<id>
    # or a district/category drill-down that pulls in an EpiWeek neighbour.
    for r in graph_store.query("SELECT ?w ?label WHERE { ?w a chip:EpiWeek ; skos:prefLabel ?label }"):
        wk = _lit(r["label"])
        add_node(_new_node(f"week:{wk}", wk, "EpiWeek", attrs={"epiweek_id": wk, "iri": _lit(r["w"])}))
    for r in graph_store.query("SELECT ?a ?b WHERE { ?a chip:precedes ?b }"):
        a_wk = _local(_lit(r["a"])).split("/", 1)[-1]
        b_wk = _local(_lit(r["b"])).split("/", 1)[-1]
        a_id, b_id = f"week:{a_wk}", f"week:{b_wk}"
        if a_id in nodes and b_id in nodes:
            add_edge(_new_edge(a_id, b_id, "PRECEDES", "precedes (epi-week spine)",
                                "chip:precedes (ontology-asserted calendar ordering)", "asserted"))

    for n in nodes.values():
        n["degree"] = len(adj.get(n["id"], []))

    elapsed = time.time() - t0
    logger.info("graph concept catalog built in %.2fs: %d nodes, %d edges", elapsed, len(nodes), len(edges))
    return {"nodes": nodes, "edges": edges, "adj": adj, "build_seconds": round(elapsed, 3)}


def get_catalog(mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    if mode in _CATALOG:
        return _CATALOG[mode]
    with _CATALOG_LOCK:
        if mode not in _CATALOG:
            _CATALOG[mode] = _build_catalog()
            _CATALOG_BUILD_SECONDS[mode] = _CATALOG[mode]["build_seconds"]
        return _CATALOG[mode]


def get_catalog_build_seconds(mode: str = "real") -> float | None:
    return _CATALOG_BUILD_SECONDS.get(mode)


# ---------------------------------------------------------------------------
# /api/graph
# ---------------------------------------------------------------------------

def _node_public(catalog, node_id) -> dict:
    n = catalog["nodes"][node_id]
    return {"id": n["id"], "label": n["label"], "type": n["type"], "subtype": n.get("subtype"),
            "degree": n["degree"], "count": n.get("count"), "attrs": n["attrs"]}


def _edge_public(e) -> dict:
    return {
        "source": e["source"], "target": e["target"], "type": e["type"],
        "edge_class": e.get("edge_class") or _edge_class(e["type"]), "label": e["label"],
        "weight": e["weight"], "evidence": e["evidence"], "epistemic_status": e["epistemic_status"],
        "attrs": e["attrs"],
    }


def _edge_type_allowed(etype: str, edge_types: set | None, exclude_edge_types: set | None) -> bool:
    """`edge_types` (allow-list) wins if both are given. Matched case-insensitively
    against the edge's `type` field (e.g. REPORTS, EXACTMATCH, SUBCLASS_OF, PRECEDES)."""
    if edge_types is not None:
        return etype.upper() in edge_types
    if exclude_edge_types is not None:
        return etype.upper() not in exclude_edge_types
    return True


def _neighbors(catalog, node_id, district=None, category=None, edge_types=None, exclude_edge_types=None):
    result = []
    for eidx in catalog["adj"].get(node_id, []):
        e = catalog["edges"][eidx]
        if not _edge_type_allowed(e["type"], edge_types, exclude_edge_types):
            continue
        other = e["target"] if e["source"] == node_id else e["source"]
        onode = catalog["nodes"].get(other)
        if onode is None:
            continue
        if district and onode["type"] == "Location" and onode["attrs"].get("pcode") != district:
            continue
        if category and onode["type"] == "SurveillanceCategory" and other != f"cat:{category}":
            continue
        result.append((other, eidx))
    result.sort(key=lambda t: -(catalog["edges"][t[1]].get("weight") or 0))
    return result[:FANOUT_CAP]


def _bfs(catalog, focus_id, depth, district=None, category=None, edge_types=None, exclude_edge_types=None):
    visited_nodes = {focus_id}
    visited_edges: set[int] = set()
    frontier = [focus_id]
    truncated = False
    for _ in range(depth):
        next_frontier = []
        for nid in frontier:
            for other, eidx in _neighbors(catalog, nid, district, category, edge_types, exclude_edge_types):
                visited_edges.add(eidx)
                if other not in visited_nodes:
                    if len(visited_nodes) >= MAX_NODES:
                        truncated = True
                        continue
                    visited_nodes.add(other)
                    next_frontier.append(other)
        frontier = next_frontier
        if not frontier:
            break
    return visited_nodes, visited_edges, truncated


def _compute_stats(n_nodes: int, n_edges: int) -> dict:
    density = round(n_edges / max(1, n_nodes * (n_nodes - 1)), 4)
    avg_degree = round(2 * n_edges / max(1, n_nodes), 2)
    return {"entities": n_nodes, "relations": n_edges, "avg_degree": avg_degree, "density": density}


def _attach_cell_detail(catalog, node_ids: set, edge_idxs: set, extra_nodes: dict, extra_edges: list,
                         district: str, category: str, epiweek: str):
    """When district+category+epiweek are all given, pull in the REAL
    per-cell individual (DiseaseObs / RankCensoredObservation / ReportingGap)
    for that exact (Location, SurveillanceCategory, EpiWeek) key -- this is
    where the four missing-data states (reported/zero/not_reported/
    rank_censored) become visible as an actual node in the response,
    instead of only existing as an aggregate REPORTS edge."""
    cat_id = f"cat:{category}"
    loc_id = f"loc:{district}"
    if cat_id not in catalog["nodes"] or loc_id not in catalog["nodes"]:
        return
    cat_iri = catalog["nodes"][cat_id]["attrs"]["iri"]
    loc_iri = catalog["nodes"][loc_id]["attrs"]["iri"]
    week_iri = f"{CHIP}EpiWeek/{epiweek}"
    week_id = f"week:{epiweek}"
    if week_id not in node_ids and week_id not in extra_nodes:
        extra_nodes[week_id] = _new_node(week_id, epiweek, "EpiWeek", attrs={"epiweek_id": epiweek, "iri": week_iri})

    # Direct index-pattern lookups (pyoxigraph `quads_for_pattern`) instead
    # of a SPARQL UNION query: measured 13x faster (~0.11s vs ~1.5s) for
    # this exact shape -- the SPARQL planner was not picking a good join
    # order for the 3-branch UNION over a 6M-triple store, even though
    # each branch alone is a cheap indexed point lookup. This runs on
    # every request (one exact cell is not worth precomputing into the
    # cached catalog — there are ~164 x ~39 x ~451 ≈ 2.9M possible cells).
    import pyoxigraph as ox
    store = graph_store.get_store()
    loc_n, cat_n, week_n = ox.NamedNode(loc_iri), ox.NamedNode(cat_iri), ox.NamedNode(week_iri)
    p_foi = ox.NamedNode(f"{graph_store.PREFIXES['sosa']}hasFeatureOfInterest")
    p_op = ox.NamedNode(f"{graph_store.PREFIXES['sosa']}observedProperty")
    p_pt = ox.NamedNode(f"{graph_store.PREFIXES['sosa']}phenomenonTime")
    p_type = ox.NamedNode(f"{graph_store.PREFIXES['rdf']}type")

    def subjects(p, o):
        return {q.subject for q in store.quads_for_pattern(None, p, o, None)}

    candidates = subjects(p_foi, loc_n) & subjects(p_op, cat_n) & subjects(p_pt, week_n)
    found = []
    for s in candidates:
        types = {q.object.value for q in store.quads_for_pattern(s, p_type, None, None)}
        if f"{CHIP}DiseaseObs" in types:
            found.append((s, "reported_or_zero"))
        elif f"{CHIP}RankCensoredObservation" in types:
            found.append((s, "rank_censored"))

    gap_candidates = (
        subjects(ox.NamedNode(f"{CHIP}gapLocation"), loc_n)
        & subjects(ox.NamedNode(f"{CHIP}gapCategory"), cat_n)
        & subjects(ox.NamedNode(f"{CHIP}gapEpiWeek"), week_n)
    )
    for s in gap_candidates:
        found.append((s, "not_reported"))

    if not found:
        return

    def one_object(s, p):
        for q in store.quads_for_pattern(s, ox.NamedNode(p), None, None):
            return q.object
        return None

    for subj, kind in found:
        obs_local = _local(subj.value)
        obs_id = f"obs:{obs_local}"
        attrs = {"cell_status": kind, "district": district, "category": category, "epiweek": epiweek}
        if kind == "reported_or_zero":
            val = float(one_object(subj, f"{graph_store.PREFIXES['sosa']}hasResult").value)
            attrs["value"] = val
            attrs["value_status"] = "reported" if val > 0 else "zero"
            label = f"{category}: {val:g}"
        elif kind == "rank_censored":
            ub = one_object(subj, f"{CHIP}upperBound")
            rank = one_object(subj, f"{CHIP}censoringRank")
            attrs["value"] = None
            attrs["value_status"] = "rank_censored"
            attrs["upper_bound"] = float(ub.value) if ub else None
            attrs["censoring_rank"] = int(rank.value) if rank else None
            label = f"{category}: censored, <= {attrs['upper_bound']:g} (top-{attrs['censoring_rank']} table)"
        else:
            attrs["value"] = None
            attrs["value_status"] = "not_reported"
            label = f"{category}: not reported (NR)"
        src = one_object(subj, f"{CHIP}sourceFile")
        if src is not None:
            attrs["source_file"] = src.value
        node_type = {"reported_or_zero": "Observation", "rank_censored": "RankCensoredObservation",
                     "not_reported": "ReportingGap"}[kind]
        node_subtype = "Disease" if node_type == "Observation" else None
        extra_nodes[obs_id] = _new_node(obs_id, label, node_type, subtype=node_subtype, attrs=attrs)
        extra_edges.append(_new_edge(loc_id, obs_id, "HAS_OBSERVATION", "district cell", "observed", "observed"))
        extra_edges.append(_new_edge(obs_id, cat_id, "OF_CATEGORY", "of category", "observed", "observed"))
        extra_edges.append(_new_edge(obs_id, week_id, "IN_WEEK", "in epi-week", "observed", "observed"))


def _parse_edge_type_list(raw: str | None) -> set | None:
    if not raw:
        return None
    return {t.strip().upper() for t in raw.split(",") if t.strip()}


def get_graph(focus: str | None, depth: int, district: str | None, category: str | None,
              epiweek: str | None, edge_types: str | None = None,
              exclude_edge_types: str | None = None, mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    catalog = get_catalog(mode)
    depth = max(1, min(3, depth))
    et = _parse_edge_type_list(edge_types)
    xet = _parse_edge_type_list(exclude_edge_types)

    effective_focus = focus
    if not effective_focus:
        if district:
            effective_focus = f"loc:{district}"
        elif category:
            effective_focus = f"cat:{category}"

    truncated = False
    if effective_focus is None:
        # Overview: the domain-model layer only (category/climate/system/
        # vector/hazard/external-concept/Class/Property nodes + the
        # flagship chain + SKOS mappings) -- NOT all 164 districts and their
        # REPORTS edges, and NOT the 451-node EpiWeek spine, either of which
        # would swamp a default view. Drill into those via
        # focus=loc:<pcode>/focus=week:<epiweek> or the district/category
        # filters.
        node_ids = {nid for nid, n in catalog["nodes"].items() if n["type"] not in ("Location", "EpiWeek")}
        edge_idxs = {i for i, e in enumerate(catalog["edges"])
                     if e["source"] in node_ids and e["target"] in node_ids
                     and _edge_type_allowed(e["type"], et, xet)}
    else:
        if effective_focus not in catalog["nodes"]:
            raise ApiProblem(404, "Unknown graph entity", f"focus={effective_focus}")
        node_ids, edge_idxs, truncated = _bfs(catalog, effective_focus, depth, district, category, et, xet)

    extra_nodes: dict[str, dict] = {}
    extra_edges: list[dict] = []
    if district and category and epiweek:
        _attach_cell_detail(catalog, node_ids, edge_idxs, extra_nodes, extra_edges, district, category, epiweek)

    nodes = [_node_public(catalog, nid) for nid in node_ids] + [
        {"id": n["id"], "label": n["label"], "type": n["type"], "subtype": n.get("subtype"),
         "degree": 1, "count": n.get("count"), "attrs": n["attrs"]}
        for n in extra_nodes.values()
    ]
    edges = [_edge_public(catalog["edges"][i]) for i in edge_idxs] + [_edge_public(e) for e in extra_edges]

    resp = {"nodes": nodes, "edges": edges, "stats": _compute_stats(len(nodes), len(edges))}
    if et or xet:
        resp["stats"]["edge_type_filter"] = {"edge_types": sorted(et) if et else None,
                                              "exclude_edge_types": sorted(xet) if xet else None}
    if truncated:
        resp["truncated"] = True
        resp["message"] = f"subgraph capped at {MAX_NODES} nodes; narrow with district/category/epiweek or reduce depth"
    return resp


# ---------------------------------------------------------------------------
# /api/graph/pathway -- the flagship causal chain (docs/KG-VIZ-SPEC.md §4.2)
#
# Precipitation/AirTemperature -> StandingWaterEvent -> AedesContainerSurveillance
# -> Dengue, as a first-class endpoint with the same node/edge contract as
# everything else, instead of only being reachable by depth-limited BFS from
# the concept catalog. Cheap: reuses the already-cached catalog (no new
# store queries), just selects the flagship node set.
# ---------------------------------------------------------------------------

_PATHWAY_NODE_IDS = [
    "climate:Precipitation", "climate:AirTemperature", "hazard:StandingWaterEvent",
    "vector:AedesContainerSurveillance", "cat:dengue",
]
_PATHWAY_EDGE_TYPES = {"INCREASES", "ENABLES", "CORRELATES_WITH"}


def get_pathway(include_grounding: bool = True, mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    catalog = get_catalog(mode)
    node_ids = {nid for nid in _PATHWAY_NODE_IDS if nid in catalog["nodes"]}
    missing = [nid for nid in _PATHWAY_NODE_IDS if nid not in catalog["nodes"]]

    edge_idxs = {
        i for i, e in enumerate(catalog["edges"])
        if e["type"] in _PATHWAY_EDGE_TYPES and e["source"] in node_ids and e["target"] in node_ids
    }

    grounding_note = None
    if include_grounding:
        # Pull in the real districts the vector node is grounded in
        # (OBSERVED_IN edges to Location nodes) -- this is what makes
        # "vector density raises dengue risk" more than a bare assertion:
        # it is anchored to real PITB-DSS entomological readings.
        vec_id = "vector:AedesContainerSurveillance"
        ground_idxs = {
            i for i in catalog["adj"].get(vec_id, [])
            if catalog["edges"][i]["type"] == "OBSERVED_IN"
        } if vec_id in node_ids else set()
        edge_idxs |= ground_idxs
        for i in ground_idxs:
            e = catalog["edges"][i]
            node_ids.add(e["target"] if e["source"] == vec_id else e["source"])
        if ground_idxs:
            grounding_note = (f"includes {len(ground_idxs)} OBSERVED_IN edges from the vector node to the "
                               "real districts it is grounded in (PITB-DSS container surveys); pass "
                               "include_grounding=false to see only the 4-node causal chain")

    nodes = [_node_public(catalog, nid) for nid in node_ids]
    edges = [_edge_public(catalog["edges"][i]) for i in edge_idxs]
    resp = {"nodes": nodes, "edges": edges, "stats": _compute_stats(len(nodes), len(edges)), "truncated": False}
    if missing:
        resp["truncated"] = True
        resp["message"] = f"pathway node(s) not present in the concept catalog: {missing}"
    elif grounding_note:
        resp["message"] = grounding_note
    return resp


# ---------------------------------------------------------------------------
# /api/graph/search
# ---------------------------------------------------------------------------

def search(q: str, limit: int, mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    catalog = get_catalog(mode)
    ql = q.strip().lower()
    if not ql:
        return {"items": []}
    items = []
    for n in catalog["nodes"].values():
        if ql in n["label"].lower() or ql in n["id"].lower():
            items.append(n)
    items.sort(key=lambda n: (-n["degree"], n["label"]))
    return {"items": [
        {"id": n["id"], "label": n["label"], "type": n["type"], "degree": n["degree"]}
        for n in items[:limit]
    ]}


# ---------------------------------------------------------------------------
# /api/graph/node/{id}
# ---------------------------------------------------------------------------

def get_node_detail(node_id: str, mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    catalog = get_catalog(mode)
    if node_id in catalog["nodes"]:
        n = catalog["nodes"][node_id]
        by_relation: dict[str, int] = {}
        for eidx in catalog["adj"].get(node_id, []):
            e = catalog["edges"][eidx]
            by_relation[e["type"]] = by_relation.get(e["type"], 0) + 1
        doid_mappings = []
        for eidx in catalog["adj"].get(node_id, []):
            e = catalog["edges"][eidx]
            if e["source"] == node_id and catalog["nodes"].get(e["target"], {}).get("type") == "ExternalConcept":
                ext = catalog["nodes"][e["target"]]
                doid_mappings.append({"predicate": e["type"], "id": ext["id"], "label": ext["label"]})
        return {
            "id": n["id"], "label": n["label"], "type": n["type"], "degree": n["degree"],
            "attrs": n["attrs"], "doid_envo_mappings": doid_mappings,
            "neighbours_by_relation": [{"relation": k, "count": v} for k, v in
                                        sorted(by_relation.items(), key=lambda kv: -kv[1])],
            "provenance": {"iri": n["attrs"].get("iri")},
        }

    # Fall back to a live lookup for a raw individual (e.g. "rc/1",
    # "obs/disease/12345", "gap/vector/7", "Location/PK101").
    full_iri = f"{CHIP}{node_id}"
    forward = list(graph_store.query(f"SELECT ?p ?o WHERE {{ <{full_iri}> ?p ?o }}"))
    if not forward:
        raise ApiProblem(404, "Unknown graph entity", f"id={node_id}")
    reverse = list(graph_store.query(f"SELECT ?p ?s WHERE {{ ?s ?p <{full_iri}> }}"))

    attrs: dict[str, list] = {}
    rdf_type = None
    for r in forward:
        p_local = _local(_lit(r["p"]))
        if p_local == "type":
            rdf_type = _local(_lit(r["o"]))
            continue
        attrs.setdefault(p_local, []).append(_lit(r["o"]))
    attrs = {k: (v[0] if len(v) == 1 else v) for k, v in attrs.items()}

    by_relation: dict[str, int] = {}
    for r in forward:
        p_local = _local(_lit(r["p"]))
        if p_local != "type":
            by_relation[p_local] = by_relation.get(p_local, 0) + 1
    for r in reverse:
        p_local = _local(_lit(r["p"]))
        by_relation[f"<- {p_local}"] = by_relation.get(f"<- {p_local}", 0) + 1

    return {
        "id": node_id, "label": attrs.get("prefLabel") or attrs.get("label") or node_id,
        "type": rdf_type or "unknown", "degree": len(forward) + len(reverse), "attrs": attrs,
        "doid_envo_mappings": [],
        "neighbours_by_relation": [{"relation": k, "count": v} for k, v in
                                    sorted(by_relation.items(), key=lambda kv: -kv[1])],
        "provenance": {"iri": full_iri, "source_file": attrs.get("sourceFile"), "table_no": attrs.get("tableNo")},
    }


# ---------------------------------------------------------------------------
# /api/graph/schema -- the TBox as a graph (docs/KG-VIZ-SPEC.md §4.1)
#
# Deliberately a SEPARATE cached build from the concept catalog above: this
# view must exist and be correct even if the (much larger, riskier) concept
# catalog enrichment below has a bug. Small (tens of nodes), built once from
# five cheap SPARQL scans (~10-30ms combined -- the whole TBox is 606
# triples), cached forever (the store is static).
#
# Node types used here: "Class" (owl:Class, both chip: terms and the
# external sosa:/time: superclasses they point to via subClassOf -- those
# externals are NOT declared as owl:Class in this store since we never
# imported the SOSA/OWL-Time ontologies themselves, so they get
# subtype="external" and no instance count), "Property" (owl:ObjectProperty
# / owl:DatatypeProperty), "SurveillanceCategory"/"ClimateVariable" (the
# named-individual controlled vocabulary the SKOS bridge actually maps
# FROM), "ExternalConcept" (DOID/ENVO/PATO terms the SKOS bridge maps TO).
# ---------------------------------------------------------------------------

# Keyed by mode -- see _META_CACHE above.
_SCHEMA_CATALOG: dict[str, dict] = {}
_SCHEMA_LOCK = threading.Lock()


def _schema_node(node_id, label, ntype, subtype=None, count=None, attrs=None):
    return {"id": node_id, "label": label, "type": ntype, "subtype": subtype,
            "degree": 0, "count": count, "attrs": attrs or {}}


def _schema_edge(source, target, etype, label, epistemic_status, evidence=None, attrs=None):
    return {
        "source": source, "target": target, "type": etype, "edge_class": _edge_class(etype),
        "label": label, "epistemic_status": epistemic_status, "weight": None,
        "evidence": evidence, "attrs": attrs or {},
    }


def _build_schema() -> dict:
    t0 = time.time()
    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    # -- instance counts for every rdf:type in the store, so Class nodes can
    # be sized by population (docs/KG-VIZ-SPEC.md §4.1: "include each
    # class's instance count") -----------------------------------------
    type_counts: dict[str, int] = {}
    for r in graph_store.query("SELECT ?type (COUNT(*) AS ?n) WHERE { ?s a ?type } GROUP BY ?type"):
        type_counts[_local(_lit(r["type"]))] = int(_lit(r["n"]))

    # -- owl:Class terms defined in the chip: TBox --------------------------
    chip_classes: set[str] = set()
    for r in graph_store.query(
        "SELECT ?c ?label WHERE { ?c a owl:Class . OPTIONAL { ?c rdfs:label ?label } }"
    ):
        local = _local(_lit(r["c"]))
        chip_classes.add(local)
        node_id = f"class:{local}"
        label = _lit(r["label"]) if r["label"] else local
        nodes[node_id] = _schema_node(node_id, label, "Class", subtype="chip",
                                       count=type_counts.get(local, 0),
                                       attrs={"local_name": local, "iri": _lit(r["c"])})

    # -- owl:ObjectProperty / owl:DatatypeProperty --------------------------
    for r in graph_store.query(
        "SELECT ?p ?kind WHERE { ?p a ?kind . FILTER(?kind IN (owl:ObjectProperty, owl:DatatypeProperty)) }"
    ):
        local = _local(_lit(r["p"]))
        node_id = f"prop:{local}"
        kind = "object" if "ObjectProperty" in _lit(r["kind"]) else "datatype"
        nodes[node_id] = _schema_node(node_id, _pretty_relation(local), "Property", subtype=kind,
                                       attrs={"local_name": local, "iri": _lit(r["p"])})

    # -- rdfs:subClassOf -- the class hierarchy. Target may be an external
    # sosa:/time: class not declared owl:Class in this store (we never
    # imported those ontologies) -- mint a lightweight external Class node
    # for it rather than dropping the edge (dropping it would silently hide
    # real structure: e.g. chip:DiseaseObs subClassOf sosa:Observation). ---
    for r in graph_store.query("SELECT ?c ?sup WHERE { ?c rdfs:subClassOf ?sup }"):
        c_local = _local(_lit(r["c"]))
        sup_iri = _lit(r["sup"])
        sup_local = _local(sup_iri)
        src_id = f"class:{c_local}"
        if sup_local in chip_classes:
            tgt_id = f"class:{sup_local}"
        else:
            tgt_id = f"class:ext:{sup_local}"
            if tgt_id not in nodes:
                nodes[tgt_id] = _schema_node(tgt_id, sup_local, "Class", subtype="external",
                                              count=None, attrs={"iri": sup_iri})
        if src_id not in nodes:
            continue
        edges.append(_schema_edge(src_id, tgt_id, "SUBCLASS_OF", "subclass of", "asserted"))

    # -- rdfs:subPropertyOf --------------------------------------------------
    for r in graph_store.query("SELECT ?p ?sup WHERE { ?p rdfs:subPropertyOf ?sup }"):
        p_local = _local(_lit(r["p"]))
        sup_iri = _lit(r["sup"])
        sup_local = _local(sup_iri)
        src_id = f"prop:{p_local}"
        tgt_id = f"prop:ext:{sup_local}"
        if tgt_id not in nodes:
            nodes[tgt_id] = _schema_node(tgt_id, sup_local, "Property", subtype="external",
                                          attrs={"iri": sup_iri})
        if src_id in nodes:
            edges.append(_schema_edge(src_id, tgt_id, "SUBPROPERTY_OF", "subproperty of", "asserted"))

    # -- rdfs:domain / rdfs:range -- only rendered as an edge when the
    # object is an entity class (chip:Location, chip:SurveillanceSystem,
    # ...); xsd: datatype ranges (xsd:string/double/integer) have no node
    # to point to and are recorded on the property's attrs instead, not
    # fabricated as a node. ---------------------------------------------
    for r in graph_store.query("SELECT ?p ?d WHERE { ?p rdfs:domain ?d }"):
        p_local, d_local = _local(_lit(r["p"])), _local(_lit(r["d"]))
        src_id, tgt_id = f"prop:{p_local}", f"class:{d_local}"
        if src_id in nodes and tgt_id in nodes:
            edges.append(_schema_edge(src_id, tgt_id, "DOMAIN", "domain", "asserted"))
    for r in graph_store.query("SELECT ?p ?d WHERE { ?p rdfs:range ?d }"):
        p_local = _local(_lit(r["p"]))
        d_iri = _lit(r["d"])
        src_id = f"prop:{p_local}"
        if src_id not in nodes:
            continue
        if d_iri.startswith(graph_store.PREFIXES["xsd"]):
            nodes[src_id]["attrs"].setdefault("range_literal", _local(d_iri))
            continue
        d_local = _local(d_iri)
        tgt_id = f"class:{d_local}"
        if tgt_id in nodes:
            edges.append(_schema_edge(src_id, tgt_id, "RANGE", "range", "asserted"))

    # -- SKOS bridge: SurveillanceCategory/ClimateVariable individuals ->
    # DOID/ENVO/PATO external concepts. These individuals ARE the
    # controlled vocabulary (39 canonical categories, 5 climate variables)
    # -- part of what makes the ontology "correct" or not, hence in-scope
    # for the schema/ontology-proof view alongside the pure TBox. ---------
    skos_preds = {
        "exactMatch": "SKOS exact match", "closeMatch": "SKOS close match",
        "broadMatch": "SKOS broad match", "narrowMatch": "SKOS narrow match",
        "relatedMatch": "SKOS related match",
    }
    for r in graph_store.query(
        "SELECT ?s ?label ?kind ?pred ?ext WHERE {"
        " ?s ?pred ?ext ; a ?kind ; rdfs:label ?label ."
        " FILTER(?pred IN (skos:exactMatch, skos:closeMatch, skos:broadMatch, skos:narrowMatch, skos:relatedMatch))"
        " FILTER(?kind IN (chip:DiseaseCategory, chip:SyndromicCategory, chip:ExposureCategory,"
        "                   chip:ClimateVariable, owl:Class))"
        "}"
    ):
        s_local = _local(_lit(r["s"]))
        kind_local = _local(_lit(r["kind"]))
        if kind_local == "Class":
            # subject is itself a TBox class (e.g. chip:StandingWaterEvent, chip:FloodEvent,
            # chip:DroughtEvent -- HazardEvent subclasses SKOS-mapped straight to ENVO) --
            # already has a "class:" node from the owl:Class scan above, reuse it.
            src_id = f"class:{s_local}"
            if src_id not in nodes:
                continue
        else:
            src_id = f"term:{s_local}"
            if src_id not in nodes:
                ntype = "ClimateVariable" if kind_local == "ClimateVariable" else "SurveillanceCategory"
                subtype = None if ntype == "ClimateVariable" else kind_local.replace("Category", "")
                nodes[src_id] = _schema_node(src_id, _lit(r["label"]), ntype, subtype=subtype,
                                              attrs={"local_name": s_local, "iri": _lit(r["s"])})
        ext_iri = _lit(r["ext"])
        pred_local = _local(_lit(r["pred"]))
        if "DOID_" in ext_iri:
            num = ext_iri.rsplit("DOID_", 1)[-1]
            ext_id, ext_label = f"doid:{num}", DOID_LABELS.get(num, f"DOID:{num}")
        elif "ENVO_" in ext_iri:
            num = ext_iri.rsplit("ENVO_", 1)[-1]
            ext_id, ext_label = f"envo:{num}", ENVO_LABELS.get(num, f"ENVO:{num}")
        elif "PATO_" in ext_iri:
            num = ext_iri.rsplit("PATO_", 1)[-1]
            ext_id, ext_label = f"pato:{num}", f"PATO:{num}"
        else:
            continue
        if ext_id not in nodes:
            nodes[ext_id] = _schema_node(ext_id, ext_label, "ExternalConcept", attrs={"iri": ext_iri})
        edges.append(_schema_edge(src_id, ext_id, pred_local.upper(), skos_preds.get(pred_local, pred_local),
                                   "asserted"))

    # -- degree ---------------------------------------------------------
    degree: dict[str, int] = {}
    for e in edges:
        degree[e["source"]] = degree.get(e["source"], 0) + 1
        degree[e["target"]] = degree.get(e["target"], 0) + 1
    for nid, n in nodes.items():
        n["degree"] = degree.get(nid, 0)

    elapsed = time.time() - t0
    node_list = list(nodes.values())
    logger.info("graph schema built in %.4fs: %d nodes, %d edges", elapsed, len(node_list), len(edges))
    return {
        "nodes": node_list, "edges": edges,
        "stats": _compute_stats(len(node_list), len(edges)),
        "truncated": False,
        "build_seconds": round(elapsed, 4),
    }


def get_schema(mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    if mode in _SCHEMA_CATALOG:
        return _SCHEMA_CATALOG[mode]
    with _SCHEMA_LOCK:
        if mode not in _SCHEMA_CATALOG:
            _SCHEMA_CATALOG[mode] = _build_schema()
        return _SCHEMA_CATALOG[mode]


# ---------------------------------------------------------------------------
# /api/graph/observation/{id} + /api/graph/observation/sample
# (docs/KG-VIZ-SPEC.md §4.3 -- "one observation exploded into its SOSA parts")
#
# Live SPARQL/index-pattern lookups against the raw store, not the concept
# catalog -- there is no useful way to precompute "one observation" (there
# are ~750k of them). Same trick as `_attach_cell_detail`: pyoxigraph
# `quads_for_pattern` point lookups, not SPARQL, since a single-subject
# fetch is a handful of indexed lookups either way and avoids SPARQL
# planner overhead on a 6M-triple store.
# ---------------------------------------------------------------------------

_SOSA = graph_store.PREFIXES["sosa"]
_OBS_TYPE_LOCALS = {"DiseaseObs", "ClimateObs", "VectorObs", "RankCensoredObservation", "ReportingGap"}


def _quad_objects(store, subj: ox.NamedNode, pred_iri: str):
    return [q.object for q in store.quads_for_pattern(subj, ox.NamedNode(pred_iri), None, None)]


def _one_object(store, subj: ox.NamedNode, pred_iri: str):
    objs = _quad_objects(store, subj, pred_iri)
    return objs[0] if objs else None


def _resolve_entity_node(store, iri: str) -> dict | None:
    """Builds a small node dict for a SOSA-linked entity (Location,
    SurveillanceCategory/ClimateVariable, EpiWeek, SurveillanceSystem,
    Procedure) by checking its rdf:type and pulling its label -- used only
    by get_observation, kept separate from the concept catalog since this
    runs against arbitrary live IRIs, not the cached ~700 concept nodes."""
    subj = ox.NamedNode(iri)
    types = {q.value for q in _quad_objects(store, subj, f"{graph_store.PREFIXES['rdf']}type")}
    local = _local(iri)

    def label_via(pred_local: str, prefix_key: str = "skos", pred_name: str = "prefLabel"):
        v = _one_object(store, subj, f"{graph_store.PREFIXES[prefix_key]}{pred_name}")
        return v.value if v else None

    if f"{CHIP}Location" in types:
        lbl = label_via("Location") or local
        admin = _one_object(store, subj, f"{CHIP}adminLevel")
        return _new_node(f"loc:{local.split('/', 1)[-1]}", lbl, "Location",
                          attrs={"iri": iri, "admin_level": admin.value if admin else None})
    if f"{CHIP}EpiWeek" in types:
        lbl = label_via("EpiWeek") or local
        return _new_node(f"week:{lbl}", lbl, "EpiWeek", attrs={"iri": iri, "epiweek_id": lbl})
    if f"{CHIP}SurveillanceSystem" in types:
        lbl = _one_object(store, subj, f"{graph_store.PREFIXES['rdfs']}label")
        lbl = lbl.value if lbl else local
        return _new_node(f"system:{local}", lbl, "SurveillanceSystem", attrs={"iri": iri})
    if "http://www.w3.org/ns/sosa/Procedure" in types:
        lbl = _one_object(store, subj, f"{graph_store.PREFIXES['rdfs']}label")
        lbl = lbl.value if lbl else local
        return _new_node(f"procedure:{local}", lbl, "Procedure", attrs={"iri": iri})
    for kind_local, subtype in (("DiseaseCategory", "Disease"), ("SyndromicCategory", "Syndromic"),
                                 ("ExposureCategory", "Exposure")):
        if f"{CHIP}{kind_local}" in types:
            lbl = _one_object(store, subj, f"{graph_store.PREFIXES['rdfs']}label")
            lbl = lbl.value if lbl else local
            return _new_node(f"cat:{_slug(lbl)}", lbl, "SurveillanceCategory", subtype=subtype,
                              attrs={"iri": iri, "local_name": local})
    if f"{CHIP}ClimateVariable" in types:
        lbl = _one_object(store, subj, f"{graph_store.PREFIXES['rdfs']}label")
        lbl = lbl.value if lbl else local
        return _new_node(f"climate:{local}", lbl, "ClimateVariable", attrs={"iri": iri})
    return None


def get_observation(obs_id: str, mode: str = "real") -> dict:
    """Explodes one observation individual into its SOSA parts. `obs_id` is
    the raw graph-store local path with the `obs:`/`rc:`/`gap:` node-id
    prefix used elsewhere in this module optionally stripped -- accepts
    both `obs/disease/136987` and `obs:obs/disease/136987` for convenience
    since /api/graph's cell-detail nodes use the latter form."""
    graph_store.set_mode(mode)
    raw = obs_id.split(":", 1)[1] if obs_id.startswith(("obs:", "rc:", "gap:")) and ":" in obs_id[:4] else obs_id
    full_iri = f"{CHIP}{raw}"
    store = graph_store.get_store()
    subj = ox.NamedNode(full_iri)
    types = {q.value for q in _quad_objects(store, subj, f"{graph_store.PREFIXES['rdf']}type")}
    matched_type = next((t for t in _OBS_TYPE_LOCALS if f"{CHIP}{t}" in types), None)
    if matched_type is None:
        raise ApiProblem(404, "Unknown observation", f"id={obs_id}: not a DiseaseObs/ClimateObs/VectorObs/"
                                                       "RankCensoredObservation/ReportingGap individual")

    nodes: dict[str, dict] = {}
    edges: list[dict] = []

    def add(n):
        nodes[n["id"]] = n
        return n

    def link(src_id, tgt_id, etype, label, epistemic="observed"):
        edges.append(_edge_public(_new_edge(src_id, tgt_id, etype, label,
                                             f"chip: extracted from source bulletin ({matched_type})",
                                             epistemic)))

    is_gap = matched_type == "ReportingGap"
    center_subtype = {"DiseaseObs": "Disease", "ClimateObs": "Climate", "VectorObs": "Vector"}.get(matched_type)
    center_type = "ReportingGap" if is_gap else ("RankCensoredObservation" if matched_type == "RankCensoredObservation" else "Observation")
    center_id = f"obs:{raw}"
    center_attrs: dict = {"iri": full_iri, "rdf_type": matched_type}

    if is_gap:
        loc = _one_object(store, subj, f"{CHIP}gapLocation")
        cat = _one_object(store, subj, f"{CHIP}gapCategory")
        wk = _one_object(store, subj, f"{CHIP}gapEpiWeek")
        sys_ = _one_object(store, subj, f"{CHIP}gapSourceSystem")
        reason = _one_object(store, subj, f"{CHIP}gapReason")
        if reason:
            center_attrs["gap_reason"] = reason.value
        edge_specs = [(loc, "GAP_LOCATION", "gap location"), (cat, "GAP_CATEGORY", "gap category"),
                      (wk, "GAP_EPIWEEK", "gap epi-week"), (sys_, "GAP_SOURCE_SYSTEM", "gap source system")]
    else:
        loc = _one_object(store, subj, f"{_SOSA}hasFeatureOfInterest")
        cat = _one_object(store, subj, f"{_SOSA}observedProperty")
        wk = _one_object(store, subj, f"{_SOSA}phenomenonTime")
        sys_ = _one_object(store, subj, f"{_SOSA}madeBySensor")
        proc = _one_object(store, subj, f"{_SOSA}usedProcedure")
        result = _one_object(store, subj, f"{_SOSA}hasResult")
        result_time = _one_object(store, subj, f"{_SOSA}resultTime")
        vector_measure = _one_object(store, subj, f"{CHIP}vectorMeasure")
        if result is not None:
            val = float(result.value)
            center_attrs["result_value"] = val
            center_attrs["value_status"] = "zero" if val == 0 else "reported"
        if matched_type == "RankCensoredObservation":
            ub = _one_object(store, subj, f"{CHIP}upperBound")
            rank = _one_object(store, subj, f"{CHIP}censoringRank")
            center_attrs["upper_bound"] = float(ub.value) if ub else None
            center_attrs["censoring_rank"] = int(rank.value) if rank else None
            center_attrs["value_status"] = "rank_censored"
        if result_time is not None:
            center_attrs["result_time"] = result_time.value
        if vector_measure is not None:
            center_attrs["vector_measure"] = vector_measure.value  # free-text; no observedProperty individual exists
        edge_specs = [(loc, "HAS_FEATURE_OF_INTEREST", "located at"), (cat, "OBSERVED_PROPERTY", "observes property"),
                      (wk, "PHENOMENON_TIME", "during epi-week"), (sys_, "MADE_BY_SENSOR", "reported by system"),
                      (proc, "USED_PROCEDURE", "used procedure")]

    for prov_pred, key in ((f"{CHIP}sourceFile", "source_file"), (f"{CHIP}tableNo", "table_no"),
                            (f"{CHIP}sourceRow", "source_row")):
        v = _one_object(store, subj, prov_pred)
        if v is not None:
            center_attrs[key] = v.value if isinstance(v.value, str) else v.value

    label_bits = [matched_type]
    if "result_value" in center_attrs:
        label_bits.append(f"= {center_attrs['result_value']:g}")
    elif center_attrs.get("value_status") == "rank_censored":
        label_bits.append(f"<= {center_attrs.get('upper_bound')}")
    add(_new_node(center_id, " ".join(label_bits), center_type, subtype=center_subtype, attrs=center_attrs))

    for obj, etype, label in edge_specs:
        if obj is None:
            continue
        ent = _resolve_entity_node(store, obj.value)
        if ent is None:
            continue
        if ent["id"] not in nodes:
            add(ent)
        link(center_id, ent["id"], etype, label)

    for n in nodes.values():
        n["degree"] = sum(1 for e in edges if e["source"] == n["id"] or e["target"] == n["id"])

    return {
        "nodes": [
            {"id": n["id"], "label": n["label"], "type": n["type"], "subtype": n.get("subtype"),
             "degree": n["degree"], "count": n.get("count"), "attrs": n["attrs"]}
            for n in nodes.values()
        ],
        "edges": edges,
        "stats": _compute_stats(len(nodes), len(edges)),
        "truncated": False,
        "center": center_id,
    }


def find_sample_observations(district: str | None, category: str | None, epiweek: str | None,
                              limit: int = 3, mode: str = "real") -> dict:
    """Finds real observation ids to seed the anatomy view with, honouring
    whichever of district/category/epiweek are given (any subset, including
    none -- an arbitrary sample of each of the four data states is still
    useful for "show me what this view looks like"). One SPARQL query per
    state (5 total: DiseaseObs/ClimateObs/VectorObs/RankCensoredObservation/
    ReportingGap), each LIMITed, so this stays cheap even unfiltered."""
    graph_store.set_mode(mode)
    loc_iri = f"{CHIP}Location/{district}" if district else None
    cat_iri = None
    if category:
        catalog = get_catalog(mode)
        cat_node = catalog["nodes"].get(f"cat:{category}")
        cat_iri = cat_node["attrs"]["iri"] if cat_node else None
    week_iri = f"{CHIP}EpiWeek/{epiweek}" if epiweek else None

    def obs_patterns(foi_pred, op_pred, pt_pred):
        pats = []
        if loc_iri:
            pats.append(f"?o {foi_pred} <{loc_iri}> .")
        if cat_iri:
            pats.append(f"?o {op_pred} <{cat_iri}> .")
        if week_iri:
            pats.append(f"?o {pt_pred} <{week_iri}> .")
        return " ".join(pats)

    items = []
    for rdf_type, state_label in (("DiseaseObs", "reported_or_zero"), ("ClimateObs", "reported_or_zero"),
                                   ("VectorObs", "reported_or_zero"), ("RankCensoredObservation", "rank_censored")):
        extra = obs_patterns("sosa:hasFeatureOfInterest", "sosa:observedProperty", "sosa:phenomenonTime")
        q = f"SELECT ?o WHERE {{ ?o a chip:{rdf_type} . {extra} }} LIMIT {limit}"
        for r in graph_store.query(q):
            o_iri = _lit(r["o"])
            state = state_label
            if rdf_type in ("DiseaseObs", "ClimateObs", "VectorObs"):
                res = list(graph_store.query(f"SELECT ?v WHERE {{ <{o_iri}> sosa:hasResult ?v }}"))
                if res:
                    state = "zero" if float(_lit(res[0]["v"])) == 0 else "reported"
            items.append({"id": _local(o_iri), "type": rdf_type, "state": state})

    # (if `category` was given but isn't a known concept-catalog id, cat_iri stays None and the
    # DiseaseObs/RankCensored queries above simply drop that filter rather than erroring)
    extra_gap = obs_patterns("chip:gapLocation", "chip:gapCategory", "chip:gapEpiWeek")
    q_gap = f"SELECT ?o WHERE {{ ?o a chip:ReportingGap . {extra_gap} }} LIMIT {limit}"
    for r in graph_store.query(q_gap):
        o_iri = _lit(r["o"])
        items.append({"id": _local(o_iri), "type": "ReportingGap", "state": "not_reported"})

    return {"items": items, "filters": {"district": district, "category": category, "epiweek": epiweek}}


# ---------------------------------------------------------------------------
# /api/graph/path -- "trace strongest path"
# ---------------------------------------------------------------------------

_BULK_COOCCURRENCE_TYPES = {"REPORTS", "MEASURES", "REPORTS_FOR"}


def _edge_cost(e: dict) -> float:
    """Lower cost = stronger evidence for THIS specific relationship.
    Statistical edges use their real rho. Mechanistic/observed pathway
    edges (the flagship chain) get a low fixed cost so a Dijkstra search
    surfaces them ahead of everything else. `REPORTS`/`MEASURES`/
    `REPORTS_FOR` are deliberately expensive: they only mean "this
    district also reports this category" / "this district also has this
    climate variable" -- mere co-location, not evidence of a relationship
    between the two things themselves. Without a high cost here, ANY
    climate variable and ANY category are trivially "connected" through
    whichever district happens to report both, which would make every
    /api/graph/path query between a climate node and a disease node return
    a meaningless via-some-district route instead of the real causal
    chain or correlation edge."""
    if e["type"] == "CORRELATES_WITH" and e["weight"] is not None:
        return max(0.05, 1 - min(abs(e["weight"]), 1))
    if e["type"] in ("INCREASES", "ENABLES"):
        return 0.3  # flagship mechanistic chain, hypothesized but purpose-built
    if e["type"] in ("OBSERVED_BY", "OBSERVED_IN"):
        return 0.1  # real PITB-DSS entomological observation
    if e["type"] in _BULK_COOCCURRENCE_TYPES:
        return 5.0
    if e["epistemic_status"] == "observed":
        return 0.4
    if e["epistemic_status"] == "asserted":
        return 0.6
    return 0.8  # hypothesized, unweighted


def find_path(from_id: str, to_id: str, max_hops: int, mode: str = "real") -> dict:
    graph_store.set_mode(mode)
    catalog = get_catalog(mode)
    if from_id not in catalog["nodes"]:
        raise ApiProblem(404, "Unknown graph entity", f"from={from_id}")
    if to_id not in catalog["nodes"]:
        raise ApiProblem(404, "Unknown graph entity", f"to={to_id}")

    import heapq
    # (cost, hops, node_id, path_nodes, path_edges)
    heap = [(0.0, 0, from_id, (from_id,), ())]
    best_cost = {from_id: 0.0}
    while heap:
        cost, hops, node, path_nodes, path_edges = heapq.heappop(heap)
        if node == to_id:
            return {
                "found": True,
                "nodes": [_node_public(catalog, nid) for nid in path_nodes],
                "edges": [_edge_public(catalog["edges"][i]) for i in path_edges],
                "hops": hops, "total_cost": round(cost, 4),
            }
        if hops >= max_hops:
            continue
        for eidx in catalog["adj"].get(node, []):
            e = catalog["edges"][eidx]
            other = e["target"] if e["source"] == node else e["source"]
            ncost = cost + _edge_cost(e)
            if other in path_nodes:
                continue
            if ncost < best_cost.get(other, float("inf")):
                best_cost[other] = ncost
                heapq.heappush(heap, (ncost, hops + 1, other, path_nodes + (other,), path_edges + (eidx,)))

    return {
        "found": False, "nodes": [], "edges": [], "hops": None, "total_cost": None,
        "reason": f"no path found between {from_id} and {to_id} within {max_hops} hops",
    }
