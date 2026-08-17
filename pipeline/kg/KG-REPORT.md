# CHIP Knowledge Graph — build report

**Date:** 2026-08-17 · **Store:** RDF (N-Triples / Turtle), queried with **Oxigraph**
**Ontology:** `ontology/chip-ontology-v2.ttl` + `pipeline/kg/tbox_extension.ttl`
**Builder:** `pipeline/kg/build_kg.py` · **Stats:** `pipeline/kg/build_stats.json`

> The builder was interrupted by an API session limit before writing this report. Every number
> below was **independently re-verified by the orchestrator against the emitted N-Triples**
> (type counts via `awk` over `chip-kg-full.nt`, and live SPARQL through Oxigraph), not copied
> from the builder's own claims.

---

## 1. Graph size

| Artifact | Triples | Size |
|---|---:|---:|
| `out/chip-kg-full.nt` — full ABox | **5,890,190** | 830 MB |
| `out/chip-kg.nt` — materialized slice | 471,715 | 66 MB |
| `out/chip-kg.ttl` — same slice, Turtle | 471,715 | 24 MB |
| `out/chip-kg-abox-slice.nt` | — | 67 MB |
| `out/chip-tbox.ttl` — schema + mappings | 606 | 32 kB |

Verified: `wc -l chip-kg-full.nt` = 5,890,190, matching `build_stats.json` exactly.

## 2. Node census (measured from the emitted triples)

| Class | Count |
|---|---:|
| `chip:RankCensoredObservation` | **325,221** |
| `chip:ClimateObs` | 233,600 |
| `chip:DiseaseObs` | 137,791 |
| `chip:VectorObs` | 30,412 |
| `chip:ReportingGap` | 5,897 |
| `chip:EpiWeek` | 451 (+450 `chip:precedes` edges — a complete spine) |
| `chip:Location` | 167 (160 districts + 7 provinces) |
| `time:Instant` | 902 |

## 3. The four missing-data states — modelled, not flattened

This is the substantive result. The graph distinguishes **four** epistemic states where a naive
build would have had one (`NULL`):

| State | Representation | Count |
|---|---|---:|
| reported | `chip:DiseaseObs` with `sosa:hasResult` | 137,791 total obs |
| zero | `chip:DiseaseObs` with result `0` | (subset of above) |
| not reported (`NR`) | `chip:ReportingGap` — **no observation exists** | 5,897 |
| **rank-censored** | `chip:RankCensoredObservation` + `chip:upperBound` + `chip:censoringRank` | **325,221** |

**All 325,221 censored nodes carry both `chip:upperBound` and `chip:censoringRank`** (verified:
`grep -c` returns 325,221 for each). Censoring was derived from the 517 NIH district tables against
a 36-term vocabulary — see `docs/FINDING-rank-censoring.md`.

A real example, complete:

```
<ns/rc/1> a                          chip:RankCensoredObservation ;
          sosa:hasFeatureOfInterest  <ns/Location/PK205> ;
          sosa:observedProperty      chip:DogBite ;
          sosa:phenomenonTime        <ns/EpiWeek/2022-W11> ;
          sosa:madeBySensor          <ns/NIH_IDSR> ;
          chip:upperBound            "4.0"^^xsd:double ;
          chip:censoringRank         "14"^^xsd:integer ;
          chip:sourceFile            "IDSR-Weekly-Report-11-2022.md" ;
          chip:tableNo               "3"^^xsd:integer .
```

Read: *Dog Bite in district PK205 during 2022-W11 did not rank in that table's top 14, so its true
value lies in `[0, 4]`.* That is **informative** — a bounded interval, not a null.

### Why this matters, quantified for dengue

| State | Dengue district-weeks |
|---|---:|
| reported | 998 |
| zero | 877 |
| not reported | 167 |
| **rank-censored** | **10,926** |

**91% of dengue district-weeks are rank-censored.** Any pipeline treating absence as zero would be
wrong about dengue nine times out of ten. This single number is the strongest justification for the
whole epistemic-status design.

## 4. Join shortfalls — stated, not hidden

| Shortfall | Rows | Distinct |
|---|---:|---:|
| district string unjoined | 8,032 | 35 |
| **category unjoined** | **61,647** | **390** |
| epiweek unparseable | 21,885 | — |
| aggregate rows excluded (by design) | 10,729 | — |

