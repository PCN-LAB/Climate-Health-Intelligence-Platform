# CHIP Explained: A Plain-Language Guide to Pakistan's Climate–Health Platform

*A guide for readers who are not data scientists, epidemiologists, or ontologists — a university
supervisor from another department, a health-ministry official, or a new team member on day one.
Every acronym is spelled out where it first appears. Every scientific claim carries a link to the
real source behind it.*

---

## Contents

1. [What CHIP is and why it exists](#1-what-chip-is-and-why-it-exists)
2. [Where the data comes from](#2-where-the-data-comes-from)
3. [The hardest problem we found: the data doesn't mean what it looks like](#3-the-hardest-problem-we-found-the-data-doesnt-mean-what-it-looks-like)
4. [How we connect climate to disease](#4-how-we-connect-climate-to-disease)
5. [The lag finding — the headline result](#5-the-lag-finding--the-headline-result)
6. [How we name diseases so the data can be shared](#6-how-we-name-diseases-so-the-data-can-be-shared)
7. [What we built on versus what we invented](#7-what-we-built-on-versus-what-we-invented)
8. [Known limitations](#8-known-limitations)
9. [Glossary](#9-glossary)
10. [References](#10-references)

---

## 1. What CHIP is and why it exists

Pakistan sits at the intersection of two hard problems. One is climate: monsoon rains, floods,
and heat waves that are becoming more extreme. The other is disease: outbreaks of illnesses such
as dengue fever and malaria that are known — from decades of published research all over the
world — to be sensitive to exactly that kind of weather. Heavy rain leaves standing water; standing
water is where the mosquitoes that carry dengue breed; more mosquitoes eventually means more
dengue cases. The two problems are connected. The data that describes them, historically, has not
been.

Pakistan's health authorities already collect disease case counts every week, broken down by
district. Meteorological and satellite agencies already collect detailed weather records. But
these live in separate systems, in separate file formats, updated on different schedules, and
sometimes using different spellings of the same district name. Nobody could easily ask a single
question like "in the ten weeks after the heaviest rain this district has seen in years, did
dengue cases rise, and by how much?"

**CHIP (Climate Health Intelligence Platform)** exists to answer that kind of question. It takes
the weekly disease-surveillance bulletins that Pakistan's health authorities already publish and
lines them up — district by district, week by week — against weather data covering the same
places and times. On top of that combined record it builds a **knowledge graph** (explained in
§6–7: a structured, queryable web of facts, rather than a set of disconnected spreadsheets) and a
public dashboard that shows the results on a map of Pakistan.

The goal is not just description but early warning: if rainfall reliably predicts a rise in
dengue cases several weeks later, health authorities could in principle use that lead time to
target mosquito-control efforts before an outbreak peaks, rather than after.

**In concrete numbers**, the version of CHIP this document describes is built from:

| What | Size |
|---|---|
| Disease-surveillance records | **247,547** |
| Districts covered | **164** (160 official + 4 newly created districts CHIP added, see §8) |
| Climate records | **46,720** |
| Time span, disease data | 2015 to 2026 (with a reporting gap — see §8) |
| Time span, climate data | late 2020 to 2026 |

The rest of this document explains, in plain language, how that combined record was built, what
went wrong along the way, what we found, and — just as importantly — what we still don't know.

---

## 2. Where the data comes from

### 2.1 Disease data: weekly bulletins

A **bulletin**, in this context, is a report — usually a document with tables — that a health
authority publishes on a regular schedule (in this case, weekly) listing how many cases of which
diseases were recorded in which districts. It is the paper (or PDF, or web-page) trail of disease
surveillance: clinics and hospitals report cases up a chain to a district health office, the
district reports to a provincial or national office, and the national office publishes a bulletin
summarizing everyone's reports for that week.

CHIP draws on several different bulletin-producing systems, because no single one covers all of
Pakistan for all years:

| Source | Full name | Coverage | Records in CHIP |
|---|---|---|---:|
| **NIH-IDSR** | National Institutes of Health – Integrated Disease Surveillance and Response | National, 2021–2026 | 196,600 |
| **DHIS** | District Health Information System | Multiple districts | 37,262 |
| **PITB-DSS** | Punjab Information Technology Board – Disease Surveillance System | Punjab province only, 2015–2018 | 11,362 |
| **AJK** | Azad Jammu & Kashmir (regional health bulletins) | Azad Jammu & Kashmir | 410 |
| **Punjab Health Week** | A separate Punjab weekly bulletin series | Punjab | 327 |

A separate, older feed — **WHO DEWS (World Health Organization Disease Early Warning System)** and
a Khyber Pakhtunkhwa (**KPK**) provincial series — was recovered and added as a historical
baseline (2012–2014, plus KPK 2017). It does not overlap the climate record in time, so it cannot
be used for the climate-linked analysis in §4–5, but it is kept as context on how the surveillance
system behaved before the main study period.

Every disease record in CHIP is keyed to a **district** and an **epi-week** (epidemiological
week) — a standardized, Monday-starting seven-day period used worldwide in disease surveillance so
that "week 21 of 2024" means the same seven calendar days everywhere, rather than depending on a
local calendar convention.

### 2.2 Climate data: ERA5

Weather data in CHIP comes from **ERA5**, the fifth-generation atmospheric reanalysis produced by
the European Centre for Medium-Range Weather Forecasts (ECMWF). A "reanalysis" is not a live
weather forecast — it is a historical reconstruction: decades of real observations from weather
stations, ships, aircraft, and satellites are combined, using physics-based models, into a
consistent, gridded record of what the weather actually was, going back to 1940. Because it is
gridded and consistent, it can supply a rainfall and temperature estimate for any district in
Pakistan on any given week, even where there was never a physical weather station.

CHIP retrieves ERA5 data through **Open-Meteo**'s free historical-weather Archive API, which
serves daily precipitation, temperature, and humidity values. These are aggregated up to the same
weekly, district-level grain as the disease data, producing the **46,720 climate records**: 160
districts × roughly 292 weeks (late 2020 through mid-2026).

Before trusting this data, we checked it against basic geography rather than simply trusting the
source: mean weekly rainfall in the dataset peaks in July (30.7 mm) — the heart of Pakistan's
monsoon — and troughs in November–December (3.5–4.0 mm). Balochistan comes out driest overall,
Sindh swings most sharply between monsoon and dry season, and the northern regions (Azad Jammu &
Kashmir, Gilgit-Baltistan) retain meaningful winter precipitation from western weather systems
rather than drying out like the rest of the country. All of that matches known Pakistani climate
patterns, which is the kind of independent check that shows a data pipeline is not silently
broken.

### 2.3 How the bulletins become structured data

The bulletins themselves are not spreadsheets — they are documents, often PDFs, with tables laid
out for human reading rather than automated extraction. Turning thousands of these tables, across
eleven years and five source systems, into one consistent table of (district, week, disease,
case-count) rows required a purpose-built extraction pipeline. That pipeline is where several of
the data-quality problems described in the rest of this document were discovered — most
importantly, the one in the next section.

---

## 3. The hardest problem we found: the data doesn't mean what it looks like

This is the single most important thing to understand about the disease data in CHIP, and it is
easy to miss if you only look at the numbers on a map.

### 3.1 What the bulletins actually publish

NIH-IDSR district tables carry a caption that says, in plain words, what the table is:

> "District-wise distribution of **most frequently reported** suspected cases"

That is not a full accounting of every disease under surveillance in that district that week. It
is a **top-ten ranking** — the ten disease categories with the highest case counts in that
district that week, and nothing else. We measured this directly: of 517 district-level tables in
the NIH bulletins, **409 (79%) contain exactly ten disease columns.** Dengue — a disease under
continuous, mandatory, year-round surveillance — appears in only **62 of those 517 tables (12%)**.

### 3.2 Why "missing" does not mean "zero"

If dengue is missing from a district's table in a given week, there are two very different
possible explanations:

1. There really were zero (or very few) dengue cases that week, or
2. There were dengue cases, but not enough of them to outrank the other nine diseases that week —
   so the table simply stopped before it got to dengue.

The bulletin gives no way to tell these apart from the table alone — a row is either printed or
it isn't. Naively treating "dengue is missing from this table" as "zero dengue cases this week"
would be a serious, systematic error, and a particularly dangerous one for an early-warning
platform: it is worst precisely for a disease that is starting to rise from a low base and hasn't
yet climbed into the top ten — which is exactly the signal an early-warning system exists to
catch.

We measured how large this problem actually is for dengue specifically, across every
district-week in the record:

| What happened that week | District-weeks |
|---|---:|
| A number was published (reported) | 998 |
| Published as literally zero | 877 |
| District failed to report at all | 167 |
| **Didn't make the top-10 table (rank-censored)** | **10,926** |

**91% of dengue district-weeks fall into that last category.** Nine times out of ten, we do not
have a dengue number for a given district-week — we have the fact that dengue wasn't in that
week's top ten.

### 3.3 What we can still say — a bracket, not a blank

The good news is that this missing information is not a total loss. Because each table is sorted
by case count, we know something precise: whatever value dengue would have had, it must have been
**lower than** the value of the tenth-ranked (lowest-ranked) disease that *did* make that same
table. So instead of a blank, we get a bracket: *the true dengue count that week was somewhere
between 0 and [the smallest number printed in that table]*. Statisticians call this kind of
partial information **interval censoring** — we don't know the exact value, but we know a genuine,
data-derived upper limit on it.

CHIP represents this explicitly as its own category — distinct from "reported," "zero," and
"district failed to report" — carrying that upper bound and the disease's rank in the table, so
that no part of the pipeline downstream can silently treat "didn't make the table" as "zero."

### 3.4 How this compares to the published literature

Under-counting in disease surveillance is a well-studied problem, and the published literature
draws a standard distinction between two mechanisms:

- **Under-ascertainment** — cases in people who never sought healthcare in the first place, so
  they never had a chance to be recorded ([Gibbons et al. 2014, *BMC Public Health*](https://link.springer.com/article/10.1186/1471-2458-14-147)).
- **Under-reporting** — cases in people who *did* seek healthcare, but whose case was never logged
  into the surveillance system (same source).

What we found in the NIH bulletins is neither of those. The patient sought care. The clinic
recorded the case. The district reported it up the chain. The information loss happens one step
later, at **publication** — when the finished report is typeset into a fixed-width printed table
and the table is cut down to the top ten. That is a different, and in one respect an easier,
problem than the classical under-reporting literature: the classical treatments (for example
[Pagano, Tu, De Gruttola & MaWhinney 1994](https://pubmed.ncbi.nlm.nih.gov/7787003/), a
foundational paper on censored surveillance data, or a
[2025 statistical framework for under-reported case counts](https://arxiv.org/html/2509.10668))
generally have to *estimate* the unknown bound using a statistical model. In CHIP's case the upper
bound is not estimated — it is directly observed, printed in the same table, for free. We searched
the literature for a name for this specific "top-N table truncation" mechanism and did not find
one; the closest framing is that it is a bounded, publication-induced special case sitting
alongside — not replacing — the established under-ascertainment/under-reporting literature above.

This finding has consequences for everything downstream. Any correlation or trend computed only
from the district-weeks where dengue *did* make the top ten is, almost by definition, computed on
an unusually high-case-count sample — the low-case weeks are the ones missing. That biases naive
statistics toward understating how strong the true relationship between weather and dengue is.
Section 5 explains how the platform's headline analysis was built to account for this rather than
ignore it.

---

## 4. How we connect climate to disease

### 4.1 The causal chain

The platform's central scientific claim rests on a chain of cause and effect, each link of which
is a separate, checkable biological or ecological fact:

**Heavy rainfall → standing water → mosquito breeding → more mosquitoes → more dengue cases.**

Below is that chain broken into individual links, each with the real research behind it. This
matters because a chain of assumptions is only as strong as its weakest, least-checked link — so
each one is stated separately rather than waved through as "common knowledge."

| Step | What it claims | Evidence |
|---|---|---|
| Rainfall → standing water | Heavy or extended rainfall fills water-holding containers and creates pools that persist | Field studies of *Aedes* (the mosquito genus that carries dengue) breeding sites report that outbreaks cluster in the rainy season and that rainfall, humidity, and temperature are the key associated environmental factors ([breeding-habitat survey, northwest Ethiopia](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5968207/); [Dire Dawa breeding-site survey](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4576013/)) |
| Standing water → mosquito breeding | Standing water in man-made containers is where *Aedes aegypti* — the mosquito species that spreads dengue — lays eggs and larvae develop | The same breeding-habitat surveys found larvae concentrated in discarded tyres (57.5% of positive containers) and mud pots (30.0%) — the basis of the standard container-counting method described below |
| Mosquito breeding → dengue transmission | More mosquitoes in an area raises the risk of dengue transmission | A Pakistani study across Lahore, Rawalpindi, and Multan (Punjab, 2016–2019) found dengue case counts "strongly associated with mosquito population levels, particularly following periods of heavy rainfall (>200 mm) with a 1–2-month lag" ([*Insects* 2025, PMC12112272](https://pmc.ncbi.nlm.nih.gov/articles/PMC12112272/)) |
| Temperature → transmission speed | Warmer temperatures shorten the time it takes a mosquito to become able to transmit dengue after biting an infected person | The same Pakistani study reports that this "extrinsic incubation period" drops from about 9 days to about 5 days as temperature rises from 26 °C to 30 °C |

**What CHIP measured directly, and what it takes from the literature.** CHIP's own disease
records and climate records give us the two *ends* of this chain: how much it rained, and how many
dengue cases were reported, for the same district and week. What CHIP does **not** directly
observe, in most of the country, is the *middle* of the chain — actual counts of standing water or
of mosquitoes. For that middle section, the platform is explicit that it is relying on published
science, not on something it measured itself, and every step above carries the citation that
justifies it rather than an unsupported "this is standard vector ecology" assertion.

### 4.2 The one place we do measure the middle of the chain: Punjab's entomological surveys

In Punjab, the PITB-DSS bulletin system (described in §2) also reports **entomological survey**
data — literally, mosquito-breeding-site inspections carried out by field teams, recording how
many houses were inspected, how many water-holding containers were checked, and how many of those
containers were found positive for mosquito larvae. CHIP holds **31,296 of these
district-level records**, which means that in Punjab specifically, the "standing water → mosquito
breeding" link of the chain is **partly observed**, not purely assumed.

Rather than store those raw counts as an invented, one-off measurement, CHIP converts them into
three standard, internationally used numbers — the **Stegomyia indices** — defined by the World
Health Organization's own dengue guidelines
([WHO, *Dengue: Guidelines for Diagnosis, Treatment, Prevention and Control*, 2009](https://digitallibrary.un.org/record/675199/files/9789241547871_eng.pdf), Chapter 5):

| Index | What it measures | Formula |
|---|---|---|
| **House Index (HI)** | Share of inspected houses with at least one infested container | (infested houses ÷ houses inspected) × 100 |
| **Container Index (CI)** | Share of inspected water-holding containers found infested | (infested containers ÷ containers inspected) × 100 |
| **Breteau Index (BI)** | Number of infested containers per 100 houses inspected | (infested containers ÷ houses inspected) × 100 |

The same WHO source states that a House Index or Breteau Index above 5%, or a Container Index
above 3%, marks an area as high-risk for mosquito-borne disease transmission. A Pakistani study
using the identical formulas across agro-climatic zones of Punjab
([PMC10787296](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10787296/)) gives CHIP's own Punjab
entomological data a direct, same-country point of comparison — the same measurement, the same
province, an independent research team.

---

## 5. The lag finding — the headline result

### 5.1 Why "this week's rain" is the wrong question

It is tempting to ask, "did dengue cases go up in weeks when it rained heavily?" — comparing
rainfall and disease counts in the *same* week. But the causal chain in §4 is not instantaneous.
Rain has to fall and collect; mosquito larvae have to hatch and mature into adults (roughly a
week or two); an adult mosquito has to bite an infected person and then wait out the "extrinsic
incubation period" described above before it can transmit the virus; a newly infected person has
their own incubation period before symptoms appear; and then that person has to seek care and be
recorded before a case ever reaches a bulletin. Stacked together, published estimates put the
whole chain — from rainfall to a recorded case — at somewhere from a few weeks to several months.
Asking about the *same* week is asking the wrong question; the effect of this week's rain, if it
exists, should show up **later**.

### 5.2 What we changed

CHIP's first attempt at this analysis only looked back **4 weeks** from any given disease count —
checking rainfall and temperature values from up to 4 weeks earlier as possible predictors. Against
the published literature (summarized in the table below), that window was too short by a wide
margin: most published studies find the rainfall effect peaking somewhere between **8 and 15
weeks** after the rain fell, well outside a 4-week window. A model that cannot look back far enough
is structurally incapable of detecting an effect that arrives later than its own limit — so the
platform's original 4-week analysis could not, even in principle, have found the true pattern.

The fix was to extend the model's memory to **26 weeks** (about six months) and to fit the whole
shape of the relationship — how risk changes smoothly as you move from 1 week after the rain to 26
weeks after it — rather than testing a handful of fixed lags one at a time. The statistical tool
for this is called a **DLNM (Distributed Lag Non-Linear Model)**: instead of asking "is dengue
correlated with rainfall from exactly 2 weeks ago," it fits a full curve of risk across the whole
lag window at once, in a way designed specifically to avoid mistaking the natural yearly cycle of
both rainfall and dengue (both rise every monsoon) for a real cause-and-effect relationship.

Two standard statistical terms are worth defining in one sentence each, since they carry the
headline numbers below:

- **Relative Risk (RR)** is a ratio: how many times more likely an outcome (here, a high weekly
  dengue count) is under one condition (heavy rain some weeks earlier) compared with a baseline,
  low-rainfall condition. An RR of 1.31 means the outcome was about 31% more likely.
- A **95% Confidence Interval (CI)** is the range within which the true value is expected to fall,
  based on how much the data could reasonably vary by chance; the true effect is not that
  precisely one number, but somewhere in that range. When the whole range sits above 1 (as in
  1.06–1.63), the result is considered statistically distinguishable from "no effect."

### 5.3 The result: a two-peak pattern

Fitting the 26-week model to dengue and rainfall produced a **bimodal** (two-peaked) pattern —
two separate periods, weeks apart, when the risk of a high dengue count was elevated following
rain:

| Rainfall level | Peak lag | Relative Risk (95% Confidence Interval) |
|---|---|---|
| Heavy rain | **9 weeks** later | **1.31 (1.06–1.63)** — statistically distinguishable from no effect |
| Moderate rain | **14–15 weeks** later | 1.16 (0.92–1.48) — not statistically distinguishable from no effect on its own, but corroborated below |

In plain terms: after a week of heavy rain, dengue risk in that district rises to a first peak
around 9 weeks later, roughly 31% above baseline; a second, broader rise follows moderate rainfall
around 14–15 weeks later.

Because §3 established that 91% of dengue district-weeks are missing exactly the information this
kind of analysis needs (rank-censored rather than a clean number), this headline result was
computed two ways: once using only the district-weeks with a clean reported number (a smaller,
biased sample — only about 11% of the eligible data), and a second time using a statistical method
that also incorporates the *bracket* information from rank-censored weeks described in §3.3 (about
98% of the eligible data). Both versions found the same two peaks, within a week of each other (9
weeks and 14 weeks in the larger, censoring-aware version) — which is itself evidence that the
two-peak pattern is a real feature of the data rather than a fluke of the smaller sample, even
though the confidence intervals from the censoring-aware version are known to be too narrow (more
below) and are not the numbers quoted above.

**Honesty about that second model's confidence intervals.** The version that includes the
rank-censored weeks produces confidence intervals dramatically tighter than the sample-size
increase alone would explain, most likely because many district-weeks share the same
table-derived upper bound and are therefore not as statistically independent as the method
assumes. The *shape* of the result — two peaks, at almost the same lags — is treated as reliable;
the *precise width* of that model's confidence intervals is not, and the 1.06–1.63 range quoted
above comes from the first, smaller-sample model rather than the second.

We also tested the same 26-week model on **malaria** and found no statistically reliable
rainfall-lag effect anywhere in the 26-week window — reported here as a genuine negative result,
not omitted because it complicates the dengue story. Malaria in Pakistan's surveillance data is
dominated by a form of the disease that can relapse from a dormant liver stage largely independent
of current rainfall, and malaria case counts are also considerably noisier week to week than
dengue's, both of which make a rainfall effect — even a real one — harder to detect with this kind
of data.

### 5.4 How this compares with the published literature

| Source | Published finding | CHIP's result |
|---|---|---|
| [Lag effect of climatic variables on dengue burden, India](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6518529/) | Rainfall lag of 8–15 weeks; peak risk at a 12-week lag | Both of CHIP's peaks (9 and 14–15 weeks) bracket the India study's 12-week peak almost exactly |
| [Spectral analysis of dengue epidemics](https://arxiv.org/pdf/1611.05741) | Mean lag of about 9 weeks | CHIP's heavy-rain peak lands at exactly 9 weeks |
| [Pakistan, 2006–2017, spatial-temporal study](https://bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8) | Rise in dengue cases 1–2 months (about 4–8 weeks) after heavy rainfall | Close — CHIP's 9-week peak is one week outside this range, using a different data source and later years, same country |
| [Bangkok DLNM study](https://link.springer.com/article/10.1186/s12889-025-25420-2) | Two-peaked (bimodal) structure: very heavy rain acts at 1–5 weeks, moderate rain at 10–20 weeks | CHIP finds the same two-peak *shape* — heavy rain acting sooner than moderate rain — but CHIP's "heavy rain" peak sits at 9 weeks, not 1–5 |

CHIP's result sits well inside the published range for the single most commonly reported estimate
(roughly 8–15 weeks) and reproduces the *qualitative* two-peak pattern reported in the most
directly comparable study (Bangkok). The one place it diverges — CHIP's heavy-rain peak arriving
later than Bangkok's fastest-reacting group — is plausibly explained by two structural differences
rather than a wrong result: CHIP measures rainfall as a *weekly total*, which cannot show a
same-week or one-week response the way daily rainfall records can, and CHIP's disease counts pass
through a published weekly bulletin (with its own compilation delay) rather than a more direct
clinical feed.

**What this replaces.** An earlier version of the platform's knowledge graph (§7) asserted a
"precipitation, 2-week lag" statistic from the original 4-week-window analysis. That statistic was
computed inside a window too short to see the effect described above, and on data that had not yet
been checked for the rank-censoring problem in §3 — it should be treated as superseded by the
26-week, censoring-aware result in this section, not as an independent finding.

---

## 6. How we name diseases so the data can be shared

### 6.1 Why naming matters

If two different systems record a case of dengue but call it two different things — "Dengue Fever"
in one bulletin, "DF" in another, "Dengue (confirmed)" in a third — a computer cannot easily tell
they are the same disease unless something ties those labels together. Multiply that by 39
disease categories and five source systems over eleven years, and inconsistent naming becomes a
serious barrier to actually joining the data.

The standard solution in health informatics is not to invent a private naming scheme, but to map
every locally used label onto an internationally maintained identifier that other researchers,
other countries, and other software can also recognize. CHIP uses the **DOID (Disease Ontology
Identifier)** system for this — a free, openly governed catalogue of diseases maintained by the
Disease Ontology project, in which every disease has a stable code (for example, dengue fever is
`DOID:12205`, malaria is `DOID:12365`) that can be looked up, cited, and cross-referenced against
other medical coding systems such as ICD-10 (the World Health Organization's International
Classification of Diseases). We checked all of our disease-identifier mappings, one at a time,
directly against the Disease Ontology's own public lookup service, and every one resolved to a
current, non-retired code
([Bello et al. 2018](https://pmc.ncbi.nlm.nih.gov/articles/PMC5897730/);
[Schriml et al. 2022](https://pmc.ncbi.nlm.nih.gov/articles/PMC8728220/)).

Because the source bulletins state plainly that "all reported cases in this report are suspected
cases," CHIP does not claim these mappings mean "this is confirmed malaria." Instead it uses a
standard, weaker linking relationship from **SKOS (Simple Knowledge Organization System)** — a
W3C (World Wide Web Consortium) standard for expressing "these two labels are related" without
claiming they are logically identical — which is the same technique the Disease Ontology project
itself uses when connecting its own terms to outside systems.

### 6.2 The genuinely hard case: syndromes without a cause

Not every category in the bulletins is a disease in the sense DOID was built to catalogue. Some
categories describe a **syndrome** — a cluster of symptoms — rather than a single, confirmed
underlying cause. Two examples that appear throughout the bulletins:

- **ILI (Influenza-Like Illness)** — a clinical presentation (fever plus cough or sore throat,
  broadly) that can be caused by influenza or by several other respiratory viruses; a case is
  logged as ILI without necessarily ever being lab-tested to confirm which virus caused it.
- **SARI (Severe Acute Respiratory Infection)** — the same idea, for more severe respiratory
  illness requiring hospitalization, again without an implied single cause.

Because DOID is a catalogue of diseases with known causes, we checked directly against its lookup
service and confirmed it has **no entry at all** for ILI or SARI — not a gap in our search, but a
genuine and expected gap in what DOID is designed to cover. There is no clean, exact identifier to
map these onto. CHIP represents them instead as a separate class of "surveillance category,"
described more in §7, linked to the nearest related disease concept with the weaker
"related, not equivalent" relationship rather than a false exact match.

> **A trap worth stating plainly: SARI and SARS are not the same thing, and are one letter apart.**
> SARI (Severe Acute Respiratory Infection) is the generic syndrome above. SARS (Severe Acute
> Respiratory Syndrome, `DOID:2945`) is a specific, named coronavirus disease. Any automated
> text-matching over the disease vocabulary that is not careful about this will silently conflate
> them. We verified `DOID:2945`'s definition directly and confirmed SARI is never mapped to it as
> an exact match — only loosely, to influenza, as one clinically related concept among several
> possible causes.

---

## 7. What we built on versus what we invented

A platform like this should be honest, term by term, about which parts are internationally
governed standards being reused, which parts are existing standards adapted for this case, and
which parts had to be invented from scratch because nothing suitable already existed. We audited
CHIP against exactly that standard.

### 7.1 Adopted from existing, governed sources

| What | What it is | Why we used it rather than inventing something |
|---|---|---|
| **SOSA (Sensor, Observation, Sample, and Actuator)** | A W3C standard vocabulary for recording "who measured what, of what, and when" | Makes a rainfall reading and a dengue case count *structurally the same kind of fact* — both are an observation of a property, of a place, at a time — which is what lets the platform ask one combined question across climate and health data at all ([W3C Recommendation, 2017](https://www.w3.org/TR/vocab-ssn/)) |
| **DOID (Disease Ontology Identifier)** | The international disease-naming catalogue described in §6 | Free, openly governed, verifiable identifiers rather than a private naming scheme |
| **SKOS (Simple Knowledge Organization System)** | A W3C standard for expressing relationships between labels (same as, narrower than, related to) without claiming false equivalence | The same mechanism the Disease Ontology project itself uses ([W3C](https://www.w3.org/TR/skos-reference/)) |
| **ENVO (Environment Ontology)** | An international catalogue of environmental concepts (flood, drought, air temperature, etc.) | Reused for 5 of 7 environmental concepts CHIP needed, verified term by term |
| **COD-AB (Common Operational Datasets – Administrative Boundaries)** | UN-coordinated official district boundary and identifier data for Pakistan | The stable, internationally recognized source of "which district is this," rather than a less stable alternative |
| **WHO IDSR (World Health Organization Integrated Disease Surveillance and Response) case-definition standard** | The internationally defined progression of "suspected," "probable," and "confirmed" case status | Pakistan's own surveillance system is itself descended from this WHO framework, so CHIP's use of the same three-state vocabulary is a direct reuse, not a coincidence, and is now cited to the WHO source document rather than left as an unexplained internal choice |
| **WHO's Stegomyia mosquito indices** | The House/Container/Breteau index framework described in §4.2 | The internationally standard way of reporting mosquito-infestation survey data, rather than storing Punjab's raw inspection counts under a private label |

### 7.2 Invented, with the reasoning stated

Two parts of CHIP's data model had no suitable existing standard to adopt, so they were built from
scratch — a step we only take, and only should take, after checking that nothing appropriate
already exists:

- **The "surveillance category" concept** — used for entries like ILI and SARI (§6.2) that
  describe a syndrome or a surveillance construct rather than a confirmed disease. An older,
  similar academic project (the Syndromic Surveillance Ontology, built at McGill University) was
  found, downloaded, and inspected, but rejected: it has no stable public web address, no stated
  license, and shows no sign of maintenance since roughly 2009 — the kind of fragile foundation
  this platform specifically tries to avoid elsewhere (see §8's boundary-vintage discussion for
  the same concern applied to district geography).
- **The "rank-censored observation" concept** described in §3 — the bracket-not-blank
  representation for diseases that didn't make a bulletin's top-ten table. No prior published work
  was found describing this specific "top-N table truncation" mechanism by name, though the
  broader field of under-reporting statistics (§3.4) was searched and is cited as the closest
  related work.

### 7.3 Platforms we looked at and did not build on

Before assuming no comparable platform existed, we searched for one. Three stood out, and each was
rejected for a stated reason rather than silently ignored:

- **KnowWhereGraph** — one of the largest publicly available knowledge graphs combining natural
  hazards, climate, and human health data, and — independently of CHIP — built on the same SOSA
  foundation CHIP uses, which is itself a point of corroboration for that choice
  ([arXiv:2410.13948](https://arxiv.org/pdf/2410.13948)). It does not, however, model
  disease-surveillance case reports at CHIP's grain (weekly, district-level, disease-specific) at
  all — its health data is US county-level social-vulnerability statistics, a different kind of
  data solving a different problem.
- **ECTO (Environmental Conditions, Treatments and Exposures Ontology)** — an internationally
  governed catalogue of exposure types (a mosquito bite, a flood) that overlaps conceptually with
  some of CHIP's own categories. It was not adopted wholesale because it treats *when* and *where*
  an exposure happened as secondary information, while CHIP's design needs time and place to be
  first-class, directly queryable facts (per the SOSA foundation above).
- **SEPIO (Scientific Evidence and Provenance Information Ontology)** — an internationally
  governed framework, built by the Monarch Initiative, for representing exactly the kind of
  distinction CHIP needs between "we measured this directly" and "we believe this because the
  literature says so." CHIP's current three-value system for marking a fact as observed, asserted,
  or hypothesized was built independently and turns out to closely resemble SEPIO's own design —
  which is reassuring, but also means CHIP re-invented a simplified version of something that
  already exists in a more mature, better-governed form. Adopting SEPIO properly is flagged as
  unfinished work, not hidden as if it were already done.

---

## 8. Known limitations

A platform that hides its own shortfalls is less trustworthy than one that states them plainly.
The following are current, verified limitations — not concerns that were resolved during
development.

- **Five districts have no population figure**, so a per-100,000-people disease rate cannot be
  computed for them. Four are in Gilgit-Baltistan (Darel, Tangir, Gupis-Yasin, Rondu), where the
  only population figures we could find traced back to a satellite flood-mapping dataset rather
  than an actual census or government population count — treated as a citation error rather than a
  usable source, so left blank rather than reproduced. The fifth, Surab (a district reported in the
  bulletins as distinct from its parent district, Khuzdar), turned out to be genuinely ambiguous:
  the only sourceable "Surab District" population figure on the public record belongs to a
  different, unrelated district that happens to share the name, so it was left blank rather than
  risk assigning the wrong number.
- **Four districts have surveillance data but no map boundary.** Hub, Surab, and South Waziristan
  Upper and Lower are districts that were formally created after the boundary dataset CHIP relies
  on (COD-AB, valid as of September 2022) was published, but the bulletins already report them
  separately. CHIP gives each a provisional identifier so their data is not lost or merged into
  their old parent district, and their data is available through the platform's search and table
  views — but because no official map boundary exists yet for them, they cannot currently be shown
  as their own shape on the map.
- **A multi-year reporting gap sits between the two main disease-data eras.** PITB-DSS (Punjab's
  system) ends in 2018; the national NIH-IDSR system begins in 2021. There is essentially no
  weekly disease data for 2018–2021 in the main record. Because CHIP's climate data also only
  begins at the very end of 2020, joint climate-and-disease analysis (§4–5) is only possible for
  the years from 2021 onward, not the full 2015–2026 span of the disease data alone.
- **PITB-DSS only ever covered Punjab.** It was never a national system, so any period where
  PITB-DSS is the only active source will show real disease data for Punjab and simply no data —
  not zero cases, no data — for every other province. This is a jurisdictional gap, not a
  reporting failure by other provinces.
- **Some of the 2015–2017 PITB-DSS numbers are running year-to-date totals, not single-week
  counts.** A small number of tables (bulletins for particular featured diseases) report a
  cumulative count "from week 1 to week N of the year" rather than that week's new cases alone. We
  found and flagged **4,962 such rows** rather than either dropping them or — worse — treating a
  running total as if it were a single week's spike; they carry an explicit flag saying so, and we
  deliberately did not try to back-calculate individual weekly counts from the cumulative totals,
  since doing so would mean inventing numbers the source data does not actually contain.
- **Roughly 12% of disease-record rows sit outside the platform's analytic scope entirely** —
  mostly outpatient categories like diabetes or cataracts that are non-communicable conditions,
  not climate-sensitive infectious diseases, and were deliberately not force-fitted into a disease
  vocabulary built for infectious disease.
- **The evidence-and-provenance layer described in §7.2 is an acknowledged, simplified
  stand-in for a more mature standard (SEPIO) that has not yet been adopted.** This does not affect
  the numbers reported in this document, but it means the platform's internal record of "how
  confident are we in this specific fact, and why" is not yet as rigorous as it could be.

---

## 9. Glossary

*Alphabetical. Each term in one plain sentence.*

- **AJK** — Azad Jammu & Kashmir, a Pakistani-administered region with its own health-bulletin
  series in this dataset.
- **CI (Confidence Interval)** — the range within which the true value of a statistical estimate
  is expected to fall, given how much the data could vary by chance.
- **COD-AB (Common Operational Datasets – Administrative Boundaries)** — internationally
  coordinated official map boundary and naming data for a country's provinces and districts.
- **DHIS (District Health Information System)** — a health-data reporting platform, one of CHIP's
  disease-record sources.
- **DLNM (Distributed Lag Non-Linear Model)** — a statistical method that estimates how the risk of
  an outcome changes across a whole range of time delays (lags) after an event, rather than
  testing one fixed delay at a time.
- **DOID (Disease Ontology Identifier)** — a stable, internationally maintained code identifying a
  specific disease, used so that different systems can agree they mean the same disease.
- **ENVO (Environment Ontology)** — an internationally maintained catalogue of standard terms for
  environmental concepts such as flood, drought, or standing water.
- **Epi-week (epidemiological week)** — a standardized, Monday-starting seven-day period used in
  disease surveillance worldwide so that a given week number means the same calendar dates
  everywhere.
- **ERA5** — the fifth-generation atmospheric reanalysis (a historical weather reconstruction)
  produced by the European Centre for Medium-Range Weather Forecasts, the source of CHIP's climate
  data.
- **ICD-10** — the World Health Organization's International Classification of Diseases, a
  separate medical coding system that DOID codes can be cross-referenced against.
- **IDSR (Integrated Disease Surveillance and Response)** — a World Health Organization strategy
  for organizing disease surveillance that Pakistan's national system (NIH-IDSR) is built on.
- **ILI (Influenza-Like Illness)** — a clinical syndrome (fever with cough or sore throat) that can
  have several possible viral causes and is not a single confirmed disease.
- **Knowledge graph** — a way of storing facts as a connected web (this place, at this time, had
  this rainfall; this place, at this time, had this many dengue cases) that can be queried across
  categories at once, rather than as separate, disconnected spreadsheets.
- **NIH-IDSR** — the National Institutes of Health's Integrated Disease Surveillance and Response
  system, Pakistan's main national disease-surveillance program from 2021 onward.
- **Ontology** — a formal, computer-readable definition of a set of concepts (like "disease" or
  "district") and how they relate to each other.
- **P-code (Place code)** — a unique, standardized identifier for a specific administrative area
  (like a district), used so that the same place is referred to consistently across datasets.
- **PITB-DSS** — the Punjab Information Technology Board's Disease Surveillance System, a
  Punjab-only disease bulletin series covering 2015–2018.
- **Rank-censoring** — the phenomenon, explained in §3, where a bulletin table only prints the
  top-ranked disease categories for a district-week, so an absent disease's true count is unknown
  but bounded, not necessarily zero.
- **RDF (Resource Description Framework)** — a standard technical format for representing facts as
  simple subject–relationship–object statements, the underlying format CHIP's knowledge graph is
  stored in.
- **Reanalysis** — a historical weather dataset built by combining real observations with
  physics-based models into a consistent, gridded record (see ERA5).
- **RR (Relative Risk)** — a ratio describing how many times more (or less) likely an outcome is
  under one condition compared with a baseline condition.
- **SARI (Severe Acute Respiratory Infection)** — a clinical syndrome of severe respiratory illness
  requiring hospitalization, not a single confirmed disease, and not to be confused with SARS.
- **SKOS (Simple Knowledge Organization System)** — a standard way of expressing that two labels
  are related, without claiming they mean exactly the same thing.
- **SOSA (Sensor, Observation, Sample, and Actuator)** — a standard vocabulary for recording "who
  measured what property, of what thing, at what time," used as the common structure for both
  CHIP's climate and disease records.
- **SPARQL** — the standard query language used to ask questions of an RDF knowledge graph.
- **Stegomyia indices** — the WHO's standard set of three numbers (House Index, Container Index,
  Breteau Index) used to summarize how infested an area is with the mosquitoes that carry dengue.
- **WHO (World Health Organization)** — the United Nations agency whose disease-surveillance and
  dengue-control guidelines underpin several of CHIP's standards choices.

---

## 10. References

*Grouped by topic. Every link below was verified against a real source document listed in this
project's grounding records.*

**Standards and specifications**
- W3C. *Semantic Sensor Network Ontology (SOSA/SSN).* Recommendation, 19 October 2017. <https://www.w3.org/TR/vocab-ssn/>
- W3C. *SKOS Simple Knowledge Organization System.* <https://www.w3.org/TR/skos-reference/>
- W3C. *PROV-O: The PROV Ontology.* <https://www.w3.org/TR/prov-o/>

**Disease surveillance standards**
- WHO/AFRO. *Technical Guidelines for Integrated Disease Surveillance and Response in the African Region*, 2nd edition, 2010. <https://www.afro.who.int/sites/default/files/2017-06/IDSR-Technical-Guidelines_Final_2010_0.pdf>
- WHO. *Integrated Disease Surveillance and Response Technical Guidelines*, 3rd edition, 2019. <https://www.who.int/publications/i/item/WHO-AF-WHE-CPI-01-2019>
- WOAH/IHR. *Pakistan IHR (International Health Regulations) report.* <https://rr-asia.woah.org/app/uploads/2020/05/ihr-pakistan-report.pdf>
- WHO. *Dengue: Guidelines for Diagnosis, Treatment, Prevention and Control*, 2009 (WHO/HTM/NTD/DEN/2009.1). <https://digitallibrary.un.org/record/675199/files/9789241547871_eng.pdf>

**Disease Ontology**
- Bello SM, Shimoyama M, Mitraka E, et al. "Disease Ontology: improving and unifying disease annotations across species." *Disease Models & Mechanisms* 2018;11(3). <https://pmc.ncbi.nlm.nih.gov/articles/PMC5897730/>
- Schriml LM, Munro JB, Schor M, et al. "The Human Disease Ontology 2022 update." *Nucleic Acids Research* 2022;50(D1). <https://pmc.ncbi.nlm.nih.gov/articles/PMC8728220/>
- Disease Ontology home. <https://www.disease-ontology.org/do/>

**Vector ecology and dengue transmission**
- "Distribution and larval breeding habitats of Aedes mosquito species," northwest Ethiopia. <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC5968207/>
- "Breeding Sites of Aedes aegypti: Potential Dengue Vectors in Dire Dawa." <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC4576013/>
- "Climate Change: A Major Factor in the Spread of Aedes aegypti and Its Associated Dengue Virus." *Insects* 2025;16(5). <https://pmc.ncbi.nlm.nih.gov/articles/PMC12112272/>
- "Stegomyia indices and pattern recognition of Aedes aegypti in selected agro-geoclimatic zones of Punjab, Pakistan." <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC10787296/>

**Rainfall/temperature and dengue lag**
- "Lag effect of climatic variables on dengue burden in India." <https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6518529/>
- "Forecast of Dengue Incidence Using Temperature and Rainfall." *PLOS Neglected Tropical Diseases*. <https://journals.plos.org/plosntds/article?id=10.1371%2Fjournal.pntd.0001908>
- "Estimation of reproduction number and non-stationary spectral analysis of dengue epidemic." <https://arxiv.org/pdf/1611.05741>
- "A spatial-temporal study for the spread of dengue depending on climate factors in Pakistan (2006–2017)." *BMC Public Health*. <https://bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8>
- "Distributed lag non-linear models" (Bangkok DLNM dengue study). *BMC Public Health* 2025. <https://link.springer.com/article/10.1186/s12889-025-25420-2>
- "Geostatistical modeling of dengue disease in Lahore, Pakistan." <https://link.springer.com/article/10.1007/s42452-019-0428-1>
- "Risk assessment of climatic factors on dengue prevalence in Lahore, Pakistan." <https://link.springer.com/article/10.1007/s00484-025-03035-x>

**Under-reporting and censoring in surveillance data**
- Gibbons CL, Mangen MJ, Plass D, et al. "Measuring underreporting and under-ascertainment in infectious disease datasets: a comparison of methods." *BMC Public Health* 2014;14:147. <https://link.springer.com/article/10.1186/1471-2458-14-147>
- Pagano M, Tu XM, De Gruttola V, MaWhinney S. "Regression analysis of censored and truncated data: estimating reporting-delay distributions and AIDS incidence from surveillance data." *Biometrics* 1994;50(4). <https://pubmed.ncbi.nlm.nih.gov/7787003/>
- "Modelling Under-Reported Data: Pitfalls of Naïve Approaches and a New Statistical Framework." <https://arxiv.org/html/2509.10668>
- "A marginal moment matching approach for fitting endemic-epidemic models to underreported disease surveillance counts." <https://arxiv.org/pdf/2003.05885>

**Prior knowledge-graph and ontology platforms considered**
- "The KnowWhereGraph Ontology." <https://arxiv.org/pdf/2410.13948>
- "A Review on Knowledge Graphs for Healthcare" (ROBOKOP). <https://arxiv.org/html/2306.04802v4>
- "Knowledge Graph Analysis of Human Health Research Related to Climate Change." <https://pmc.ncbi.nlm.nih.gov/articles/PMC7599824/>
- ECTO — Environmental Conditions, Treatments and Exposures Ontology. <https://link.springer.com/article/10.1186/s13326-023-00283-x>
- AHSO — Animal Health Surveillance Ontology. <https://www.sciencedirect.com/science/article/pii/S0167587718301703>
- SEPIO — Scientific Evidence and Provenance Information Ontology. <https://github.com/monarch-initiative/SEPIO-ontology> · OBO Foundry registration: <https://obofoundry.org/ontology/sepio.html>
- SSO/ESSO — Syndromic Surveillance Ontology. <http://surveillance.mcgill.ca/projects/sso/ontology.html> · Extended version: <https://ceur-ws.org/Vol-744/paper10.pdf>

**Data sources**
- Open-Meteo ERA5 archive API. <https://archive-api.open-meteo.com/v1/archive>
- Pakistan Bureau of Statistics, 7th Population and Housing Census (2023). <https://www.pbs.gov.pk/census-2017-district-wise>

**Internal project documents** *(not public sources — cited here for anyone continuing this work)*
- `docs/GROUNDING-AUDIT.md` — the full assessment of what is and is not grounded in published literature
- `docs/DERIVATIONS.md` — what was adopted, adapted, or invented, and why
- `docs/RELATED-WORK.md` and `docs/GROUNDING-IMPLEMENTATION.md` — the prior-art survey and citation implementation
- `docs/FINDING-rank-censoring.md` — the full rank-censoring discovery and analysis
- `docs/FINDING-column-leakage-and-vintage.md` — the transposed-table and district-boundary-vintage findings
- `docs/HANDOFF.md` — the current verified state of the whole platform
- `docs/POPULATION-SOURCES.md` — the district population sourcing notes behind §8
- `pipeline/analysis/DLNM-REPORT.md` — the full statistical report behind §5
- `pipeline/gold/ZERO-CASE-CUMULATIVE-REPORT.md` — the zero-case and cumulative-total fix behind §8

