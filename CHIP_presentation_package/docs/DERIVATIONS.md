# CHIP — Derivations and Departures

**What we adopted, where it came from, what we changed, and why.**

Compiled 2026-08-20. Every external identifier in this document was verified against a live
source during the work; the verification method is named in each entry so it can be repeated.

This document exists because the platform now differs from `docs/architecture_v1/` in ways that
are deliberate but not self-evident. Anyone reading the architecture docs alone would not find
`chip:SurveillanceCategory`, `chip:RankCensoredObservation`, or a SOSA backbone, and would
reasonably ask where they came from.

---

## Part I — The ontology

### I.1 What the original design specified

`architecture_v1/architecture/subsystems/04-knowledge-graph-rag.md` §1.1 defines a **bespoke
property-graph vocabulary**: a canonical/dimension layer (`Disease`, `Symptom`,
`ClimateVariable`, `Location`, `EpiWeek`, `Organization`) over a reified fact layer
(`DiseaseObs`, `ClimateObs`, `HazardEvent`, `MediaSignal`, `Assertion`, `Evidence`,
`Document`, `AlertRisk`, `RiskModel`).

Two properties of that design matter here:

1. **`Disease` is keyed on `icd10`** — "Climate-sensitive disease (dengue, malaria, cholera,
   ARI…), natural key `icd10` (or curated `disease_code`)".
2. **Nothing is grounded in an external ontology.** Every label is invented for CHIP. The design
   is coherent and well-reasoned, but it is a private vocabulary: no term in it can be resolved,
   cited, or aligned with anything outside the project.

The `Assertion` layer — n-ary reified claims carrying `status ∈ {observed, statistical,
hypothesized, refuted}` — is genuinely good design and **we kept it unchanged**. The departures
below concern the canonical layer only.

### I.2 The first finding that forced a change

Before adopting anything, we tested whether the original design could actually name what
Pakistan reports.

**Method.** Direct queries against the EBI Ontology Lookup Service (OLS4) restricted to the
Disease Ontology: `https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=doid`.

**Result.** DOID returns **zero results** for `ILI`, `SARI`, `AWD`, `AFP`, `AD (Non-Cholera)`
and `Dog Bite`. Meanwhile all 22 *etiologically defined* conditions map cleanly
(`DOID:12365` malaria, `DOID:12205` dengue, `DOID:12287` CCHF, and so on).

This is not a defect in DOID. The Disease Ontology is, by design, a nosology of
etiologically-defined diseases; it has no case-definition or syndromic-surveillance layer. Both
DO methods papers were read to confirm this is intentional rather than an omission — neither
discusses syndromic surveillance at all.

**The corroborating evidence is in the source data itself.** The IDSR bulletins state plainly:

> "All reported cases in this report are suspected cases."

So the reporting vocabulary mixes three different kinds of thing:

| Kind | Examples | Can DOID name it? |
|---|---|---|
| Disease (etiologically defined) | Malaria, Dengue, Measles, Diphtheria | Yes |
| **Syndrome (clinical presentation, no etiology)** | ILI, SARI, AD (Non-Cholera), AWD | **No** |
| **Surveillance construct** | AFP (polio surveillance), Dog Bite (rabies proxy) | **No** |

**Consequence.** Keying `Disease` on ICD-10, as the original design does, would assert confirmed
etiology that the source explicitly disclaims. Recording a suspected acute-watery-diarrhoea
presentation as `ICD-10 A00 cholera` is not a modelling shortcut — it is a false clinical claim.

### I.3 What we adopted: W3C SSN/SOSA

**Source.** *Semantic Sensor Network Ontology*, W3C Recommendation, 19 October 2017.
<https://www.w3.org/TR/vocab-ssn/>

**Why this and not something else.** Three reasons, in order of weight:

**(a) It makes the platform's central claim structural rather than rhetorical.** CHIP asserts
that climate and health can be integrated. Under the original design that integration is a join
between two separately-invented tables. Under SOSA both are literally the same kind of thing —
*a value of a property, of a feature, at a time, produced by a procedure*:

