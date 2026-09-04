# Ontology Research — Health/Disease Vocabulary for CHIP

Status: COMPLETE

Scope note: CHIP's surveillance data is drawn from Pakistan NIH IDSR bulletins and consists largely of
**suspected syndromic categories**, not laboratory-confirmed diseases. The vocabulary includes both
etiologically-named diseases (Malaria, Dengue, Typhoid, Measles, Diphtheria, Pertussis, Mumps,
Chickenpox, Neonatal Tetanus, CCHF, Chikungunya, Leishmaniasis, Brucellosis, Anthrax, Rabies, Mpox,
Nipah, Zika, Hepatitis A/B/C/E, Tuberculosis, COVID-19, Polio) and syndromic/surveillance-construct
categories that are NOT diseases per se (ILI, SARI, AD (Non-Cholera), AWD, AFP, Dog Bite). This report
gathers raw material on existing ontologies to ground both halves of that vocabulary. It does not
propose a CHIP-specific ontology design.

---

## 1. Human Disease Ontology (DOID)

### Identity

- **Full name:** Human Disease Ontology (commonly "Disease Ontology", DO / DOID).
- **Maintaining body:** Institute for Genome Sciences, University of Maryland School of Medicine (Baltimore), in collaboration with Mouse Genome Database (MGD) and Rat Genome Database (RGD). Part of the OBO Foundry. [disease-ontology.org](https://www.disease-ontology.org/do/), [OBO Foundry DOID page](https://obofoundry.org/ontology/doid.html)
- **Current version:** Monthly dated releases; latest observed at research time was **v2026-07-31** (released 2026-08-01), containing **12,247 disease classes** (9,975 with textual definitions, 81.4%). Prior monthly releases: v2026-06-30, v2026-05-30, v2026-04-30, v2026-03-31. [GitHub Releases](https://github.com/DiseaseOntology/HumanDiseaseOntology/releases). Note: a separately-crawled aggregator (ontolearner) reported 15,343 classes as of an index dated 2024-12-18 — the discrepancy likely reflects different snapshot dates/counting methods (main-branch OWL vs. released doid.owl); treat the GitHub release page as authoritative for "current" figures. [ontolearner DOID page](https://ontolearner.readthedocs.io/benchmarking/medicine/doid.html)
- **License: CC0 1.0** (public-domain dedication, no restrictions on reuse) — confirmed by OBO Foundry registry entry. [obofoundry.org/ontology/doid.html](https://obofoundry.org/ontology/doid.html)

### Canonical download URLs

- OWL (pre-reasoned, canonical PURL, updated daily from GitHub main): `http://purl.obolibrary.org/obo/doid.owl`
- OBO: `http://purl.obolibrary.org/obo/doid.obo`
- Source/dev tree (OWL, OBO, and other release artifacts, incl. JSON via ROBOT conversion in release folders): `https://github.com/DiseaseOntology/HumanDiseaseOntology/tree/main/src/ontology`
- Dated release assets: `https://github.com/DiseaseOntology/HumanDiseaseOntology/releases`
- Also mirrored by OntoBee, BioPortal, and EBI OLS.
[obofoundry.org/ontology/doid.html](https://obofoundry.org/ontology/doid.html), [disease-ontology.org/downloads](https://disease-ontology.org/downloads/), [GitHub repo](https://github.com/DiseaseOntology/HumanDiseaseOntology)

### ID format

- CURIE form: `DOID:<integer>`, e.g. **`DOID:12365`** (malaria), **`DOID:2945`** (severe acute respiratory syndrome).
- IRI/PURL form: `http://purl.obolibrary.org/obo/DOID_<integer>` (underscore, not colon), e.g. `http://purl.obolibrary.org/obo/DOID_12365`.
- Root term: `DOID:4` ("disease"). [DO FAQ](https://disease-ontology.org/about/faq/)

### Programmatic access

- **DO's own REST API** (OpenAPI 3.1): base URL `https://api.disease-ontology.org/v1`, with term lookup, advanced search, and faceted search endpoints; full spec on SwaggerHub: `https://app.swaggerhub.com/apis/UMIGS/DiseaseOntology/1.0.0`. [disease-ontology.org/do-kb/api_doc](https://www.disease-ontology.org/do-kb/api_doc)
- **DO-KB SPARQL sandbox:** `https://www.disease-ontology.org/do-kb/sparql`
- **DO-KB Faceted search UI:** `https://www.disease-ontology.org/do-kb/facet`
- **EBI Ontology Lookup Service (OLS4) API** — general-purpose, used throughout this research, e.g. `https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=doid`, and term/children lookups such as `https://www.ebi.ac.uk/ols4/api/ontologies/doid/terms/<url-encoded-IRI>/children`.
- Also queryable via BioPortal and OntoBee APIs (standard OBO tooling).

### Top-level class hierarchy

Direct children of the root `DOID:4` "disease" (8 top-level branches), retrieved via OLS4:

1. `DOID:0014667` — disease of metabolism
2. `DOID:0050117` — disease by infectious agent
3. `DOID:0080015` — physical disorder
4. `DOID:14566` — disease of cellular proliferation
5. `DOID:150` — disease of mental health
6. `DOID:225` — syndrome
7. `DOID:630` — genetic disease
8. `DOID:7` — disease of anatomical entity

[EBI OLS4 API, ontologies/doid/terms/DOID_4/children](https://www.ebi.ac.uk/ols4/api/ontologies/doid/terms/http%253A%252F%252Fpurl.obolibrary.org%252Fobo%252FDOID_4/children)

This is a genuinely multi-parental/polyhierarchical structure — e.g. "intestinal cancer" appears simultaneously under "disease of cellular proliferation" and under the relevant "disease of anatomical entity" (gastrointestinal system disease) branch, per the DO literature (see §2/§3 below). Primary edges use `is_a` (etiology-based subtyping); DO also asserts `RO:0001025 located_in` (anatomical grounding) and `RO:0003304 contributes_to_condition` (susceptibility→condition linking), among others documented in the DO update papers below.

### Does DOID model syndromic surveillance categories?

**No — DOID is a nosology of etiologically/anatomically-defined diseases, not a case-definition or syndromic-surveillance ontology.** Direct OLS4 searches (scoped to the `doid` ontology) for the CHIP syndromic terms returned:

| CHIP syndromic term | DOID search result |
|---|---|
| ILI (influenza-like illness) | **0 results** — no DOID term |
| SARI (severe acute respiratory infection) | 0 results for that exact phrase, but "severe acute respiratory **syndrome**" (SARS) exists as `DOID:2945` — a specific named viral disease, not a generic surveillance syndrome category |
| AWD / "acute watery diarrhoea" | **0 results** for the phrase; only `DOID:1498` "cholera" (an etiological disease) surfaces from diarrhea-related searches |
| AD (Non-Cholera) / generic acute diarrhoea | DOID has `DOID:13250` "diarrhea" and `SYMP:0000570` "diarrhea" (imported Symptom Ontology term) — these are generic symptom/manifestation terms, not a "non-cholera acute diarrhoea" surveillance case-definition |
| AFP (acute flaccid paralysis) | **0 results** for the phrase; DOID only has actual paralytic diseases (`DOID:0050515` paralytic poliomyelitis, `DOID:4953` poliomyelitis, `DOID:11285` tick paralysis) — no generic "AFP" surveillance-syndrome node |
| Dog Bite (rabies exposure proxy) | **0 results** for "dog bite" as a term; the search only surfaced `DOID:11260` rabies and `DOID:2123` tularemia as topically related diseases |

Conclusion: DOID's scope is deliberately etiological/nosological ("disease... organized by etiology" per OBO Foundry's own description). Syndromic/case-definition constructs used in public-health surveillance (ILI, SARI, AWD, AFP, exposure proxies like dog bite) fall **outside** DOID's modeling scope and would need to be sourced from elsewhere (see §4) or modeled as a CHIP-specific "SurveillanceSyndrome" class distinct from `Disease`.

### DOID terms found for CHIP vocabulary items (etiological diseases)

All retrieved via EBI OLS4 (`https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=doid`):

| CHIP term | DOID ID(s) | Label(s) |
|---|---|---|
| Malaria | `DOID:12365` | malaria (general); also `DOID:14067` P. falciparum malaria, `DOID:12978` P. vivax malaria, `DOID:12919` P. ovale malaria, `DOID:14324` P. malariae malaria, `DOID:14325` mixed malaria, `DOID:14069` cerebral malaria, `DOID:14068` blackwater fever |
| Dengue | `DOID:12205` | dengue disease; also `DOID:12206` dengue hemorrhagic fever, `DOID:0050125` dengue shock syndrome, `DOID:0050143` asymptomatic dengue |
| Typhoid | `DOID:13258` | typhoid fever |
| Measles | `DOID:8622` | measles; also `DOID:0070702` measles inclusion body encephalitis |
| Diphtheria | `DOID:11405` | diphtheria; also `DOID:12275` cutaneous diphtheria, `DOID:13310` diphtheritic peritonitis |
| Pertussis | `DOID:1116` | pertussis; also `DOID:11750` Bordetella parapertussis whooping cough |
| Mumps | `DOID:10264` | mumps |
| Chickenpox | `DOID:8659` | chickenpox |
| Neonatal Tetanus | `DOID:13521` | tetanus neonatorum; general `DOID:11338` tetanus |
| CCHF | `DOID:12287` | Crimean-Congo hemorrhagic fever |
| Chikungunya | `DOID:0050012` | chikungunya |
| Leishmaniasis | `DOID:9065` | leishmaniasis; also `DOID:9111` cutaneous, `DOID:9146` visceral, `DOID:9155` mucocutaneous |
| Brucellosis | `DOID:11077` | brucellosis; species-specific: `DOID:11076` B. suis, `DOID:14019` B. canis, `DOID:14456` B. melitensis, `DOID:14457` B. abortus |
| Anthrax | `DOID:7427` | anthrax disease; also `DOID:7426` cutaneous, `DOID:13386` gastrointestinal, `DOID:0050059` oropharyngeal, `DOID:0050160` inhalation, `DOID:0081239` injection |
| Rabies | `DOID:11260` | rabies |
| Mpox | `DOID:3292` | mpox |
| Nipah | `DOID:0050192` | Nipah virus encephalitis |
| Zika | `DOID:0060478` | Zika fever; also `DOID:0080180` Zika virus congenital syndrome |
| Hepatitis A | `DOID:12549` | hepatitis A |
| Hepatitis B | `DOID:2043` | hepatitis B |
| Hepatitis C | `DOID:1883` | hepatitis C |
| Hepatitis E | `DOID:4411` | hepatitis E |
| Tuberculosis | `DOID:399` | tuberculosis (general); 9+ site-specific subtypes (pulmonary/extrapulmonary), e.g. `DOID:9861` miliary TB, `DOID:1638` CNS TB, `DOID:1639` skeletal TB |
| COVID-19 | `DOID:0080600` | COVID-19; also `DOID:0081014` non-severe, `DOID:0081013` severe, `DOID:0081012` critical, `DOID:0080848` long COVID, `DOID:0080711` multisystem inflammatory syndrome in children |
| Polio | `DOID:4953` | poliomyelitis; also `DOID:0050515` paralytic poliomyelitis, `DOID:4986` nonparalytic poliomyelitis, `DOID:9786` bulbar polio, `DOID:0050513` spinal polio, `DOID:0050514` bulbospinal polio, `DOID:4952` postpoliomyelitis syndrome |

Not found in DOID at all (confirms the syndromic-gap finding above): **ILI, SARI (as a generic construct — only the specific disease SARS exists), AWD (as a generic construct — only cholera exists), AFP (as a generic construct — only specific paralytic diseases exist), Dog Bite, and "AD (Non-Cholera)"** as a named case-definition class.

Sources for this subsection: EBI OLS4 API search results, `https://www.ebi.ac.uk/ols4/api/search?q=<term>&ontology=doid` (queried per term, August 2026).

---

## 2. PMC5897730 — "Disease Ontology: improving and unifying disease annotations across species" (Bello et al., 2018)

**Note on source identity:** Both PMC5897730 and PMC8728220 (§3) turn out to be primary DO literature itself (the 2018 and 2022 "DO update" papers), not independent third-party ontologies. This is reported faithfully rather than forced into a different shape — they are the two key methods papers that document how DO's relation model, cross-references, and infectious-disease/etiology framework were built, which is directly useful raw material for grounding CHIP.

### Citation
Bello SM, Shimoyama M, Mitraka E, Laulederkind SJF, Smith CL, Eppig JT, Schriml LM. "Disease Ontology: improving and unifying disease annotations across species." *Disease Models & Mechanisms*, 2018, 11(3):dmm032839. DOI: [10.1242/dmm.032839](https://doi.org/10.1242/dmm.032839). PMCID: PMC5897730. [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC5897730/), [journal](https://journals.biologists.com/dmm/article/11/3/dmm032839/53189/Disease-Ontology-improving-and-unifying-disease), [PDF](https://www.disease-ontology.org/media/publication-pdfs/Bello2018.full.pdf)

### Problem solved
Cross-species/cross-database disease annotation was fragmented: researchers integrating model-organism data (mouse, rat) with human disease data used disparate vocabularies (OMIM, MeSH, RDO), requiring manual reconciliation and blocking computational inference. Verbatim: *"Model organisms are vital to uncovering the mechanisms of human disease and developing new therapeutic tools. Researchers collecting and integrating relevant model organism and/or human data often apply disparate terminologies (vocabularies and ontologies), making comparisons and inferences difficult."* Three databases — Mouse Genome Database (MGD), Rat Genome Database (RGD), and DO — collaborated to make DO the unifying resource.

### What DO is (per this paper)
Verbatim: *"The DO's primary purpose is to provide the biomedical community with a consistent, reusable and sustainable resource for descriptions of all human diseases with extensive cross-mapping to other disease vocabularies."*

And: *"DO provides a unified etiology-based human disease classification, maintaining up-to-date disease nomenclature with extensive cross-references to National Cancer Institute (NCI) Thesaurus, OMIM, MeSH, ICD9CM, ICD10, ICD10CM, Orphanet, National Organization for Rare Disorders (NORD), SNOMED Clinical Terms (CT), Unified Medical Language System (UMLS), Experimental Factor Ontology (EFO)."*

### Class hierarchy / relations
- Primary structural relation is `is_a` (subtype), producing an etiology-based tree.
- Relations formalized via the OBO Relation Ontology (RO). Verbatim: *"Defined relationships between two ontology terms are captured using the Open Biological and Biomedical Ontology (OBO) Foundry's Relation Ontology (RO); this allows data annotated to a highly specific (child) term to be inferred to be associated with all of the less specific (parent) terms that are related to it."*
- New relation added in this work cycle: **`contributes to condition` (RO:0003304)**, used to link OMIM disease-susceptibility terms to DO disease terms. Verbatim definition quoted from RO: *"A relationship between an entity (e.g. a genotype, genetic variation, chemical, or environmental exposure) and a condition (a phenotype or disease), where the entity has some contributing role that influences the condition."*
- Anatomical grounding via **`located in` (RO:0001025)** relations to UBERON anatomy terms, which let a term be multiply classified (e.g., a brain cancer inferred under both the cancer branch and the nervous-system-disease branch). Verbatim: *"The addition of anatomy-based relations to a term allows for multiple parents to be inferred and displayed."*
- Worked example: Parkinson's disease (`DOID:14330`) → early-onset Parkinson disease (`DOID:0060894`) → autosomal recessive early-onset Parkinson disease 6 (`DOID:0060369`).

### Evaluation of alternative vocabularies (directly relevant to CHIP's choice of `icd10` as a Disease key)
Verbatim: *"The ICD vocabularies, developed primarily for medical billing, contain many non-disease terms related to injuries and medical procedures that would require extensive filtering prior to use. The SNOMED vocabulary was excluded due to licensing issues for non-US users."* — This is a direct, citable caution against keying a disease ontology purely on ICD codes, and a licensing red flag for SNOMED CT reuse outside the US (relevant to a Pakistan-based platform).

### Quantitative results of the described expansion
Over 1,200 new disease terms added; ~1,900 new cross-references added (1,800 OMIM, 620 ORDO, 130 ICD10, 60 MeSH); 1,100+ new `located in` relationships; 815 new terms for OMIM phenotypic series members.

### Artifact availability
- GitHub: `https://github.com/DiseaseOntology/HumanDiseaseOntology` (OWL/OBO, simple and merged/reasoned variants)
- Official site: `http://www.disease-ontology.org`
- Registered in OBO Foundry and BioPortal.

### Relevance to CHIP
This paper is the primary evidence for (a) DO's RO-based relation vocabulary CHIP could reuse conceptually (`is_a`, `located_in`/`disease_has_location`, `contributes_to_condition`, `transmitted_by` — see §3), (b) DO's explicit ICD10/ICD10CM cross-reference set, which is the most direct bridge for CHIP's existing `icd10` key on `Disease` nodes (DO terms carry ICD10 xrefs that can be looked up rather than invented), and (c) an explicit warning that ICD codes alone are billing-oriented and not disease-semantics-complete, reinforcing the case for using DOID as the primary ontological anchor and ICD10 only as a secondary cross-reference/billing key.

---

## 3. PMC8728220 — "The Human Disease Ontology 2022 update" (Schriml et al., 2022)

### Citation
Schriml LM, Munro JB, Schor M, Olley D, McCracken C, Felix V, Baron JA, Jackson R, Bello SM, Bearer C, Lichenstein R, Bisordi K, Campion Dialo N, Giglio M, Greene C. "The Human Disease Ontology 2022 update." *Nucleic Acids Research*, 2022, 50(D1):D1255–D1261 (published online 2021, NAR Database Issue). DOI: [10.1093/nar/gkab1063](https://doi.org/10.1093/nar/gkab1063). PMCID: PMC8728220. [PMC](https://pmc.ncbi.nlm.nih.gov/articles/PMC8728220/), [journal](https://academic.oup.com/nar/article/50/D1/D1255/6424774), [PDF](https://disease-ontology.org/media/publication-pdfs/Schriml2021.pdf)

### Problem solved
Documents DO's growth and structural maturation since the 2018 paper, positioning DO as the standard disease-nomenclature layer for FAIR (Findable, Accessible, Interoperable, Reusable) biomedical data integration, used across "over 280 biomedical resources and 50+ biomedical ontologies." Verbatim: *"The Human Disease Ontology (DO) database, has significantly expanded the disease content and enhanced our userbase and website since the DO's 2018 Nucleic Acids Research DATABASE issue paper."*

### What DO is (per this paper)
Verbatim: *"The DO, funded as a NHGRI Genomic Resource, plays a key role in disease knowledge organization, representation, and standardization, serving as a reference framework for multiscale biomedical data integration and analysis across thousands of clinical, biomedical and computational research projects and genomic resources around the world."*

Verbatim: *"The DO is a domain ontology and a semantic disease classification, is intended to be reasoned computationally, is formally structured and serves as a disease nomenclature and disease term harmonization resource supporting development of over 50 application ontologies."*

### Class hierarchy / relations (expanded relation set vs. the 2018 paper)
- OWL logical axioms (restrictions) pair an RO relation with a term from another OBO ontology. Verbatim: *"The DO contains these logical definitions (axioms) to describe relevant disease drivers, constructed with specific RO terms, as a Web Ontology Language (OWL) object property, to create a restriction between a DO term and another Open Biological and Biomedical Ontology (OBO) Foundry ontology term."*
- **`disease has feature`** — used when one disease is a clinical feature of another, e.g., cataracts as a feature of a syndrome. Verbatim: *"The RO term, 'disease has feature' is utilized to define when a disease, such as cataracts, is a feature of another disease."*
- **`disease has location`** — anatomical grounding; this RO term **replaced** the earlier `located in` term used in the 2018 paper. Verbatim: *"Previously, axioms defining anatomical locations of a disease were defined using the RO term 'located in' which has been replaced with the RO term 'disease has location' to align with RO revisions."*
- **`derives from`** — cell-of-origin, paired with Cell Ontology terms, e.g. carcinoma defined via an equivalent-class axiom against "epithelial cell." Verbatim example: *"carcinoma is defined with an Equivalent Class axiom ('cell type cancer' and 'derives from' some 'epithelial cell') defining the cell type with Cell Ontology terms."*
- **`has phenotype`** — links disease to phenotype/symptom ontology terms; example query given: *"querying the axiom ('has phenotype' some 'Abnormal immunoglobulin level') retrieves 27 autoimmune-related disease terms."*
- **`transmitted by`** — models disease transmission route(s), directly relevant to infectious-disease modeling for CHIP. Verbatim, with a COVID-19 worked example: *"Axioms are defined by pairing an ontology relation term and one or more ontology terms, such as 'transmitted by' some ('droplet spread transmission' or 'airborne transmission') for COVID-19."* This is the clearest evidence that DO models transmission mechanism (not syndromic surveillance category) for infectious diseases.
- 15 total import files integrated into the DO OWL tree, each supplying a modeling axis: *"the DO integrates 15 import files: anatomy, cell types, chemicals, (age of) onset, disease drivers, evidence codes, food material, inheritance pattern, omim_susceptibilty (genetic risk factors), phenotypes, sequence (structural and functional variants), symptoms, taxonomy and transmission methods."* Note "symptoms" and "taxonomy" (pathogen organism) are both first-class import axes — i.e., DO already imports the **Symptom Ontology (SYMP)** as one of its 15 import files, and pathogen taxonomy from NCBITaxon (consistent with the OLS search results in §1 that returned NCBITaxon hits alongside DOID hits).
- Advanced-search metadata fields: *"Users can explore disease metadata by submitting queries for Name (disease name), Synonym, Definition, Subset (e.g. DO_cancer_slim or DO_AGR_slim), DOID, Alternate ID, Xrefs (from clinical vocabularies: OMIM, NCIthesaurus, ICD, SNOMED, GARD, Orphanet) or Relation."*
- Cross-reference reconciliation now uses SKOS mapping predicates. Verbatim: *"We introduced the use of Simple Knowledge Organization System (SKOS) mapping terms (skos:narrowMatch, skos:exactMatch and skos:broadMatch) to express mapping relationships and reconcile differences between the DO's cross-references."* — useful precedent for CHIP if it needs to express "this CHIP syndromic category broadly-matches DOID:X" rather than a strict equivalence.

### Scale (2021/"100th Release" snapshot cited in-paper)
10,862 disease terms (1,793 new since 2018); 22,137 new SubClassOf axioms; 8,880+ textual definitions (12,739 documented definition sources); 35,984 clinical vocabulary cross-references (MeSH, NCI Thesaurus, SNOMED CT, plus manually curated Orphanet/OMIM/GARD); DO terms annotated to over 1.5 million biomedical data elements/citations, a 10x increase over 5 years.

### Syndromic categories / case definitions / surveillance
The paper contains **no discussion of syndromic surveillance or case-definition modeling**. This corroborates the direct OLS search findings in §1: DO's scope is etiological disease classification plus its imported modeling axes (anatomy, phenotype/symptom, transmission route, pathogen taxon, genetics), not surveillance-construct categories like ILI/SARI/AWD/AFP.

### Limitations / future work stated
Verbatim: *"Modeling and defining the environmental components of complex diseases will expand the DO's repertoire for differential diagnosis exploration. Expanding our understanding of the underpinnings and impact of genetic variation will enhance the DO's multifaceted view of human disease etiology."*

### Artifact availability
Same as §2 — `https://www.disease-ontology.org/`, `https://github.com/DiseaseOntology/HumanDiseaseOntology`, plus a related **Disease Drivers Ontology (DISDRIV)**: `https://github.com/DiseaseOntology/DiseaseDriversOntology`.

### Relevance to CHIP
1. **Relation vocabulary to borrow conceptually:** `transmitted_by` (vector-borne vs. droplet vs. waterborne — directly relevant for CHIP's climate-health links, e.g. modeling malaria/dengue/CCHF as vector-borne to connect to climate variables driving vector activity), `disease_has_location`, `has_phenotype`/`has_symptom`, `derives_from`.
2. **DO already imports SYMP and NCBITaxon** — meaning DOID terms can be traversed outward to Symptom Ontology terms (for symptom-level modeling, potentially useful for approximating "what a syndromic bulletin category is actually capturing") and to pathogen taxonomy (useful for vector-borne/zoonotic disease chains — CCHF, Nipah, rabies, anthrax, brucellosis all have identifiable pathogen/vector chains in NCBITaxon-linked DO terms).
3. **SKOS broad/narrow/exact match precedent** directly informs how CHIP could formally express the fact that a syndromic bulletin category (e.g., "AWD") is *not* equivalent to but only *broadly related to* a DOID disease term like cholera (`DOID:1498`) — i.e., use `skos:broadMatch` rather than `owl:equivalentClass` or `rdfs:subClassOf` when linking CHIP syndromic categories to DOID.
4. **ICD10/ICD10CM/SNOMED/MeSH cross-reference infrastructure already exists inside DOID** — CHIP does not need to hand-map its `icd10` key; it can instead resolve Disease→DOID first, then read DOID's existing ICD10 xrefs, cutting duplicate curation work.

---

## 4. Supplementary ontologies

### SYMP — Symptom Ontology

- **Name:** Symptom Ontology (SYMP), maintained by the same Institute for Genome Sciences / Disease Ontology team, hosted as a sub-repository (`DiseaseOntology/SymptomOntology`) of the DO GitHub organization.
- **ID scheme:** `SYMP:<integer>` (e.g. `SYMP:0020033` paroxysmal cough, `SYMP:0000570` diarrhea — both surfaced directly in the DOID searches above because DO imports SYMP as one of its 15 axes, per §3).
- **Version:** data-version `releases/2024-05-17/symp.obo` (most recent identified). [raw.githubusercontent.com/.../symp.obo](https://raw.githubusercontent.com/DiseaseOntology/SymptomOntology/main/src/ontology/symp.obo)
- **License:** CC0. [OBO Foundry symp.md](https://github.com/OBOFoundry/OBOFoundry.github.io/blob/master/ontology/symp.md), [Bioregistry](https://bioregistry.io/symp)
- **Download:** `symp.owl` / `symp.obo` via GitHub (`https://github.com/DiseaseOntology/SymptomOntology`), OLS4 (`https://www.ebi.ac.uk/ols4/ontologies/symp`), disease-ontology.org resource page (`https://disease-ontology.org/resources/symptom-ontology/`).
- **Scope:** A symptom is defined (per the ontology's guiding concept, found via disease-ontology.org's SYMP resource page) as *"A perceived change in function, sensation or appearance reported by a patient indicative of a disease."* The ontology is explicitly broadening scope to also capture **Signs** ("the objective observation of an illness") alongside patient-reported Symptoms. [disease-ontology.org/resources/symptom-ontology](https://disease-ontology.org/resources/symptom-ontology/)
- **Fitness for CHIP:** SYMP models individual clinical symptoms/signs (fever, paroxysmal cough, diarrhea, paralysis, rash, etc.), not surveillance case-definitions or syndromic categories as bundled constructs. It is a plausible *component* vocabulary if CHIP wants to define e.g. "ILI" compositionally as "fever AND cough" using SYMP atoms — but SYMP itself has no "ILI" or "AFP" term. Already cross-linked into DOID (see §3), so reusing DOID gets SYMP linkage for free.

### IDO — Infectious Disease Ontology

- **Name:** Infectious Disease Ontology (IDO), specifically "IDO-core" as the disease-and-pathogen-neutral upper ontology of a suite of interoperable extension ontologies (IDO Virus/VIDO, Coronavirus Infectious Disease Ontology/CIDO, IDO-COVID-19, etc.). Maintained by University at Buffalo (Barry Smith, John Beverley, Lindsay Cowell et al.), built on **Basic Formal Ontology (BFO)** as its top-level ontology, per OBO Foundry conventions. [obofoundry.org/ontology/ido](https://obofoundry.org/ontology/ido), [infectiousdiseaseontology.org](http://infectiousdiseaseontology.org/page/Main_Page)
- **ID scheme:** `IDO:<integer>` CURIEs (OBO Foundry-standard IRI pattern `http://purl.obolibrary.org/obo/IDO_<integer>`).
- **License:** CC-BY 3.0. [OBO Foundry IDO registry](https://obofoundry.org/ontology/ido)
- **Version:** Recorded registry version 2017-11-03 in one indexed snapshot; substantive updates described in "The Infectious Disease Ontology in the age of COVID-19" (2021) and an "Infectious Disease Ontology in 2020" paper by Babcock, Cowell, Beverley & Smith — treat as actively maintained with the core dated more recently than the 2017 snapshot suggests; extension CIDO's latest release was May 2021. [PMC8286442](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC8286442/), [NCOR wiki](https://ncorwiki.buffalo.edu/index.php/Infectious_Disease_Ontology)
- **Download:** OWL at `https://purl.obolibrary.org/obo/ido.owl`.
- **Scope:** *"IDO core [hosts] terms of general relevance across the [infectious disease] domain, while extension ontologies host terms specific to particular parts of the domain."* It models infectious-disease *processes* — host-pathogen interaction, disposition, infection process, transmission — using BFO's process/disposition/quality framework, not clinical syndromic case definitions. No evidence found of ILI/SARI/AWD/AFP-style syndromic surveillance terms.
- **Fitness for CHIP:** Strong candidate for modeling the *mechanism* side of vector-borne/zoonotic diseases in CHIP's climate-health graph (e.g. representing "infection process," "disposition to be infected," host/vector/pathogen roles) — complementary to, not competing with, DOID (DOID names the disease-as-classified; IDO models the infection-as-process). Not useful for the syndromic-category modeling gap.

### ICD-10 and ICD-11

- **ICD-10 (WHO edition, not the US ICD-10-CM clinical modification):** Maintained by WHO. Free online browser at `https://icd.who.int/browse10/2019/en` (2019 is the last WHO-published version before ICD-11's adoption). **Important distinction:** WHO's ICD-10 has far fewer codes than the US **ICD-10-CM** (Clinical Modification, >70,000 codes, produced by CDC/NCHS for US billing) — CHIP's existing `icd10` key must specify *which* ICD-10 variant it targets, since DOID's own ICD10 cross-references (per §2/§3) may be sourced against either edition depending on curation history. [WHO ICD browser](https://icd.who.int/browse10/2019/en), [WHO classification of diseases](https://www.who.int/standards/classifications/classification-of-diseases), [risingms.com ICD-10 systems comparison](https://www.risingms.com/big-differences-between-three-icd-10-coding-systems/)
- **ICD-11:** Current WHO standard (adopted 2019, in effect since 2022). Structured programmatic access via the **ICD-API**, a REST API requiring free OAuth2 registration for an access key: `https://icd.who.int/icdapi`. Documentation: `https://icd.who.int/docs/icd-api/APIDoc-Version2`. Also deployable locally via Docker container (`whoicd/icd-api` image) or system service for offline/on-prem use — relevant if CHIP needs to avoid live external API dependency. [icd.who.int/icdapi](https://icd.who.int/icdapi), [Docker Hub whoicd/icd-api](https://hub.docker.com/r/whoicd/icd-api)
- **ICD-11 licensing:** Released under **CC BY-ND 3.0 IGO** (Attribution–NoDerivatives) as *"a global public good"* — free to use, including commercially, but WHO's terms prohibit creating and distributing derivative/modified versions of the classification itself; WHO separately grants *"a non-exclusive, non-transferable and non-assignable royalty-free license to use and incorporate the ICD-11 Software"* into applications. Full terms: `https://www.who.int/publications/m/item/icd-11-terms-of-use-and-license-agreement` and `https://icd.who.int/docs/icd-api/license`. [ICD-11 license PDF](https://cdn.who.int/media/docs/default-source/classification/icd/icd11/icd11-license.pdf), [ICD-API license page](https://icd.who.int/docs/icd-api/license)
- **Fitness for CHIP:** ICD-11 API is the more future-proof, formally-licensed, programmatically-accessible option (free registration, REST API, Dockerizable), and WHO explicitly frames ICD-11 as a public good — lower legal risk than SNOMED CT (which DO's own 2018 paper flagged as excluded from their own reuse due to non-US licensing restrictions, see §2). If CHIP's existing `icd10` key is meant as a billing/interoperability cross-reference rather than the primary disease-semantics key, DOID (or DOID+ICD cross-reference) is the safer primary key, with ICD-10/11 kept as a secondary xref — consistent with the DO team's own stated rationale for not building DO natively on ICD (§2: *"contain many non-disease terms related to injuries and medical procedures that would require extensive filtering prior to use"*).

### Syndromic surveillance / case-definition ontologies

This is the one area where dedicated ontologies exist that plausibly cover CHIP's syndromic categories directly:

- **Syndromic Surveillance Ontology (SSO)** — developed by a McGill University group (surveillance.mcgill.ca), designed to formally encode consensus definitions of syndromes used in emergency-department chief-complaint-based surveillance, in a shareable format. Verbatim (via search-indexed page text): *"three main classes describe fundamental knowledge about clinical syndromes used for public health surveillance: Syndrome, Clinical Condition (member of sensitive or specific definition of a syndrome), and Clinical Concept (used to define clinical conditions)."* Key property: `hasSensitiveDefinition` (a Syndrome can be filled in by multiple Clinical Conditions, distinguishing sensitive vs. specific case definitions). The group developed definitions for **four syndromes: Influenza-Like Illness, Constitutional, Respiratory, and Gastrointestinal** — i.e., SSO directly models an "Influenza-Like Illness" class, which is exactly the CHIP "ILI" category that DOID does not cover. Project pages: `http://surveillance.mcgill.ca/projects/sso/` (ontology description, Onto-Browser, Onto-Classifier tools) — **note: the live site failed to connect during this research (ECONNREFUSED) and could not be independently re-verified beyond search-engine cached text; treat exact class/property names as reported by secondary indexing, not confirmed by direct primary-source fetch.** [surveillance.mcgill.ca/projects/sso/ontology.html](http://surveillance.mcgill.ca/projects/sso/ontology.html) (unreachable at fetch time), search-engine summary sourced via web search.
- **Extended Syndromic Surveillance Ontology (ESSO)** — an open-source terminological extension of SSO, built to mine free-text English clinical documents for disease-outbreak surveillance. Per search-indexed summaries: *"ESSO consists of 279 clinical concepts across eight syndromes and is enriched with regular expressions to support concept identification in text."* Published as: "The Extended Syndromic Surveillance Ontology," CEUR Workshop Proceedings Vol. 744, paper 10 (`https://ceur-ws.org/Vol-744/paper10.pdf`) — **the PDF could not be parsed by the fetch tool (binary/encoded extraction failure); title/venue confirmed, but full author list, exact class hierarchy, and verbatim definitional quotes could not be independently extracted and are not reported here.** A related evaluation is indexed at the Syndromic Surveillance knowledge repository: `https://knowledgerepository.syndromicsurveillance.org/evaluating-syndrome-definitions-extended-syndromic-surveillance-ontology`.
- **BioCaster Ontology** — an ontology-based text-mining system (launched 2008, relaunched 2021) for early outbreak detection from open news sources, covering epidemiological roles of pathogens and geographic entities in **eight languages**. Per its 2021 relaunch paper (Bioinformatics / PMC9477518): the ontology *"is one of two comprehensive knowledge base resources for syndromic surveillance"* but is noted as *"difficult to manipulate, customize, reuse and extend without knowledge of ontology development environments (like Protege) and Semantic Web standards (like RDF and OWL)."* Citation: "BioCaster in 2021: automatic disease outbreaks detection from global news media," *Bioinformatics* 38(18):4446–4453, 2022. [PMC9477518](https://pmc.ncbi.nlm.nih.gov/articles/PMC9477518/), [Oxford Academic](https://academic.oup.com/bioinformatics/article/38/18/4446/6651060)
- **PHSkb (Public Health Surveillance Knowledge Base)** — a CDC-developed coding resource for communicating *notifiable disease* findings among US public health officials. Per search-indexed summary, it is explicitly **not** suited to syndromic (pre-diagnostic) surveillance because *"its focus is on diagnosed diseases rather than pre-diagnostic surveillance"* — i.e., it is closer in spirit to DOID/ICD (confirmed-disease reporting) than to SSO/ESSO/BioCaster (syndromic/pre-diagnostic reporting). Relevant precedent for how "notifiable disease" vocabularies (which is closer to what Pakistan's IDSR non-syndromic categories like Malaria/Dengue/Typhoid actually are) differ structurally from syndromic case-definition vocabularies (which is what ILI/SARI/AWD/AFP actually are) — reinforcing that CHIP likely needs **two distinct linking strategies**, not one, for its two vocabulary halves.
- **Animal Health Surveillance Ontology (AHSO)** — identified via search as a related ontology-development effort for animal-health surveillance (One Health relevance for a climate-health platform, given zoonotic entries in CHIP's vocabulary like CCHF, rabies, anthrax, brucellosis, Nipah, mpox). Found via: "Drivers for the development of an Animal Health Surveillance Ontology (AHSO)" (ResearchGate). Not independently fetched/verified in this pass — flagged for follow-up if CHIP later models animal-side surveillance. [researchgate.net/publication/331637496](https://www.researchgate.net/publication/331637496_Drivers_for_the_development_of_an_Animal_Health_Surveillance_Ontology_AHSO)

**Overall finding for this sub-section:** dedicated syndromic-surveillance ontologies **do exist** (SSO/ESSO explicitly model "Influenza-Like Illness" and syndrome categories close to SARI/AD/AWD's "Respiratory"/"Gastrointestinal" groupings; BioCaster targets outbreak-event text mining). However, none of them appear to be actively-maintained, OBO Foundry-registered, PURL-resolvable artifacts on the order of DOID/SYMP/IDO — SSO's own project site was unreachable at fetch time, and none surfaced with a clear current download URL, version number, or license in this research pass. They read as academic-project artifacts (McGill, CEUR workshop proceedings) rather than production-grade, continuously-maintained ontologies. This is itself a load-bearing finding: **if CHIP wants first-class ILI/SARI/AWD/AFP nodes grounded in an external ontology, the strongest existing prior art (SSO's "Influenza-Like Illness" class) is not in a state (unclear maintenance, unclear license, unreachable host) that is safely reusable as-is** — it would need independent verification of current availability before being cited as a reuse target, or CHIP would need to model these as a lightweight CHIP-native "SurveillanceSyndrome" class informed by, but not directly importing, SSO's three-tier Syndrome/Clinical Condition/Clinical Concept pattern.

---

## Summary table

| Resource | ID scheme | License | Download/Access | Covers CHIP etiological diseases? | Covers CHIP syndromic categories (ILI/SARI/AWD/AFP/Dog Bite)? |
|---|---|---|---|---|---|
| Human Disease Ontology (DOID) | `DOID:<n>` | CC0 1.0 | `http://purl.obolibrary.org/obo/doid.owl` / `.obo`; REST API `api.disease-ontology.org/v1`; SPARQL `disease-ontology.org/do-kb/sparql`; OLS4 | Yes — near-complete coverage found for all 22 named diseases in the CHIP list (see §1 table) | **No** — 0 direct hits for ILI, generic SARI/AWD/AFP, or Dog Bite |
| Symptom Ontology (SYMP) | `SYMP:<n>` | CC0 | GitHub `DiseaseOntology/SymptomOntology`; OLS4 | N/A (symptom-level, not disease-level) | Partial — atomic symptoms (fever, cough, diarrhea, paralysis) exist but no bundled syndrome/case-definition terms |
| Infectious Disease Ontology (IDO) | `IDO:<n>` | CC-BY 3.0 | `https://purl.obolibrary.org/obo/ido.owl` | Indirectly (models infection process/mechanism, not disease-as-classified) | No |
| ICD-10 (WHO) | numeric/alpha code (e.g. A90) | WHO terms; browse free | `https://icd.who.int/browse10/2019/en` | Yes, but coarser and billing-oriented per DO's own critique | No dedicated syndromic-surveillance code block found in this pass |
| ICD-11 | MMS codes | CC BY-ND 3.0 IGO ("global public good") | ICD-API (OAuth2, free registration) `https://icd.who.int/icdapi`, Dockerizable | Yes | Not confirmed in this pass |
| Syndromic Surveillance Ontology (SSO) / ESSO | project-internal (no OBO PURLs found) | Unclear/unconfirmed | McGill project site (unreachable at fetch time); CEUR PDF (unparseable) | N/A | **Yes in principle** — SSO explicitly defines an "Influenza-Like Illness" class plus Respiratory/Gastrointestinal/Constitutional syndromes, closest existing prior art to CHIP's syndromic half — but maintenance/license/availability could not be confirmed |
| BioCaster Ontology | project-internal | Described as "freely available" | Not independently located in this pass | N/A | Partial — outbreak/pathogen event-oriented, not case-definition-oriented |
| PHSkb (CDC) | CDC-internal coding | Not determined | Not independently located in this pass | Notifiable-disease-oriented (confirmed diagnoses) | No — explicitly described as unsuited to pre-diagnostic syndromic surveillance |

## Headline findings

1. **DOID is a strong, well-maintained, permissively-licensed (CC0) anchor for the 22 etiologically-named diseases in the CHIP vocabulary**, with real DOID IDs found for all of them (§1), monthly dated releases, a REST/SPARQL API, and existing cross-references into ICD10/ICD10CM/SNOMED/MeSH/OMIM/Orphanet that CHIP could read rather than re-curate (§2, §3).
2. **DOID has no concept of syndromic surveillance case definitions.** ILI, SARI (as a generic construct), AWD (as a generic construct), AFP (as a generic construct), and Dog Bite are all absent from DOID — confirmed by direct, per-term OLS4 API queries (§1) and corroborated by the complete absence of any surveillance/case-definition discussion in either primary DO paper (§2, §3). This is not a data-quality gap in this research; it reflects DOID's explicitly etiological/nosological design scope.
3. **A small, mostly-dormant academic literature on syndromic-surveillance ontologies exists** (SSO, ESSO, BioCaster, PHSkb) and SSO in particular defines exactly an "Influenza-Like Illness" class plus Respiratory/Gastrointestinal/Constitutional syndrome classes — but none of these were confirmed in this research pass to be currently hosted, versioned, licensed, or PURL-resolvable the way DOID/SYMP/IDO are (§4). Any reuse claim about SSO/ESSO should be re-verified directly before being relied upon.
4. **DO's own methods papers explicitly warn against building disease semantics directly on ICD** ("many non-disease terms related to injuries and medical procedures that would require extensive filtering") **and flag SNOMED CT's non-US licensing as a reuse blocker** — both directly relevant cautions for a Pakistan-based platform currently keying `Disease` on `icd10` (§2).
5. **DO's relation vocabulary (`is_a`, `disease_has_location`, `transmitted_by`, `has_phenotype`/`has_symptom`, `derives_from`, `contributes_to_condition`) and its SKOS broad/narrow/exact-match cross-reference pattern** are concrete, citable prior art for how a climate-health KG could formally express "vector-borne," "waterborne," or "airborne" transmission edges, and how it could express a syndromic bulletin category as *broadly matching* (not equivalent to) one or more DOID etiological diseases (§3).

Status: COMPLETE.
