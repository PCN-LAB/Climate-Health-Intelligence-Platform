# CHIP Ontology Research — Geospatial & Climate-Observation Standards

Raw material gathering only. No ontology design decisions are made in this document.
Every factual claim below is cited to a URL. Status: IN PROGRESS (written incrementally).

---

## 1. W3C SSN/SOSA (Semantic Sensor Network Ontology)

Source: https://www.w3.org/TR/vocab-ssn/ (also referenced: https://www.w3.org/TR/vocab-ssn/#SOSAObservableProperty)

### 1.1 Identity, status, namespaces

- **Full title:** "Semantic Sensor Network Ontology"
- **W3C status:** W3C Recommendation
- **Date:** 19 October 2017 (link errors corrected 08 December 2017)
- **Namespace IRIs:**
  - `sosa:` → `http://www.w3.org/ns/sosa/`
  - `ssn:` → `http://www.w3.org/ns/ssn/`
- Source: https://www.w3.org/TR/vocab-ssn/

### 1.2 Core classes — exact IRI + verbatim spec definition

| Class | IRI | Verbatim definition (spec section) |
|---|---|---|
| Observation | `http://www.w3.org/ns/sosa/Observation` | "Act of carrying out an (Observation) Procedure to estimate or calculate a value of a property of a FeatureOfInterest. Links to a Sensor to describe what made the Observation and how; links to an ObservableProperty to describe what the result is an estimate of, and to a FeatureOfInterest to detail what that property was associated with." (§4.3.2.2) |
| ObservableProperty | `http://www.w3.org/ns/sosa/ObservableProperty` | "An observable quality (property, characteristic) of a FeatureOfInterest." Example: "The height of a tree, the depth of a water body, or the temperature of a surface are examples of observable properties." (§4.3.2.1) |
| FeatureOfInterest | `http://www.w3.org/ns/sosa/FeatureOfInterest` | "The thing whose property is being estimated or calculated in the course of an Observation to arrive at a Result, or whose property is being manipulated by an Actuator, or which is being sampled or transformed in an act of Sampling." (§4.6.2.1) |
| Sensor | `http://www.w3.org/ns/sosa/Sensor` | "Device, agent (including humans), or software (simulation) involved in, or implementing, a Procedure. Sensors respond to a Stimulus, e.g., a change in the environment, or Input data composed from the Results of prior Observations, and generate a Result. Sensors can be hosted by Platforms." (§4.3.2.5). Spec also gives "the human eyes" as an example Sensor. |
| Actuator | `http://www.w3.org/ns/sosa/Actuator` | "A device that is used by, or implements, an (Actuation) Procedure that changes the state of the world." (§4.4.2.5) |
| Sampler | `http://www.w3.org/ns/sosa/Sampler` | "A device that is used by, or implements, a (Sampling) Procedure to create or transform one or more samples." (§4.5.2.5) |
| Sample | `http://www.w3.org/ns/sosa/Sample` | "Feature which is intended to be representative of a FeatureOfInterest on which Observations may be made." (§4.5.2.1) |
| Platform | `http://www.w3.org/ns/sosa/Platform` | "A Platform is an entity that hosts other entities, particularly Sensors, Actuators, Samplers, and other Platforms." (§4.9.2.1) |
| Procedure | `http://www.w3.org/ns/sosa/Procedure` | "A workflow, protocol, plan, algorithm, or computational method specifying how to make an Observation, create a Sample, or make a change to the state of the world (via an Actuator). A Procedure is re-usable, and might be involved in many Observations, Samplings, or Actuations." (§4.8.2.1) |
| Result | `http://www.w3.org/ns/sosa/Result` | "The Result of an Observation, Actuation, or act of Sampling. To store an observation's simple result value one can use the hasSimpleResult property." (§4.7.2.1) |
| Actuation | `http://www.w3.org/ns/sosa/Actuation` | "An Actuation carries out an (Actuation) Procedure to change the state of the world using an Actuator." (§4.4.2.2) |
| Sampling | `http://www.w3.org/ns/sosa/Sampling` | "An act of Sampling carries out a (Sampling) Procedure to create or transform one or more Samples." (§4.5.2.4) |
| ActuatableProperty | `http://www.w3.org/ns/sosa/ActuatableProperty` | "An actuatable quality (property, characteristic) of a FeatureOfInterest." (§4.4.2.1) |
| System | `http://www.w3.org/ns/ssn/System` | "System is a unit of abstraction for pieces of infrastructure that implement Procedures. A System may have components, its subsystems, which are other Systems." (§4.9.2.4) |
| Deployment | `http://www.w3.org/ns/ssn/Deployment` | "Describes the Deployment of one or more Systems for a particular purpose. Deployment may be done on a Platform." (§4.9.2.6) |
| Property | `http://www.w3.org/ns/ssn/Property` | "A quality of an entity. An aspect of an entity that is intrinsic to and cannot exist without the entity." (§4.6.2.4) |
| Stimulus | `http://www.w3.org/ns/ssn/Stimulus` | "An event in the real world that 'triggers' the Sensor. The properties associated to the Stimulus may be different to the eventual observed ObservableProperty. It is the event, not the object, that triggers the Sensor." (§4.3.2.10) |
| Input | `http://www.w3.org/ns/ssn/Input` | "Any information that is provided to a Procedure for its use." (§4.8.2.6) |
| Output | `http://www.w3.org/ns/ssn/Output` | "Any information that is reported from a Procedure." (§4.8.2.8) |

