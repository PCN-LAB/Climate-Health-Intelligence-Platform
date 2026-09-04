# CHIP Ontology v1 — design

**Status:** proposed · **Supersedes:** the ad-hoc vocabulary in subsystem 04 §1.1
**Grounded in:** `ONTOLOGY-RESEARCH-health.md`, `ONTOLOGY-RESEARCH-geo.md`, `ORCHESTRATOR-FINDINGS.md`
**Governing ADRs:** 005 (grain + provenance), 006 (COD-AB spatial key), 008 (epi-week), 010 (assertion-shaped KG contract)

---

## 0. The two findings this design is built on

Everything below follows from two empirical results, not from taste.

**(1) DOID cannot name what Pakistan actually reports.** Direct OLS4 queries against the
`doid` ontology return **zero results** for `ILI`, `SARI`, `AWD`, `AFP`, `AD (Non-Cholera)`
and `Dog Bite`. DOID is a nosology of etiologically-defined diseases; it has no
case-definition or surveillance-construct layer, and the DO methods papers
(Bello 2018, Schriml 2022) contain no discussion of syndromic surveillance at all.
Meanwhile every one of the 22 *etiological* conditions maps cleanly
(`DOID:12365` malaria, `DOID:12205` dengue, `DOID:12287` CCHF, …).

Combined with the bulletin's own disclaimer — *"All reported cases in this report are
suspected cases"* — binding IDSR labels directly to `Disease.icd10` (as subsystem 04
currently does) would assert confirmed etiology that the source explicitly disclaims.

**(2) SOSA already models the vintage problem.** The spec distinguishes:

> `phenomenonTime` — "The time that the Result of an Observation … applies to the
> FeatureOfInterest. **Not necessarily the same as the resultTime.**"

That is *exactly* the distinction ADR-015 Part B set out to instrument by hand: the epi-week
the cases occurred in, versus the bulletin that reported them. And per F-C, NIH bulletins
carry three retrospective columns (`W7 | W8 | W9`), so the same epi-week is reported
repeatedly by successive bulletins.

**Consequence: revision tracking is a modelling artefact, not a bespoke mechanism.** Three
bulletins reporting week 7 become three `sosa:Observation`s sharing a `phenomenonTime` and
differing in `resultTime`. The vintage record falls out of the standard.

---

## 1. Namespaces

| Prefix | IRI | Role | License |
|---|---|---|---|
| `sosa:` | `http://www.w3.org/ns/sosa/` | observation backbone | W3C Rec, 2017-10-19 |
| `ssn:` | `http://www.w3.org/ns/ssn/` | systems/deployment (sparingly) | W3C Rec |
| `doid:` | `http://purl.obolibrary.org/obo/DOID_` | disease nosology | **CC0** |
| `symp:` | `http://purl.obolibrary.org/obo/SYMP_` | symptoms (already a DO import) | CC BY |
| `envo:` | `http://purl.obolibrary.org/obo/ENVO_` | environmental features/hazards | CC BY |
| `time:` | `http://www.w3.org/2006/time#` | epi-week spine | W3C Rec |
| `skos:` | `http://www.w3.org/2004/02/skos/core#` | **cross-vocabulary mapping** | W3C Rec |
| `chip:` | `https://chip.pcn.nu.edu.pk/ns/` | CHIP-specific extension | ours |

**Rule: `chip:` may only define what no standard covers.** Every term below either
subclasses an external class or is justified by a documented gap.

---

## 2. Layer A — the observation backbone

The structural claim of the platform is that **climate and health are the same kind of
thing**: a value of a property, of a place, at a time, produced by a procedure. SOSA makes
that literal, and it is what turns "climate–health integration" into a modelled fact rather
than two tables joined on a key.

```
        chip:DiseaseObs                         chip:ClimateObs
     (⊑ sosa:Observation)                    (⊑ sosa:Observation)
              │                                       │
   ┌──────────┼───────────┐               ┌───────────┼──────────┐
   │          │           │               │           │          │
sosa:hasFeatureOfInterest │        sosa:observedProperty         │
   │          │           │               │           │          │
   ▼          ▼           ▼               ▼           ▼          ▼
chip:Location │   sosa:hasResult    chip:ClimateVariable    sosa:hasResult
(⊑ sosa:FeatureOfInterest)              (⊑ sosa:ObservableProperty)
              │
   sosa:observedProperty
              ▼
   chip:SurveillanceCategory  ──skos:*Match──►  doid:*
   (⊑ sosa:ObservableProperty)
```

### 2.1 Every observation carries the same five links

