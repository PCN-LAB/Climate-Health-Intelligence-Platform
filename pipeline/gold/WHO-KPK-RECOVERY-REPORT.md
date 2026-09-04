# WHO DEWS / KPK 2017 Recovery Report

Generated: 2026-09-04T15:35:05
Extractor: `pipeline/gold/extract_who_kpk.py` (additive; does NOT modify `extract_gold_panel.py` or its outputs)

Full archetype-by-archetype diagnosis with header/row-count tables: `pipeline/gold/WHO-KPK-ARCHETYPES.md` (produced by `_who_kpk_diagnose.py`, run before any extraction logic was written, per instructions). Note: the live per-archetype table counts below differ slightly from that preliminary diagnosis (e.g. fewer `Z_other_unclassified`, more `C_province_rows_metrics`) because this extractor adds `clean_headers()` (longest-common-prefix boilerplate stripping) before classifying -- some tables the diagnosis script saw as unclassifiable garbage (headers glued with a repeated title-row prefix, e.g. "Number of CCHF cases ... 2012 and 2013. Province") turned out to be genuine C/B-archetype tables once the header text was cleaned. This is a strict improvement, not a discrepancy to reconcile.

## 1. What was recovered

- Output rows: **11832** (long-format, one row per district/province x epiweek-or-annual x category observation)
- Parquet written: **True**

| Source | Rows |
|---|---:|
| WHO | 11442 |
| KPK | 390 |

### WHO archetype -> table counts

| Archetype | Tables seen | Recovered? |
|---|---:|---|
| E_week_year_trend_national | 1062 | no -- out of scope, see script docstring |
| F_disease_national_cumulative | 227 | no -- out of scope, see script docstring |
| C_province_rows_metrics | 210 | YES |
| A_outbreak_linelist | 105 | YES |
| G_demographic_no_geo | 92 | no -- out of scope, see script docstring |
| D_transposed_province | 72 | YES |
| Z_other_unclassified | 61 | no -- out of scope, see script docstring |
| B_district_annual_matrix | 5 | YES |
| H_district_rows_direct | 2 | YES |

WHO files scanned: **94**; tables seen: **1836**

### KPK table counts

| Category | Tables |
|---|---:|
| excluded_non_disease | 33 |
| recovered | 7 |

KPK files scanned: **1**; tables seen: **154**. Of the **7** recovered tables: 4 are the primary district x (denominator, numerator, rate) tables (Malaria Slide Positivity, Malaria P. Falciparum Rate, Hepatitis B, Hepatitis C -- 3 category rows per district each); the remaining are companion district-ranking tables ("District | %age") presenting the SAME underlying positivity rate as a sorted chart-legend list immediately after the primary table -- included for completeness since they are genuine district x value tables in the source document, disambiguated to the correct disease via their short bold caption label (e.g. "Hepatitis C +ve") rather than the shared section heading, which is reused verbatim for both Hep B and Hep C. All other district-keyed KPK tables (ANC, deliveries, immunization, family planning, mortality rate, low birth weight, stillbirths, district rankings, reporting compliance) were reviewed and deliberately excluded as RMNCH/immunization/KPI/administrative, consistent with the main extractor's existing NON_DISEASE_HEADER_KEYWORDS convention and the task brief's explicit scope boundary.

## 2. value_status breakdown (tri-state NR preservation)

| value_status | count |
|---|---:|
| reported | 7062 |
| zero | 2642 |
| not_reported | 2121 |
| unparsed | 7 |

## 3. Duplicate-key handling

Key: (source, source_file, table_no, district_raw, category_raw). **3294** keys had >1 raw row before collapsing (15310 raw rows -> 11832 after). This is expected and legitimate for archetype A (outbreak line-list): a single weekly bulletin can report more than one outbreak alert for the same district+disease (different dates/areas within the same district), so duplicate keys are **summed** (not dropped) to a per-district-per-week total, exactly analogous to how the main extractor's district_rows path already sums nothing (each place appears once per matrix table) but line-list data structurally requires this aggregation step to reach the same district x epiweek x category grain.

Post-collapse duplicate-key check: **0** (must be 0).

## 4. Caption-vs-filename week conflicts

