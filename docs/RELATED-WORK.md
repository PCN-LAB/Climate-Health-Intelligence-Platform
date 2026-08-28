# CHIP — Related Work

**Audit recommendation #6** (`docs/GROUNDING-AUDIT.md` §6/§7): *"No prior-art survey was performed
for the platform as a whole."* This document is that survey. It was never performed before this
pass; every source below was fetched and read (not assumed) during this pass, dated 2026-08-28,
except where explicitly marked as coming from `docs/GROUNDING-AUDIT.md`'s own already-verified
research.

**Standard applied**, per audit §0: an international artefact needs no local specificity to be
good grounding. The question for each item below is not "is this Pakistani" but "does it solve
our problem, and if we didn't adopt it, why not." Where prior art is honestly stronger than what
CHIP built, that is stated plainly — a related-work section that only finds reasons to reject
everything is not a real survey.

---

## 1. Geospatial and climate-health knowledge graphs

### 1.1 KnowWhereGraph

**What it is.** A large public geospatial knowledge graph. Fetched directly (`arxiv.org/pdf/2410.13948`,
"The KnowWhereGraph Ontology", 2024). From its own abstract: *"KnowWhereGraph is one of the
largest fully publicly available geospatial knowledge graphs. It includes data from 30 layers on
natural hazards (e.g., hurricanes, wildfires), climate variables (e.g., air temperature,
precipitation), soil properties, crop and land-cover types, demographics, and human health..."*
— *"resulting in a knowledge graph with over 28 billion triples."* Built with a public SPARQL
endpoint, using a "modular ontology modeling" (MOMo) methodology.

**How it overlaps CHIP.** Directly, at the top level: hazards + climate + human health in one
graph, exactly CHIP's domain combination. It also **reuses SOSA/SSN**, the same backbone CHIP is
built on — independent convergence on the same choice is a point in favour of that choice, not
against it. Confirmed by direct fetch: *"As mentioned previously, SOSA/SSN was reused within the
KWG ontology. In particular, we model observations made by sensors that detect physical properties
(e.g., climate, weather, hazard properties)... and information about demographics and public
health (e.g., disease statistics, socioeconomic indicators such as poverty and social
vulnerability)."*

**Where it differs from CHIP, materially.** Two things, both checked by direct read of the paper,
not assumed:

1. **What "health" means in each graph is different.** KWG's health layer is US county-level
   social-vulnerability and aggregate disease-statistics data (the paper's own example: *"mentally
   unhealthy days"* from CDC/University of Wisconsin Population Health Institute, joined at
   county grain). CHIP's health layer is a weekly, district-grain, disease-specific case-count
   surveillance feed with a controlled `SurveillanceCategory` vocabulary, a `confirmationStatus`
   progression, and per-bulletin provenance (`sourceFile`, `tableNo`, `sourceRow`). KWG does not
   model IDSR-style disease surveillance case reporting at all — it was not built for that
   problem.
2. **How `sosa:observableProperty` is used is different, and KWG says so itself:** *"different
   from traditional works of using SOSA/SSN, in which sosa:observableProperty (often defined by
   experts) is used to integrate different datasets, KWG mainly relies on the spatiotemporal
   dimension... and our way of modeling sosa:observableProperty is mainly bottom-up."* CHIP is
   the "traditional" pattern KWG explicitly contrasts itself with: our `SurveillanceCategory` /
   `ClimateVariable` classes *are* expert-defined observable properties doing the integration
   work, not a spatial-grid join.

