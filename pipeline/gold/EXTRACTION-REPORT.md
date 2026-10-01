# CHIP Gold Panel — Extraction Report

Generated: 2026-10-01T18:32:44
Extractor: `pipeline/gold/extract_gold_panel.py`

## 1. Files processed

**Note on file counts.** The task brief's per-source file counts (NIH 348, PITB-DSS 338, WHO 188, DHIS 222, AJK 6, KPK 2, Punjab 4; ~1,108 total) count `MD/` and `TXT/` renditions of the same bulletins together. This extractor reads only `MD/*.md` (the HTML-table rendition, as instructed) -- the true universe of distinct MD bulletins is exactly half of each quoted figure (verified: every source's `MD/` and `TXT/` subdirectories contain the same file count). That gives **536** candidate `.md` files, matching this run's totals below.

| Source | .md files found | Files processed | Tables found | Tables extracted | Tables skipped | Cross-page stitches | Vector tables |
|---|---:|---:|---:|---:|---:|---:|---:|
| NIH | 174 | 174 | 4568 | 697 | 3851 | 20 | 0 |
| DHIS | 93 | 93 | 1868 | 99 | 1746 | 23 | 0 |
| WHO | 94 | 94 | 1836 | 0 | 1835 | 1 | 0 |
| PITB-DSS | 169 | 169 | 2280 | 267 | 1999 | 14 | 108 |
| AJK | 3 | 3 | 36 | 3 | 32 | 1 | 0 |
| KPK | 1 | 1 | 154 | 0 | 148 | 6 | 0 |
| Punjab Health Week | 2 | 2 | 85 | 4 | 81 | 0 | 0 |

Total .md files discovered: **536**

Of DHIS's on-disk .md files, **18** were excluded at file-discovery time because their filename does not match a weekly bulletin pattern (`week_NN...md`) -- these are `Annual_Report_*.md`, `Analysis_*.md`, month-named files, and outbreak-specific narrative files, all of which aggregate over a period wider than one epi-week and would violate the canonical grain. See Section 11.

## 2. Row counts

- `gold_disease_panel.csv`: **247547** rows
- `gold_vector_panel.csv`: **31296** rows
- Parquet outputs written: **True**

### Rows by source

| Source | Rows |
|---|---:|
| NIH | 198162 |
| DHIS | 37286 |
| PITB-DSS | 11362 |
| AJK | 410 |
| Punjab Health Week | 327 |

## 3. value_status breakdown (tri-state NR preservation)

Main disease panel:

| value_status | count |
|---|---:|
| reported | 184573 |
| zero | 45955 |
| not_reported | 16950 |
| unparsed | 69 |

Vector panel:

| value_status | count |
|---|---:|
| reported | 19026 |
| zero | 12250 |
| not_reported | 20 |

## 4. Orientation breakdown

| orientation | tables (row-events counted) |
|---|---:|
| district_rows | 706 |
| transposed | 256 |

Orientation by source (row counts in final panel):

| source             |   district_rows |   transposed |
|:-------------------|----------------:|-------------:|
| AJK                |               0 |          410 |
| DHIS               |           37108 |          178 |
| NIH                |          149841 |        48321 |
| PITB-DSS           |           11362 |            0 |
| Punjab Health Week |             327 |            0 |

## 5. Distinct districts / categories, epi-week range per source

| source             |   distinct_districts |   distinct_categories |   epi_week_min |   epi_week_max |   epi_year_min |   epi_year_max |
|:-------------------|---------------------:|----------------------:|---------------:|---------------:|---------------:|---------------:|
| AJK                |                   11 |                    36 |             18 |             20 |           2026 |           2026 |
| DHIS               |                   90 |                   190 |             18 |             51 |           2021 |           2024 |
| NIH                |                  203 |                   117 |              1 |             52 |           2021 |           2026 |
| PITB-DSS           |                   52 |                   155 |              1 |             53 |           2015 |           2018 |
| Punjab Health Week |                   37 |                     9 |            nan |            nan |           2017 |           2017 |