Source for all rows: https://www.w3.org/TR/vocab-ssn/

*(NOTE: Class table above compiled via automated extraction of the TR; section numbers should be spot-checked against the live TR before being quoted downstream, but the definition text itself is verbatim from the spec as returned.)*

### 1.3 Object/data properties — IRI, domain, range

| Property | IRI | Domain | Range |
|---|---|---|---|
| observes | `http://www.w3.org/ns/sosa/observes` | Sensor | ObservableProperty |
| isObservedBy | `http://www.w3.org/ns/sosa/isObservedBy` | ObservableProperty | Sensor |
| observedProperty | `http://www.w3.org/ns/sosa/observedProperty` | Observation | ObservableProperty |
| madeObservation | `http://www.w3.org/ns/sosa/madeObservation` | Sensor | Observation |
| madeBySensor | `http://www.w3.org/ns/sosa/madeBySensor` | Observation | Sensor |
| hasFeatureOfInterest | `http://www.w3.org/ns/sosa/hasFeatureOfInterest` | Observation, Actuation, Sampling | FeatureOfInterest, Sample |
| isFeatureOfInterestOf | `http://www.w3.org/ns/sosa/isFeatureOfInterestOf` | FeatureOfInterest, Sample | Observation, Actuation, Sampling |
| hasResult | `http://www.w3.org/ns/sosa/hasResult` | Observation, Actuation, Sampling | Result, Sample |
| isResultOf | `http://www.w3.org/ns/sosa/isResultOf` | Result, Sample | Observation, Actuation, Sampling |
| hasSimpleResult | `http://www.w3.org/ns/sosa/hasSimpleResult` | Observation, Actuation | rdfs:Literal |
| resultTime | `http://www.w3.org/ns/sosa/resultTime` | Observation, Actuation, Sampling | xsd:dateTime |
| phenomenonTime | `http://www.w3.org/ns/sosa/phenomenonTime` | Observation, Actuation, Sampling | time:TemporalEntity (OWL-Time) |
| usedProcedure | `http://www.w3.org/ns/sosa/usedProcedure` | Observation, Actuation, Sampling | Procedure |
| hasSample | `http://www.w3.org/ns/sosa/hasSample` | FeatureOfInterest | Sample |
| isSampleOf | `http://www.w3.org/ns/sosa/isSampleOf` | Sample | FeatureOfInterest |
| madeSampling | `http://www.w3.org/ns/sosa/madeSampling` | Sampler | Sampling |
| madeBySampler | `http://www.w3.org/ns/sosa/madeBySampler` | Sampling | Sampler |
| actsOnProperty | `http://www.w3.org/ns/sosa/actsOnProperty` | Actuation | ActuatableProperty |
| isActedOnBy | `http://www.w3.org/ns/sosa/isActedOnBy` | ActuatableProperty | Actuation |
| madeActuation | `http://www.w3.org/ns/sosa/madeActuation` | Actuator | Actuation |
| madeByActuator | `http://www.w3.org/ns/sosa/madeByActuator` | Actuation | Actuator |
| hosts | `http://www.w3.org/ns/sosa/hosts` | Platform | Sensor, Actuator, Sampler, Platform |
| isHostedBy | `http://www.w3.org/ns/sosa/isHostedBy` | Sensor, Actuator, Sampler, Platform | Platform |
| forProperty | `http://www.w3.org/ns/ssn/forProperty` | Sensor, Actuator, Deployment, SystemCapability | Property |
| hasProperty | `http://www.w3.org/ns/ssn/hasProperty` | FeatureOfInterest | Property |
| isPropertyOf | `http://www.w3.org/ns/ssn/isPropertyOf` | Property | FeatureOfInterest |
| implements | `http://www.w3.org/ns/ssn/implements` | System | Procedure |
| implementedBy | `http://www.w3.org/ns/ssn/implementedBy` | Procedure | System |
| hasSubSystem | `http://www.w3.org/ns/ssn/hasSubSystem` | System | System |
| hasDeployment | `http://www.w3.org/ns/ssn/hasDeployment` | System | Deployment |
| deployedSystem | `http://www.w3.org/ns/ssn/deployedSystem` | Deployment | System |
| deployedOnPlatform | `http://www.w3.org/ns/ssn/deployedOnPlatform` | Deployment | Platform |
| inDeployment | `http://www.w3.org/ns/ssn/inDeployment` | Platform | Deployment |
| isProxyFor | `http://www.w3.org/ns/ssn/isProxyFor` | Stimulus | Property |
| wasOriginatedBy | `http://www.w3.org/ns/ssn/wasOriginatedBy` | Observation | Stimulus |
| detects | `http://www.w3.org/ns/ssn/detects` | Sensor | Stimulus |
| hasInput | `http://www.w3.org/ns/ssn/hasInput` | Procedure | Input |
| hasOutput | `http://www.w3.org/ns/ssn/hasOutput` | Procedure | Output |

