# CHIP — Grounding Implementation Notes

**Companion to `docs/GROUNDING-AUDIT.md`.** That document is the audit (read-only, not modified
here). This document records what was actually done to implement audit recommendations #2–#5
(§7 of the audit), with exact quotes, exact source URLs fetched, and — where the fix belongs to a
file this worker does not own — exact instructions for the owning worker. Written incrementally
2026-08-28. Owner: ontology worker. Scope: `ontology/**` and new `docs/**` files only;
`pipeline/**` and `backend/**` were read but not modified.

Every citation below was either (a) fetched directly during this pass — PDF downloaded and
grepped, or a live page fetched via WebFetch — with the verification date noted, or (b) carried
over unchanged from `docs/GROUNDING-AUDIT.md`, which is itself sourced. No citation in this file
was invented. Where a claim in the audit could not be re-verified by direct fetch, that is stated
explicitly rather than silently repeated.

---

## 1. `confirmationStatus` — WHO IDSR citation (audit rec #2)

**Implemented in:** `ontology/chip-ontology-v2.ttl` (`chip:ConfirmationStatus`,
`chip:confirmationStatus`, and the three `chip:suspected`/`chip:probable`/`chip:confirmed`
individuals now carry `rdfs:isDefinedBy`, `dc:source` and `skos:note`), and
`ontology/surveillance_category_map.csv` (9 rows re-mapped or re-cited, see §1.2).

### 1.1 Verification method

Two sources were fetched directly (not paraphrased from search results):

1. **WHO/AFRO IDSR Technical Guidelines, 2nd edition (2010)** — downloaded in full
   (`https://www.afro.who.int/sites/default/files/2017-06/IDSR-Technical-Guidelines_Final_2010_0.pdf`,
   3.2 MB, 405 pages) and converted with `pdftotext -layout` for direct grep/quote extraction.
   Confirmed title page: *"Technical Guidelines for Integrated Disease Surveillance and Response
   in the African Region, 2nd Edition, October 2010"* — WHO Regional Office for Africa (Brazzaville)
   with US CDC (Atlanta).
2. **WHO IDSR Technical Guidelines, 3rd edition (2019)** — metadata confirmed via WebFetch of
   `https://www.who.int/publications/i/item/WHO-AF-WHE-CPI-01-2019`: *"Integrated disease
   surveillance and response technical guidelines: Booklet Two: sections 1, 2, and 3, 3rd ed"*,
   2019. Full text of this edition was not fetched (paywalled behind the WHO IRIS session flow);
   the 2010 2nd edition supplied the verbatim quotes below, which is sufficient per the task brief
   ("fetch at least one").

### 1.2 The exact quote (generic framework)

From the 2010 PDF, Section 9 introduction, p.230–231 (page numbers as printed in the PDF, not the
PDF page index):

> **Standard case definition**
> Suspected case: A definition is provided for suspecting a case or outbreak of this disease or
> event.
> Probable case: A definition is provided for a suspected case with epidemiological link to a
> confirm[ed] case or an outbreak.
> Confirmed case: A definition is provided for classifying a case as confirmed through laboratory
> diagnostic testing.