**Verdict: not built on, and honestly assessed as a near-miss rather than irrelevant.** KWG is the
closest thing to "does a platform like ours already exist" that was found, and the answer is: a
much larger graph exists in the same three domains, but at a different grain (county/region,
social indicators) and with a different integration strategy (spatial join vs. expert-curated
observable properties) than the disease-surveillance-case-count problem CHIP solves. A reviewer
asking "why not just use KnowWhereGraph" now has a real answer: KWG doesn't carry IDSR-grain
disease case data, and its own paper explains why its modeling strategy wouldn't fit that data
even if it did. This is corroboration for the "SOSA backbone, expert-curated ObservableProperty"
choice CHIP already made (audit item #1), not a reason to change it.

### 1.2 ROBOKOP

**What it is.** A large biomedical knowledge graph. Per a review paper fetched directly
(`arxiv.org/html/2306.04802v4`, "A Review on Knowledge Graphs for Healthcare"): ROBOKOP has been
used *"to validate associations between workplace chemical exposures and immune-mediated
diseases"* and for *"systematic evidence mapping in environmental health"*; per the review's own
comparison table, ROBOKOP is one of the largest biomedical KGs surveyed (8.6M nodes, 130.4M
edges, 1064 edge types).

**How it overlaps CHIP.** ROBOKOP's exposure→disease validation use case is structurally the same
shape as CHIP's climate→dengue causal chain: an edge asserting a relationship between an exposure
and an outcome, with evidence attached. **This is the more useful comparator for CHIP's
`CORRELATES_WITH`/`INCREASES` edge design than a full biomedical-KG adoption would be** — not
because CHIP should ingest ROBOKOP's graph (wrong domain, wrong grain — pharmacovigilance/chemical
exposure, not weekly disease surveillance), but because ROBOKOP's edge-provenance pattern
(attaching structured evidence to a typed causal edge, at the scale of 130M edges) is exactly the
kind of discipline audit rec #3 asks CHIP to apply to five edges. **Honest admission:** ROBOKOP
almost certainly has a more mature evidence-scoring/provenance model on its edges than CHIP's
current `evidence` free-text string + `epistemic_status` enum (see §3 below on SEPIO for the same
point from a different angle). This is a real gap, not resolved by this pass — see
`docs/GROUNDING-AUDIT.md` §3.3 / rec #7 (SEPIO adoption), which is a separate, unassigned
recommendation.

**Verdict: not built on** (wrong domain — pharmacological/chemical exposure networks, not disease
surveillance), **but its edge-evidence pattern is a legitimate design target** CHIP has not yet
reached.

### 1.3 "Knowledge Graph Analysis of Human Health Research Related to Climate Change" (PMC7599824)

**What it actually is — a correction to the audit's characterization.** The audit's §6 table lists
this as "Prior KG work in this exact domain." Direct fetch of the paper (`pmc.ncbi.nlm.nih.gov/
articles/PMC7599824/`) shows this is **not a semantic/RDF knowledge graph** — it is a
**bibliometric co-citation and keyword co-occurrence analysis of the published literature**, using
HistCite and CiteSpace over 6,719 Web of Science articles (2003–2018) to map *research trends*
(which countries publish, which keywords cluster, which papers are most cited), not to represent
climate–health *facts* as queryable triples. The word "knowledge graph" in its title refers to a
citation-network visualization, a different and older sense of the term than CHIP's SOSA/RDF
usage.

**How it overlaps CHIP.** Useful only for positioning/context — e.g. its finding that climate-health
research is dominated by US/Australia/UK output and that *"temperature, air pollution, and heat
waves"* are the field's dominant research hotspots is a reasonable pointer to what published
literature exists to cite elsewhere in this grounding effort. It provides no ontology, no schema,
and no data to build on.

**Verdict: not comparable, and the audit's framing of it as "prior KG work in this exact domain"
should be read as "prior *bibliometric-network* work in this exact research area," not as a
semantic-KG precedent.** This is flagged here rather than silently corrected in the audit, per the
instruction not to modify `docs/GROUNDING-AUDIT.md`.

---

## 2. Exposure-event ontologies

### 2.1 ECTO — Environmental Conditions, Treatments and Exposures Ontology