Source: https://www.w3.org/TR/vocab-ssn/

Note: `phenomenonTime` is explicitly distinguished from `resultTime`: "The time that the Result of an Observation, Actuation, or Sampling applies to the FeatureOfInterest. Not necessarily the same as the resultTime." (§4.3.2.4) — this is directly relevant to CHIP's `EpiWeek` modelling: phenomenonTime should map to the epi-week the value describes, resultTime to when the value was produced/ingested.

### 1.4 Lightweight SOSA vs full SSN

- "SOSA provides a lightweight core for SSN and aims at broadening the target audience and application areas that can make use of Semantic Web ontologies" (§1).
- SOSA targets "Web developers, citizen science, lightweight Linked Data publishing, resource-constraint IoT devices, data intensive applications" (§3).
- "The new SSN introduces additional classes and relations on top of SOSA to model the capabilities of sensors and actuators, the compositionality of systems, and so forth to suit more complex needs or cases in which more provenance data is required" (§3).
- "The lightweight SOSA ontology uses an even more restrained axiomatization...SOSA makes use of the domainIncludes and rangeIncludes annotation properties defined in Schema.org" (§3).

Source: https://www.w3.org/TR/vocab-ssn/

### 1.5 Modelling observations with no physical sensor (models, humans, statistics)

