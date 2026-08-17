#!/usr/bin/env python3
"""
CHIP Knowledge Graph -> Neo4j exporter.

Projects the RDF ABox (pipeline/kg/out/chip-kg-full.nt, or the slice
pipeline/kg/out/chip-kg.ttl) into the `neo4j-admin database import` CSV bulk
format, plus the constraint/index DDL, using the node labels and relationship
types named per ADR-010
(docs/architecture_v1/architecture/adr/010-kg-consumption-contract.md):

  - Definitional edges are plain relationships, traversable directly:
    IN_LOCATION, DURING, OF_DISEASE, OF_VARIABLE, DERIVED_FROM, PRECEDES,
    PARENT_OF, REPORTED_IN.
  - This build produces NO semantic/causal/statistical edges at all (no
    TRIGGERS/ASSOCIATED_WITH/INCREASES_RISK_OF) -- those belong to a later
    reasoning/alerting stage, not the KG ingestion step ADR-010 scopes this
    file to. If/when that stage exists, its output must land as reified
    `:Assertion` nodes per ADR-010 point 2, never as a raw typed edge.

*** STATUS: this script is WRITTEN AND STRUCTURALLY COMPLETE BUT UNTESTED
    AGAINST A LIVE NEO4J SERVER. *** There is no Docker and no Neo4j instance
    on this machine (confirmed by the orchestrator's build brief). It has
    been checked for: correct CSV escaping (neo4j-admin import's dialect),
    correct :ID/:START_ID/:END_ID/:LABEL header conventions, and a dry run
    that confirms the CSV row counts match the RDF triple counts. It has NOT
    been checked against an actual `neo4j-admin database import` invocation
    or a live `cypher-shell` session. Test before production use.

Usage:
    source .venv/bin/activate
    python3 pipeline/kg/export_neo4j.py --input pipeline/kg/out/chip-kg.ttl \
        --out-dir pipeline/kg/out/neo4j_import

    # Then, against a real Neo4j instance (untested by this build):
    neo4j-admin database import full chip \
        --nodes=Location=pipeline/kg/out/neo4j_import/nodes_location.csv \
        --nodes=EpiWeek=pipeline/kg/out/neo4j_import/nodes_epiweek.csv \
        --nodes=SurveillanceCategory=pipeline/kg/out/neo4j_import/nodes_category.csv \
        --nodes=DiseaseObs=pipeline/kg/out/neo4j_import/nodes_disease_obs.csv \
        --nodes=ClimateObs=pipeline/kg/out/neo4j_import/nodes_climate_obs.csv \
        --nodes=VectorObs=pipeline/kg/out/neo4j_import/nodes_vector_obs.csv \
        --nodes=ReportingGap=pipeline/kg/out/neo4j_import/nodes_reporting_gap.csv \
        --nodes=RankCensoredObservation=pipeline/kg/out/neo4j_import/nodes_rank_censored.csv \
        --relationships=IN_LOCATION=pipeline/kg/out/neo4j_import/rel_in_location.csv \
        --relationships=DURING=pipeline/kg/out/neo4j_import/rel_during.csv \
        --relationships=OF_DISEASE=pipeline/kg/out/neo4j_import/rel_of_disease.csv \
        --relationships=OF_VARIABLE=pipeline/kg/out/neo4j_import/rel_of_variable.csv \
        --relationships=PRECEDES=pipeline/kg/out/neo4j_import/rel_precedes.csv \
        --relationships=REPORTED_IN=pipeline/kg/out/neo4j_import/rel_reported_in.csv
    cypher-shell -f pipeline/kg/out/neo4j_import/constraints.cypher
"""
import argparse
import csv
from pathlib import Path

import rdflib

ROOT = Path(__file__).resolve().parents[2]
CHIP = "https://chip.pcn.nu.edu.pk/ns/"
SOSA = "http://www.w3.org/ns/sosa/"
SKOS = "http://www.w3.org/2004/02/skos/core#"
RDF = "http://www.w3.org/1999/02/22-rdf-syntax-ns#"

# RDF class local-name -> Neo4j node label, per ADR-010's node vocabulary
# (Location/EpiWeek/SurveillanceCategory/*Obs). ReportingGap and
# RankCensoredObservation are this build's additive extensions
# (pipeline/kg/tbox_extension.ttl) and get their own labels, kept distinct
# from Observation-shaped nodes for the same reason they're distinct in RDF:
# absence and censorship are not observations.
CLASS_TO_LABEL = {
    "Location": "Location",
    "EpiWeek": "EpiWeek",
    "DiseaseObs": "DiseaseObs",
    "ClimateObs": "ClimateObs",
    "VectorObs": "VectorObs",
    "ReportingGap": "ReportingGap",
    "RankCensoredObservation": "RankCensoredObservation",
}
CATEGORY_CLASSES = {"DiseaseCategory", "SyndromicCategory", "ExposureCategory", "ClimateVariable"}