| Link | `chip:DiseaseObs` | `chip:ClimateObs` |
|---|---|---|
| `sosa:hasFeatureOfInterest` | `chip:Location` (COD-AB district) | `chip:Location` (same node) |
| `sosa:observedProperty` | `chip:SurveillanceCategory` | `chip:ClimateVariable` |
| `sosa:phenomenonTime` | the `chip:EpiWeek` the cases fall in | the `chip:EpiWeek` aggregated over |
| `sosa:resultTime` | **publication date of the reporting bulletin** | reanalysis production/retrieval time |
| `sosa:usedProcedure` | `chip:IDSRReportingProtocol` | `chip:ERA5Reanalysis` |
| `sosa:madeBySensor` | `chip:SurveillanceSystem` (NIH IDSR, DHIS2, PITB-DSS) | `chip:ReanalysisModel` |

`sosa:madeBySensor` is licensed for non-devices by the spec itself: a Sensor is a
*"Device, **agent (including humans)**, or **software (simulation)** involved in, or
implementing, a Procedure"* — the spec even offers "the human eyes" as an example. A
district surveillance office and an ERA5 pipeline are both legitimate `sosa:Sensor`s. This
matters: it means CHIP does not need a parallel invented vocabulary for "things that
produce numbers without being instruments."

### 2.2 What this buys, concretely

- **Vintage/revision tracking for free** — see §0(2).
- **One query shape for both domains.** "Give me every observation for district X in
  epi-week W" traverses identical structure whether the answer is rainfall or dengue.
- **Lag queries stay symmetric** — climate at `phenomenonTime` *t−3* against disease at *t*
  is one pattern over one property, not a join between two schemas.
- **`NR` becomes representable.** Per F-H(4) the current extractor collapses `NR` to NULL.
  In SOSA, "not reported" is the **absence of an Observation**, which is structurally
  distinct from an Observation whose result is `0`. The standard forces the distinction the
  pipeline currently destroys.

---

## 3. Layer B — `chip:SurveillanceCategory`, the load-bearing extension

This is the one genuinely novel class, and §0(1) is its justification.

```
chip:SurveillanceCategory  ⊑ sosa:ObservableProperty
├── chip:DiseaseCategory      — etiologically named, reported as SUSPECTED
├── chip:SyndromicCategory    — defined by clinical presentation, no etiology
└── chip:ExposureCategory     — an exposure event, not an illness
```

### 3.1 Required properties

| Property | Range | Purpose |
|---|---|---|
| `chip:caseDefinition` | `xsd:string` | verbatim case definition from the source's own protocol |
| `chip:confirmationStatus` | `{suspected, probable, confirmed}` | IDSR is `suspected` throughout |
| `chip:reportedBy` | `chip:SurveillanceSystem` | which system uses this category |
| `chip:reportedAs` | `xsd:string`* | every observed surface form (see §3.3) |

### 3.2 Mapping to DOID — SKOS, never `owl:equivalentClass`

