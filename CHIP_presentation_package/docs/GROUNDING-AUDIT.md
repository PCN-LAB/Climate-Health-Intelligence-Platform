# CHIP — Grounding Audit

**A critical scrutiny of the ontology, knowledge graph and causal chains: what is grounded in
published literature, what is not, and what the alternatives are.**

Compiled 2026-08-28 · **No changes were made to the system.** This is an assessment for a
locking-in decision.

---

## 0. Method and standard applied

For a research output, every modelling construct should be in one of three states:

| State | Meaning |
|---|---|
| **REUSED** | An existing published artefact used as-is, cited. |
| **ADAPTED** | An existing published artefact modified for our case, with the modification and its justification stated. |
| **MINTED** | Invented by us. Permissible **only** where a documented search found no suitable prior art — and the search must be recorded. |

Anything MINTED without a recorded search is, for our purposes, **unjustified** — and this audit
finds several.

### What "grounded" does and does not require

**It does not require local specificity.** An international ontology, a WHO guideline, or a study
conducted in India, Brazil or Ethiopia is perfectly adequate grounding. Reusing a well-governed
generic artefact is *stronger* practice than minting a Pakistan-specific one, because the generic
artefact is maintained, cited and interoperable.

**What it does require is a justified adaptation.** Where we take an external artefact and change
it, the write-up must state: what we took, what we changed, and why our case needs the change.
"We adapted WHO's case-definition vocabulary because our source publishes at a different
granularity" is a complete justification. Silence is not.

Pakistan-specific literature is therefore treated in this audit as **corroboration, not a
requirement** — useful for showing the adopted model behaves as expected in our setting, never a
precondition for adopting it.

Each construct below is assessed on two axes: **is it grounded**, and if not, **what would we
replace it with**. Alternatives were researched during this audit; sources are linked inline and
collected in §7.

---

## 1. Scorecard

| # | Construct | State | Verdict |
|---|---|---|---|
| 1 | SOSA/SSN observation backbone | REUSED | ✅ Solid |
| 2 | DOID disease identifiers | REUSED | ✅ Solid |
| 3 | SKOS mapping predicates | REUSED | ✅ Solid — precedent is DO's own practice |
| 4 | ENVO environmental terms | REUSED | ✅ Solid (5 of 7 terms) |
| 5 | COD-AB spatial keys | REUSED | ✅ Solid |
| 6 | WHO/ISO epi-weeks | REUSED | 🟡 Cited informally, needs a formal reference |
| 7 | `chip:SurveillanceCategory` | MINTED | 🟡 Search recorded, but grounding is thin — see §3.1 |
| 8 | `confirmationStatus` {suspected, probable, confirmed} | MINTED | 🔴 **Should be REUSED from WHO IDSR — see §3.2** |
| 9 | `epistemic_status` {observed, asserted, hypothesized} | MINTED | 🔴 **Prior art exists and was never searched — see §3.3** |
| 10 | `chip:RankCensoredObservation` | MINTED | 🟡 Novel *application*, but the statistics are well-established and uncited — §3.4 |
| 11 | **The causal chain** rainfall→water→Aedes→dengue | MINTED | 🔴 **Asserted with zero citations — §4** |
| 12 | **Lag structure (1–4 weeks)** | MINTED | 🔴 **Contradicts the literature — §5. Most serious finding.** |
| 13 | `chip:VectorObs` / vector measures | MINTED | 🔴 **A standard index framework exists and is unused — §3.5** |
| 14 | `chip:HeatWaveEvent` | MINTED | 🟢 Justified — documented ENVO gap |
| 15 | Prior-art survey for the platform as a whole | — | 🔴 **Never performed — §6** |

**Four red findings and one methodological gap.** The externally-anchored *vocabulary* is in good
shape; the **domain science and the epistemics are the weak half.**

---

## 2. What is genuinely well-grounded

These need no change. Recorded so the audit is balanced.