**What it is.** An OBO Foundry ontology for organismal exposures. Fetched directly
(`pmc.ncbi.nlm.nih.gov/articles/PMC9951428/`, *"The Environmental Conditions, Treatments, and
Exposures Ontology (ECTO): connecting toxicology and exposure to human health and beyond"*,
Journal of Biomedical Semantics 14:3, 2023). Confirmed OBO Foundry registration in its own text:
*"ECTO is an Open Biological and Biomedical Ontology (OBO) Foundry ontology that is designed for
interoperability, reuse, and axiomatization with other ontologies."* It is species-agnostic,
built with Dead Simple OWL Design Patterns (DOSDP), contains 2,700+ exposure terms, and is
compositional over other OBO ontologies including **ENVO** — which CHIP already uses independently
for climate/hazard terms, a second point of convergence.

**How it overlaps CHIP.** Directly: CHIP's `chip:ExposureCategory` (Dog Bite, Snake Bite) and
`chip:HazardEvent` (Flood, Drought, HeatWave, StandingWater) are both, in ECTO's terms, exposure
classes. ECTO is the OBO-registered home for exactly this kind of concept.

**Why CHIP did not adopt it as a formal import, checked directly rather than assumed.** ECTO
models the *type taxonomy* of an exposure (what kind of exposure this is — dietary, occupational,
chemical, biological) but, per direct fetch, treats the spatiotemporal instance structure as
secondary: *"The contextual aspects of the exposure including temporality and location are
currently modeled as annotations in the ECTO model."* CHIP's `chip:HazardEvent` needs exactly the
opposite emphasis — it is `rdfs:subClassOf sosa:Observation` specifically so that
`sosa:phenomenonTime` → `chip:EpiWeek` and `sosa:hasFeatureOfInterest` → `chip:Location` are
first-class, queryable, not annotations. Adopting ECTO wholesale would mean giving up the SOSA
observation structure that makes CHIP's spatial/temporal joins work. **Honest assessment: this is
a real gap in CHIP, not a reason ECTO is wrong.** CHIP's `chip:DogBite`/`chip:SnakeBite`/hazard
event *type* taxonomy is minted where ECTO's *type* taxonomy already exists and is
better-governed.