> **sosa:Observation** — "Act of carrying out an (Observation) Procedure to estimate or calculate
> a value of a property of a FeatureOfInterest. Links to a Sensor to describe what made the
> Observation and how; links to an ObservableProperty to describe what the result is an estimate
> of, and to a FeatureOfInterest to detail what that property was associated with."
> — §4.3.2.2

A rainfall reading and a dengue count become two instances of one pattern. "Give me everything
observed in this district in this epi-week" is then a single query shape returning both domains,
which is exactly what the Knowledge Graph screen's Observation-anatomy view now demonstrates.

**(b) It solves the revision-tracking problem for free.** ADR-015 Part B sets out to instrument
"vintage" — the distinction between when cases occurred and when they were reported — by hand.
SOSA already distinguishes these:

> **sosa:phenomenonTime** — "The time that the Result of an Observation … applies to the
> FeatureOfInterest. **Not necessarily the same as the resultTime.**"

Since NIH bulletins reprint three retrospective columns (`W7 | W8 | W9`), the same epi-week is
reported repeatedly by successive bulletins. Under SOSA those are three Observations sharing a
`phenomenonTime` and differing in `resultTime`. The vintage record falls out of the standard
instead of needing a bespoke mechanism.

**(c) It admits non-instrument sensors, which we need.** A district surveillance office is not a
device. The spec licenses this explicitly — a Sensor is a *"Device, agent (including humans), or
software (simulation) involved in, or implementing, a Procedure"*, and the spec itself offers
"the human eyes" as an example. So `sosa:madeBySensor` can carry NIH IDSR, DHIS2, PITB-DSS and
an ERA5 reanalysis pipeline without inventing a parallel vocabulary for "things that produce
numbers without being instruments."

**What we did not take.** SSN's deployment/platform machinery (`ssn:Deployment`,
`ssn:System`, `ssn:hasSubSystem`) is used sparingly or not at all — it models sensor
installations, which we do not track.

### I.4 What we improvised: `chip:SurveillanceCategory`

This is **the one genuinely novel class in the ontology**, and §I.2 is its justification.

```
chip:SurveillanceCategory  ⊑ sosa:ObservableProperty
├── chip:DiseaseCategory      — etiologically named, but reported as SUSPECTED
├── chip:SyndromicCategory    — defined by clinical presentation, no etiology
└── chip:ExposureCategory     — an exposure event, not an illness
```

It subclasses `sosa:ObservableProperty` rather than standing alone, so it inherits the
observation backbone. It carries `chip:caseDefinition` (verbatim from the source protocol),
`chip:confirmationStatus`, `chip:reportedBy`, and `chip:reportedAs` (every observed surface
form).

**Before minting it, we checked whether an existing syndromic ontology could be reused.**

**Candidate: SSO / ESSO (Syndromic Surveillance Ontology, McGill).**
`http://surveillance.mcgill.ca/projects/sso/ontology.html`

This was investigated twice. The first attempt failed to reach the host and the finding was
recorded as unresolved rather than as a verdict. The second attempt reached it via direct
`curl` (HTTP 200, confirmed 2026-08-17) and **downloaded the actual artifact**:
`SyndromeDefinitions.owl`, 1,058,971 bytes of RDF/XML, authored in Protégé 3.4.1. It does
contain what we needed — three top classes (`Syndrome`, `ClinicalCondition`,
`ClinicalConcept`), a `hasSensitiveDefinition` / `isInSensitiveDefinitionOf` property pair, and
a real `InfluenzaLikeIllnessSyndrome` class (36 references in the file).

**We still did not adopt it, and the reason is governance, not availability:**

- Its base IRI is a named researcher's personal path on a faculty server
  (`medicine.mcgill.ca/epidemiology/buckeridge/syndromes.owl#`). It is not a PURL, not an OBO
  Foundry registration, not under `obolibrary.org`. Nothing prevents that path disappearing in
  the next server reorganisation — unlike `purl.obolibrary.org/obo/DOID_*`, which resolves
  through a redirect layer independent of any single host.
- No licence metadata. No evidence of maintenance since roughly 2009.
- Asserting a SKOS edge to an unlicensed, non-PURL, single-host IRI would import exactly the
  class of fragile external dependency that **ADR-006 already rejected GADM identifiers for**.
  Making that mistake in the health dimension having avoided it in the spatial one would be
  incoherent.