**SOSA/SSN** — [W3C Recommendation, 19 Oct 2017](https://www.w3.org/TR/vocab-ssn/). A W3C REC is
the most stable dependency class available. Used as-is; the `phenomenonTime`/`resultTime`
distinction is applied exactly as the spec defines it.

**DOID** — [disease-ontology.org](https://www.disease-ontology.org/do/), CC0, OBO Foundry PURLs.
All 35 identifiers verified by term-by-IRI lookup against
[EBI OLS4](https://www.ebi.ac.uk/ols4/). Methods papers read:
[Bello et al. 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC5897730/) and
[Schriml et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC8728220/).

**SKOS mapping predicates** — the strongest-grounded decision in the ontology, because the
precedent is the source ontology's *own* documented practice (Schriml 2022).

**ENVO** — 5 of 7 concepts resolved with verified IDs; the 2 gaps documented with the exhaustive
queries that established them.

**COD-AB** — ADR-006's reasoning is sound and was independently re-tested.

---

## 3. Ungrounded constructs, with researched alternatives

### 3.1 `chip:SurveillanceCategory` — thin, but defensible

**Current state.** MINTED, with a recorded search: SSO/ESSO was downloaded, inspected, and
rejected on governance grounds (no PURL, no licence, unmaintained since ~2009).

**What this audit adds.** The rejection reasoning is sound but the *search was too narrow*. Other
candidates exist that were never considered:

| Alternative | Pros | Cons |
|---|---|---|
| **[ESSO](https://ceur-ws.org/Vol-744/paper10.pdf)** (Extended SSO) | Already **reorganised to conform to SKOS** — which is exactly our mapping mechanism. Includes preferred/alternative/hidden labels and links to external vocabularies, so our `reportedAs` surface-form problem is already solved in it. | Same governance defects as SSO; CEUR workshop paper, not a maintained resource. |
| **[AHSO](https://www.sciencedirect.com/science/article/pii/S0167587718301703)** (Animal Health Surveillance Ontology) | Peer-reviewed in *Preventive Veterinary Medicine*; purpose-built for **surveillance observations** rather than diseases; designed explicitly for the data-integration problem we have. | Animal health, not human — would need adaptation. Relevant to One Health framing, though. |
| **Keep `chip:SurveillanceCategory`** | Full control; already implemented; SKOS-mapped to DOID so it interoperates regardless. | MINTED — a reviewer will ask why. |

**Recommendation.** Keep the class, but **strengthen the justification** by (a) citing ESSO's
SKOS-conformance as convergent design rather than ignoring it, and (b) adding `skos:closeMatch`
edges to ESSO concept IRIs *as documentation* while keeping DOID as the only load-bearing
alignment. This converts "we invented it" into "we independently arrived at the same shape as the
published syndromic ontologies, and align to them non-normatively."

### 3.2 🔴 `confirmationStatus` — should be REUSED, not MINTED

**Current state.** The values `{suspected, probable, confirmed}` are asserted in
`chip-ontology-v2.ttl` with **no citation**. They were inferred from bulletin text.

**The problem.** This is not a matter of taste — these are **defined terms in the WHO IDSR
standard case definitions**, and Pakistan runs an IDSR-derived system. We reproduced a standard's
vocabulary without citing the standard, which is the weakest possible position: it looks invented
when it is in fact correct.

**The source we should be citing:**
[WHO Technical Guidelines for Integrated Disease Surveillance and Response, 3rd edition](https://www.who.int/publications/i/item/WHO-AF-WHE-CPI-01-2019)
(Booklet Two, sections 1–3), and the
[2010 AFRO edition PDF](https://www.afro.who.int/sites/default/files/2017-06/IDSR-Technical-Guidelines_Final_2010_0.pdf).
These define standard case definitions and the suspected/probable/confirmed progression used for
detecting priority diseases.

**Adopting the WHO guideline is sufficient.** IDSR originated as a WHO AFRO strategy and Pakistan
runs a cross-sectoral IDSR mechanism ([IHR Pakistan report](https://rr-asia.woah.org/app/uploads/2020/05/ihr-pakistan-report.pdf)).
The regional origin is **not** an obstacle — the suspected/probable/confirmed progression is the
international standard, and adopting it is exactly the "reuse a well-governed generic artefact"
case. The only thing required is a one-line justification in the write-up: *we adopt WHO IDSR
case-definition semantics; Pakistan's IDSR implementation derives from the same strategy.*

**Recommendation.** Cite the WHO IDSR Technical Guidelines directly and mark
`chip:confirmationStatus` as REUSED from that standard. If Pakistan's own case-definition annex is
obtainable, add it as corroboration — but it is **not a blocker**.

This also gives a principled route for the `Hepatitis B +ve` / `Covid-19 Positive` columns that
break the "suspected throughout" assumption: the standard defines how laboratory-confirmed cases
are designated, so those columns map to `confirmed` rather than needing a bespoke rule.

### 3.3 🔴 `epistemic_status` — mature prior art exists and was never searched

**Current state.** `{observed, asserted, hypothesized}` on every KG edge. MINTED with **no search
performed**. This is the clearest methodological failure in the ontology: we invented an
epistemics vocabulary for a research platform when representing evidence and provenance is a
well-developed field.

**What exists:**

| Alternative | Pros | Cons |
|---|---|---|
| **[SEPIO](https://github.com/monarch-initiative/SEPIO-ontology)** — Scientific Evidence and Provenance Information Ontology | **[OBO Foundry registered](https://obofoundry.org/ontology/sepio.html)**, Monarch Initiative, actively maintained. Built for exactly our problem: representing the evidence and provenance behind assertions. Crucially it **already makes our distinction** — it separates scientific Assertions (conclusions drawn from evidence and inference) from *"accounts of directly observed facts… made in the absence of evidence and inference."* That is precisely `hypothesized` vs `observed`. Supports "vertical expansion" where one assertion's evidence is itself an assertion — which would let a correlation edge cite the analysis that produced it. | Heavier than three string values; requires modelling Assertion/EvidenceLine/EvidenceItem nodes. Learning curve. |
| **[PROV-O](https://www.w3.org/TR/prov-o/)** — W3C Recommendation | Same stability class as SOSA, which we already use. Excellent for *derivation* provenance: which file, which process, which agent produced a value. | Models provenance, **not epistemic strength**. It cannot say "this link is hypothesized." Complements SEPIO rather than replacing it. |
| **Keep the 3-value enum** | Trivially simple; already implemented; renders directly as line style in the UI. | MINTED; not interoperable; cannot carry the evidence *behind* a status. |

**Assessment.** Our subsystem-04 `Assertion` layer (inherited from the original architecture,
carrying `status ∈ {observed, statistical, hypothesized, refuted}`) is **structurally very close to
SEPIO's model** — which is encouraging, but means we re-derived an existing ontology instead of
adopting it.

**Recommendation.** Adopt **SEPIO for the assertion/evidence layer** and keep the three-value enum
as a derived UI-facing simplification. Add **PROV-O** for pipeline provenance (`sourceFile`,
`tableNo`, `sourceRow` are already PROV-shaped). This is the highest-value single change available
and directly strengthens the "research project" framing.

### 3.4 `chip:RankCensoredObservation` — right idea, missing its literature

**Current state.** MINTED from direct observation of the data (409/517 tables are top-10 rankings).
The *empirical finding* is solid and was independently verified. But the document presents it as if
no prior art exists, and that is wrong: **censoring and under-reporting in surveillance data is an
established field.**

**Literature we should be citing:**
- [Measuring underreporting and under-ascertainment in infectious disease datasets: a comparison of methods](https://link.springer.com/article/10.1186/1471-2458-14-147) (*BMC Public Health* 2014) — establishes the standard distinction between **under-ascertainment** (cases never seeking care) and **under-reporting** (symptomatic cases not reported by facilities).
- [Regression analysis of censored and truncated data: estimating reporting-delay distributions and AIDS incidence from surveillance data](https://pubmed.ncbi.nlm.nih.gov/7787003/) — the classical treatment of surveillance data as a censoring problem.
- [Modelling Under-Reported Data: Pitfalls of Naïve Approaches and a New Statistical Framework](https://arxiv.org/html/2509.10668) — directly on the failure mode we identified.
- [A marginal moment matching approach for fitting endemic-epidemic models to underreported disease surveillance counts](https://arxiv.org/pdf/2003.05885).

**The genuinely novel part, correctly identified.** Our mechanism is **neither** under-ascertainment
**nor** under-reporting. The district *did* report and the facility *did* record; the **publication
truncated the table to a top-N ranking**. That is a third mechanism, and I could not find it named
in the literature. It is closest to **interval-censoring with a known, data-derived upper bound** —
which is a stronger position than most under-reporting work, where the bound is unknown.

**Recommendation.** Keep the class. **Reframe it in the write-up** as a specific, bounded case of
publication-induced truncation, positioned against the under-ascertainment/under-reporting
literature — and state explicitly that the upper bound is *observed*, not modelled. That is a
defensible contribution. Presenting it as unprecedented without engaging the literature is not.

### 3.5 🔴 `chip:VectorObs` — a standard index framework exists and is unused

**Current state.** PITB-DSS entomological data (`Total Containers`, `Checked`, `Positive`,
`Number of Spots`, `Number of Houses`) is modelled as MINTED `chip:vectorMeasure` values.

**The problem.** Those columns are not arbitrary — they are the raw inputs to the **standard
Stegomyia indices**, which are the internationally used measures of Aedes infestation:

- **House Index (HI)** — % of houses infested with larvae/pupae
- **Container Index (CI)** — % of water-holding containers infested
- **Breteau Index (BI)** — number of positive containers per 100 houses

We hold `houses`, `containers checked` and `containers positive` — i.e. **we can compute all three
directly** — but we store the raw counts under invented property names instead of deriving the
standard, comparable indices.

**Directly relevant Pakistani study:**
[Stegomyia indices and pattern recognition of *Aedes aegypti* in selected agro-geoclimatic zones of Punjab, Pakistan](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10787296/)
— same vector, same province, same index framework. This is the natural comparator for our data
and it is currently uncited.

**Recommendation.** Derive HI, CI and BI as first-class observed properties alongside the raw
counts, and cite the Stegomyia index framework — which is an **international WHO-associated
standard**, not a Pakistani one. This makes our entomological layer comparable to the published
literature instead of being a private encoding, at very low implementation cost. The Punjab study
above then becomes a natural comparator for our own values.

---

## 4. 🔴 The causal chain is asserted, not cited

**Current state.** The flagship chain —
`Precipitation → StandingWaterEvent → AedesContainerSurveillance → Dengue` — is materialised in
the KG with `epistemic_status: hypothesized` and an evidence string reading *"standard vector
ecology, not directly measured here."*

**"Standard vector ecology" is not a citation.** For a research project this is the weakest link
in the entire graph: the platform's headline scientific claim rests on an appeal to common
knowledge. Each edge needs a reference.

**The literature is abundant and supportive, and none of it needs to be Pakistani** — the
mechanism is general vector ecology. The problem is purely that we did not cite it. Pakistan-based
studies appear in the last row as corroboration that the general mechanism holds in our setting,
not as the grounding itself:

| Edge | Supporting evidence found |
|---|---|
| Rainfall → standing water / container filling | Aedes aegypti *"breeds abundantly during wet seasons"*; significant positive correlation between rainfall and immature counts across study sites — [Aedes breeding-habitat surveys](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5968207/), [Dire Dawa breeding sites](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4576013/) |
| Container habitat → Aedes production | Breeding concentrated in man-made water-holding containers — discarded tyres (57.5%), mud pots (30.0%); the basis of the container-index framework |
| Vector abundance → dengue incidence | *"Dengue incidence exhibited a strong association with mosquito population levels, particularly following periods of heavy rainfall (>200 mm) with a 1–2-month lag"* — [Pakistan spatial-temporal study 2006–2017](https://bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8) |
| Climate → dengue, Pakistan-specific | [Geostatistical modeling of dengue in Lahore](https://link.springer.com/article/10.1007/s42452-019-0428-1); [risk assessment of climatic factors on dengue prevalence in Lahore](https://link.springer.com/article/10.1007/s00484-025-03035-x); 2011 Lahore outbreak — 17,000+ confirmed cases, 290 deaths |
| Temperature threshold | WHO: temperatures above 26 °C and heavy rainfall significantly influence transmission — corroborated in the Pakistan studies |

**Recommendation.** Attach a **real citation to every causal edge** via the existing `evidence`
field, and keep `epistemic_status: hypothesized` where the link is inferred from literature rather
than measured in our data. A cited hypothesis is a legitimate research object; an uncited one is
an assumption.

---

## 5. 🔴 The lag structure contradicts the published literature

**This is the most serious finding in the audit.**

**Current state.** `gold_climate_panel.parquet` computes `lag_1w` … `lag_4w` for precipitation and
temperature, plus a 4-week rolling precipitation sum. The KG asserts
`CORRELATES_WITH · "precipitation, 2-week lag (Spearman ρ +0.208)"` and a 4-week temperature lag.

**What the literature says:**

| Source | Rainfall lag | Temperature lag |
|---|---|---|
| [Lag effect of climatic variables on dengue burden in India](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6518529/) | **8–15 weeks**; peak RR at 60 mm with **12-week** lag | **0–3 weeks** at 30 °C; 2-week lag at 26 °C min temp |
| [Forecast of Dengue Incidence Using Temperature and Rainfall](https://journals.plos.org/plosntds/article?id=10.1371%2Fjournal.pntd.0001908) | multi-week | — |
| [Spectral analysis of dengue epidemics](https://arxiv.org/pdf/1611.05741) | mean lag **9 weeks** | — |
| [Pakistan 2006–2017 spatial-temporal study](https://bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8) | **1–2 months (≈4–8 weeks)** after heavy rainfall | best model uses **1-month** lag |
| Singapore study (via review) | risks elevated up to 20 weeks; higher RR at **3–4 months** | — |
| [Bangkok DLNM](https://link.springer.com/article/10.1186/s12889-025-25420-2) | **bimodal**: >70 mm at **1–5 wk**; 20–50 mm at **10–20 wk** | 25–27 °C at **1–8 wk** |
| **CHIP as built** | **max 4 weeks** | **max 4 weeks** |

**Two distinct problems:**

**(a) The feature window is too short to detect the established effect.** Every source puts the
rainfall→dengue lag at 4 weeks *or longer*, most at 8–15 weeks. Our longest precipitation lag
feature is **4 weeks**. We are structurally incapable of observing the relationship the literature
describes — the effect is outside our measurement window. The ρ=+0.208 at 2 weeks is therefore
**not evidence of the known mechanism**; it is whatever happens to be visible at the short end,
and it may be a different phenomenon entirely (or an artefact of shared seasonality).

**(b) Our lag ordering is inverted relative to the literature.** We report temperature peaking
*later* (4 weeks) than precipitation (2 weeks). The literature consistently reports the opposite —
temperature acts fast (0–3 weeks, affecting development rate and biting), rainfall acts slowly
(8–15 weeks, via container filling → larval development → adult emergence → transmission cycle).
An inverted ordering is a signal that the short window is producing spurious structure.

**Compounding factor.** Per `FINDING-rank-censoring.md`, 91% of dengue district-weeks are
rank-censored, so these coefficients are computed on a **range-truncated high tail**. Two
independent reasons to distrust them.

### 5b. Why not simply compute every lag?

The obvious response — "take the whole series, test all 52+ lags" — is wrong, and the reason is
worth recording because it also fixes the window question.

**Compute is not the constraint.** The climate panel is 46,720 rows; 52 lags cost milliseconds.
The 4-week cap was never justified by cost — it was simply unexamined.

**Four things break as the window grows:**

1. **Seasonality confounding (the decisive one).** Dengue and rainfall both cycle annually. At a
   lag near 52 weeks, correlation is high purely because one monsoon is being compared with the
   *next* monsoon; near 26 weeks it inverts. Neither is causal. Any lag approaching a multiple of
   the annual period is uninterpretable without explicit deseasonalisation — so an unbounded
   search would produce the most impressive coefficients in the analysis, all of them artefacts.
2. **Autocorrelation.** Lag-8 and lag-9 precipitation are nearly the same variable. Fifty-two lags
   are not fifty-two independent tests; naive treatment overstates confidence badly.
3. **Multiple comparisons.** 52 lags × 6 climate variables × 39 categories ≈ 12,000 tests. At
   p<0.05 roughly 600 false positives are expected. A "best lag" would be found every time.
4. **Series length.** Each lag week costs observations off the front of an already-short joint
   window (climate–disease overlap begins 2021, ~292 weeks), compounding the 91% censoring.

**Biology supplies the upper bound.** Container filling → larval development → adult emergence →
extrinsic incubation in the vector → human incubation → care-seeking → reporting sums to roughly
**4–12 weeks**. Beyond ~20 weeks there is no mechanism left to detect.

**What the literature does instead.** [Distributed lag non-linear models (DLNM)](https://agupubs.onlinelibrary.wiley.com/doi/10.1029/2025GH001608)
fit the entire **lag–response surface** with penalised splines rather than testing lags
independently, with maximum lag typically **3–12 months**, selected via cross-correlation and
wavelet behaviour. See also
[Colombo](https://riviste.unimi.it/index.php/ebph/article/view/17750) and
[Costa Rica / INLA](https://arxiv.org/pdf/2302.06747).

**⚠ This partly rehabilitates our 2-week coefficient.** The
[Bangkok DLNM study](https://link.springer.com/article/10.1186/s12889-025-25420-2) reports a
**bimodal** rainfall structure: precipitation >70 mm acts at **lag 1–5 weeks**, while 20–50 mm
acts at **lag 10–20 weeks**. Our ρ=+0.208 at 2 weeks may therefore be the genuine heavy-rainfall
short-lag arm rather than an artefact. We cannot tell — because we never looked past week 4 to
see whether the second arm exists. The defect is the **truncated window**, not necessarily the
coefficient.

**Recommendation — highest priority.**
1. **Extend lag features to 0–26 weeks** (covers both arms of the bimodal structure, stays inside
   biological plausibility, avoids the annual-cycle confound at ≥52). The ERA5 fetcher is
   resumable and cached, so the cost is low.
2. **Model the lag–response surface with a DLNM**, with seasonality explicitly controlled — not
   independent per-lag correlations.
3. **Combine with censoring-aware estimation** (§3.4); the two corrections compound.
4. **Until then, mark the ρ values in the KG edge labels as window-limited** and not comparable to
   published estimates. They are currently rendered in the UI as findings.

---

## 6. 🔴 No prior-art survey was performed for the platform as a whole

We searched for ontologies **term by term** (a DOID for malaria, an ENVO term for flood) but never
asked the prior question: *does a climate–health knowledge graph already exist that we should build
on or benchmark against?*

**What that search surfaces:**

| Prior art | Relevance | Assessment |
|---|---|---|
| **[KnowWhereGraph](https://arxiv.org/pdf/2410.13948)** | One of the largest **publicly available geospatial knowledge graphs**, integrating natural hazards, climate variables, soil, demographics **and human health** | Directly overlapping. At minimum a benchmark; possibly a source of reusable spatial/hazard patterns. Not evaluating it is a real gap in a research write-up. |
| **[ECTO](https://link.springer.com/article/10.1186/s13326-023-00283-x)** — Environmental Conditions, Treatments and Exposures Ontology | OBO Foundry; models **exposure events** in knowledge graphs; species-agnostic | Our `chip:ExposureCategory` (Dog Bite) and `chip:HazardEvent` are exposure-event constructs. ECTO is the OBO-registered home for exactly this. Strong candidate to replace or align our minted exposure terms. |
| **[Knowledge Graph Analysis of Human Health Research Related to Climate Change](https://pmc.ncbi.nlm.nih.gov/articles/PMC7599824/)** | Prior KG work in this exact domain | Useful for positioning and related-work framing. |
| **[ROBOKOP](https://arxiv.org/html/2306.04802v4)** | Biomedical KG validating exposure–disease associations | Methodological comparator for our correlation edges. |

**Recommendation.** Perform and **document** a proper related-work survey before locking the design.
Even if the conclusion is "we build our own", a research output must show the alternatives were
assessed. Right now the ontology docs would not survive a reviewer asking *"why not KnowWhereGraph
or ECTO?"* — because the question was never asked.

---

## 7. Ranked recommendations

Ordered by ratio of credibility gained to effort spent. **Nothing here has been implemented.**

| # | Action | Effort | Why it matters |
|---|---|---|---|
| 1 | **Extend lags to 0–26 weeks and re-analyse as a DLNM surface** | Low–Medium | Current window cannot see the long arm of a bimodal effect; per-lag correlations are the wrong estimator |
| 2 | **Cite WHO IDSR for `confirmationStatus`** (Pakistan's own annex optional) | Low | Converts an apparently-invented enum into a standards-conformant one |
| 3 | **Attach real citations to every causal-chain edge** | Low | Removes "standard vector ecology" as the basis of the flagship claim |
| 4 | **Derive Stegomyia HI / CI / BI from the PITB columns** | Low | Makes the entomological layer comparable to published Pakistani studies |
| 5 | **Position rank-censoring against the under-reporting literature** | Low | Keeps the contribution while showing the field was engaged |
| 6 | **Document a related-work survey (KnowWhereGraph, ECTO, ROBOKOP)** | Medium | Currently absent; a reviewer will ask |
| 7 | **Adopt SEPIO for the assertion/evidence layer; PROV-O for pipeline provenance** | Medium–High | Replaces the most clearly ungrounded construct with an OBO-registered standard |
| 8 | **Align `chip:SurveillanceCategory` to ESSO via non-normative `closeMatch`** | Medium | Reframes a minted class as convergent with published work |

**What does *not* need changing:** SOSA, DOID, SKOS, ENVO, COD-AB. Those are solid and should be
left alone.

---

## 8. Honest summary

The **vocabulary layer is in good shape** — externally anchored, verified identifier by identifier,
with traps documented. That work holds up.

The **domain-science layer does not currently meet a research standard.** The causal chain is
asserted rather than cited; the lag structure contradicts the published literature and is
measured through a window too narrow to see the established effect; the entomological measures
ignore a standard index framework; and the epistemic vocabulary was invented without searching for
the mature prior art that exists.

None of this invalidates the engineering. The panel, the four-state data model, the spatial
crosswalk and the graph infrastructure are sound and independently verified. But **the scientific
claims layered on top need grounding before they are published**, and the lag finding (§5) should
be treated as a correction to make, not a nuance to note.

---

## Sources

**Standards**
- W3C. *Semantic Sensor Network Ontology.* <https://www.w3.org/TR/vocab-ssn/>
- W3C. *PROV-O: The PROV Ontology.* <https://www.w3.org/TR/prov-o/>
- WHO. *Technical Guidelines for Integrated Disease Surveillance and Response*, 3rd ed. <https://www.who.int/publications/i/item/WHO-AF-WHE-CPI-01-2019> · [2010 AFRO PDF](https://www.afro.who.int/sites/default/files/2017-06/IDSR-Technical-Guidelines_Final_2010_0.pdf)
- WOAH/IHR. *Pakistan IHR report.* <https://rr-asia.woah.org/app/uploads/2020/05/ihr-pakistan-report.pdf>

**Ontologies and evidence models**
- SEPIO — Scientific Evidence and Provenance Information Ontology. <https://github.com/monarch-initiative/SEPIO-ontology> · [OBO Foundry](https://obofoundry.org/ontology/sepio.html) · [ICBO 2016 paper](https://ceur-ws.org/Vol-1747/IT605_ICBO2016.pdf)
- *Bridging the Scientific Knowledge Gap and Reproducibility: A Survey of Provenance, Assertion and Evidence Ontologies.* <https://pmc.ncbi.nlm.nih.gov/articles/PMC12376154/>
- ECTO — Environmental Conditions, Treatments and Exposures Ontology. <https://link.springer.com/article/10.1186/s13326-023-00283-x>
- AHSO — Animal Health Surveillance Ontology. <https://www.sciencedirect.com/science/article/pii/S0167587718301703>
- SSO — Syndromic Surveillance Ontology. <http://surveillance.mcgill.ca/projects/sso/ontology.html> · [BioPortal](https://bioportal.bioontology.org/ontologies/SSO)
- ESSO — Extended Syndromic Surveillance Ontology. <https://ceur-ws.org/Vol-744/paper10.pdf>
- KnowWhereGraph. <https://arxiv.org/pdf/2410.13948>
- *A Review on Knowledge Graphs for Healthcare.* <https://arxiv.org/html/2306.04802v4>
- *Knowledge Graph Analysis of Human Health Research Related to Climate Change.* <https://pmc.ncbi.nlm.nih.gov/articles/PMC7599824/>

**Dengue–climate lag**
- *Lag effect of climatic variables on dengue burden in India.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6518529/>
- *Forecast of Dengue Incidence Using Temperature and Rainfall.* <https://journals.plos.org/plosntds/article?id=10.1371%2Fjournal.pntd.0001908>
- *Empirical model for estimating dengue incidence using temperature, rainfall and relative humidity (East Delhi, 19 years).* <https://pmc.ncbi.nlm.nih.gov/articles/PMC5309726/>
- *Estimation of reproduction number and non-stationary spectral analysis of dengue epidemic.* <https://arxiv.org/pdf/1611.05741>
- *Association between environmental factors and dengue incidence in Lao PDR.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10683213/>
- *Time series analysis of dengue incidence in Guadeloupe.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC3128053/>

**Pakistan-specific**
- *A spatial-temporal study for the spread of dengue depending on climate factors in Pakistan (2006–2017).* <https://bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8>
- *Geostatistical modeling of dengue disease in Lahore, Pakistan.* <https://link.springer.com/article/10.1007/s42452-019-0428-1>
- *Risk assessment of climatic factors on dengue prevalence in Lahore, Pakistan.* <https://link.springer.com/article/10.1007/s00484-025-03035-x>
- *Stegomyia indices and pattern recognition of Aedes aegypti in selected agro-geoclimatic zones of Punjab, Pakistan.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10787296/>
- *Climate Change: A Major Factor in the Spread of Aedes aegypti and Its Associated Dengue Virus.* <https://pmc.ncbi.nlm.nih.gov/articles/PMC12112272/>

**Vector ecology / entomological indices**
- *Distribution and larval breeding habitats of Aedes mosquito species, northwest Ethiopia.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5968207/>
- *Breeding Sites of Aedes aegypti: Potential Dengue Vectors in Dire Dawa.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4576013/>
- *Spatial modelling of the infestation indices of Aedes aegypti.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC7164210/>

**Under-reporting and censoring**
- *Measuring underreporting and under-ascertainment in infectious disease datasets: a comparison of methods.* <https://link.springer.com/article/10.1186/1471-2458-14-147>
- *Regression analysis of censored and truncated data: estimating reporting-delay distributions and AIDS incidence.* <https://pubmed.ncbi.nlm.nih.gov/7787003/>
- *Modelling Under-Reported Data: Pitfalls of Naïve Approaches and a New Statistical Framework.* <https://arxiv.org/html/2509.10668>
- *A marginal moment matching approach for fitting endemic-epidemic models to underreported surveillance counts.* <https://arxiv.org/pdf/2003.05885>
- *Infectious Disease Underreporting Is Predicted by Country-Level Preparedness, Politics, and Pathogen Severity.* <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10818036/>

**Disease Ontology**
- Bello SM, et al. "Disease Ontology: improving and unifying disease annotations across species." *Dis Model Mech* 2018;11(3). <https://pmc.ncbi.nlm.nih.gov/articles/PMC5897730/>
- Schriml LM, et al. "The Human Disease Ontology 2022 update." *Nucleic Acids Res* 2022;50(D1). <https://pmc.ncbi.nlm.nih.gov/articles/PMC8728220/>