**Recommendation (not implemented in this pass — flagged for a future pass or the ontology
worker's next session):** align `chip:ExposureCategory` and `chip:HazardEvent` subclasses to ECTO
type-classes via non-normative `skos:closeMatch`, the same pattern the audit recommends for
ESSO in §3.1 — keep the SOSA/SSN structural backbone (CHIP's own), borrow ECTO's governed type
vocabulary (non-normative alignment, not a replacement).

---

## 3. Evidence and provenance ontologies

### 3.1 SEPIO — Scientific Evidence and Provenance Information Ontology

Per `docs/GROUNDING-AUDIT.md` §3.3 (audit's own verified research, carried over here rather than
re-fetched — the audit already did this work and cites the OBO Foundry registration directly):
SEPIO is OBO Foundry registered, maintained by the Monarch Initiative, and separates scientific
*Assertions* (conclusions drawn from evidence and inference) from *"accounts of directly observed
facts... made in the absence of evidence and inference"* — precisely CHIP's `hypothesized` vs
`observed` distinction, arrived at independently.

**How it overlaps CHIP.** CHIP's `epistemic_status` enum (`observed`/`asserted`/`hypothesized`) is,
per the audit, "structurally very close to SEPIO's model" — CHIP re-derived a simplified fragment
of an existing, better-governed ontology instead of adopting it.

**Why not adopted in this pass.** Adopting SEPIO is audit recommendation #7 (Medium–High effort),
**not one of the five recommendations (#2–#6) assigned to this pass**. It is recorded here for
completeness of the related-work survey, honestly, as unimplemented: CHIP's current
`epistemic_status` remains a MINTED simplification of a REUSABLE artefact, and that gap is not
closed by this document. The citations for each causal edge added in this pass (§2 of
`docs/GROUNDING-IMPLEMENTATION.md`) are stored as `dc:source`/plain evidence text, not as SEPIO
`EvidenceLine`/`EvidenceItem` structures — a future SEPIO adoption would give those citations a
much richer, queryable representation than a string.

### 3.2 PROV-O

W3C Recommendation, same governance class as SOSA/SSN (which CHIP already uses). Models
*derivation* provenance — which file, which process, which agent produced a value — complementary
to, not a substitute for, SEPIO's epistemic-strength modeling. CHIP's existing `chip:sourceFile`,
`chip:tableNo`, `chip:sourceRow` properties (seen in `pipeline/kg/out_v2/chip-tbox.ttl`) are
already PROV-shaped in spirit but not formally aligned to `prov:wasDerivedFrom`/`prov:Activity`.
Not adopted in this pass (same reasoning as SEPIO — this is audit rec #7, unassigned); recorded
for completeness.

---

## 4. Syndromic and surveillance-specific ontologies

### 4.1 SSO / ESSO

Per audit §3.1 (audit's own research, carried over): SSO (Syndromic Surveillance Ontology,
McGill) was downloaded and inspected; rejected on governance grounds — no PURL, no licence,
unmaintained since ~2009. **ESSO** (Extended SSO) is, per the audit, *"already reorganised to
conform to SKOS"* — the same mapping mechanism CHIP already uses for its DOID alignments — and
includes preferred/alternative/hidden labels that would directly solve CHIP's `reportedAs`
surface-form problem, but shares SSO's governance defects (CEUR workshop paper, not a maintained
resource).

**How it overlaps CHIP.** `chip:SurveillanceCategory` (ILI, SARI, AWD, AFP, Dog Bite — categories
with no DOID equivalent) is exactly SSO/ESSO's problem space.

**Why not adopted.** Governance: no stable PURLs, no license, not maintained. CHIP's own
`chip:SurveillanceCategory` is kept, but per audit recommendation #8 (also unassigned to this
pass, Medium effort) should be aligned to ESSO concepts via non-normative `skos:closeMatch` as
documentation of convergent design, while DOID remains the only load-bearing alignment. Not
implemented here.

### 4.2 AHSO — Animal Health Surveillance Ontology

Peer-reviewed: Dórea FC, Vial F, Hammar N, Lindberg A, Lambrix P, Blomqvist J, Revie CW.
*"Drivers for the development of an Animal Health Surveillance Ontology (AHSO)."* Preventive
Veterinary Medicine 166 (2019): 39–48 (bibliographic details confirmed via search of the
publisher/PubMed/Strathprints listings 2026-08-28; full text behind a ScienceDirect paywall not
directly fetchable in this pass — treat detailed claims below as sourced from the paper's own
listed abstract/summary, not independently re-verified page-by-page).

**How it overlaps CHIP.** Per its listed abstract, AHSO exists to solve exactly CHIP's integration
problem — *"hindrances to integration and interoperability among surveillance systems when data
emerge from different sources"* — for animal rather than human health, built in OWL, combining
domain-expert knowledge with reused ontological components from related disciplines. This is the
closest published precedent, in *problem shape*, to what `chip:SurveillanceCategory` /
`chip:SurveillanceSystem` / `chip:reportedBy` / `chip:confirmationStatus` are trying to do for
IDSR/DHIS2/PITB-DSS.

**Why not adopted directly.** Wrong domain (animal, not human, health) — but the design
*pattern* (surveillance-system-as-sensor, case-definition-carrying category, multi-source
integration) is convergent with CHIP's own independently-arrived-at design. **Honest
assessment:** this convergence is a point of corroboration for CHIP's `SurveillanceCategory`
design (audit item #7), similar to the KnowWhereGraph SOSA convergence above — two independent
groups solving structurally similar surveillance-integration problems arrived at similar
ontology shapes, which is evidence the shape is reasonable, not proof it's optimal.

---

## 5. Under-reporting and censoring statistics

Covered in full in `docs/GROUNDING-IMPLEMENTATION.md` §5 (audit rec #5, positioning
`chip:RankCensoredObservation`). Summary for this survey:

- **Gibbons et al. 2014** (BMC Public Health 14:147) — defines under-ascertainment
  (community-level, never sought care) vs. underreporting (healthcare-level, sought care but not
  captured) as the field's standard two-mechanism distinction. CHIP's rank-censoring is neither.
- **Pagano, Tu, De Gruttola & MaWhinney 1994** (Biometrics 50(4):1203–1214) — the classical
  censored/truncated-regression treatment of surveillance reporting delay; assumes an unknown
  bound that must be modelled.
- **2025 arXiv under-reported-data framework** (`arxiv.org/abs/2509.10668`) — models reported
  counts as a binomially thinned latent process; again, the true count is unobserved and
  estimated.
- **Marginal moment matching for underreported endemic-epidemic models** (`arxiv.org/pdf/
  2003.05885`, linked in the audit, not independently re-fetched in this pass) — a further
  method in the same "unknown bound, must be estimated" family.

**Honest assessment.** This is the strongest, most mature body of prior art touched by this
survey — a genuine 20+ year statistical literature on exactly the class of problem CHIP has (an
undercounted surveillance series). CHIP's contribution is narrow and should be described as such:
not a new general method for under-reporting, but the observation that one specific,
data-verifiable truncation mechanism (a top-N ranked table) yields an *observed* rather than
*modelled* bound — a special case that happens to be easier than the general problem the cited
literature solves, not a replacement for that literature. Any future work correcting CHIP's
rank-censored dengue counts for genuine under-ascertainment/underreporting *underneath* the
rank-censoring layer should use the cited methods above, not invent a new one.

---

## 6. Summary verdicts

| Prior art | Domain match | Adopted? | Verdict |
|---|---|---|---|
| KnowWhereGraph | Same 3 domains (hazard/climate/health), different grain and integration strategy | No | Near-miss; corroborates CHIP's SOSA + expert-ObservableProperty choice |
| ROBOKOP | Biomedical KG, exposure→disease edges | No (wrong domain) | Edge-evidence pattern is a legitimate unmet design target (→ SEPIO, rec #7) |
| PMC7599824 "KG analysis" | Bibliometric network, not semantic KG | No — not comparable | Audit's characterization corrected here: it is not KG prior art in CHIP's sense |
| ECTO | Exposure-event ontology, OBO-registered | No | Structural mismatch (annotations vs. SOSA Observation); alignment via `closeMatch` recommended, not implemented |
| SEPIO | Evidence/provenance ontology, OBO-registered | No (rec #7, unassigned) | Stronger than CHIP's own `epistemic_status`; genuine gap, openly stated |
| PROV-O | W3C provenance standard | No (rec #7, unassigned) | Complementary to SEPIO; genuine gap |
| SSO / ESSO | Syndromic surveillance ontology | No (governance) | ESSO's SKOS-native design is convergent with CHIP; alignment recommended (rec #8, unassigned) |
| AHSO | Animal health surveillance ontology, peer-reviewed | No (wrong domain) | Convergent design pattern; corroboration, not a source to import |
| Under-reporting/censoring literature | Statistics, not ontology | Positioned, not adopted | Strongest prior art found; CHIP's contribution is a narrow special case, stated precisely in `docs/GROUNDING-IMPLEMENTATION.md` §5 |

**What this survey did not find:** a published, actively maintained knowledge graph or ontology
that already does what CHIP does — IDSR/DHIS2/PITB-DSS-grain disease surveillance, joined to
climate reanalysis, at Pakistani-district/epi-week grain, with an explicit epistemic-status
discipline on every edge. That absence is itself a finding worth stating plainly: CHIP is not
reinventing an existing platform, but it is built from parts (SOSA, DOID, ENVO, and now — per
this pass — WHO IDSR and the Stegomyia index framework) that all have governed, citable
homes, and two of its own MINTED constructs (`epistemic_status`, `chip:SurveillanceCategory`)
have direct, better-governed published analogues (SEPIO; ESSO/AHSO respectively) that a future
pass should align to non-normatively, per audit recommendations #7 and #8.
