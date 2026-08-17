# CHIP Ontology v2 — finalized design

**Status:** finalized · **Supersedes:** `CHIP-ONTOLOGY-v1.md`
**Machine-readable artifact:** `ontology/chip-ontology-v2.ttl` (540 triples, parses clean under rdflib 7.x — see §Verification method)
**Companion join table:** `ontology/surveillance_category_map.csv` (185 rows, 39 canonical categories)
**Grounded in:** `ONTOLOGY-RESEARCH-health.md`, `ONTOLOGY-RESEARCH-geo.md`, `ORCHESTRATOR-FINDINGS.md`, and the live-query evidence in this document
**Governing ADRs:** 005 (grain + provenance), 006 (COD-AB spatial key), 008 (epi-week), 010 (assertion-shaped KG contract)

This document does one job: it takes v1's five open items and closes them, with evidence,
or marks them BLOCKED with the reason. **It does not redesign v1.** The SOSA backbone, the
SurveillanceCategory extension, SKOS-not-`owl:equivalentClass`, and COD-AB-as-key all stand
as v1 argued them. Where I think a v1 decision deserves a second look, it is flagged in
§8 "Challenges to v1" rather than changed silently.

---

## 1. Open item 1 — ENVO term IDs (RESOLVED, mixed coverage)

Method: direct queries against the live EBI OLS4 API, both fuzzy search
(`https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=envo`) and exact term-by-IRI
lookup (`https://www.ebi.ac.uk/ols4/api/ontologies/envo/terms/<double-url-encoded-IRI>`),
run 2026-08-17. `ONTOLOGY-RESEARCH-geo.md` never actually reached this section (it is
marked "IN PROGRESS," and its §1–§6 cover SOSA and COD-AB/GADM only) — so this is fresh
research, not a re-verification of existing material.

