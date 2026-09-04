# CHIP — Orchestrator findings (2026-08-17)

Evidence-based observations from reading the architecture docs and probing the actual
data in `Data_sources_1/`. These are things the architecture docs assume, assert, or
leave open — and which the data now answers.

---

## F-A. The parsing problem (ADR-012) is already solved for this corpus

`Data_sources_1/*/MD/*.md` contain **HTML `<table>` markup**, not flat text. That is the
signature of an agentic/layout-aware parse (ADR-012's LlamaParse path), already executed.

- NIH: 348 files · PITB-DSS: 338 · WHO: 188 · DHIS: 222 · AJK: 6 · KPK: 2 · Punjab: 4
- Both `MD/` and `TXT/` renditions exist per source.

**Consequence:** F3 in `CRITIQUE-AND-OPEN-ISSUES.md` ("no OCR path — is this a 2-day or a
2-month job?") is **closed by the artifact, not by argument.** The backfill's blocking
unknown no longer blocks. What remains is *table-to-panel extraction* from this markup —
a well-shaped, deterministic problem, not a document-AI problem.

## F-B. The canonical grain IS satisfiable — district data is abundant

> **Correction (2026-08-17).** An earlier version of this section claimed district-level
> disease data barely existed and that the canonical grain was unreachable. **That was
> wrong.** It rested on two errors: probing only Table 1 of a single NIH bulletin, and
> misreading the layer-1 catalog sentence *"Sindh, Balochistan, KP have no district-level
> data **outside** of NIH IDSR"* — which says NIH IDSR **is** their district source, not
> that they lack one. The corrected census is below. The erroneous version is preserved
> in git history rather than silently replaced.

NIH's Table 1 is indeed province-grain (`Diseases | AJK | Balochistan | GB | ICT | KP |
Punjab | Sindh | Total`, with `NR` cells). But **Tables 2–4 of the same bulletins are
district-wise**, captioned e.g.:

> **Table 2: District-wise distribution of most frequently reported suspected cases
> during Week 09, Sindh.**

### Census of district-grain disease tables across the whole corpus

| Source | Files w/ district tables | Tables | Data rows | Distinct district strings |
|---|---:|---:|---:|---:|
| NIH IDSR | 154 | 446 | 14,820 | 226 |
| DHIS (Punjab) | 51 | 686 | 19,124 | 266 |
| PITB-DSS (Punjab) | 168 | 174 | 6,207 | 57 |
| WHO DEWS | 94 | 106 | 743 | 334 |
| KPK 2017 | 1 | 32 | 819 | 169 |
| Punjab Health Week | 2 | 50 | 1,839 | 90 |
| AJK IDSR | 6 | (transposed — see below) | — | 10 |
| **Total** | | **~1,494** | **~43,500** | |

NIH district coverage by year: 2022 (6 files), 2023 (32), 2024 (52), 2025 (52), 2026 (12).
Provinces carrying district tables in NIH: **Sindh, KP, Balochistan** (~81 tables each).
Punjab is `NR` in NIH — but is covered in depth by DHIS and PITB-DSS.
Cell-level `NR` rate across NIH district tables is only **2.4%** (3,586 / 148,050).

**Corrected conclusion: ~43,500 district-week-disease observations already exist in the
parsed corpus.** The canonical grain of ADR-005 is reachable, and a genuine ~160-district
choropleth is supportable. The remaining thin spots are **GB and ICT**, not the major
provinces.

### ⚠ Extraction consequence: district tables appear in TWO orientations

- **Districts as rows** — NIH Tables 2–4, DHIS, PITB-DSS, KPK.
  `Districts | Malaria | AD (Non-Cholera) | ILI | TB | …`
- **Districts as columns (transposed)** — AJK, and NIH's province-level Table 1.
  `Disease Name | Muzaffarabad | Jhelum Valley | Neelum | Poonch | Bagh | … | AJ&K`

A table extractor that assumes one orientation silently drops the other. This is the
single most important detail for whoever builds the panel extractor, and it is not
mentioned anywhere in the architecture docs.

### Still true, and still needs a decision

Coverage is **ragged**: different provinces expose different disease columns in different
years, `NR` is a distinct state from zero, and a total row (`Total`) is interleaved with
district rows. The panel therefore needs an explicit `admin_level` and a
reported-vs-missing-vs-zero tri-state per cell — but this is ordinary data-quality work,
not the structural blocker the earlier version of this section claimed.

## F-C. Vintage record exists, but is shallow (≈3 weeks)

`CRITIQUE §6 Q2` asks whether bulletins print prior weeks' numbers (which would make the
archive a complete vintage history). **They do — but only three columns:** the VPD tables
carry `Disease | W7 | W8 | W9`.

So `ingestion_revision` (ADR-015 Part B) can observe a **~3-week revision window**, not an
open-ended one. That is enough to *measure* revision behaviour, which is what ADR-015
actually asks for. It is not enough to reconstruct arbitrary historical vintages.

## F-D. ⚠ IDSR reports *suspected syndromic categories*, not diseases

Verbatim from the bulletin: **"All reported cases in this report are suspected cases."**

The reporting vocabulary mixes three different kinds of thing:

| Kind | Examples | Ontology consequence |
|---|---|---|
| Disease | Malaria, Dengue, Measles, Diphtheria | maps to DOID |
| **Syndrome** | ILI, SARI, AD (Non-Cholera), AWD | **does not map to DOID** |
| **Surveillance construct** | AFP (polio surveillance), Dog Bite (rabies proxy) | maps to neither |

Observed frequency across the NIH corpus (case-insensitive term counts):

```
cholera 8452 · ILI 6292 · malaria 4714 · typhoid 4071 · SARI 3542 · measles 2569
dog bite 2530 · AWD 2140 · dengue 1850 · mumps 1363 · AFP 1281 · meningitis 1000
pertussis 941 · diphtheria 799 · brucellosis 741 · CCHF 530 · chikungunya 526
polio 474 · COVID 445 · influenza 409 · rabies 354 · mpox 277 · hepatitis A/B/C/E
leishmaniasis 170 · pneumonia 133 · tetanus 106 · anthrax 86 · TB 84 · Nipah 32 · Zika 21
```

**Design consequence (this is the important one):** binding `Disease.icd10` directly to
these labels would encode a scientific error — asserting confirmed cholera where the
source says *suspected acute watery diarrhoea*. The KG needs a
**`SurveillanceCategory`** node distinct from `Disease`, related by an evidence-bearing
`suggests` link carrying the case definition and confirmation status.

This is not pedantry: it is exactly the architecture's own epistemic-status discipline
(D4 in subsystem 04) applied one layer earlier than the docs apply it.

## F-E. PITB-DSS is entomological surveillance — it grounds the mechanism

PITB-DSS bulletins carry, at **district** grain:

```
Total Containers | Checked | Positive | Number of Spots | Number of Houses
No. of Cases | Health Facility Type | Age | Gender | Hospital
```

That is **larval/container vector surveillance**, plus 2014–2018 year-over-year case
columns.

Subsystem 04 §0.2 worries that the mechanistic chain
`HeavyRainfall → StandingWater → AedesBreeding → Dengue` has intermediate nodes that
"are not in any data source" and must be hand-curated as uncited priors.

**For Punjab dengue, `StandingWater` and `AedesBreeding` are measured.** Container
positivity is an observation of the middle of the chain. This converts the flagship
explainability path from a curated hypothesis into a partially *observed* chain — which
is a materially stronger result than the design anticipated, and it is the strongest
available evidence for the §0.1 Cypher-vs-SQL gate.

## F-F. Doc/user conflict: UI kit

Subsystem 06 §3.1 decides **Ant Design 5** (citing first-class RTL for Urdu).
The user requires **IBM Carbon Design System**. User's call governs, but it carries
real consequences that must be designed around rather than discovered late:

| Concern | AntD 5 (doc) | Carbon (required) |
|---|---|---|
| RTL / Urdu | `ConfigProvider direction="rtl"` | weaker; needs manual logical-property discipline |
| Charts | ECharts (doc's pick) | `@carbon/charts` is the idiomatic pairing |
| Data-dense tables | strong | strong |

Needs a superseding ADR rather than a silent deviation (06 explicitly asks for this).

## F-H. Existing prototype code: what exists, which copy wins, and where it stops

The initial layer of CHIP is already built, scattered across Desktop in several snapshots.
`CHIP_full` itself contained **data but zero code** before this consolidation.

### The recurring pipeline, and which copy is authoritative

| File | Copies found | Authoritative copy | Why |
|---|---|---|---|
| `ingest.py` | 4 | **`CHIP_Clean/`** (2026-07-09, 5,726 B) | Only version with dynamic source discovery; other 3 are an identical older build (`cb55fb02`) |
| `parse_silver.py` | 4 | **`DashBoard/CHIP_DB/`** (2026-07-23, 19,235 B) | Newest by two weeks. `CHIP_Clean`'s is 07-09; `CHIP (2)`/`CHIP (3)` share an older build |
| `filter_nih.py` | 1 | `DashBoard/CHIP_DB/` | Exists nowhere else |
| `LlamaParsing.py` | 12 | **`243102de`** variant (9,022 B) | Largest and most widely deployed — 7 identical copies across DHIS/KPK/AJK/Punjab/PITB. Two older variants (`e4a23a60` 7,822 B, `472f57ea` 8,020 B) kept for reference |

Note the trap: `CHIP_Clean` is the newest folder overall, but its `parse_silver.py` is **not**
the newest file. Picking one folder wholesale would have silently regressed the extractor by
two weeks of work.

### What the existing pipeline does well

`parse_silver.py` is genuinely good engineering, and two of its behaviours are non-obvious
and worth preserving deliberately:

- **Cross-page table stitching.** It detects when a table continues after a page break by
  checking that the gap text is pure noise (`is_line_noise`: page numbers, logos, `---`)
  *and* that column counts and headers match, then merges the rows. PDF-derived bulletins
  split tables constantly; without this, every long district table would fragment.
- **Monthly unpivot to 1NF.** Tables with ≥3 month-named columns are automatically
  unpivoted into `(dimensions…, month_name, month_index, value)`.
- Content-hash dedup with an immutable bronze layer (`ingest.py` chmods copies to `0444`
  and logs SHA-256 to a SQLite audit table) — this maps cleanly onto ADR-005's provenance
  requirement and the bronze-is-the-system-of-record principle.

### ⚠ Where it stops — the gap to the architecture

The pipeline is a competent **bronze → raw-tables extractor**. It is *not* the canonical
model ADR-005 specifies, and the distance between them is the real work remaining:

1. **No canonical grain.** It emits one Postgres table per distinct header signature —
   **2,333 tables** in the existing dump (`tbl_dhis_*` 1,215, `tbl_nih_*` 816,
   `tbl_who_*` 301). There is no `district × epi-week` panel anywhere.
2. **No spatial normalization.** District strings go in verbatim. No COD-AB P-code
   mapping, no alias resolution — against 226 distinct district spellings in NIH alone.
3. **No epi-week library.** Week numbers are regex-scraped from filenames
   (`extract_temporal_metadata`), with no WHO/ISO convention handling (ADR-008).
4. **`NR` is destroyed.** `clean_cell` collapses `NR`, `N/A`, `-` and `""` all to SQL NULL.
   **"Not reported" and "no data" become indistinguishable** — and per F-B, `NR` is a
   meaningful 2.4% of NIH district cells. This is the most consequential defect: it is
   silent, it is lossy, and re-running the extractor is the only way to recover.
5. **No transposed-table handling** — see F-B; districts-as-columns tables (AJK, NIH
   Table 1) are parsed as if districts were data values.
6. Everything is `TEXT`; no typing, no units, no validation.
7. Only three sources are wired (`["dhis","nih","who"]`) — PITB, AJK, KPK and Punjab
   Health Week are unreferenced despite their data being present.

### The frontend

`DashBoard/` is the only working end-to-end prototype (`server.py` + vanilla-JS
`js/{map,app,charts,dataManager}.js` + GeoJSON + SQLite/Postgres). It is **not** React and
**not** Carbon, so it cannot be evolved into the required dashboard — but it is a valuable
reference for the map/data-join approach, and it is the sole source of Pakistan GeoJSON on
the machine.

## F-G. Spatial key: COD-AB stays canonical; GADM is geometry/alias

ADR-006 already adjudicates this and rejects GADM as the primary key (GADM ids are not
stable across versions; stakeholders report in OCHA P-codes). The user's GADM link is
still useful — as **geometry + alternate-name harvesting**, which is precisely the role
ADR-006 §2 assigns it. No conflict; no relitigation needed.