Total logged: **15** (`caption_vs_filename_conflicts_who_kpk.csv`). Nearly all of these are the EXPECTED, non-error case described above: WHO's 'Continuous Outbreaks (Wk-N)' tables intentionally report on a week earlier than the bulletin's own headline week, as follow-up on an ongoing investigation. The field is retained for audit, not treated as a data error.

## 5. District strings needing crosswalk entries

Distinct district_raw strings observed across WHO+KPK: **111**
- Already present in `geo/district_crosswalk.csv` (476 rows): **111**
- New, need crosswalk entries: **0**

See `district_strings_observed_who_kpk.csv` for the full list with frequencies and province context.

## 6. How to combine with the main panel

`gold_disease_panel_who_kpk.csv`/`.parquet` uses the EXACT SAME first-16 column schema as `gold_disease_panel.csv`/`.parquet`, with one additional trailing column `grain_note` (provenance: event-based vs. annual-cumulative vs. weekly-snapshot, and whether a value is aggregated from a finer grain). A simple concat is safe:

```python
import pandas as pd
main = pd.read_parquet('pipeline/gold/gold_disease_panel.parquet')
who_kpk = pd.read_parquet('pipeline/gold/gold_disease_panel_who_kpk.parquet')
main['grain_note'] = None  # main panel has no equivalent column
combined = pd.concat([main, who_kpk], ignore_index=True)
```

The main panel's 245,961 rows are untouched -- `extract_gold_panel.py` was not modified and was not re-run by this work.

## 7. Manual spot-checks

Verified during development against raw markup, one per major archetype (all values below confirmed exactly against the output CSV, not merely against intent):

1. **Archetype A (outbreak line-list)**, WHO `02-1601-2013.md`, table immediately following caption "Current week's (2/2013) Outbreaks:". Raw row: `Date=11-Jan | Disease=Leishmaniasis | Province=Balochistan | District=Killa Saifullah | Area=Muslim Bagh town area, Tehsil Muslim Bagh | <5M=1 | >5M=6 | <5F=1 | >5F=2`. Verified emitted rows: district_raw="Killa Saifullah", province="Balochistan", epi_year=2013, epi_week=02 (from caption '2/2013', matching the filename's own week 02), category_raw="Leishmaniasis | <5M" value=1 value_status=reported, and 3 more rows for >5M=6, <5F=1, >5F=2, all reported.
2. **Archetype D (transposed province)**, WHO `01-0801-2014.md`, table headed "Malaria tests \Province" under caption "...Malaria slide positivity and Falciparum ratio in week 52, 2013...". Raw row: `P. Falciparum | Sindh=17 | Punjab=1 | Balochistan=44 | KPK=5 | FATA=6 | AJK=0 | GB=0 | ICT=0`. Verified emitted rows: admin_level="province", district_raw="Sindh", category_raw="Malaria | P. Falciparum", value=17, value_status=reported; district_raw="AJK" for the same category, value=0, value_status=**zero** (correctly distinguished from not_reported).
3. **KPK district disease table**, `Annual Report 2017 Updated.md`, table under heading "MALARIA CASES / SLIDE POSITIVITY RATE" / "Malaria Parasite". Raw row: `S#=1 | DISTRICT=Nowshera | Slides examined=17485 | Slides MP +ve=3022 | %age=17`. Verified emitted rows: district_raw="Nowshera", province="Khyber Pakhtunkhwa", epi_year=2017, epi_week=None, category_raw="Malaria | Slides examined" value=17485; category_raw="Malaria | Slides MP +ve" value=3022; category_raw="Malaria | %age" value=17 -- all value_status=reported.
4. **Archetype B (district annual matrix)**, WHO `26-0307-2013.md`, table under caption "Number of CCHF cases reported in year 2012 and 2013 up till June.". Raw row: `Province=Balochistan | District=Quetta | 2012 Suspected=38 | 2012 Lab confirmed=23 | 2012 Deaths=7 | 2013 Suspected=26 | 2013 Lab confirmed=8 | 2013 Deaths=5`. Verified emitted rows: district_raw="Quetta", province="Balochistan", epi_week=None (annual/cumulative grain), category_raw="CCHF | 2012 Suspected" value=38, epi_year=2012; category_raw="CCHF | 2012 Lab confirmed" value=23; category_raw="CCHF | 2012 Deaths" value=7; and the matching 2013 triple (26/8/5) with epi_year=2013 -- all value_status=reported, all 6 values matching the raw table exactly.