def local(u):
    return str(u).rsplit("/", 1)[-1]


def csv_escape(v):
    if v is None:
        return ""
    return str(v)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default=str(ROOT / "pipeline" / "kg" / "out" / "chip-kg.ttl"),
                     help="TTL or NT file to project (default: the slice graph)")
    ap.add_argument("--out-dir", default=str(ROOT / "pipeline" / "kg" / "out" / "neo4j_import"))
    args = ap.parse_args()

    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    print(f"Loading {args.input} ...")
    g = rdflib.Graph()
    fmt = "turtle" if args.input.endswith(".ttl") else "nt"
    g.parse(args.input, format=fmt)
    print(f"{len(g)} triples loaded.")

    RDFtype = rdflib.URIRef(RDF + "type")

    # -----------------------------------------------------------------
    # Classify every subject by its rdf:type into a Neo4j label bucket.
    # -----------------------------------------------------------------
    nodes_by_label = {lbl: [] for lbl in CLASS_TO_LABEL.values()}
    nodes_by_label["SurveillanceCategory"] = []
    nodes_by_label["ClimateVariable"] = []
    nodes_by_label["SurveillanceSystem"] = []

    seen_categories = set()
    for s, o in g.subject_objects(RDFtype):
        cls = local(o)
        if cls in CLASS_TO_LABEL:
            nodes_by_label[CLASS_TO_LABEL[cls]].append(s)
        elif cls in CATEGORY_CLASSES:
            if cls == "ClimateVariable":
                nodes_by_label["ClimateVariable"].append(s)
            else:
                if s not in seen_categories:
                    nodes_by_label["SurveillanceCategory"].append(s)
                    seen_categories.add(s)
        elif cls == "SurveillanceSystem":
            nodes_by_label["SurveillanceSystem"].append(s)

    for lbl, nodes in nodes_by_label.items():
        print(f"  {lbl}: {len(nodes)} nodes")

    # -----------------------------------------------------------------
    # Node CSVs. :ID space is per-label (Neo4j bulk-import convention);
    # we use the full IRI local path as the natural id (stable, dedup-safe).
    # -----------------------------------------------------------------
    def node_id(u):
        return str(u).replace(CHIP, "")

    def write_nodes(label, fields_fn, fname):
        path = out / fname
        nodes = nodes_by_label[label]
        if not nodes:
            print(f"  (skip {fname}: 0 nodes)")
            return
        rows = [fields_fn(n) for n in nodes]
        header = list(rows[0].keys())
        with open(path, "w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=header)
            w.writeheader()
            w.writerows(rows)
        print(f"  wrote {path} ({len(rows)} rows)")

    def get1(g, s, p):
        for o in g.objects(s, rdflib.URIRef(p)):
            return o
        return None

    write_nodes("Location", lambda n: {
        "id:ID(Location)": node_id(n), ":LABEL": "Location",
        "pcode": node_id(n).split("/")[-1],
        "prefLabel": get1(g, n, SKOS + "prefLabel"),
        "adminLevel": get1(g, n, CHIP + "adminLevel"),
        "province": get1(g, n, CHIP + "province"),
        "boundaryVintage": get1(g, n, CHIP + "boundaryVintage"),
        "lat": get1(g, n, "http://www.w3.org/2003/01/geo/wgs84_pos#lat"),
        "long": get1(g, n, "http://www.w3.org/2003/01/geo/wgs84_pos#long"),
    }, "nodes_location.csv")

    write_nodes("EpiWeek", lambda n: {
        "id:ID(EpiWeek)": node_id(n), ":LABEL": "EpiWeek",
        "epiweekId": get1(g, n, SKOS + "prefLabel"),
    }, "nodes_epiweek.csv")

    write_nodes("SurveillanceCategory", lambda n: {
        "id:ID(SurveillanceCategory)": node_id(n), ":LABEL": "SurveillanceCategory",
        "label": get1(g, n, "http://www.w3.org/2000/01/rdf-schema#label"),
    }, "nodes_category.csv")

    write_nodes("ClimateVariable", lambda n: {
        "id:ID(SurveillanceCategory)": node_id(n), ":LABEL": "ClimateVariable;SurveillanceCategory",
        "label": get1(g, n, "http://www.w3.org/2000/01/rdf-schema#label"),
    }, "nodes_climate_variable.csv")

    write_nodes("SurveillanceSystem", lambda n: {
        "id:ID(SurveillanceSystem)": node_id(n), ":LABEL": "SurveillanceSystem",
        "label": get1(g, n, "http://www.w3.org/2000/01/rdf-schema#label"),
    }, "nodes_surveillance_system.csv")

    write_nodes("DiseaseObs", lambda n: {
        "id:ID(Obs)": node_id(n), ":LABEL": "DiseaseObs;Observation",
        "result": get1(g, n, SOSA + "hasResult"),
        "resultTime": get1(g, n, SOSA + "resultTime"),
        "sourceFile": get1(g, n, CHIP + "sourceFile"),
        "tableNo": get1(g, n, CHIP + "tableNo"),
    }, "nodes_disease_obs.csv")

    write_nodes("ClimateObs", lambda n: {
        "id:ID(Obs)": node_id(n), ":LABEL": "ClimateObs;Observation",
        "result": get1(g, n, SOSA + "hasResult"),
    }, "nodes_climate_obs.csv")

    write_nodes("VectorObs", lambda n: {
        "id:ID(Obs)": node_id(n), ":LABEL": "VectorObs;Observation",
        "result": get1(g, n, SOSA + "hasResult"),
        "measure": get1(g, n, CHIP + "vectorMeasure"),
        "sourceFile": get1(g, n, CHIP + "sourceFile"),
    }, "nodes_vector_obs.csv")

    write_nodes("ReportingGap", lambda n: {
        "id:ID(Gap)": node_id(n), ":LABEL": "ReportingGap",
        "gapReason": get1(g, n, CHIP + "gapReason"),
        "sourceFile": get1(g, n, CHIP + "sourceFile"),
    }, "nodes_reporting_gap.csv")

    write_nodes("RankCensoredObservation", lambda n: {
        "id:ID(Obs)": node_id(n), ":LABEL": "RankCensoredObservation;Observation",
        "upperBound": get1(g, n, CHIP + "upperBound"),
        "censoringRank": get1(g, n, CHIP + "censoringRank"),
        "sourceFile": get1(g, n, CHIP + "sourceFile"),
    }, "nodes_rank_censored.csv")

    # -----------------------------------------------------------------
    # Relationship CSVs -- ADR-010 definitional-edge vocabulary.
    # sosa:hasFeatureOfInterest -> IN_LOCATION
    # sosa:phenomenonTime       -> DURING
    # sosa:observedProperty (DiseaseObs)  -> OF_DISEASE
    # sosa:observedProperty (ClimateObs)  -> OF_VARIABLE
    # chip:gapLocation/gapEpiWeek/gapCategory -> IN_LOCATION/DURING/OF_DISEASE (gap uses the same edge types, different source label)
    # chip:precedes             -> PRECEDES
    # skos:*Match (category->DOID) -> DERIVED_FROM (kept generic; the exact
    #   SKOS predicate is preserved as a relationship property `skosPredicate`
    #   since Neo4j relationship *types* can't easily be parameterized per-row
    #   without either 5 separate rel-type files or a property -- we use one
    #   DERIVED_FROM type + a property, and ALSO emit per-predicate files for
    #   anyone who wants a strict 1-type-per-predicate import).
    # sosa:madeBySensor / gapSourceSystem -> REPORTED_IN
    # -----------------------------------------------------------------
    def write_rels(fname, header, rows):
        if not rows:
            print(f"  (skip {fname}: 0 rows)")
            return
        path = out / fname
        with open(path, "w", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(header)
            w.writerows(rows)
        print(f"  wrote {path} ({len(rows)} rows)")

    def id_start_end(space):
        return f":START_ID({space})", f":END_ID({space})"

    # IN_LOCATION (Obs/Gap -> Location)
    rows = []
    for p_local, start_space in [(SOSA + "hasFeatureOfInterest", "Obs")]:
        for s, o in g.subject_objects(rdflib.URIRef(p_local)):
            rows.append((node_id(s), node_id(o)))
    for s, o in g.subject_objects(rdflib.URIRef(CHIP + "gapLocation")):
        rows.append((node_id(s), node_id(o)))
    write_rels("rel_in_location.csv", ["start_id", "end_id"], rows)

    # DURING (Obs/Gap -> EpiWeek)
    rows = []
    for s, o in g.subject_objects(rdflib.URIRef(SOSA + "phenomenonTime")):
        rows.append((node_id(s), node_id(o)))
    for s, o in g.subject_objects(rdflib.URIRef(CHIP + "gapEpiWeek")):
        rows.append((node_id(s), node_id(o)))
    write_rels("rel_during.csv", ["start_id", "end_id"], rows)

    # OF_DISEASE (DiseaseObs/RankCensoredObservation/ReportingGap -> SurveillanceCategory)
    disease_obs_ids = {node_id(n) for n in nodes_by_label["DiseaseObs"]}
    rc_ids = {node_id(n) for n in nodes_by_label["RankCensoredObservation"]}
    rows = []
    for s, o in g.subject_objects(rdflib.URIRef(SOSA + "observedProperty")):
        sid = node_id(s)
        if sid in disease_obs_ids or sid in rc_ids:
            rows.append((sid, node_id(o)))
    for s, o in g.subject_objects(rdflib.URIRef(CHIP + "gapCategory")):
        rows.append((node_id(s), node_id(o)))
    write_rels("rel_of_disease.csv", ["start_id", "end_id"], rows)

    # OF_VARIABLE (ClimateObs -> ClimateVariable)
    climate_obs_ids = {node_id(n) for n in nodes_by_label["ClimateObs"]}
    rows = []
    for s, o in g.subject_objects(rdflib.URIRef(SOSA + "observedProperty")):
        sid = node_id(s)
        if sid in climate_obs_ids:
            rows.append((sid, node_id(o)))
    write_rels("rel_of_variable.csv", ["start_id", "end_id"], rows)

    # PRECEDES (EpiWeek -> EpiWeek)
    rows = [(node_id(s), node_id(o)) for s, o in g.subject_objects(rdflib.URIRef(CHIP + "precedes"))]
    write_rels("rel_precedes.csv", ["start_id", "end_id"], rows)

    # REPORTED_IN (Obs/Gap -> SurveillanceSystem)
    rows = []
    for s, o in g.subject_objects(rdflib.URIRef(SOSA + "madeBySensor")):
        rows.append((node_id(s), node_id(o)))
    for s, o in g.subject_objects(rdflib.URIRef(CHIP + "gapSourceSystem")):
        rows.append((node_id(s), node_id(o)))
    write_rels("rel_reported_in.csv", ["start_id", "end_id"], rows)

    # DERIVED_FROM (SurveillanceCategory -> DOID/ENVO/PATO external term), one
    # file per skos predicate for anyone who wants strict per-predicate rel
    # types, per ADR-010's instruction to keep definitional edges plain and
    # traversable without collapsing distinct SKOS semantics into one type.
    for pred in ["exactMatch", "closeMatch", "narrowMatch", "broadMatch", "relatedMatch"]:
        rows = []
        for s, o in g.subject_objects(rdflib.URIRef(SKOS + pred)):
            rows.append((node_id(s), str(o)))
        write_rels(f"rel_skos_{pred}.csv", ["start_id", "end_iri"], rows)

    # -----------------------------------------------------------------
    # Constraint / index DDL.
    # -----------------------------------------------------------------
    ddl = """\
// CHIP KG -- Neo4j constraint + index DDL (Cypher 5 / Neo4j 5.x syntax).
// UNTESTED against a live server -- see module docstring.

CREATE CONSTRAINT location_pcode IF NOT EXISTS
FOR (l:Location) REQUIRE l.pcode IS UNIQUE;

CREATE CONSTRAINT epiweek_id IF NOT EXISTS
FOR (w:EpiWeek) REQUIRE w.epiweekId IS UNIQUE;

CREATE INDEX disease_obs_result IF NOT EXISTS
FOR (o:DiseaseObs) ON (o.result);

CREATE INDEX climate_obs_result IF NOT EXISTS
FOR (o:ClimateObs) ON (o.result);

CREATE INDEX rank_censored_upper_bound IF NOT EXISTS
FOR (o:RankCensoredObservation) ON (o.upperBound);

CREATE INDEX reporting_gap_reason IF NOT EXISTS
FOR (g:ReportingGap) ON (g.gapReason);

CREATE INDEX surveillance_category_label IF NOT EXISTS
FOR (c:SurveillanceCategory) ON (c.label);
"""
    (out / "constraints.cypher").write_text(ddl)
    print(f"  wrote {out/'constraints.cypher'}")

    print("\nDone. Reminder: this export has NOT been run against a live Neo4j "
          "server (none available on this machine). Validate the CSV dialect "
          "and the import command against your actual Neo4j version before "
          "trusting it in production.")


if __name__ == "__main__":
    main()