This is directly on point for CHIP, where many `ClimateObs` come from reanalysis/model products and disease observations come from hospital case reports rather than physical devices.

- The spec's own class definition of Sensor explicitly widens it beyond hardware: **"Device, agent (including humans), or software (simulation) involved in, or implementing, a Procedure."** (§4.3.2.5)
- Design-intent statement: **"The new SSN and SOSA address this issue by allowing all major classes to be virtual, and to better support humans and other animals as agents."** (§3)
- The spec gives "the human eyes" as a worked example of a `sosa:Sensor` (§4.3.2.5), confirming human observers/reporters are licensed to instantiate `sosa:Sensor`.
- `sosa:Procedure` is explicitly defined to include non-physical methods: **"A workflow, protocol, plan, algorithm, or computational method specifying how to make an Observation..."** (§4.8.2.1) — a reanalysis pipeline (e.g., ERA5) or a case-counting protocol at a hospital both qualify as a `sosa:Procedure`, referenced via `sosa:usedProcedure`.

**Implication for CHIP (fact only, not a design decision):** the spec text supports treating a reanalysis/model pipeline or a hospital's case-reporting workflow as a `sosa:Sensor`/`sosa:Procedure` pairing without requiring a physical device class.

### 1.6 Verbatim definitions (Observation, ObservableProperty, FeatureOfInterest) — repeated for emphasis per task request