| CHIP concept | Result | ENVO ID | Label | Evidence |
|---|---|---|---|---|
| Flood | **FOUND** | `ENVO:01000710` | "flood" | Def: *"An unusual accumulation of water above the ground caused by high tide, heavy rain, melting snow or rapid runoff from paved areas."* [OLS4](https://www.ebi.ac.uk/ols4/api/ontologies/envo/terms/http%253A%252F%252Fpurl.obolibrary.org%252Fobo%252FENVO_01000710) |
| Drought | **FOUND** ⚠ID quirk | `ENVO:1000745` | "drought" | **7-digit ID, no leading zero.** `ENVO:01000745` (8-digit, zero-padded) is a *different* term — "area of perennial snow" — confirmed by direct term lookup on both IRIs. Do not zero-pad. [OLS4](https://www.ebi.ac.uk/ols4/api/ontologies/envo/terms/http%253A%252F%252Fpurl.obolibrary.org%252Fobo%252FENVO_1000745) |
| Heat wave | **NOT FOUND — genuine gap** | — | — | `q=heat wave`, `q=heatwave`, `q=extreme heat event`, `q=hot spell` against `ontology=envo` all return **zero results**. `ENVO:01000318` "extreme high temperature environment" was checked and rejected: its definition fixes an **80°C threshold** ("temperatures above 80 degrees Celsius") — it models industrial/geothermal habitats, not ambient meteorological heat waves. **Fallback:** `chip:HeatWaveEvent`, minted, no `skos:exactMatch`/`closeMatch` to ENVO. SNOMED CT has "Heatwave" (`1287960006`, found via unrestricted OLS4 search) but is not used — DO's own methods paper (Bello 2018, PMC5897730) flags SNOMED CT's non-US licensing as a reuse risk, directly relevant to a Pakistan platform. |
| Standing water | **FOUND (best-fit, not literal)** | `ENVO:03501370` | "stagnant water" | Def: *"A liquid water which has no current or flow and is **susceptible to contamination by pathogens or pathogenic vectors**."* Chosen over the more literal `ENVO:01000871` "puddle of water" (kept as `skos:narrowMatch`) because its definition explicitly names vector susceptibility — directly on-point for the StandingWater→AedesBreeding chain (v1 §5). A literal search for `"standing water"` returns unrelated ecosystem terms (wet meadow, estuarine layers); `"stagnant water"` and `"puddle"` were the terms that actually resolved. [OLS4](https://www.ebi.ac.uk/ols4/api/ontologies/envo/terms/http%253A%252F%252Fpurl.obolibrary.org%252Fobo%252FENVO_03501370) |
| Precipitation | **FOUND** | `ENVO:01001363` | "volume of hydrological precipitation" | Quantity term: *"The volume of water which has fallen during a precipitation process."* Chosen over the process-class `ENVO:01000875` "precipitation process" because SOSA's `ObservableProperty` pattern wants a measurable quantity, not a process. [OLS4](https://www.ebi.ac.uk/ols4/api/ontologies/envo/terms/http%253A%252F%252Fpurl.obolibrary.org%252Fobo%252FENVO_01001363) |
| Air temperature | **FOUND** | `ENVO:09200001` | "temperature of air" | [OLS4](https://www.ebi.ac.uk/ols4/api/ontologies/envo/terms/http%253A%252F%252Fpurl.obolibrary.org%252Fobo%252FENVO_09200001) |
| Humidity | **NOT FOUND in ENVO — partial fallback** | — | — | `q=relative humidity` and `q=humidity` against `ontology=envo` surface only `ENVO:09200015` "humidity of soil" (wrong domain — soil, not air) and `ENVO:01000828` "humid air" (an environment/material class, not a quantity). The one usable hit is **cross-ontology**: `PATO:0015009` "humidity", a generic quality term. Used as `skos:closeMatch` on `chip:RelativeHumidity`, explicitly flagged in the TTL as a partial anchor rather than a clean match. |

**Bottom line:** 5 of 7 concepts have a real ENVO ID; 2 (heat wave, humidity-as-quantity) are
genuine ontology gaps, not research gaps — confirmed by exhaustive query variants, not a
single missed search term.

---

## 2. Open item 2 — SSO/ESSO verdict (RESOLVED: alive, not safely reusable as an import)

`ONTOLOGY-RESEARCH-health.md` §4 left this unresolved: the McGill project site returned
`ECONNREFUSED` at fetch time and the CEUR ESSO PDF wouldn't parse. This pass re-attempted
both, plus BioPortal, with a different fetch path.

**What's new:**
- `http://surveillance.mcgill.ca/projects/sso/ontology.html` and `.../index.html` **are
  reachable** via direct `curl` (HTTP 200, confirmed 2026-08-17) — the earlier
  `ECONNREFUSED` was a transient/tooling issue, not a dead host. WebFetch (this session's
  tool) still could not reach it (`ECONNREFUSED` again on retry) and separately got a 403
  from a proxied fetch of the same URL — the site is real but flaky/bot-defensive.
- The actual ontology file, `SyndromeDefinitions.owl` ("SSO version 1.0"), **downloads
  successfully** — 1,058,971 bytes of RDF/XML, built in Protégé 3.4.1.
- It **does** contain exactly what the health research doc reported: three top classes
  (`Syndrome`, `ClinicalCondition`, `ClinicalConcept`), the `hasSensitiveDefinition` /
  `isInSensitiveDefinitionOf` property pair, and a confirmed
  `#InfluenzaLikeIllnessSyndrome` class (36 references in the file, e.g. line 769:
  `<SyndromeMetaClass rdf:ID="InfluenzaLikeIllnessSyndrome">`).
- Full IRI: `http://www.medicine.mcgill.ca/epidemiology/buckeridge/syndromes.owl#InfluenzaLikeIllnessSyndrome`.

**Why it is still not adopted as a formal import, replacing `chip:ILI`:**

1. **No stable, institutionally-governed namespace.** The base IRI is a named
   researcher's personal path on a McGill medical-faculty server
   (`medicine.mcgill.ca/epidemiology/buckeridge/`), not a PURL, not an OBO Foundry
   registration, not `obolibrary.org`. There is nothing preventing that path from
   disappearing with the next server reorg — unlike `purl.obolibrary.org/obo/DOID_*`,
   which resolves through a redirect layer independent of any one host.
2. **No embedded license.** The OWL file has no `owl:versionInfo`, no rights/license
   annotation of any kind (checked by grepping the file for `license`/`rights` — zero
   hits beyond incidental substring matches). BioPortal lists it with a last-submission
   date of **2009-09-18** — effectively unmaintained for 17 years, even though the file
   is still being served.
3. **Legacy modeling pattern.** SSO uses OWL Full-style class/instance punning
   (`SyndromeMetaClass`, `ConditionMetaClass` as metaclasses whose instances are
   themselves classes, e.g. `InfluenzaLikeIllnessSyndrome`) — a pattern from
   pre-OWL2 Protégé 3.x that does not import cleanly into a modern OWL2-DL pipeline
   without special handling.
4. Not registered in OBO Foundry; not resolvable via `purl.obolibrary.org`.

**Verdict:** SSO is **alive but not production-reusable**. It is cited, not imported: the
CHIP TTL records the McGill IRI as a **comment**, not a `skos:closeMatch` triple (adding an
unlicensed, non-PURL external IRI as a formal SKOS edge would import exactly the kind of
fragile dependency ADR-006 rejected GADM ids for). This is a stronger, evidence-based
version of v1's original justification for minting `chip:SurveillanceCategory`/`chip:ILI`
rather than a weaker one — the ontology exists, was inspected directly, and the decision
not to import it is deliberate, not "the site was down."

ESSO (the CEUR Vol-744 paper) — still not independently verifiable in this pass; the PDF
at `https://ceur-ws.org/Vol-744/paper10.pdf` was not re-fetched (SSO's own artifact was
sufficient to answer the reusability question; ESSO is a text-mining extension of the same
underlying syndrome definitions, so the licensing/governance verdict above applies
transitively).

---

## 3. Open item 3 — `chip:` namespace IRI (requirements noted, NOT resolved — cannot register a domain)

Current value: `https://chip.pcn.nu.edu.pk/ns/`.

**Fact-check performed:** `pcn.nu.edu.pk` has **no DNS record** (`getent hosts` returns
nothing; direct HTTPS request returns no connection). The parent domain `nu.edu.pk` does
resolve (`203.124.44.78`, HTTP 200) — so the institution's domain is live, but the `pcn`
subdomain used in the namespace IRI is not yet provisioned. This confirms v1's caveat
("must resolve before external publication") was correct and is still open.

**Requirements for whoever provisions it** (not a design decision, just what's needed):
- DNS record for `pcn.nu.edu.pk` (or whatever subdomain is finally chosen).
- HTTPS certificate covering it.
- Content negotiation at `/ns/` and `/ns/{Term}`: return `text/turtle` or
  `application/rdf+xml` for RDF-aware `Accept` headers, human-readable HTML otherwise
  (standard OBO/W3C PURL pattern — see how `purl.obolibrary.org` and `w3.org/ns/sosa/`
  both do this).
- A redirect layer (like OBO's PURL system) is strongly preferable to serving directly
  from the institutional host, precisely because of the SSO lesson above: an IRI tied to
  one server's uptime is a liability the moment the ontology outlives the person who set
  it up.
- Until this resolves, **the ontology is usable internally** (rdflib doesn't care whether
  `https://chip.pcn.nu.edu.pk/ns/` dereferences — see §Verification method) but **must not
  be cited externally as a resolvable IRI**.

**Status: BLOCKED** — requires action outside this task's authority (domain registration/DNS).

---

## 4. Open item 4 — ICD-10 as a derived DOID attribute (RESOLVED)

Verified the claim directly rather than trusting the research docs' paraphrase of the DO
papers. Queried the OLS4 term endpoint for four DOID terms and inspected the `obo_xref`
array:

```
GET https://www.ebi.ac.uk/ols4/api/ontologies/doid/terms/<double-encoded-IRI>
```

Response shape (verified live, `DOID:12365` malaria):

```json
"obo_xref": [
  {"database": "ICD10CM", "id": "B54", "url": "https://www.icd10data.com/search?s=B54"},
  {"database": "ICD9CM",  "id": "084", "url": "http://icd9cm.chrisendres.com/..."},
  {"database": "MESH",    "id": "D008288", ...},
  {"database": "SNOMEDCT_US_2025_09_01", "id": "154374002", ...},
  {"database": "UMLS_CUI", "id": "C0024530", ...}
]
```

Spot-checked three more (`DOID:12205` dengue → `ICD10CM:A90`; `DOID:1498` cholera →
`ICD10CM:A00`; `DOID:4953` poliomyelitis → `ICD10CM:A80`; `DOID:8469` influenza →
`ICD10CM:J11.1`) — **all four carry an `ICD10CM` xref**, consistently.

**Two findings that refine, not just confirm, v1's item 3:**

1. **The extraction shape is real and simple**: `xrefs.filter(database == "ICD10CM")` on
   the OLS4 term response. This is directly programmable — no separate curation needed, as
   v1 hoped.
2. **The database field is `ICD10CM`, not `ICD10`.** DOID's cross-references are to the US
   Clinical Modification, not WHO's ICD-10 (per `ONTOLOGY-RESEARCH-health.md` §2's citation
   of the WHO-vs-CM distinction). For most acute infectious diseases in CHIP's list, the
   3-character root code is identical between WHO ICD-10 and ICD-10-CM (e.g. `A90` dengue,
   `A00` cholera) — but this should **not** be assumed for every code without a per-code
   check, especially where ICD-10-CM appends a CM-only subdivision (e.g. `J11.1` for
   influenza, which is a CM-specific extension digit). If subsystem 01's `dim_disease` is
   meant to key on WHO ICD-10 specifically, treat the DOID-derived code as ICD-10-CM and
   convert/verify, don't assume identity.

**Decision:** ICD-10(-CM) is **not** stored as an independent `chip:` property in the TTL.
It is retrieved at query time via DOID → OLS4/DO-API lookup, exactly as v1 proposed. This
is why the required-properties list in the TTL (`chip:caseDefinition`,
`chip:confirmationStatus`, `chip:reportedBy`, `chip:reportedAs`) does **not** include an
`icd10` property — adding one would re-introduce the duplicate-key problem v1 argued
against.

---

## 5. Open item 5 — DOID verification of §3.2's mapping table (RESOLVED: zero errors found)

Every one of v1's 18 originally-cited DOIDs was checked with a **direct term-by-IRI
lookup** (not just fuzzy search) against
`https://www.ebi.ac.uk/ols4/api/ontologies/doid/terms/<encoded IRI for http://purl.obolibrary.org/obo/DOID_<n>>`,
confirming both the returned `label` and `is_obsolete: false`. Query run 2026-08-17.

| DOID cited in v1 | Expected label | **Verified label** | `is_obsolete` | Verdict |
|---|---|---|---|---|
| `DOID:12365` | malaria | malaria | false | ✅ correct |
| `DOID:12205` | dengue | dengue disease | false | ✅ correct (v1 said "dengue"; canonical label is "dengue disease" — not an error, just the exact string) |
| `DOID:13258` | typhoid | typhoid fever | false | ✅ correct |
| `DOID:8622` | measles | measles | false | ✅ correct |
| `DOID:11405` | diphtheria | diphtheria | false | ✅ correct |
| `DOID:1116` | pertussis | pertussis | false | ✅ correct |
| `DOID:12287` | CCHF | Crimean-Congo hemorrhagic fever | false | ✅ correct |
| `DOID:0050012` | chikungunya | chikungunya | false | ✅ correct |
| `DOID:9065` | leishmaniasis | leishmaniasis | false | ✅ correct |
| `DOID:9111` | cutaneous leishmaniasis | cutaneous leishmaniasis | false | ✅ correct |
| `DOID:11077` | brucellosis | brucellosis | false | ✅ correct |
| `DOID:11260` | rabies | rabies | false | ✅ correct |
| `DOID:3292` | mpox | mpox | false | ✅ correct |
| `DOID:1498` | cholera | cholera | false | ✅ correct |
| `DOID:13250` | diarrhea | diarrhea | false | ✅ correct |
| `DOID:8469` | influenza | influenza | false | ✅ correct |
| `DOID:4953` | poliomyelitis (AFP-related) | poliomyelitis | false | ✅ correct |
| `DOID:2945` | SARS | severe acute respiratory syndrome | false | ✅ correct, and — critically — **confirmed distinct from SARI**, validating v1's own "SARI trap" warning |

**Verdict: 18/18 correct. No wrong DOID IDs found in v1.** This is a genuinely negative
result worth stating plainly: the design doc's own domain research (`ONTOLOGY-RESEARCH-health.md`)
had already done careful, source-cited OLS4 lookups before v1 was written, and it held up
under independent re-verification with a stricter method (exact IRI dereference, not fuzzy
search, which can silently match a *different* term with a similar label).

**Extended verification, beyond the original 18** — needed to build a complete
`surveillance_category_map.csv` covering every F-D term, not just v1's 22-item table.
All confirmed via the same direct-IRI method:

| Concept | DOID | Label | Status |
|---|---|---|---|
| Meningitis | `DOID:9471` | meningitis | ✅ |
| Naegleria meningitis / PAM | `DOID:0050242` | primary amebic meningoencephalitis | ✅ (found via `q=naegleria`; this is a genuinely distinct etiology from generic meningitis and appears as its own PITB-DSS column — kept separate, not folded into `chip:Meningitis`) |
| Pneumonia | `DOID:552` | pneumonia | ✅ |
| Tetanus (neonatal) | `DOID:13521` | tetanus neonatorum | ✅ |
| Tetanus (general) | `DOID:11338` | tetanus | ✅ |
| Anthrax | `DOID:7427` | anthrax disease | ✅ |
| Tuberculosis | `DOID:399` | tuberculosis | ✅ |
| Nipah | `DOID:0050192` | Nipah virus encephalitis | ✅ |
| Zika | `DOID:0060478` | Zika fever | ✅ |
| COVID-19 | `DOID:0080600` | COVID-19 | ✅ |
| Hepatitis A | `DOID:12549` | hepatitis A | ✅ |
| Hepatitis B | `DOID:2043` | hepatitis B | ✅ |
| Hepatitis C | `DOID:1883` | hepatitis C | ✅ |
| Hepatitis D | `DOID:2047` | hepatitis D | ✅ (needed for the "VH (B,C&D)" composite bin, not in v1's original table) |
| Hepatitis E | `DOID:4411` | hepatitis E | ✅ |
| Mumps | `DOID:10264` | mumps | ✅ |
| Chickenpox | `DOID:8659` | chickenpox | ✅ (verified for completeness; not used — not in F-D's observed vocabulary, see CSV scope note below) |
| Snake bite | — | — | **No DOID exists.** `q=snake bite`, `q=snakebite`, `q=envenomation` all return zero results against `doid`. Modeled with no `skos:*Match` at all (unlike Dog Bite→rabies), since there is no single canonical outcome disease to point to. |

---

## 6. Preserved from v1 (unchanged, per this task's instructions)

- **SOSA backbone** (§2 of v1): `chip:DiseaseObs`/`chip:ClimateObs`/`chip:VectorObs` as
  `sosa:Observation` subclasses, `phenomenonTime` vs `resultTime` doing the vintage-tracking
  work. Unchanged.
- **`chip:SurveillanceCategory` as the load-bearing extension**, justified by DOID's
  confirmed zero-coverage of ILI/SARI/AWD/AFP/Dog Bite (re-confirmed in this pass, §5
  above, and independently by the live OLS4 zero-result searches logged during CSV
  construction). Unchanged.
- **SKOS, never `owl:equivalentClass`**, for every DOID mapping — including the SARI trap
  guard, which this pass explicitly tested (§5: confirmed `DOID:2945` is never touched by
  any SARI mapping in the TTL — checked with a SPARQL-equivalent graph query after parsing,
  zero matches). Unchanged.
- **COD-AB as the spatial key, GADM as alias-only** (v1 §4, ADR-006). Not re-litigated;
  `ONTOLOGY-RESEARCH-geo.md` §2/§6 already settled this with a hard number (COD-AB: 160
  districts, matching CHIP's own ~160 Location count; GADM: ~145 via secondary sources).
  Unchanged.
- **EpiWeek as a first-class node with a `chip:precedes` spine**, not replaced by pure
  OWL-Time, for the stated reason (cheap graph traversal for lag queries). Unchanged; the
  TTL adds `chip:precedes rdfs:subPropertyOf time:intervalMeets` as the concrete alignment
  v1 said should exist but didn't spell out.

---

## 7. Changelog vs. v1

| # | Change | Why |
|---|---|---|
| 1 | **No DOID ID corrections.** All 18 originally-cited IDs verified correct. | See §5. This is a confirmation, not a fix — recorded because the task explicitly asked for every wrong ID, and the honest answer is "none." |
| 2 | Extended the disease-mapping table from v1's 22 items to 39 canonical categories, to give `surveillance_category_map.csv` full coverage of every term in ORCHESTRATOR-FINDINGS F-D plus the composite bins (VH, AVH) v1's own table already named but didn't fully expand. | Task C requires "every label from the observed IDSR vocabulary," which is wider than v1's illustrative table. |
| 3 | Added `DOID:9471` (meningitis), `DOID:0050242` (Naegleria/PAM), `DOID:552` (pneumonia), `DOID:11338`/`DOID:13521` (tetanus), `DOID:7427` (anthrax), `DOID:399` (TB), `DOID:0050192` (Nipah), `DOID:0060478` (Zika), `DOID:0080600` (COVID-19), `DOID:12549`/`2043`/`1883`/`2047`/`4411` (hepatitis A–E) as new mapping instances. | These all appear in F-D's observed-term census but were not in v1 §3.2's table, which focused on the 22 diseases named in the original scoping. |
| 4 | Composite bins "VH (B,C&D)" and "AVH (A&E)" are modeled as **instances of `chip:DiseaseCategory`** (not a 4th OWL subclass), each carrying multiple `skos:narrowMatch` edges. `category_kind = Composite` exists only as CSV/pipeline metadata, not as a distinct class in the TTL. | v1 §3 names exactly 3 `SurveillanceCategory` subclasses, and task B explicitly asks for those 3; task C's CSV schema explicitly asks for a 4th `category_kind` value. Both instructions are followed literally rather than silently reconciled by changing v1's class hierarchy — the tension is resolved at the instance-typing level, not the schema level. Flagged here so it isn't mistaken for an oversight. |
| 5 | Resolved ENVO IDs for flood (`ENVO:01000710`) and drought (`ENVO:1000745`, note the ID-length quirk) — v1 §4 mentioned these "where terms exist" without citing IDs. | Open item 1. |
| 6 | Documented genuine ENVO gaps for heat wave and humidity-as-a-quantity, with `chip:HeatWaveEvent`/`chip:RelativeHumidity` minted as fallbacks rather than left unresolved. | Open item 1. |
| 7 | `chip:StandingWaterEvent` grounded in `ENVO:03501370` "stagnant water" (`skos:closeMatch`) with `ENVO:01000871` "puddle of water" as a `skos:narrowMatch` — v1 flagged this as needing verification and it wasn't resolved before. | Open item 1. |
| 8 | SSO/ESSO verdict changed from "site unreachable, status unconfirmed" (v1 §6 item 4) to "reachable, inspected directly, not adopted as a formal import" — a stronger and more specific conclusion, still landing on the same design outcome (keep the minted `chip:` terms). | Open item 2. |
| 9 | Confirmed `pcn.nu.edu.pk` does not currently resolve (no DNS record); parent domain `nu.edu.pk` does. | Open item 3 — status is BLOCKED, not resolved, since domain provisioning is outside this task's authority. |
| 10 | Confirmed the DOID→ICD10CM xref extraction path with 4 live examples and flagged the ICD10 vs ICD10CM naming distinction as a concrete risk for subsystem 01, not just an abstract caution. | Open item 4. |
| 11 | Added `chip:SnakeBite` as a second `chip:ExposureCategory` instance (no DOID mapping — confirmed absent), and `chip:reportedAs` values sourced from real bulletin headers grepped out of `Data_sources_1/NIH/MD/*.md`, `.../PITB-DSS/MD/*.md`, `.../DHIS/MD/*.md`, and `.../WHO/MD/*.md`, not invented. | Task C requires the CSV to be "what the pipeline will actually join against" — surface forms are taken from the actual corpus, not guessed. |
| 12 | `chip:confirmationStatus` modeled as an `owl:ObjectProperty` to three named individuals (`chip:suspected`/`chip:probable`/`chip:confirmed`) rather than a bare string literal. | Minor modeling choice for OWL cleanliness; v1's table only specified the value set `{suspected, probable, confirmed}`, not the representation. Noted here since it's a divergence in representation, even though the semantics are identical. |

---

## 8. Challenges to v1 (flagged, not applied)

Per this task's instructions, these are recorded as disagreements/observations, not
changes:

1. **The "suspected" default is not universal in the observed corpus.** Several surface
   forms grepped directly from source bulletins carry their own confirmation signal that
   contradicts the bulletin-wide "all cases are suspected" disclaimer v1 leans on: `"Hepatitis
   B +ve"`, `"Hepatitis C +ve"`, `"Covid-19 Positive"`, `"Influenza A/B Positive"`,
   `"Measles Confirm Cases"`. These are flagged in the CSV's `notes` column
   (`confirmation_status = confirmed` for the `+ve`/`Positive` rows) rather than forced to
   `suspected`. This is a small crack in v1's otherwise-clean "IDSR is suspected throughout"
   claim (v1 §0(1)) — it's still true for the *disease-level bulletin as a whole*, but not
   for every column inside every source (some PITB-DSS lab-result columns are genuinely
   confirmed counts). Worth a domain-partner sign-off pass specifically on these rows before
   the pipeline treats them uniformly.
2. **The age-band information in ALRI<5/Pneumonia<5/>5/AWD<5/>5-type columns has nowhere
   to live.** v1's `SurveillanceCategory` properties (`caseDefinition`,
   `confirmationStatus`, `reportedBy`, `reportedAs`) don't include an age-band slot, so
   "ALRI <5 years" and a hypothetical "ALRI ≥5 years" would collide onto the same
   `chip:ALRI_Under5` category if not handled upstream. This didn't block anything in this
   pass (age band is recorded only informally in `chip:reportedAs`/CSV notes), but a future
   revision should consider whether age-stratified categories need their own property
   rather than being folded into free-text surface forms.
3. **DOID label vs. v1's shorthand.** Not an error, but worth noting precisely: v1's table
   used shorthand labels ("dengue," "AFP-related") where the canonical DOID label is
   slightly different ("dengue disease," "poliomyelitis"). Zero semantic risk — the IDs are
   what carry meaning — but it's worth using canonical labels going forward so a future
   grep for the DOID label string doesn't come up empty.

Item 5 from v1's own open-items list ("every `skos:*Match` needs epidemiology
domain-partner sign-off") is **not** resolved by this pass and is **not** claimed to be —
OLS4 verification confirms the *IDs* are real and the *labels* match; it says nothing about
whether e.g. `AWD → skos:narrowMatch cholera` is the clinically correct relation for every
edge case. That sign-off remains an open, human step.

---

## 9. Verification method (for the TTL and CSV)

```
python3 -m venv /home/usaid/Desktop/CHIP_full/.venv
source /home/usaid/Desktop/CHIP_full/.venv/bin/activate
pip install rdflib
python3 -c "
import rdflib
g = rdflib.Graph()
g.parse('/home/usaid/Desktop/CHIP_full/ontology/chip-ontology-v2.ttl', format='turtle')
print(len(g))
"
```

**Result: 540 triples, clean parse, rdflib 7.x.** Additional graph-level sanity checks run
after parsing (not just "does it parse"):
- 43 edges point at a `DOID:*` term IRI, 6 at an `ENVO:*`/`PATO:*` term IRI.
- Zero triples link any `chip:` individual to `doid:2945` (SARS) — the SARI trap guard
  holds structurally, not just by comment.
- All 17 classes named in task B (`DiseaseObs`, `ClimateObs`, `VectorObs`, `Location`,
  `EpiWeek`, `SurveillanceCategory` + 3 subclasses, `ClimateVariable`, `HazardEvent` + 3
  hazard subclasses, `SurveillanceSystem`, `ConfirmationStatus`) are present as
  `owl:Class` in the parsed graph.

The CSV was validated with Python's `csv` module (`csv.reader`, checked every row has
exactly 8 fields) after being generated via `csv.writer` rather than hand-typed, because an
earlier hand-typed draft had unescaped commas inside labels like `"VH (B,C&D)"` that broke
column alignment — caught by exactly this validation step, not shipped.

---

## 10. Summary for the caller

- **DOID verification:** 18/18 of v1's originally-cited IDs are correct. Zero corrections
  required. 17 additional IDs verified for CSV/TTL completeness beyond v1's original scope.
- **ENVO:** flood and drought resolved to real IDs (note drought's non-standard 7-digit ID:
  `ENVO:1000745`, not `ENVO:01000745`); heat wave and humidity-as-quantity are confirmed
  genuine gaps with documented, non-invented fallbacks.
- **SSO/ESSO:** alive (downloadable OWL file, real `InfluenzaLikeIllnessSyndrome` class
  inspected directly) but not adopted as an import — no PURL, no license, 2009 last-touch,
  legacy OWL-Full punning pattern. `chip:SurveillanceCategory`/`chip:ILI` stand as minted.
- **Namespace:** `pcn.nu.edu.pk` does not currently resolve. BLOCKED, requires domain
  provisioning outside this task's scope.
- **ICD-10:** confirmed derivable from DOID's `obo_xref` array (`database: "ICD10CM"`) via
  a live, reproducible OLS4 query; not stored as an independent property.
- **Triple count:** 540, verified by an actual rdflib parse, not asserted.