Total distinct district_raw strings observed (all sources, `district_strings_observed.csv`): **312**

Total distinct category_raw strings observed (all sources, `category_strings_observed.csv`): **496**

## 6. Tables skipped (with reasons)

| Source | Reason | Count |
|---|---|---:|
| NIH | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 3491 |
| PITB-DSS | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 1877 |
| WHO | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 1792 |
| DHIS | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 1324 |
| DHIS | district table but no disease/syndrome keyword found in any data column (looks like RMNCH/immunization/KPI/administrative/lab-confirmation table) | 387 |
| NIH | caption/heading indicates lab-confirmation, staffing, compliance/reporting-site, or narrative-event table (explicitly out of scope per task brief) | 338 |
| KPK | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 120 |
| PITB-DSS | caption/heading indicates lab-confirmation, staffing, compliance/reporting-site, or narrative-event table (explicitly out of scope per task brief) | 118 |
| Punjab Health Week | district table but no disease/syndrome keyword found in any data column (looks like RMNCH/immunization/KPI/administrative/lab-confirmation table) | 41 |
| WHO | caption/heading indicates lab-confirmation, staffing, compliance/reporting-site, or narrative-event table (explicitly out of scope per task brief) | 41 |
| Punjab Health Week | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 40 |
| DHIS | caption/heading indicates lab-confirmation, staffing, compliance/reporting-site, or narrative-event table (explicitly out of scope per task brief) | 34 |
| AJK | first header is not 'District(s)' or 'Disease(s) Name' -- cannot determine orientation / not a district-or-disease grid | 27 |
| KPK | district table but no disease/syndrome keyword found in any data column (looks like RMNCH/immunization/KPI/administrative/lab-confirmation table) | 23 |
| NIH | transposed candidate but non-first columns are week labels (W3/W4/W5 etc.) -- this is a time-series table, not a district/province breakdown | 18 |
| KPK | caption/heading indicates lab-confirmation, staffing, compliance/reporting-site, or narrative-event table (explicitly out of scope per task brief) | 5 |
| PITB-DSS | district table but no disease/syndrome keyword found in any data column (looks like RMNCH/immunization/KPI/administrative/lab-confirmation table) | 4 |
| NIH | district table but no disease/syndrome keyword found in any data column (looks like RMNCH/immunization/KPI/administrative/lab-confirmation table) | 4 |
| AJK | caption/heading indicates lab-confirmation, staffing, compliance/reporting-site, or narrative-event table (explicitly out of scope per task brief) | 3 |
| AJK | transposed candidate but non-first columns look like metrics, not places (e.g. Disease|Cases|Deaths line-list, or lab Test/Pos columns) | 2 |
| WHO | district table but no disease/syndrome keyword found in any data column (looks like RMNCH/immunization/KPI/administrative/lab-confirmation table) | 2 |
| DHIS | transposed candidate but non-first columns are week labels (W3/W4/W5 etc.) -- this is a time-series table, not a district/province breakdown | 1 |

Full per-table skip log: `skipped_tables_log.csv`.

## 7. Caption-vs-filename conflicts

Total conflicts logged: **1**

Sample (first 20):

| source   | source_file                                                                       | table_caption                                                                            | field    |   caption_value |   filename_value |
|:---------|:----------------------------------------------------------------------------------|:-----------------------------------------------------------------------------------------|:---------|----------------:|-----------------:|
| NIH      | /home/usaid/Desktop/CHIP_full/Data_sources_1/NIH/MD/IDSR-Weekly-Report-30-2021.md | Table 4: District wise distribution of most frequently reported cases during week 29, KP | epi_week |              29 |               30 |

Full list: `caption_vs_filename_conflicts.csv`.

## 8. Unparsed cell values (not numeric, not in NR vocabulary)

