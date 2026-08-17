# Findings: bidirectional column leakage, control-character damage, and gazetteer vintage drift

**Date:** 2026-08-18 · **Status:** all measured · Discovered while closing the category-mapping gap.

---

## 1. Control characters are leaking out of PDF extraction (fixed)

**56 distinct category labels / 9,467 panel rows carry a literal `U+0002` (STX) control byte**,
e.g. `'OPD\x02 Susp pertussis'`, `'OPD\x02 Epilepsy'`.

This is nastier than ordinary whitespace noise because it is **invisible in every report and
terminal**, `\s` does not match it, and Unicode NFKC does not remove it. Any such label silently
failed every regex and every join, then landed in the "unmapped" bucket looking exactly like
genuine unknown vocabulary. It cost ~9,500 rows and was indistinguishable from a real data gap
until the bytes were inspected directly.

**Fixed** in `ontology/normalize_category.py`: Unicode categories `Cc` (control) and `Cf` (format)
are replaced with a space **before** NFKC and every other rule, with a regression test.

District strings were checked and are **clean** — the damage is confined to category headers.

**Generalizable lesson:** when a label "should" match but doesn't, print `repr()` and the
codepoints before concluding the data is genuinely missing.

## 2. Column leakage is BIDIRECTIONAL — and it is the same bug in both directions

Two symptoms that look unrelated are one defect:

| Direction | Symptom | Scale |
|---|---|---|
| district → category column | District names appear as disease categories: `Chitral Lower`, `D.I. Khan`, `Dir Upper`, `Buner`, `Abbottabad`, `Kohistan Upper`, `Kolai Palas`, … | ~2,000 rows, ~20 labels |
| category → district column | Disease names appear as districts: `AWD (S. Cholera)` (312 rows), `Dog Bite` (312), `Typhoid`, `SARI` | part of 7,976 unmatched district rows |

Both are the signature of a **transposed table parsed in the wrong orientation** — the extractor
read a districts-as-columns table as districts-as-rows, or vice versa, so the two axes swapped.

This is the exact failure mode flagged as the #1 correctness trap when the extractor was
commissioned. It was handled for the *bulk* of tables (51,015 rows were correctly detected as
transposed), but a residual set still slips through.

**Handled downstream for now:** such labels are classified `OutOfScope` with
`canonical_category = "DISTRICT NAME (extraction artifact)"` so they cannot contaminate analysis.
**But the real fix belongs upstream** in `pipeline/gold/extract_gold_panel.py` — the orientation
detector needs a cross-check that rejects a parse when the "category" axis matches the district
gazetteer (or the "district" axis matches the category vocabulary). That check is cheap and would
catch both directions at once.

## 3. The gazetteer misses recently-created districts (vintage drift)

Four of the largest unmatched district strings are **real districts that genuinely exist** but are
absent from the 160-district gazetteer:

| String | Rows | What it is |
|---|---:|---|
| `Hub` | 1,321 | Balochistan — split from Lasbela |
| `Surab` | 1,261 | Balochistan — split from Khuzdar |
| `SWA` | 708 | South Waziristan **Agency** (Upper), KP — post-FATA-merger split |
| `SWU` | 483 | South Waziristan Upper, KP — same |

The gazetteer's vintage is `COD-AB v01 (valid_on 2022-09-09)`. Pakistan kept creating districts
after that date, and the bulletins report the newer ones. **~3,773 rows are lost to vintage drift
alone** — not to bad matching.

This is precisely the risk ADR-015 (boundary versioning) exists to manage, now observed in the
data rather than anticipated. Two actions:
1. Add these districts to the gazetteer with their own `boundary_vintage`, and record the
   parent→child lineage (Lasbela→Hub, Khuzdar→Surab) so pre-split and post-split series can be
   reconciled rather than silently double-counted or dropped.
2. `SWA`/`SWU` are **abbreviations**, so they also need crosswalk alias entries.

⚠ Do **not** simply fuzzy-match these into the nearest existing district — merging Hub into Lasbela
would double-count a region that the source is deliberately reporting separately.

---

---

# RESOLVED (2026-08-18)

## §2 fixed at source — axis cross-check in the extractor