This is the *generic* three-state framework description that introduces Section 9 ("Summary
guidelines for specific priority diseases and conditions"). Every priority disease then gets its
own instantiation in **Annex 1A** (p.42–44 in the same PDF), e.g. for Dengue Fever (p.44):

> Dengue Fever Suspected case: Any person with acute febrile illness of 2-7 days duration with 2
> or more of the following: headache, retro-orbital pain, myalgia, arthralgia, rash, haemorrhagic
> manifestations, leucopenia.
> Dengue Fever Confirmed case: A suspected case with laboratory confirmation (positive IgM
> antibody, rise in IgG antibody titres, positive PCR or viral isolation).

And the smallpox exemplar (p.354) is the cleanest illustration of the *probable* state, which
Pakistan's own bulletins never use but which is part of the cited standard's vocabulary:

> Probable case: A case that meets the clinical case definition, is not laboratory confirmed, but
> has an epidemiological link to a confirmed or probable case.

**Verdict, per audit §0's REUSED/ADAPTED/MINTED standard:** REUSED. What we took — the
suspected/probable/confirmed progression and its lab-confirmation semantics. What we changed —
nothing. Why — IDSR is a WHO AFRO regional strategy and Pakistan runs an IDSR-derived
cross-sectoral mechanism (WOAH/IHR Pakistan report,
<https://rr-asia.woah.org/app/uploads/2020/05/ihr-pakistan-report.pdf>, linked in the audit); the
regional origin is not an obstacle per the audit's own stated standard. Pakistan's own
case-definition annex was not independently located in this pass and remains open as
corroboration, not as a blocker.

### 1.3 The inconsistency this unlocks — lab-positive columns

The standard's own logic — *"Confirmed case: ... classifying a case as confirmed through
laboratory diagnostic testing"* — gives a principled rule: any reporting column whose own label
asserts a laboratory result (not just a clinical presentation) maps to `confirmed`, not
`suspected`. Applying that rule to `ontology/surveillance_category_map.csv` surfaced **9 rows**
(not just the 2 named in the audit) that needed the fix:

| `reported_label` | Action taken |
|---|---|
| `Covid-19 Positive` | already `confirmed`; citation added to `notes` |
| `Hepatitis B +ve` | already `confirmed`; citation added to `notes` |
| `Hepatitis C +ve` | already `confirmed`; citation added to `notes` |
| `Influenza A Positive` | already `confirmed`; citation added to `notes` |
| `Influenza B Positive` | already `confirmed`; citation added to `notes` |
| `Measles Confirm Cases` | **promoted** `suspected` → `confirmed`; was previously flagged "for domain-partner review" with no rule to resolve it |
| `Malaria Positive [col 1]` | **promoted** `suspected` → `confirmed` |
| `Malaria Positive [col 2]` | **promoted** `suspected` → `confirmed` |
| `OPD-Monkey Pox (Confirmed)` | **promoted** `suspected` → `confirmed` |

The 5 already-`confirmed` rows had the right value but no citation (the audit's complaint —
"resolved" without a rule). The 4 newly-promoted rows had been sitting as `suspected` with a
domain-partner-review flag and no principled way to close that flag; the WHO IDSR rule closes it.
All 9 rows now cite `chip:ConfirmationStatus`'s `skos:note` in the ttl.

**Not touched:** rows like `Cholera`/`S. Cholera` inside the `chip:AWD` composite, and any column
whose label is a clinical descriptor without a lab-result word (`Positive`, `+ve`, `Confirm[ed]`)
— those remain `suspected` per the bulletin-wide IDSR default, correctly.

---

## 2. Causal-chain citations (audit rec #3)

**Where the edges actually live:** `backend/app/modules/graph/service.py`, function around
lines 471–516 (`_new_edge(...)` calls building the "flagship mixed observed/hypothesized causal
chain"). This is **not** ontology/**-owned code and was **not edited**. What follows is (a) the
citations, now also attached to the relevant ontology classes as `dc:source`/`skos:note` so the
grounding is discoverable from the TBox regardless of what the backend does, and (b) the *exact*
replacement text the backend worker should paste into `service.py` so the API's `evidence` field
actually surfaces a citation instead of "standard vector ecology, not directly measured here".

### 2.1 Per-edge citations (all independently fetched and quoted 2026-08-28)

| Edge (as built in `service.py`) | Ontology class carrying the citation | Citation |
|---|---|---|
| `precip -> standing_water` ("heavy rainfall creates standing water") | `chip:Precipitation` | PMC5968207 *"Distribution and larval breeding habitats of Aedes mosquito species"* (northwest Ethiopia): *"[m]ost arboviral disease outbreaks occur during the rainy season and are associated with environmental factors such as rainfall, humidity, and temperature."* PMC4576013 *"Breeding Sites of Aedes aegypti: Potential Dengue Vectors in Dire Dawa"*: *"Stored water in the container for long period, extended rainfall during the last rainy season, and ambient relative humidity and temperature may favor the breeding of Ae. aegypti."* |
| `standing_water -> vector` ("standing water enables Aedes larval breeding") | `chip:StandingWaterEvent` | PMC5968207, Results: *"The type of water-holding container in the study with the highest rate of positivity for Aedes mosquito larvae was discarded tires (57.5%), followed by mud pots (30.0%), mud dishes (21.7%), ditches (21.1%), and plastic containers (14.8%)."* |
| `vector -> dengue` ("vector density raises dengue transmission risk") | `chip:VectorObs` | PMC12112272 *"Climate Change: A Major Factor in the Spread of Aedes aegypti (Diptera: Culicidae) and Its Associated Dengue Virus"*, Insects 2025;16(5):513 (Lahore/Rawalpindi/Multan, Punjab, Pakistan, 2016–2019): *"dengue incidence exhibited a strong association with mosquito population levels, particularly following periods of heavy rainfall (>200 mm) with a 1–2-month lag."* Corroborated qualitatively by PMC7318413 (Pakistan 2006–2017 spatial-temporal study): *"an increase in the number of dengue cases occurred after an increase in rainfall."* |
| `precip -> dengue` CORRELATES_WITH (2-week lag, ρ=+0.208) | — (statistical edge, not a TBox class) | This is *our own measured statistic*, not a literature claim, so it needs no external citation — but its `evidence` string should say so explicitly (see §2.2) and should keep the existing rank-censoring caveat, which is correct and already well-cited to `docs/FINDING-rank-censoring.md`. |
| `temp -> dengue` CORRELATES_WITH (4-week lag, ρ=+0.253) | `chip:AirTemperature` | PMC12112272, Discussion: *"the time of virus detection in the salivary gland decreases from 9 to 5 days while feeding at 26 and 30°C"* (temperature-dependent extrinsic incubation period). A Lahore biometeorology study (`10.1007/s00484-025-03035-x`, International Journal of Biometeorology, 2007–2018 data) reports, per a WebSearch-derived summary of its findings — **not independently fetched full-text; treat as UNVERIFIED pending direct access** — a 1-month lag model where "each 1°C increase in a month's average temperature was associated with a 12% decrease in dengue cases". This is offered as a pointer for follow-up, not asserted as verified. |

**Correction to the audit:** §4's table attributes the *"strong association with mosquito
population levels ... 1–2-month lag"* quote to the "Pakistan spatial-temporal study 2006–2017"
(`bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8`, PMC7318413). Direct
fetch of PMC7318413 in this pass did **not** find that sentence in it. The sentence was located,
verbatim, in **PMC12112272** instead (a different, more recent Pakistan paper, also already listed
in the audit's own Pakistan-specific sources). The citations above use PMC12112272 for the
quantified claim and keep PMC7318413 as separate, qualitative corroboration. This is a citation
*correction*, not new material — both papers were already in the audit's source list.

**What was checked and explicitly not used:** a generic "WHO: temperature above 26°C significantly
influences transmission" claim appears in the audit's summary row but could not be traced to a
fetchable WHO primary source in this pass (the WHO 2009 dengue guidelines, fetched in full for
Task 3 below, discuss temperature only in the context of *Aedes* development/EIP, not as a single
26°C transmission threshold stated as such). Not asserted in the ontology as a WHO citation;
the PMC12112272 EIP quote is used instead because it was directly verified.

### 2.2 What the backend worker should do

None of `backend/app/modules/graph/service.py` was edited (out of scope for this worker). To
surface these citations in the API's `evidence` field, replace the four `evidence` strings at
approximately lines 483–516 as follows (citations only; `epistemic_status` stays `"hypothesized"`
throughout — a cited hypothesis is a legitimate research object, per the audit's own framing in
§4, and none of these edges are directly measured in our data):

```python
# precip -> standing_water (was: "...come from docs/CHIP-ONTOLOGY-v2.md §1.")
"hypothesized: mechanistic — no chip:StandingWaterEvent individuals are asserted in the "
"graph (0 ABox instances); the class itself, and its ENVO:03501370 'stagnant water' mapping, "
"come from docs/CHIP-ONTOLOGY-v2.md §1. Literature: rainfall/wet-season conditions favour "
"Aedes container breeding (PMC5968207, PMC4576013 — see ontology/chip-ontology-v2.ttl "
"chip:Precipitation dc:source for exact quotes)."

# standing_water -> vector (was: "...standard vector ecology.")
"hypothesized: mechanistic step. Literature: discarded tyres and mud pots are the highest-"
"positivity Aedes breeding containers (57.5% and 30.0% respectively, PMC5968207 Results — "
"see chip:StandingWaterEvent dc:source)."

# vector -> dengue (append to the existing string)
"... Literature: dengue incidence is strongly associated with mosquito population levels "
"following heavy rainfall (>200mm) with a 1-2 month lag, in Lahore/Rawalpindi/Multan, Punjab "
"(PMC12112272) — same province PITB-DSS covers. See chip:VectorObs dc:source."

# temp -> dengue CORRELATES_WITH (append to the existing string)
"... Literature context (not the source of this coefficient, which is our own measured "
"statistic): temperature shortens the dengue extrinsic incubation period (26 vs 30C, "
"PMC12112272) — see chip:AirTemperature dc:source."
```

The full citation text (author list, journal, DOI where known) is in the ontology `dc:source`
values referenced above — pulling from there rather than re-typing avoids drift between the two
files.

---

## 3. Stegomyia indices (audit rec #4)

**Implemented in:** `ontology/chip-ontology-v2.ttl` — `chip:VectorIndex` (parent class) and
`chip:HouseIndex`, `chip:ContainerIndex`, `chip:BreteauIndex` (the three indices), each a
`sosa:ObservableProperty` with a `skos:definition` carrying the formula and a `dc:source` carrying
the verified WHO citation.

### 3.1 Source verified

**WHO. *Dengue: Guidelines for Diagnosis, Treatment, Prevention and Control*, new edition, 2009.**
Reference number `WHO/HTM/NTD/DEN/2009.1`. Fetched in full (160 pages) via a UN Digital Library
mirror (`https://digitallibrary.un.org/record/675199/files/9789241547871_eng.pdf` — the WHO/PAHO
canonical hosts (`iris.who.int`, `paho.org`) both returned HTTP 403 to automated fetch in this
pass; the UN Digital Library PDF is the same document, ISBN 9789241547871) and converted with
`pdftotext -layout`.

Chapter 5, "Surveillance, emergency preparedness and response," §5.2.2.2 "Sampling larvae and
pupae," p.116–117:

> The following three indices are commonly used to record *Ae. aegypti* infestation levels:
>
> - **House (premise) index (HI)** — i.e. percentage of houses infested with larvae and/or pupae.
>   `HI = Infested houses × 100 / houses inspected`
> - **Container index (CI)** — i.e. percentage of water-holding containers infested with larvae or
>   pupae.
>   `CI = Containers positive × 100 / containers inspected`
> - **Breteau index (BI)** — i.e. number of positive containers per 100 houses inspected.
>   `BI = Number of positive containers × 100 / houses inspected`
>
> The house index has been used most widely for measuring population levels, but it does not take
> into account the number of positive containers or the productivity of those containers. ...
> The Breteau index establishes a relationship between positive containers and houses, and is
> considered to be the most informative...

§5.2.2.3 (same chapter) confirms these are *"the traditional Stegomyia (Aedes) indices."*

This is the internationally used WHO framework the audit called for — not a Pakistan-specific
document, per audit §0's standard that international sources need no local specificity.

### 3.2 Comparator study (Pakistan, same province)

**"Stegomyia indices and pattern recognition of *Aedes aegypti* in selected agro-geoclimatic zones
of Punjab, Pakistan."** PMC10787296. Fetched directly 2026-08-28; reports the identical formulas
(§2.4 "Examination of the Water Containers"):

> HI = Number of houses infested / Total number of houses inspected × 100
> CI = Number of positive containers / Total number of containers inspected × 100
> BI = Number of positive containers / Total number of households inspected × 100

and WHO high-risk thresholds it attributes to the same 2009 WHO source: *"The areas were
considered at high risk of mosquito-borne disease transmission, if the threshold of HI and BI
found more than 5% and of CI found more than 3%."*

### 3.3 Exact formulas and required PITB-DSS source columns — for the pipeline worker

**Do not compute these into the panel here** — `pipeline/**` is out of this worker's ownership.
The formulas and the PITB-DSS columns needed are:

| Index | Formula | Numerator column (PITB-DSS) | Denominator column (PITB-DSS) | Notes |
|---|---|---|---|---|
| **House Index (HI)** | `HI = (houses infested / houses inspected) × 100` | Houses with ≥1 positive container — **not directly present**; must be derived per-house from container-level data (see caveat below) | `Number of Houses` | The PITB-DSS "Positive" column counts positive *containers*, not infested *houses*; if the source data is only container-level (no house-level positive flag), HI cannot be computed without a house→container join that the pipeline worker should confirm is available before implementing. |
| **Container Index (CI)** | `CI = (containers positive / containers inspected) × 100` | `Positive` | `Total Containers` or `Checked` | Direct — both columns map straight onto the WHO formula, no derivation needed. |
| **Breteau Index (BI)** | `BI = (containers positive / houses inspected) × 100` | `Positive` | `Number of Houses` | Direct — both columns already present. |

If the house-level infestation flag genuinely isn't in the PITB-DSS export (only container-level
`Positive`/`Checked`/`Total Containers` and `Number of Houses`), CI and BI are computable
immediately; HI requires either (a) a source column not yet inventoried, or (b) treating "≥1
positive container in that house" as the infestation criterion, which requires house-level
container data rather than the aggregate district/week counts currently in
`gold_vector_panel` (or equivalent) — the pipeline worker should check which grain PITB-DSS
actually exports before implementing HI.

---

## 4. Related-work survey

See `docs/RELATED-WORK.md` (separate file, audit rec #6).

---

## 5. Positioning `chip:RankCensoredObservation` (audit rec #5)

**Implemented in:** `ontology/chip-ontology-v2.ttl` — the class itself, plus `chip:upperBound`
and `chip:censoringRank`, were backported into this canonical file from
`pipeline/kg/out_v2/chip-tbox.ttl`, where they already existed and were already in use by
`pipeline/kg/build_kg.py` but had never been added to the ontology source-of-truth file (see the
note in the ttl for the backport). Its `skos:note` carries the positioning below; the full
argument is here.

### 5.1 The two established mechanisms

**Gibbons et al. 2014**, *"Measuring underreporting and under-ascertainment in infectious disease
datasets: a comparison of methods."* BMC Public Health 14:147. `doi:10.1186/1471-2458-14-147`.
PMCID PMC4015559. Fetched directly 2026-08-28, "Definitions" section:

> Under-ascertained infections occur in individuals that do not seek healthcare and hence cannot
> be captured by surveillance systems.
>
> Underreported infections are infections in individuals that do seek healthcare, but whose
> health event is not captured by the surveillance system.

Both mechanisms describe **loss before or at the point of report** — the patient never presents,
or presents but the encounter is never logged into the surveillance system.

**Pagano, Tu, De Gruttola & MaWhinney 1994**, *"Regression analysis of censored and truncated
data: estimating reporting-delay distributions and AIDS incidence from surveillance data."*
Biometrics 50(4):1203–1214. PMID 7787003 (abstract metadata confirmed via search; full text not
directly fetched — PubMed's abstract page returned only a cookie-consent shell to automated
fetch in this pass). Per its indexed abstract, the paper fits regression models to AIDS
surveillance data "that can be truncated and even censored in arbitrary intervals" to estimate
reporting-*delay* distributions — i.e. cases that will eventually be reported but have not yet
been, an unknown-bound censoring problem resolved by modelling the delay distribution.

**A 2025 arXiv framework**, *"Modelling Under-Reported Data: Pitfalls of Naïve Approaches and a
New Statistical Framework"* (`arxiv.org/abs/2509.10668`, abstract fetched 2026-08-28): *"Reported
cases are often modelled as a binomially thinned version of an underlying count process"* — i.e.
the true count is a latent variable, unobserved, and must be inferred through a reporting
probability model.

**The common thread across all three:** the true value is *unknown* and must be *estimated* —
via a reporting-probability model, a delay distribution, or a thinning parameter.

### 5.2 What rank-censoring actually is, and why it is different

Per `docs/FINDING-rank-censoring.md` (empirically verified: 409/517 NIH district tables carry
exactly 10 disease columns; the table caption itself reads *"...most frequently reported... cases"*,
not a full census; dengue appears in only 62/517 = 12.0% of tables despite year-round mandatory
surveillance):

- The individual **sought care**.
- The facility **recorded** the case.
- The district **reported** it up the IDSR chain.
- The **publication step** — rendering the district's full report as a fixed-width printed table —
  truncated the column list to the top-N most-frequent categories that week.

This is **neither** under-ascertainment (the case was ascertained) **nor** underreporting (the
case was reported) in Gibbons et al.'s own definitions above. It is a fourth mechanism: the
*publication* of an already-complete report was truncated to a ranking.

**The decisive difference from the cited literature:** in under-ascertainment and underreporting,
and in the classical Pagano/censored-regression treatment, the bound on the true value is
*unknown and must be modelled*. In rank-censoring as CHIP defines it, the bound is **directly
observed**: `chip:upperBound` is set to the minimum value that *was* printed elsewhere in that
same district's own table row that same week — i.e. the (N+1)-th-ranked category's true count is
known to be ≤ the Nth-ranked category's printed count, because the table is sorted. No model, no
estimated reporting probability, no delay distribution — the bound falls directly out of the
publication's own sort order.

**Formally:** this is interval censoring, `true_value ∈ [0, upperBound]`, with a **data-derived,
not model-derived** upper bound. That is a stronger evidentiary position than most of the
under-reporting literature, which typically must assume a parametric model (binomial thinning,
a delay distribution, a reporting-probability covariate model) to say anything about the
unobserved true value at all. This is stated as the precise, narrow claim it is — not "we solved
under-reporting," but "the specific truncation mechanism in NIH's published tables yields a bound
we did not have to estimate."

### 5.3 What this does not claim

- It does not claim rank-censoring is the *only* source of undercounting in the CHIP data —
  under-ascertainment (patients who never sought care) and underreporting (encounters never
  logged) are both presumably still present *underneath* the rank-censoring layer; `upperBound`
  bounds only the publication-truncation effect, not those earlier losses.
- It does not claim the search for prior art naming this exact mechanism was exhaustive — only
  that it was performed (BMC 2014, the classical censored-regression literature, and the 2025
  under-reporting framework were checked directly) and came up empty for this specific
  "top-N-ranked table" case, which is why the class is marked MINTED (with the search recorded)
  rather than REUSED, even while its *statistical framing* is cited.
- It does not resolve the separate, more serious lag-window finding in audit §5 — that is a
  distinct problem (measurement window vs. label truncation) and out of scope for this worker's
  assigned tasks.