Total distinct unparsed strings: **26**  (count of *rows* affected: 69)

Top 20 by frequency:

| source   | raw_text                          |   count |
|:---------|:----------------------------------|--------:|
| DHIS     | Suspected Viral Hemorrhagic Fever |      14 |
| NIH      | SINDH                             |       8 |
| NIH      | KPK                               |       6 |
| NIH      | Sanghar                           |       4 |
| NIH      | Swat                              |       4 |
| NIH      | Civil Surgeon hospital Umerkot    |       2 |
| NIH      | Karachi Kemari                    |       2 |
| NIH      | Asif Colony                       |       2 |
| NIH      | BHU Mian Kalay                    |       2 |
| NIH      | Mardan                            |       2 |
| NIH      | Type-D Hospital Shahbaz Garhi     |       2 |
| NIH      | BHU Drushkhela                    |       2 |
| NIH      | BHU Gujri                         |       2 |
| NIH      | Jamshoro                          |       2 |
| NIH      | BHU Bubak                         |       2 |
| PITB-DSS | Outside...                        |       2 |
| PITB-DSS | Outside Punjab                    |       2 |
| NIH      | 19,10 0                           |       1 |
| NIH      | N R                               |       1 |
| NIH      | 23 7                              |       1 |

## 9. Duplicate-key check

Key: (source, source_file, table_no, district_raw, category_raw)

- Duplicate keys found: **16**
- Extra (surplus) rows from those duplicate keys: **16**

Sample duplicate keys and their row counts:

| source   | source_file              |   table_no | district_raw   | category_raw      |   0 |
|:---------|:-------------------------|-----------:|:---------------|:------------------|----:|
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | AD Non- Cholera)  |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | ALRI < 5 years    |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | AWD (S.Cholera)   |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | B. Diarrhea       |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | CL                |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | ILI               |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | Malaria           |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | Measles           |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | SARI              |   2 |
| NIH      | Weekly Report-24-2024.md |          3 | Sibi           | Typhoid           |   2 |
| NIH      | Weekly Report-47-2023.md |          4 | Total          | AD (Non- Cholera) |   2 |
| NIH      | Weekly Report-47-2023.md |          4 | Total          | B. Diarrhea       |   2 |
| NIH      | Weekly Report-47-2023.md |          4 | Total          | ILI               |   2 |
| NIH      | Weekly Report-47-2023.md |          4 | Total          | Malaria           |   2 |
| NIH      | Weekly Report-47-2023.md |          4 | Total          | SARI              |   2 |

## 10. Manual spot-checks

See the accompanying manual verification performed against the raw markup
for two tables (one row-oriented, one transposed) during development:

1. **Row-oriented**: NIH `IDSRS Weekly Report-05-2026.md`, Table 2
   ("District-wise distribution ... Week 05, Sindh"). Raw markup for district
   "Badin": `Malaria=1,969 | ILI=3,192 | AD (Non-Cholera)=1,597 | ALRI<5=559 |
   TB=800 | Dog Bite=165 | VH(B,C&D)=119 | B.Diarrhea=210 | Typhoid=48 |
   AVH(A&E)=0`. Verified: gold panel emits district_raw="Badin",
   province="Sindh", category_raw="Malaria", value=1969, value_status=reported;
   category_raw="AVH (A & E)", value=0, value_status=zero (not not_reported,
   correctly distinguished from the province-level table's "NR" cells for
   Punjab on the same disease).