So `chip:SurveillanceCategory` and `chip:ILI` are minted deliberately, on the evidence that the
alternative was inspected and found unsafe to depend on — not because "the site was down."

### I.5 How we bind to DOID: SKOS, never `owl:equivalentClass`

**Source (precedent).** Schriml LM, Munro JB, Schor M, et al. "The Human Disease Ontology 2022
update." *Nucleic Acids Research* 2022;50(D1):D1255–D1261.
DOI [10.1093/nar/gkab1063](https://doi.org/10.1093/nar/gkab1063) · PMCID PMC8728220

That paper records the DO project's own practice:

> "We introduced the use of Simple Knowledge Organization System (SKOS) mapping terms
> (skos:narrowMatch, skos:exactMatch and skos:broadMatch) to express mapping relationships"

**So CHIP is following the source ontology's own mechanism, not inventing one.** This matters:
using `owl:equivalentClass` would assert logical identity, which is false for every syndromic
category — and for the etiological ones too, since the source reports *suspected* cases.

The mapping predicate encodes a real epistemic distinction:

| IDSR category | Kind | Predicate | Target | Reasoning |
|---|---|---|---|---|
| Malaria | Disease | `skos:exactMatch` | `DOID:12365` | same concept, though reported as suspected |
| Dengue | Disease | `skos:exactMatch` | `DOID:12205` | as above |
| **AWD (S. Cholera)** | Syndromic | `skos:narrowMatch` | `DOID:1498` | cholera is **one cause** of acute watery diarrhoea |
| **AD (Non-Cholera)** | Syndromic | `skos:relatedMatch` | `DOID:13250` | explicitly *excludes* cholera |
| **AFP** | Syndromic | `skos:narrowMatch` | `DOID:4953` | polio is one cause of acute flaccid paralysis |
| **ILI** | Syndromic | `skos:relatedMatch` | `DOID:8469` | **no DOID equivalent exists** |
| **SARI** | Syndromic | `skos:relatedMatch` | `DOID:8469` | ⚠ see the trap below |
| **Dog Bite** | Exposure | `skos:relatedMatch` | `DOID:11260` | an exposure, not an illness |

> ### ⚠ The SARI trap
> "SARI" (Severe Acute Respiratory **Infection**, a generic clinical syndrome) and "SARS"
> (`DOID:2945`, a specific coronavirus disease) differ by one letter and are unrelated. Any
> fuzzy string match over the disease vocabulary will make this error. The mapping is asserted
> as `skos:relatedMatch` to influenza, never `exactMatch` to `DOID:2945`, and a regression test
> guards it. During verification we confirmed directly that `DOID:2945` really is "severe acute
> respiratory syndrome" and is distinct from anything we map SARI to.

**Verification of every identifier.** All 18 DOID IDs asserted in the design were checked by
**term-by-IRI lookup**, not fuzzy search:
`https://www.ebi.ac.uk/ols4/api/ontologies/doid/terms/<double-URL-encoded-IRI>`.
Each label matched and each term had `is_obsolete: false`. **Zero errors were found.** A further
17 IDs were added under the same method (meningitis `DOID:9471`, pneumonia `DOID:552`,
tuberculosis `DOID:399`, anthrax `DOID:7427`, tetanus `DOID:11338`/`13521`, hepatitis A–E,
Nipah, Zika, COVID-19, mumps, and PAM/*Naegleria* `DOID:0050242`).

### I.6 ICD-10 becomes derived, not primary

The original design keys `Disease` on ICD-10. We inverted that: **ICD-10 is now a derived
attribute of the DOID mapping.**

**Verified rather than assumed.** Querying the OLS4 term endpoint and inspecting `obo_xref` for
`DOID:12365` (malaria) returns:

```json
"obo_xref": [
  {"database": "ICD10CM", "id": "B54"},
  {"database": "ICD9CM",  "id": "084"},
  {"database": "MESH",    "id": "D008288"},
  {"database": "SNOMEDCT_US_2025_09_01", "id": "154374002"},
  {"database": "UMLS_CUI", "id": "C0024530"}
]
```

Spot-checked further: `DOID:12205` dengue → `ICD10CM:A90`; `DOID:1498` cholera → `ICD10CM:A00`;
`DOID:4953` poliomyelitis → `ICD10CM:A80`; `DOID:8469` influenza → `ICD10CM:J11.1`.

**Two findings, one of them a correction:**

1. The extraction is trivially programmable — `xrefs.filter(database == "ICD10CM")` — so no
   separate ICD curation is needed.
2. **The field is `ICD10CM`, not `ICD10`.** DOID cross-references the *US Clinical
   Modification*, not WHO ICD-10. These are not interchangeable: ICD-10-CM is a US-specific
   extension with finer granularity and different codes in places. Since subsystem 01 keys
   `dim_disease` on ICD-10 for a **Pakistani** health system that follows WHO ICD-10, this
   distinction has to be surfaced rather than silently absorbed.

### I.7 Environmental terms: ENVO, with two honest gaps

**Source.** The Environment Ontology, queried live via OLS4 on 2026-08-17, using both fuzzy
search and exact term-by-IRI lookup.

| CHIP concept | ENVO ID | Label | Note |
|---|---|---|---|
| Flood | `ENVO:01000710` | flood | clean match |
| Drought | `ENVO:1000745` | drought | ⚠ **7 digits, no leading zero** |
| Standing water | `ENVO:03501370` | stagnant water | best-fit, see below |
| Precipitation | `ENVO:01001363` | volume of hydrological precipitation | quantity, not process |
| Air temperature | `ENVO:09200001` | temperature of air | clean match |
| **Heat wave** | — | — | **genuine gap** → `chip:HeatWaveEvent` |
| **Relative humidity** | — | — | **genuine gap** → `PATO:0015009` as `closeMatch` only |

Four decisions in that table deserve their reasoning stated:

**The drought ID is a trap.** `ENVO:1000745` has seven digits and no leading zero.
`ENVO:01000745` — the zero-padded form anyone would naturally write — is a **different term**,
"area of perennial snow". Both IRIs were looked up directly to confirm. Do not zero-pad.

**"Standing water" resolved to "stagnant water", deliberately.** A literal search for "standing
water" returns unrelated ecosystem terms (wet meadow, estuarine layers). `ENVO:03501370` was
chosen over the more literal `ENVO:01000871` "puddle of water" (retained as `skos:narrowMatch`)
because its definition explicitly names the property we care about: *"A liquid water which has
no current or flow and is **susceptible to contamination by pathogens or pathogenic vectors**."*
That is precisely the standing-water → Aedes-breeding link in the causal chain.

**Precipitation is bound to the quantity, not the process.** `ENVO:01001363` ("the volume of
water which has fallen") was chosen over `ENVO:01000875` "precipitation process" because SOSA's
`ObservableProperty` pattern wants a measurable quantity. Binding a process class where a
quantity belongs would break the observation pattern.

**Heat wave is a real ontology gap, confirmed exhaustively.** `heat wave`, `heatwave`,
`extreme heat event` and `hot spell` all return zero results against ENVO.
`ENVO:01000318` "extreme high temperature environment" was checked and **rejected**: its
definition fixes an 80 °C threshold, so it models industrial and geothermal habitats, not
ambient meteorological heat waves. SNOMED CT does have "Heatwave" (`1287960006`) — but it is not
used, because DO's own methods paper (Bello 2018) flags SNOMED CT's non-US licensing as a reuse
risk, which is directly material for a Pakistan-based platform. Fallback: `chip:HeatWaveEvent`,
minted, with **no** false `exactMatch`.

### I.8 The class the sources could not give us: `chip:RankCensoredObservation`

This has **no external precedent**. It was derived from the data.

**The observation.** NIH IDSR district tables carry the caption *"District-wise distribution of
**most frequently reported** suspected cases"*. Measured across the corpus: **409 of 517** NIH
district tables contain exactly ten disease columns. They are a **top-10 ranking, not a census**.
Corroboration: dengue appears in only **62 of 517** such tables (12%), despite being nationally
notifiable and under continuous surveillance.

**Why this needed a new class.** The platform already distinguished three states —
`reported`, `zero`, `not_reported` (`NR`). Rank-censoring is a **fourth**, and it is not the same
as any of them:

| State | What happened | Representation |
|---|---|---|
| `reported` | a value was published | `chip:DiseaseObs` with a result |
| `zero` | published as literally 0 | `chip:DiseaseObs`, result 0 |
| `not_reported` | **the district failed to report** | `chip:ReportingGap` — no observation exists |
| **`rank_censored`** | **the district *did* report; the publication truncated the table** | `chip:RankCensoredObservation` |

The distinction between the last two is causal, not cosmetic: one is a failure of the reporting
district, the other a formatting decision by the publisher. Folding them together would
misattribute responsibility and destroy information.

**And it is informative, not merely absent.** A rank-censored cell is **interval-censored**: the
true value lies in `[0, value of the lowest-ranked disease in that table]`. We know a genuine
upper bound. The class therefore carries `chip:upperBound` and `chip:censoringRank`. A real
instance from the graph:

```turtle
<ns/rc/1> a                          chip:RankCensoredObservation ;
          sosa:hasFeatureOfInterest  <ns/Location/PK205> ;
          sosa:observedProperty      chip:DogBite ;
          sosa:phenomenonTime        <ns/EpiWeek/2022-W11> ;
          chip:upperBound            "4.0"^^xsd:double ;
          chip:censoringRank         "14"^^xsd:integer ;
          chip:sourceFile            "IDSR-Weekly-Report-11-2022.md" .
```

Read: *Dog Bite in district PK205 during 2022-W11 did not rank in that table's top 14, so its
true value lies in [0, 4].* That is a bounded interval with provenance, not a null.

**Why this matters more than any other item in this document.** For dengue: 998 reported, 877
zero, 167 not-reported, and **10,926 rank-censored — 91%**. Any pipeline treating absence as
zero is wrong about dengue nine times in ten, and the bias is worst exactly where a disease is
emerging from a low baseline, which is the signal an early-warning platform exists to detect.
It also means every association measured on observed rows is a **lower bound**.

---

## Part II — Departures outside the ontology

### II.1 Climate source: Open-Meteo ERA5, not the on-disk GRIB

**Original.** `00-ARCHITECTURE-OVERVIEW.md` names "Open-Meteo/ERA5" as the intended climate
source but no acquisition was ever implemented.

**What was actually on disk.** 2.1 GB of ECMWF operational analysis (`ec.oper.an.sfc`,
redistributed via NCAR GDEX dataset `d113001`) — seven days, global coverage, three variables:
`2t` (2 m temperature), `2d` (2 m dewpoint), `skt` (skin temperature).

**Why we rejected it.** It contains **no precipitation variable**. The platform's flagship causal
chain is rainfall → standing water → Aedes breeding → dengue. A climate source without
precipitation cannot support the platform's central scientific claim. It is also seven days of
global data where we need six years of one country.

**What we adopted.** The Open-Meteo ERA5 archive API — free, keyless, daily resolution, coverage
back to 1940, verified working from this machine before committing:

```
https://archive-api.open-meteo.com/v1/archive
  ?latitude=..&longitude=..&start_date=..&end_date=..
  &daily=precipitation_sum,temperature_2m_max,temperature_2m_min,relative_humidity_2m_mean
  &timezone=Asia%2FKarachi
```

**How we validated it.** Not by trusting the API, but by checking the physics. Mean weekly
precipitation peaks in **July at 30.7 mm**, troughs in Nov–Dec at 3.5–4.0 mm. By province,
monsoon (Jul–Sep) vs dry (Nov–Feb): Sindh 21.0 / 0.9 · Punjab 25.3 / 3.9 · Balochistan
10.4 / 3.2 (driest) · KP 29.1 / 13.5 · AJK 34.7 / 18.0 · GB 25.3 / 16.6. Balochistan being
driest, Sindh swinging 23-fold, and AJK/GB retaining winter precipitation from western
disturbances are all correct for Pakistan. A pipeline error would not reproduce that pattern.

The GRIB sample is retained as a **format reference only**, documented as such.

### II.2 Spatial keys: COD-AB retained, provisional codes minted

**Original.** ADR-006 already decided this correctly: OCHA COD-AB admin-2 P-codes are canonical;
GADM is rejected as a key because its identifiers are unstable across versions; GADM and
geoBoundaries serve as geometry and alternate-name sources only. **We changed nothing here** —
this entry exists to record that the decision was tested and held.

**What we added.** Four districts appear in the bulletins but postdate the boundary vintage
(`COD-AB v01, valid_on 2022-09-09`): Hub (split from Lasbela), Surab (from Khuzdar), and South
Waziristan Upper and Lower (post-FATA-merger splits). Together they carry ~3,800 rows.

**The improvisation, and why it takes this form.** Provisional codes use a **parent-plus-letter**
scheme — `PK217A` is the child of Lasbela `PK217` — rather than the next free number.
Minting `PK236` would look official and would **silently collide** the day OCHA assigns that
code to a different district. The suffix form cannot collide with numeric COD-AB codes and
encodes the parent lineage in the key itself. `source_of_truth` and `boundary_vintage` both say
"CHIP provisional / NOT an official COD-AB P-code".

**A related judgement.** `SWA` was **not** made a new district. The panel shows `NWA` (2023–24)
is an abbreviation of North Waziristan, which appears spelled out from 2024 — and `SWA`
(2023–24) → `SWU` / "South Waziristan (Upper)" (2025–26) follows the same
abbreviation-then-expansion pattern, with `SWA` and `SWU` never co-occurring in any of 119
files. So `SWA` denotes South Waziristan **Agency**, the pre-split whole, and maps to the
existing `PK530`. It is flagged `needs_review` because the inference is by symmetry rather than
by an authoritative statement.

### II.3 Query engine: Oxigraph, not in-memory rdflib

**Not a design change — a measurement.** rdflib exceeded **900 seconds** loading the 6.14M-triple
graph and never completed; a single three-week lag query took **576 seconds**. Oxigraph loads the
same graph in **5.9 s** and answers queries in 0.05–0.9 s.

The lag query is not an exotic case — it is *the* query the platform exists to answer, and it is
the one rdflib handles worst, because walking the `chip:precedes` epi-week spine plus a
two-domain join degenerates into nested loops with no index.

### II.4 Storage: RDF now, Neo4j as an exporter

**Original.** ADR-001 and ADR-010 specify Neo4j.

**Departure, and its honest status.** The MVP is built on RDF because the ontology is RDF-native
(SOSA, SKOS and DOID are all RDF) and because no Docker is available on the development machine.
A Neo4j exporter exists and is written to ADR-010's contract, but **has never been run against a
live server**. This is flagged as an open decision (D-1 in the issues register), not presented as
settled.

### II.5 Interface: Carbon, Tailwind, Cytoscape

**Original.** Subsystem 06 §3.1 chose Ant Design 5, partly for its first-class RTL support
(`ConfigProvider direction="rtl"`) with Urdu in mind, and Apache ECharts for charts.

**Departure.** IBM Carbon on the project lead's instruction, later restyled in Tailwind with a
second Fluent 2 personality. The **cost is real and was not hidden**: Carbon's RTL support is
weaker than AntD's, so Urdu now requires manual CSS-logical-property discipline. Whether Urdu is
a graded requirement is an open question (D-5).

**Cytoscape.js** replaced a hand-rolled d3-force renderer for the knowledge-graph screen — but
the renderer was only half the problem. The API originally projected **four** edge types
(`REPORTS`, `MEASURES`, `OBSERVED_IN`, `REPORTS_FOR`), of which `REPORTS` dominated: the default
view was 41 nodes and 40 edges, all `REPORTS`. That is a bipartite co-occurrence mesh; no layout
could make it informative. The fix was to project the semantic structure the store already held —
SKOS mappings, `subClassOf`, `precedes`, the SOSA observation pattern, provenance — and *then*
render it with typed shapes and epistemic line styles.

### II.6 An added source: the news corpus

**Original.** ADR-013 commits the news layer to NAaaS, the group's previous NRPU project.

**What we added.** `geonews.db` — 10,807 Pakistani TV news items with transcripts and English
translations, 2023-04 to 2026-07, with 2,740 flood, 672 monsoon and 151 dengue mentions,
overlapping the surveillance window exactly. An earlier survey had judged it irrelevant; that
verdict was overturned on inspection.

**Status, stated plainly.** It is adopted as an available corpus, **not** as a replacement for
NAaaS. Its own LLM extraction pipeline processed 2,051 videos and persisted **zero** rows — a
silent failure, so it is unfinished work rather than a completed asset. Copyright and platform
terms for scraped broadcast transcripts remain an open governance question (G-2).

---

## Part III — What we kept unchanged

Recording this matters as much as recording departures: most of the architecture survived.

- **ADR-005** canonical grain and provenance — the district × epi-week panel is exactly as
  specified.
- **ADR-006** COD-AB as canonical spatial key, GADM rejected as a key — tested and upheld.
- **ADR-008** WHO/ISO Monday-start epi-weeks, `YYYY-Www`.
- **ADR-015** boundary versioning — every Location carries `boundaryVintage`; the four
  provisional districts are precisely the case this ADR anticipated.
- **Subsystem 04's Assertion/Evidence/Document layer** — reified, epistemic-status-bearing,
  evidence-linked, unchanged.
- **ADR-001's modular-monolith serving core** — the backend is one FastAPI application with
  thin routers over services.

---

## References

**Standards and specifications**
- W3C. *Semantic Sensor Network Ontology.* W3C Recommendation, 19 October 2017.
  <https://www.w3.org/TR/vocab-ssn/> — observation backbone; `sosa:Observation` §4.3.2.2,
  `sosa:ObservableProperty` §4.3.2.1.
- W3C. *SKOS Simple Knowledge Organization System.* <https://www.w3.org/TR/skos-reference/> —
  cross-vocabulary mapping predicates.

**Ontologies**
- Human Disease Ontology. <https://www.disease-ontology.org/do/> · CC0 ·
  IRIs `http://purl.obolibrary.org/obo/DOID_*`
- Environment Ontology (ENVO), via OBO Foundry PURLs.
- EBI Ontology Lookup Service (OLS4) — the verification instrument for every identifier:
  `https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=<ont>` and
  `https://www.ebi.ac.uk/ols4/api/ontologies/<ont>/terms/<double-URL-encoded-IRI>`

**Papers**
- Bello SM, Shimoyama M, Mitraka E, Laulederkind SJF, Smith CL, Eppig JT, Schriml LM.
  "Disease Ontology: improving and unifying disease annotations across species."
  *Disease Models & Mechanisms* 2018;11(3):dmm032839.
  DOI [10.1242/dmm.032839](https://doi.org/10.1242/dmm.032839) · PMCID PMC5897730
- Schriml LM, Munro JB, Schor M, Olley D, McCracken C, Felix V, et al.
  "The Human Disease Ontology 2022 update." *Nucleic Acids Research* 2022;50(D1):D1255–D1261.
  DOI [10.1093/nar/gkab1063](https://doi.org/10.1093/nar/gkab1063) · PMCID PMC8728220 —
  source of the SKOS-mapping precedent.

**Considered and not adopted**
- Syndromic Surveillance Ontology (SSO/ESSO), McGill.
  <http://surveillance.mcgill.ca/projects/sso/ontology.html> ·
  `SyndromeDefinitions.owl` (1,058,971 bytes, retrieved 2026-08-17) — rejected on governance
  grounds (§I.4).
- SNOMED CT "Heatwave" `1287960006` — rejected on licensing grounds (§I.7).
- GADM. <https://gadm.org/metadata.html> — rejected as a key by ADR-006; retained for geometry
  and alternate names.

**Data sources**
- Open-Meteo ERA5 archive API. <https://archive-api.open-meteo.com/v1/archive> — free tier,
  non-commercial, **attribution required**.
- geoBoundaries. <https://www.geoboundaries.org/> — CC-BY.
- OCHA COD-AB Pakistan administrative boundaries, via HDX.

**Internal**
- `docs/FINDING-rank-censoring.md` — the full rank-censoring analysis.
- `docs/FINDING-column-leakage-and-vintage.md` — transposed-table leakage and boundary drift.
- `docs/CHIP-ONTOLOGY-v2.md` — per-item resolutions with verification evidence.
- `docs/HANDOFF.md` §3 — the superseding-decision table (D1–D5, D3b).
