#!/usr/bin/env python3
"""Execute every labeled query in queries.sparql against the slice graph and
print real result rows (used to populate KG-REPORT.md -- never hand-typed)."""
import re
import sys
import time
from pathlib import Path

import rdflib

ROOT = Path(__file__).resolve().parents[2]
KG = ROOT / "pipeline" / "kg"

PREFIXES = """
PREFIX rdf:   <http://www.w3.org/1999/02/22-rdf-syntax-ns#>
PREFIX rdfs:  <http://www.w3.org/2000/01/rdf-schema#>
PREFIX skos:  <http://www.w3.org/2004/02/skos/core#>
PREFIX sosa:  <http://www.w3.org/ns/sosa/>
PREFIX time:  <http://www.w3.org/2006/time#>
PREFIX doid:  <http://purl.obolibrary.org/obo/DOID_>
PREFIX chip:  <https://chip.pcn.nu.edu.pk/ns/>
"""


def extract_queries(text):
    # Split on lines like "# QUERY_A" / "# QUERY_F_DIAGNOSTIC" markers.
    parts = re.split(r"^# (QUERY_[A-Z_]+)\s*$", text, flags=re.MULTILINE)
    # parts[0] is preamble; then alternating name, body
    out = {}
    for i in range(1, len(parts), 2):
        name = parts[i]
        body = parts[i + 1]
        # stop body at the next '# ---' banner or next QUERY marker (already split) or EOF
        body = re.split(r"\n# -{5,}", body)[0]
        out[name] = body.strip()
    return out


def main():
    text = (KG / "queries.sparql").read_text()
    queries = extract_queries(text)
    print(f"Found {len(queries)} labeled queries: {list(queries.keys())}\n")

    g = rdflib.Graph()
    t0 = time.time()
    g.parse(KG / "out" / "chip-kg.ttl", format="turtle")
    print(f"Loaded slice graph: {len(g)} triples in {time.time()-t0:.1f}s\n")

    for name, body in queries.items():
        print(f"===== {name} =====")
        full = PREFIXES + "\n" + body
        try:
            t1 = time.time()
            res = g.query(full)
            rows = list(res)
            dt = time.time() - t1
            print(f"vars: {res.vars}")
            print(f"{len(rows)} rows in {dt:.2f}s")
            for r in rows[:25]:
                print("  ", tuple(str(x) for x in r))
        except Exception as e:
            print(f"ERROR: {e}")
        print()


if __name__ == "__main__":
    main()