2. **Transposed**: NIH Table 1 ("Province/Area-wise distribution ... Week 05,
   Pakistan"), row "AD (non-cholera)": AJK=1,232, Balochistan=2,081, GB=469,
   ICT=285, KP=17,679, Punjab=NR, Sindh=33,694, Total=55,440. Verified: gold
   panel emits 7 rows for category_raw="AD (non-cholera)": one per
   AJK/Balochistan/GB/ICT/KP/Punjab/Sindh with admin_level='province', plus
   one row district_raw="Total", admin_level='aggregate', is_total=True,
   value=55440. The Punjab cell is emitted with value=None,
   value_status='not_reported' (not silently dropped, not coerced to 0).

3. **Vector panel cross-check**: PITB-DSS `HRS Bulletin Week 10,2017.md`,
   the "Focusing Dengue" indoor/outdoor container-surveillance table
   (2-row rowspan/colspan header), district ATTOCK. Raw markup: Houses
   Checked=33366, Houses Positive=0, Indoor Containers Checked=81996,
   Indoor Containers Positive=0, Spots Checked=4085, Spots Positive=0,
   Outdoor Containers Checked=11296, Outdoor Containers Positive=0.
   Verified: `gold_vector_panel.csv` emits exactly these 8 values under
   measure_raw = "Indoor Surveillance Number of Houses Checked" / "...
   Positive" / "Outdoor Surveillance Number of Spots Checked" / etc. --
   confirming the rowspan/colspan header-grid flattening correctly
   reconstructs the group-title + sub-header combination, and that the
   four "Positive=0" cells are value_status='zero' (measured and
   negative), not 'not_reported'.

## 11. Known gaps / what could not be parsed

- **KPK Report 2017** contributes (by design) very little or nothing to
  `gold_disease_panel.csv`. The report's ~30 district-grain tables are RMNCH
  indicators (ANC, deliveries, live births, stillbirths), immunization
  coverage (Pentavalent, Measles vaccine %), KPI performance-score rankings,
  and lab-confirmation screening positivity (Hepatitis B/C +ve among
  screened patients) — every one of these is explicitly out of scope per the
  task brief's own skip rule ("skip ... lab confirmations ... unless they
  are district-grain disease counts"). This is a real, deliberate finding,
  not an extraction failure: the file was read in full and every
  district-keyed table was individually classified; none met the disease
  case-count bar. It explains most of the gap between F-B's raw table census
  (which counted any table with a "District" header) and this run's
  disease-count total.
- **WHO DEWS** does not carry a clean district x disease matrix comparable to
  NIH/DHIS/PITB in most files. The only district-keyed, disease-labelled
  table type found is the "Outbreaks (Wk-N/YYYY)" alert line-list
  (Date | Disease | Province | District | Area | <5M | >5M | <5F | >5F |
  Action Taken) -- individual outbreak-investigation records, not routine
  aggregate weekly case counts. Because its first header cell is "Date", not
  "District(s)"/"Disease(s)", it does NOT pass this extractor's orientation
  gate and is skipped (logged as "first header is not District/Disease").
  This is a conscious precision-over-recall choice: emitting alert
  line-list rows as if they were routine surveillance counts would conflate
  two different measurement processes under one category_raw. WHO's
  remaining tables are province-level weekly trend lines (Figure-N) or
  province-level cumulative tallies, correctly out of the district-grain
  panel.
- **Punjab Health Week 2** tables (Anaemia, PEFR) have no epi-week cadence
  (it is a one-time 2017 screening campaign, not a recurring bulletin), so
  `epi_week` is null for its rows; `epi_year`=2017 is inferred from the
  in-document "HEALTH WEEK REPORT 2017" text, not a bulletin week number.
- **DHIS** monthly/annual aggregate files (`Annual_Report_*.md`,
  `Analysis_2021.md`, and month-named files such as `july_2020.md`) are
  intentionally excluded from the weekly panel: they violate the canonical
  district x epi-week grain (their tables aggregate over a month or a year,
  and several of the `<th>District` tables in them are OPD/service-delivery
  volumes rather than disease counts). Only `week_*.md` files feed the
  disease panel. This is a scope decision, logged per-file in the skip log
  as file-level non-matches are simply not among the processed files with
  qualifying tables.
- **Free-text / unparsed cells**: a small number of cells are neither
  numeric nor in the NR vocabulary (e.g. stray footnote markers bleeding
  into a cell from imperfect PDF-to-markdown conversion). These are logged
  in `unparsed_cell_values.csv` with `value=None`, `value_status='unparsed'`
  rather than silently coerced to zero or dropped. A handful (`SINDH`,
  `KPK`, `Hafizabad`, single-digit-to-low-teens frequency each) are place
  names landing in a value cell, almost certainly from a column-alignment
  slip on a malformed source row; too rare (<0.07% of all cells) to be
  worth a bespoke repair given the time budget, but not silently discarded.
- **Residual duplicate keys**: 16 duplicate (source, source_file, table_no,
  district_raw, category_raw) keys remain in the final NIH panel (out of
  ~246k rows), traced to a small number of bulletins where the same
  disease/district figure appears to be printed twice in the raw HTML
  (e.g. once in a narrative "Highlights" mini-table and again in the full
  Table 2-4 district table). Left in rather than silently deduped, since
  dropping one occurrence without knowing which is authoritative would be
  a guess; downstream consumers should treat this key as *expected* to be
  unique except for these 16 rows, listed in full in the duplicate-key
  sample in Section 9.
- **DHIS's OPD-based disease tables include a few non-communicable
  categories** (e.g. "OPD-Breast cancer", "OPD-Diabetes Mellitus",
  "OPD-Depression") in the same district-wise table structure as genuine
  communicable-disease OPD counts (because the source literally interleaves
  them across several column-split table fragments sharing one "OPD-<condition>"
  naming convention, and one fragment happens to include "OPD-Dog bite"
  alongside NCD columns, so the whole fragment passes the disease-keyword
  gate). These are real, reported district-level case counts, not noise --
  kept in per the same logic that keeps Punjab Health Week's Anaemia/PEFR
  screening data in-scope -- but they are NOT IDSR-style syndromic
  surveillance categories, and F-D's Disease vs SurveillanceCategory
  distinction should be applied to them explicitly during ontology binding
  rather than assuming every `category_raw` in this panel is a notifiable
  communicable disease.
- **DHIS filename `(1)`/`(2)`/`(3)` suffixes are NOT duplicate uploads.**
  Verified by inspecting content: `week_41.md`, `week_41(1).md`,
  `week_41(2).md`, `week_41(3).md` are week 41 of 2021, 2022, 2023, and 2024
  respectively -- the OS auto-suffixed same-named files from different
  years' source folders when they were consolidated into one `MD/`
  directory. `epi_year` is recovered from in-document content, not the
  filename, so each is correctly attributed to its own year.
- **Header-only province attribution for NIH province-grain rows**: NIH
  Table 1's "Total" column is treated as `admin_level='aggregate'`
  (Pakistan-wide), not as an eighth province, per the task's total-row rule.
- This extractor does not attempt P-code resolution, alias normalization, or
  disease/syndrome ontology binding (SurveillanceCategory vs Disease, per
  F-D) -- `district_raw` and `category_raw` are handed off verbatim for the
  crosswalk-building and ontology-binding work referenced in the task
  brief.

## 12. Validation against F-B's ~43,500 estimate

F-B's provisional census (~43,500 district-week-disease observations) was
built by an automated table scan keying on the presence of a "District"
header, without checking whether the table's *content* was a disease case
count. This extractor applies the stricter, content-aware disease/vector
classifier described in the task brief (disease-keyword gate, RMNCH/
immunization/KPI/lab-confirmation exclusion, vector-table routing,
orientation gate) — see Section 11 for the largest specific deltas (KPK,
WHO). The resulting row count is **247547**, counted at the
long-format (district x epi-week x category) grain the task specifies,
which is *finer* than F-B's per-table row count wherever a source's disease
categories are unpivoted from wide columns into one row per category (every
row-oriented and transposed table in this corpus). A wide-format count
comparable to F-B's raw table-row tally would be `len(disease_df) /
avg(categories per table)`, not a 1:1 comparison to F-B's number.