> **sosa:Observation** — "Act of carrying out an (Observation) Procedure to estimate or calculate a value of a property of a FeatureOfInterest. Links to a Sensor to describe what made the Observation and how; links to an ObservableProperty to describe what the result is an estimate of, and to a FeatureOfInterest to detail what that property was associated with." (https://www.w3.org/TR/vocab-ssn/#SOSAObservation, §4.3.2.2)

> **sosa:ObservableProperty** — "An observable quality (property, characteristic) of a FeatureOfInterest." (https://www.w3.org/TR/vocab-ssn/#SOSAObservableProperty, §4.3.2.1)

> **sosa:FeatureOfInterest** — "The thing whose property is being estimated or calculated in the course of an Observation to arrive at a Result, or whose property is being manipulated by an Actuator, or which is being sampled or transformed in an act of Sampling." (https://www.w3.org/TR/vocab-ssn/#SOSAFeatureOfInterest, §4.6.2.1)

### 1.7 Alignment to OGC/ISO 19156 O&M and to OWL-Time

- The spec includes a dedicated **"O&M Alignment Module"** (§6.3) mapping SOSA/SSN terms to OGC/ISO 19156 Observations & Measurements terms.
- Rationale note: **"O&M was designed to be more 'user-centric' with the target of the observation and the observed property as first-class objects"** (§3) — i.e. the spec itself frames SOSA/SSN as convergent with, but not identical in emphasis to, O&M.
- **OWL-Time alignment:** `sosa:phenomenonTime` has range `time:TemporalEntity`, i.e. it is typed directly against the W3C OWL-Time ontology's `TemporalEntity` class (§4.3.2.4), rather than a bespoke time class. This is the anchor point for aligning `EpiWeek` (see §5, OWL-Time, below) to `sosa:phenomenonTime`.

Source for all of §1: https://www.w3.org/TR/vocab-ssn/ (and anchor https://www.w3.org/TR/vocab-ssn/#SOSAObservableProperty)

---

## 6. OCHA COD-AB / HDX — Pakistan Administrative Boundaries (authoritative source for CHIP's `Location` P-codes)

Source: HDX CKAN API, `https://data.humdata.org/api/3/action/package_show?id=cod-ab-pak` (fetched via `curl` after direct WebFetch was blocked with HTTP 403 by HDX's bot protection; dataset page for humans: https://data.humdata.org/dataset/cod-ab-pak). Also verified directly by downloading and parsing the dataset's own GeoJSON attribute table.

### 6.1 Dataset identity

- **Title:** "Pakistan - Subnational Administrative Boundaries"
- **HDX dataset slug:** `cod-ab-pak`
- **Source organization on HDX:** OCHA Field Information Services Section (FISS)
- **Underlying data source:** World Food Programme SDI (per `dataset_source` field)
- **Part of:** "Global Subnational Administrative Boundaries" (https://data.humdata.org/dataset/cod-ab-global)
- **Version:** v01 (per `version` field embedded in the feature attributes, and per dataset notes: "Pakistan administrative level 0-3 boundaries (COD-AB) dataset version 01")
- **Provenance dates (from dataset notes):** boundaries created by source and last edited before publishing on 2 September 2022; "valid for use by the humanitarian community" from 9 September 2022; reviewed for accuracy and completeness on 27 September 2024.
- **Last modified (metadata):** 2026-08-14 (per HDX API `last_modified`/`metadata_modified` fields at time of this research — HDX keeps re-touching metadata timestamps even when the underlying boundary version is unchanged, so treat the *boundary* version as v01/2024-review, not the metadata date, as the meaningful version marker).

Source: https://data.humdata.org/api/3/action/package_show?id=cod-ab-pak

### 6.2 License (quote exact)

> License title: "Creative Commons Attribution for Intergovernmental Organisations (CC BY-IGO)"
> License URL: http://creativecommons.org/licenses/by/3.0/igo/legalcode
> License ID (CKAN): `cc-by-igo`

Source: https://data.humdata.org/api/3/action/package_show?id=cod-ab-pak

This is materially more permissive than GADM's license (§2.2): CC BY-IGO requires attribution but does **not** carry GADM's "no commercial use / no redistribution without permission" restriction. This makes OCHA COD-AB the better-fit license for a platform (CHIP) whose distribution terms are not yet fixed.

### 6.3 Admin-level structure (verbatim from dataset notes)

> "This dataset is structured into 3 levels:
> - Admin 1: 7 Province or Territory
> - Admin 2: 160 District
> - Admin 3: 577 Tehsil"

Source: dataset `notes` field, https://data.humdata.org/api/3/action/package_show?id=cod-ab-pak

**This 160-district Admin2 count was independently confirmed** by downloading `pak_admin_boundaries.geojson.zip` and parsing `pak_admin2.geojson`: it contains exactly **160 features**. This matches CHIP's own stated `Location` node count (~160 districts) exactly, confirming OCHA COD-AB Admin2 is the correct source geometry/identifier set for CHIP's `Location` nodes, not GADM.

### 6.4 P-code / attribute column names (from live data, admin2 layer)

Directly observed properties on a `pak_admin2.geojson` feature (district = Bagh, Azad Kashmir):

```json
{
  "adm2_name": "Bagh",
  "adm2_name1": null,
  "adm2_name2": null,
  "adm2_name3": null,
  "adm2_pcode": "PK101",
  "adm1_name": "Azad Kashmir",
  "adm1_name1": null,
  "adm1_name2": null,
  "adm1_name3": null,
  "adm1_pcode": "PK1",
  "adm0_name": "Pakistan",
  "adm0_name1": null,
  "adm0_name2": null,
  "adm0_name3": null,
  "adm0_pcode": "PK",
  "valid_on": "2022-09-09",
  "valid_to": null,
  "area_sqkm": 694.41686731,
  "version": "v01",
  "lang": "en",
  "lang1": null, "lang2": null, "lang3": null,
  "adm2_ref_name": "Bagh",
  "center_lat": 34.00345966,
  "center_lon": 73.73137722
}
```

**This directly confirms the task's example P-code**: `PK101` = Bagh district (Azad Kashmir province, `PK1`), exactly the `PK101`-style admin2 P-code identifier CHIP's `Location` nodes already key on.

Column-name pattern (lower-cased in this GeoJSON export; note that the more commonly cited OCHA COD naming convention elsewhere, e.g. in shapefile/geodatabase exports, uses upper-case `ADM2_PCODE`, `ADM2_EN`, `ADM1_PCODE`, `ADM1_EN`, `ADM0_PCODE` — both casings refer to the same fields, the GeoJSON export here just lower-cases them):
- `adm{N}_pcode` — the P-code identifier at level N (e.g. `PK`, `PK1`, `PK101`)
- `adm{N}_name` — primary name at level N; `_name1/_name2/_name3` are alternate-language name slots (null for English-only Pakistan export)
- `adm{N}_ref_name` — reference/canonical name
- `valid_on` / `valid_to` — temporal validity of the boundary version
- `area_sqkm`, `center_lat`, `center_lon` — geometry-derived attributes
- `version` — COD-AB dataset version tag (`v01`)
- `lang` — language code of the name fields

Source: `pak_admin2.geojson` inside `pak_admin_boundaries.geojson.zip`, downloaded from https://data.humdata.org/dataset/a64d1ff2-7158-48c7-887d-6af69ce21906/resource/c6521e04-75e1-41be-8e02-0554a424d9f4/download/pak_admin_boundaries.geojson.zip

### 6.5 Available resources / download URLs

| Resource | Format | URL |
|---|---|---|
| `pak_admin_boundaries.gdb.zip` | File Geodatabase | https://data.humdata.org/dataset/a64d1ff2-7158-48c7-887d-6af69ce21906/resource/fb374327-a40f-435e-b634-92e9518ab345/download/pak_admin_boundaries.gdb.zip |
| `pak_admin_boundaries.shp.zip` | Shapefile | https://data.humdata.org/dataset/a64d1ff2-7158-48c7-887d-6af69ce21906/resource/d2752403-3c34-4e03-8b4e-3e55500ded10/download/pak_admin_boundaries.shp.zip |
| `pak_admin_boundaries.geojson.zip` | GeoJSON | https://data.humdata.org/dataset/a64d1ff2-7158-48c7-887d-6af69ce21906/resource/c6521e04-75e1-41be-8e02-0554a424d9f4/download/pak_admin_boundaries.geojson.zip |
| `pak_admin_boundaries.xlsx` | XLSX (attribute table only, no geometry) | https://data.humdata.org/dataset/a64d1ff2-7158-48c7-887d-6af69ce21906/resource/cd81f0e7-50c7-4861-9e65-1f3134a7f5a5/download/pak_admin_boundaries.xlsx |

Source: https://data.humdata.org/api/3/action/package_show?id=cod-ab-pak

The `.geojson.zip` archive itself contains 12 files covering admin0-3 boundaries, admin capitals, admin lines, admin points, and "expanded metadata" (`_em`) variants of each (`pak_admin0.geojson`, `pak_admin0_em.geojson`, `pak_admin1.geojson`, `pak_admin1_em.geojson`, `pak_admin2.geojson`, `pak_admin2_em.geojson`, `pak_admin3.geojson`, `pak_admin3_em.geojson`, `pak_admincapitals.geojson`, `pak_adminlines.geojson`, `pak_adminlines_em.geojson`, `pak_adminpoints.geojson`) — directly observed from the downloaded zip's file listing.

---

## 2. GADM — Administrative Boundaries

Sources: https://gadm.org/metadata.html , https://gadm.org/data.html , https://gadm.org/license.html , https://gadm.org/download_v4.html , https://gadm.org/download_country.html , https://gadm.org/maps/PAK.html , https://gadm.org/maps/PAK/punjab_2.html

### 2.1 Version & coverage

- **Current version:** 4.1 (https://gadm.org/data.html). A v4.0.4 "beta" existed with a stated expectation that "a 'release' version 4.1 is expected by April 2022" (https://gadm.org/download_v4.html) — i.e. 4.1 is the current stable line as of this research.
- Note: gadm.org/data.html surfaced a forward reference to a **version 5 release date of January 2026** during this fetch (https://gadm.org/data.html) — worth re-checking gadm.org before final ontology lock, since CHIP is being built after that date.
- **Coverage:** GADM "delimits 400,276 administrative areas" globally (https://gadm.org/data.html).
- Data can be downloaded per-country or as a world dataset; per-country is the recommended path (https://gadm.org/download_country.html, https://gadm.org/download_world.html).

### 2.2 License — commercial-use restriction (quote exact wording)

> "The data are freely available for academic use and other non-commercial use. Redistribution or commercial use is not allowed without prior permission."

Source: https://gadm.org/license.html

Additional notes from the same page:
- The license explicitly permits use in academic research articles published by journals such as PLoS, Springer Nature, Elsevier, and MDPI, and authors may publish the resulting maps under open licenses like CC-BY (https://gadm.org/license.html).
- **Exception:** Austria's subdivision data is separately licensed under Creative Commons Attribution-ShareAlike 2.0 from the Government of Austria (https://gadm.org/license.html).
- **Implication for CHIP:** if CHIP or its outputs are ever used commercially or redistributed, GADM boundary geometries would require prior permission from GADM — this is a real constraint distinct from GADM's Pakistan admin data, and is the main reason to prefer the OCHA COD-AB Pakistan dataset (§6 below, CC BY-IGO, no commercial restriction) as the geometry source of record, using GADM only as a secondary/cross-reference layer if needed.

### 2.3 GID identifier scheme (verbatim structure + examples)

- "The GID starts with the three letter ISO 3166-1 alpha-3 country code. If there are subdivisions these are identified by a number from 1 to n" — concatenated to the parent code with a `.` delimiter, and a version suffix appended with `_` (https://gadm.org/metadata.html).
- Worked examples given by the spec page (using Afghanistan, AFG, as GADM's own illustrative country): first-level `AFG.1`, `AFG.2`, …, `AFG.n`; second-level `AFG.1.1`, `AFG.1.2`, `AFG.1.3`; version-suffixed form `AFG.3_1` (https://gadm.org/metadata.html).
- Applying the same documented pattern to Pakistan (`PAK` is Pakistan's ISO 3166-1 alpha-3 code) gives the general form: `GID_0 = PAK`, `GID_1 = PAK.1`…`PAK.7` (7 provinces/territories), `GID_2 = PAK.1.1`, `PAK.1.2`, … (districts within a province), each with a version suffix, e.g. `PAK.1.1_1` — this is the documented general pattern (https://gadm.org/metadata.html); a page enumerating live Punjab districts was fetched (https://gadm.org/maps/PAK/punjab_2.html: Rawalpindi, Gujranwala, Sargodha, Lahore, Faisalabad, Multan, Dera Ghazi Khan, Bahawalpur) but did not surface literal `GID_2` values in the fetched HTML, so treat `PAK.1.1_1`-style codes as pattern-derived, not spec-quoted, until confirmed from the downloaded attribute table.
- "The GID codes are persistent after version 3.6" — i.e. codes assigned from v3.6 onward are stable identifiers suitable for use as foreign keys (https://gadm.org/metadata.html).

### 2.4 Attribute/column schema (verbatim column meanings)

| Column | GADM's stated meaning |
|---|---|
| `GID_i` | "Preferred unique ID at level i" |
| `NAME_i` | "Official name in latin script" |
| `VARNAME_i` | "Alternate names in usage for the place, separated by pipes \|" |
| `NL_NAME_i` | Official name in non-Latin scripts |
| `TYPE_i` | Administrative type in local language |
| `ENGTYPE_i` | "Administrative type in English (following commonly used translations)" |
| `CC_i` | Country code used within the nation |
| `HASC_i` | Unique ID sourced from the Statoids database |
| `VALIDFR_i` | Date when data validity began |
| `VALIDTO_i` | Date when data validity ended |
| `REMARKS_i` | Comments on edits and historical changes |

Level 0 uses `UID`, `ID_0`, `GID_0`, `NAME_0`; levels 1-5 use the `_i`-suffixed pattern above.

Source: https://gadm.org/metadata.html

### 2.5 File formats and download URLs

Formats offered, with GADM's own descriptions (https://gadm.org/formats.html):
- **Geopackage** (`.gpkg`) — "a very good general spatial data file format (for vector data)"
- **Shapefile** — "an older, but still commonly used format" (bundle of `.shp`/`.shx`/`.dbf`/`.prj`)
- **Google Earth** `.kmz`
- **GeoJSON** `.json` — "useful for web mapping with javascript"

Confirmed live URL pattern on GADM's file host, UC Davis geodata server, root at `https://geodata.ucdavis.edu/gadm/gadm4.1/` with per-format subdirectories `shp/`, `gpkg/`, `json/` (directory index pages: https://geodata.ucdavis.edu/gadm/gadm4.1/, https://geodata.ucdavis.edu/gadm/gadm4.1/shp/, https://geodata.ucdavis.edu/gadm/gadm4.1/gpkg/, https://geodata.ucdavis.edu/gadm/gadm4.1/json/ — surfaced via web search of the UC Davis index; a Cambodia-analog file `gadm41_COD.gpkg` was directly observed at `https://geodata.ucdavis.edu/gadm/gadm4.1/gpkg/gadm41_COD.gpkg`, confirming the naming template `gadm41_<ISO3>.gpkg`). Applying the same template, Pakistan's geopackage is expected at `https://geodata.ucdavis.edu/gadm/gadm4.1/gpkg/gadm41_PAK.gpkg` and its shapefile bundle at `https://geodata.ucdavis.edu/gadm/gadm4.1/shp/gadm41_PAK_shp.zip` — **these two Pakistan URLs are pattern-inferred from the confirmed `gadm41_COD.gpkg` example, not individually confirmed by direct fetch** (direct fetches to `geodata.ucdavis.edu` failed twice with `ECONNREFUSED` during this research session, see method note below), so verify with a live request before depending on them.

Method note: `gadm.org/download_country.html`'s interactive country/format picker did not expose its underlying URL construction in the fetched static HTML, so the download URL had to be triangulated via `gadm.org/download_v4.html` (confirms the `https://geodata.ucdavis.edu/gadm/gadm[VERSION]/[FILENAME]` template, exemplified there by v4.0.4's `gadm404-shp.zip`) plus a live search-engine-cached index of the v4.1 directories.

### 2.6 Admin levels available for Pakistan, per GADM

Web search of secondary sources (not GADM's own page, since https://gadm.org/maps/PAK.html only rendered a partial country-overview excerpt) indicates GADM's Pakistan hierarchy is 3 levels: Level 1 = provinces/territories (1 capital territory, 4 provinces, 2 autonomous territories, 1 tribal area), Level 2 = 145 districts ("Zillahs"), Level 3 = 470 tehsils. Source: web search results summarizing GADM Pakistan structure (query run 2026-08-17; no single authoritative GADM page URL was returned for this exact figure — treat the 145/470 counts as approximate/secondary and cross-check against §6's OCHA COD-AB figures, which are primary and give a different, authoritative count: OCHA COD-AB lists 160 districts at Admin2 for Pakistan, see §6).

**Important discrepancy to flag (fact, not resolved here):** GADM's district count for Pakistan (~145 via secondary sources) differs from OCHA COD-AB's authoritative count (160 districts, confirmed directly from the downloaded COD-AB attribute data, §6). CHIP's own `Location` node count (~160) matches OCHA COD-AB, not GADM — reinforcing that OCHA COD-AB, not GADM, is the correct primary geometry/identifier source for CHIP's districts. GADM is documented here for completeness per the task, and as a cross-reference/enrichment layer only.