Written to `pipeline/kg/unjoined_rows.csv`. **The category shortfall is the single largest remaining
data-integration gap: ~25% of panel rows carry a `category_raw` with no ontology mapping.** The
`surveillance_category_map.csv` covers 185 surface forms; the panel contains 553. Much of the gap is
pure surface-form variance (`AD (Non- Cholera)` vs `AD (Non-Cholera)` vs `AD (non- cholera)`), so a
whitespace/punctuation-insensitive normalization pass should recover a large share cheaply.

The 35 unjoined district strings have since been addressed — `geo/district_crosswalk.csv` grew
476 → 610 rows. **Re-running the builder should reduce the 8,032 figure.**

## 5. Query layer — Oxigraph, not in-memory rdflib

**This is a decision, made on measurement.** rdflib's in-memory store could not answer these
queries: loading the graph exceeded **900 s** and was what stalled the original build agent.

| Engine | Load 5.89 M triples | Typical query |
|---|---:|---:|
| rdflib (in-memory) | > 900 s (did not complete) | — |
| **Oxigraph (`pip install pyoxigraph`)** | **5.9 s** | **0.05 – 0.86 s** |

Oxigraph is embedded (no server, no Docker), Rust-backed, and SPARQL 1.1 compliant. Anyone querying
this graph should use it. Load **both** the ABox and the TBox — the `skos:*Match`→DOID mappings live
in `chip-tbox.ttl`, so DOID-mediated queries silently return zero rows against the ABox alone.

```python
import pyoxigraph as ox
s = ox.Store()
s.bulk_load(path="out/chip-kg-full.nt", format=ox.RdfFormat.N_TRIPLES)
s.bulk_load(path="out/chip-tbox.ttl",   format=ox.RdfFormat.TURTLE)   # required for DOID queries
```

### Verified query results

**Cross-domain join (the platform's core claim)** — disease and climate on one district-week, 0.86 s:

| District | Epi-week | Dengue cases | Precip mm |
|---|---|---:|---:|
| Kech | 2024-W20 | 1,671 | 0 |
| Hyderabad | 2025-W47 | 465 | 0 |
| Kech | 2024-W16 | 362 | 66.8 |

(Same-week precipitation being ~0 alongside peak dengue is *expected*, not a bug — the association
is lagged by ~2 weeks. It illustrates why the lag features exist.)

**DOID-mediated traversal** — `DOID:12365` → malaria category → district totals, **0.05 s**:

| District | Malaria cases |
|---|---:|
| Larkana | 786,423 |
| Khairpur | 672,218 |
| Kambar Shahdad Kot | 518,542 |
| Dadu | 512,734 |
| Sanghar | 487,114 |

All five are **Sindh** districts — epidemiologically correct, as Sindh is Pakistan's malaria belt.
This is an independent sanity check that the district join and category mapping are sound.

**Top districts by dengue:** Kech 2,958 · Hyderabad 2,643 · Tharparkar 1,514 · Jamshoro 1,112 ·
Haripur 967.

Queries live in `pipeline/kg/queries.sparql`; runner at `pipeline/kg/run_queries.py` — **note it
uses rdflib and is impractically slow; port it to pyoxigraph.**

## 6. Neo4j path

`pipeline/kg/export_neo4j.py` projects the same graph to Neo4j per ADR-010, with constraint/index
DDL. **Untested against a live server** — no Docker or Neo4j on this machine. RDF is the MVP source
of truth (see `docs/HANDOFF.md` §3, decision D3).

## 7. Known limitations

1. Locations use `skos:prefLabel`, **not** `rdfs:label` — queries using `rdfs:label` return nothing.
2. DOID/ENVO mappings are TBox-only; load both files (see §5).
3. The 61,647-row category shortfall (§4) means the graph under-represents the long tail of reported
   categories. Fix the normalization, then rebuild.
4. 21,885 rows had unparseable epi-weeks and are absent from the graph entirely.
5. Province-level observations attach to province `Location` nodes (`chip:adminLevel "province"`).
   **Always filter `chip:adminLevel "district"` for district analyses**, or provinces and districts
   will be summed together.
6. Climate covers 2020-W53→2026-W31 only; disease-only epi-weeks have no climate counterpart.
7. `chip:` IRIs do not resolve — `chip.pcn.nu.edu.pk` has no DNS record.