`pipeline/gold/extract_gold_panel.py` now runs `verify_orientation()` after
`classify_first_header()`. It compares the **non-key column headers** against the district
gazetteer and the disease vocabulary, and flips the orientation when the columns
overwhelmingly look like the *other* axis. Every event is written to
`pipeline/gold/axis_corrections_log.csv`.

**Result: 21 orientation corrections (13 transposed→district_rows, 8 district_rows→transposed),
zero tables rejected, and the panel GREW 245,961 → 247,547 rows.** Leakage measured before and
after:

| Leak direction | Before | After |
|---|---:|---:|
| district names in the category column | 3,089 rows / 59 labels | **0** |
| disease names in the district column | 3,132 rows / 15 labels | **0** |

### ⚠ A trap worth recording: the first version of this check destroyed 148,000 rows

The initial implementation seeded its district vocabulary from `district_crosswalk.csv`'s
`raw_string` column — **which contains the very leaked disease names the check exists to
detect** (`AWD (S. Cholera)`, `Dog Bite`, `Typhoid`, `SARI`). Every ordinary disease column
header therefore matched a "district name", 446 tables were judged ambiguous and rejected, and
the panel collapsed to 97,706 rows.

Two lessons, both now encoded in the code comments:
1. **Never seed a validator's reference vocabulary from data that the validator is meant to
   clean.** Only crosswalk rows with a resolved `matched_pcode` are used now.
2. **Prefer warn over reject in a recall-oriented extractor.** The ambiguity branch now keeps
   the table and logs a note; dropping whole tables on a heuristic cost far more than the
   leakage it prevented.

## §3 fixed — four post-vintage districts added

`geo/add_missing_districts.py` adds the districts that postdate the COD-AB v01 cut:

| Provisional P-code | District | Parent | Rows recovered |
|---|---|---|---:|
| `PK217A` | Hub | Lasbela (PK217) | 1,331 |
| `PK213A` | Surab | Khuzdar (PK213) | 1,271 |
| `PK530A` | South Waziristan Upper | South Waziristan (PK530) | 483 |
| `PK530B` | South Waziristan Lower | South Waziristan (PK530) | 673 |

**`SWA` was NOT made a new district.** Panel evidence: `NWA` (2023-24) is already an alias of
North Waziristan, which appears spelled out from 2024 — the same abbreviation-then-expansion
pattern that `SWA` (2023-24) → `SWU`/`South Waziristan (Upper)` (2025-26) follows. `SWA` and
`SWU` never co-occur in any of 119 files. So **SWA = South Waziristan *Agency*, the pre-split
whole = PK530**, an alias. It is flagged `needs_review` since the inference is by symmetry.

**P-code policy:** these are `parent + letter` (`PK217A`), never the next free number. A minted
`PK236` would silently collide the day OCHA assigns that code to a different district. The
suffix form cannot collide and encodes the lineage in the key. `source_of_truth` and
`boundary_vintage` both say "CHIP provisional / NOT an official COD-AB P-code".

**Centroids are inherited from the parent and flagged `approximate (inherited from parent)`** —
good enough to attach a climate series to, explicitly not the district's true centre.

⚠ **These four have no geometry** (`pakistan_districts_web.geojson` still has 160 features), so
they appear in the API and the table view but **not on the choropleth**. The dashboard's existing
unmatched-district notice surfaces this. Real boundaries are needed to render them.

---

## Impact of the fixes made in this pass

| Metric | Before | After |
|---|---:|---:|
| Category map surface forms | 185 | **596** |
| Row coverage (exact match) | 65.42% | — |
| Row coverage (after normalization only) | 71.12% | — |
| **Row coverage (normalization + curation)** | — | **99.24%** |
| …of which in analytic scope (excludes NCD/OutOfScope) | — | 87.93% |
| KG category-join failures | 61,647 rows / 390 labels | **1,684 rows / 54 labels** |
| KG `chip:DiseaseObs` | 137,791 | **151,953** |
| KG total triples | 5,890,190 | 5,991,265 |
| Backend unmapped-category rows | 58,049 | **1,883** |
| Backend fact cells | 108,545 | **149,614** |
| Backend categories served | 39 | **208** |

District-join failures are **unchanged** (8,032 → 8,052) because they are a different problem —
§2 and §3 above, not category mapping.