The DO project itself uses SKOS mapping predicates to reconcile cross-references
(Schriml 2022: *"We introduced the use of Simple Knowledge Organization System (SKOS)
mapping terms (skos:narrowMatch, skos:exactMatch and skos:broadMatch) to express mapping
relationships"*). CHIP adopts the same mechanism — this is precedent, not invention.

| IDSR category | Kind | Mapping | Note |
|---|---|---|---|
| Malaria | Disease | `skos:exactMatch doid:12365` | suspected |
| Dengue | Disease | `skos:exactMatch doid:12205` | suspected |
| Typhoid | Disease | `skos:exactMatch doid:13258` | suspected |
| Measles | Disease | `skos:exactMatch doid:8622` | suspected |
| Diphtheria | Disease | `skos:exactMatch doid:11405` | suspected |
| Pertussis | Disease | `skos:exactMatch doid:1116` | suspected |
| CCHF | Disease | `skos:exactMatch doid:12287` | suspected |
| Chikungunya | Disease | `skos:exactMatch doid:0050012` | suspected |
| Leishmaniasis (CL) | Disease | `skos:exactMatch doid:9065` | `CL` → cutaneous `doid:9111` |
| Brucellosis | Disease | `skos:exactMatch doid:11077` | suspected |
| Rabies | Disease | `skos:exactMatch doid:11260` | suspected |
| Mpox | Disease | `skos:exactMatch doid:3292` | suspected |
| **AWD (S. Cholera)** | **Syndromic** | `skos:narrowMatch doid:1498` | cholera is *one cause* of AWD |
| **AD (Non-Cholera)** | **Syndromic** | `skos:relatedMatch doid:13250` | explicitly *excludes* cholera |
| **ILI** | **Syndromic** | `skos:relatedMatch doid:8469` | **no DOID equivalent exists** |
| **SARI** | **Syndromic** | `skos:relatedMatch doid:8469` | ⚠ *not* SARS (`doid:2945`) |
| **AFP** | **Syndromic** | `skos:narrowMatch doid:4953` | polio is one cause of AFP |
| **Animal / Dog Bite** | **Exposure** | `skos:relatedMatch doid:11260` | an exposure, not an illness |
| `VH (B,C&D)` / `AVH (A&E)` | Composite | `skos:narrowMatch` ×3 / ×2 | 01 OQ-4 — keep as reported bins |
| `ALRI < 5 years` | Syndromic + age | `skos:relatedMatch` | carries an age restriction |

⚠ **The SARI trap.** "SARI" and "SARS" differ by one letter and are unrelated: SARI is a
generic clinical syndrome; `doid:2945` is a specific coronavirus disease. Any fuzzy string
match on the disease vocabulary will make this error. Assert `skos:relatedMatch`, never
`exactMatch`, and add a regression test.

### 3.3 Surface forms are data, not identity

226 distinct district strings and multiple spellings per disease exist in NIH alone
(F-B, F-H). `chip:reportedAs` records every observed surface form against the canonical
category; resolution happens **before** the graph, per subsystem 04 §2.4, and the alias
table stays auditable in Postgres.

---

## 4. Layer C — geography, time, environment

- **`chip:Location` ⊑ `sosa:FeatureOfInterest`**, keyed by **COD-AB admin-2 P-code**
  (ADR-006). GADM and geoBoundaries `shapeID`s are `skos:closeMatch` aliases only —
  ADR-006 rejected GADM as a key because its ids are unstable across versions.
  ⚠ The only GeoJSON on hand has **126** district features against ~160 real districts
  (F-H), i.e. an older boundary vintage — so `chip:boundaryVintage` is mandatory on every
  Location node, per ADR-015.
- **`chip:EpiWeek`** — retained as a first-class node with the `chip:precedes` spine
  (subsystem 04 D2), aligned to `time:Interval` and WHO/ISO Monday-start (ADR-008). Kept
  rather than replaced by OWL-Time because the spine walk is what makes lag queries cheap
  in Cypher.
- **`chip:HazardEvent`** — grounded in ENVO where terms exist (flood, drought), with
  `sosa:hasFeatureOfInterest` → Location and `sosa:phenomenonTime` → EpiWeek, so hazards
  join the same backbone.
- **Assertion / Evidence / Document / AlertRisk / RiskModel** — **unchanged** from
  subsystem 04 and ADR-010. Reified, epistemic-status-bearing, evidence-linked. This design
  does not touch them.

---

## 5. Where the mechanistic chain gets grounded

Subsystem 04 §0.2 states that `StandingWater` and `AedesBreeding` "exist in no data source"
and must be hand-curated as uncited priors. **For Punjab dengue this is false** (F-E):
PITB-DSS reports `Total Containers | Checked | Positive | Number of Spots | Number of
Houses` at district grain — larval container surveillance, i.e. a direct measurement of the
middle of the chain.

So the flagship explanation splits into *observed* and *hypothesized* segments:

```
HeavyRainfall ──────────► StandingWater ──────► AedesBreeding ──────► Dengue
 chip:ClimateObs          chip:VectorObs        chip:VectorObs        chip:DiseaseObs
 (ERA5, observed)         (PITB containers      (PITB positivity,     (IDSR, observed
                           checked, OBSERVED)    OBSERVED)             but SUSPECTED)
        └── hypothesized ──┘        └─ hypothesized ─┘      └─ hypothesized ─┘
              (cited prior)            (cited prior)          (cited prior)
```

This adds one class — **`chip:VectorObs ⊑ sosa:Observation`** — and materially strengthens
the §0.1 Cypher-vs-SQL gate: a traversal mixing observed and hypothesized hops, each
carrying epistemic status and evidence, is genuinely graph-shaped and awkward in SQL.

---

## 6. Open items

1. **ENVO term IDs** for flood / drought / heatwave / standing water — pending the geo
   research completing; ENVO coverage of "standing water" needs verification.
2. **`chip:` namespace IRI** must resolve before external publication.
3. **ICD-10 secondary coding.** Subsystem 01 keys `dim_disease` on ICD-10 and OQ-4 asks
   whether composite bins should be split. DOID already carries ICD xrefs, so ICD-10
   should be a *derived* attribute of the DOID mapping, not an independent key.
4. **SSO/ESSO** (McGill) is the closest prior art and explicitly models an
   "Influenza-Like Illness" class — but its project site was unreachable and its
   maintenance status could not be confirmed. Worth one more attempt before finalising
   §3, since reusing a published syndromic ontology would beat minting `chip:` terms.
5. **Validation:** every `skos:*Match` in §3.2 needs sign-off from the epidemiology domain
   partner. The mappings are defensible but they are *my* reading of the case definitions,
   not a clinician's.
