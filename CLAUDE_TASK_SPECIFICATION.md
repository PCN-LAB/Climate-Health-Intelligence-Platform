# CHIP Surveillance Platform: Comprehensive Bug Fix & Architecture Overhaul Specification

> **Target Audience:** Autonomous AI Coding Agent (Claude 3.7 / Claude 3.5 Sonnet)  
> **Objective:** Fix data ingestion flaws, resolve missing data false alarms, isolate disparate data sources with dynamic timelines, implement population-adjusted choropleth scaling, and overhaul dashboard UI components in a single coordinated execution.

---

## 1. Executive Summary & Problem Overview

The CHIP (Climate Health Intelligence Platform) surveillance dashboard visualizes infectious disease trends across Pakistan districts alongside meteorological data. Several structural bugs currently degrade the fidelity of the platform:

1. **False "Missing Data" Flags on Zero-Case Districts (Punjab PITB-DSS):**
   - *Problem:* In weekly surveillance reports (e.g., Week 31, 2015), districts with **zero confirmed cases** were listed in a spanning table footer cell (e.g., `<td colspan="3">Sheikhupura</td>`). The parser flagged these as `unparsed`, which the database interpreted as `not_reported` (hatched pattern).
   - *Impact:* Confirmed zero-incidence districts falsely appear as broken/missing data.
2. **Cumulative Year-to-Date Totals Ingested as Single-Week Snapshots:**
   - *Problem:* PITB bulletins published cumulative year-to-date cases for featured diseases (e.g., *"Focusing Meningitis (Week 1 to Week 31) Total = 328"*). The ingestion pipeline stamped the entire cumulative count onto a single epiweek (`2015-W31`), creating artificial epidemic spikes.
3. **Empty Map on Week 53, 2020 (Climate & Disease Week Coupling):**
   - *Problem:* The global week slider combined all distinct weeks from ERA5 climate data and disease bulletins into a single list. ERA5 data begins at `2020-W53`, but disease surveillance reports have no weekly data for 2020 (PITB ended mid-2018; NIH began mid-2021).
   - *Impact:* Navigating to `2020-W53` produces a completely blank/hatched national map with "0 cases / Missing data".
4. **Extreme Color Contrast / Outlier Scaling Skew:**
   - *Problem:* Choropleth coloring uses a naive linear ramp from `0` to `max(reported_cases)`. When one district reports 130 cases and others report 1–4 cases, the low-incidence districts are assigned near-white colors ($< 3\%$ of scale), appearing as if they had no disease.
   - *Impact:* The map gives the misleading impression of only one active district while the rest of the province appears blank.
5. **Lack of Data Source Separation & Provenance:**
   - *Problem:* PITB-DSS (Punjab only, 2015–2018), NIH-IDSR (National, 2021–2026), and DHIS-2 are lumped together without clear separation.
   - *Impact:* Non-Punjab provinces appear broken/hatched during 2015–2018 because PITB had no mandate outside Punjab. Users are left confused about why data is missing.

---

## 2. In-Depth Root Cause Analysis & Code References

### Issue A: Spanning Cells Ingested as `unparsed` Instead of Confirmed `zero`
- **Location:** `pipeline/gold/extract_gold_panel.py` (`parse_html_table` & `parse_cell_value`) and `backend/app/data/build.py:288-297`.
- **Cause:** When HTML tables converted by LlamaParse contain `<td colspan="3">DistrictName</td>` without separate numeric cells, `parse_cell_value()` receives no numbers and tags the row as `unparsed`. In `build.py`, `unparsed` rows are converted to `not_reported`.
- **Fix:** In `extract_gold_panel.py`, detect when table rows contain only a district name across a spanning cell in a zero-case table footer. Explicitly assign `value = 0.0` and `value_status = 'zero'`.

### Issue B: Cumulative YTD vs Incident Weekly Snapshots
- **Location:** `pipeline/gold/extract_gold_panel.py` (`resolve_pitb` and `process_table`).
- **Cause:** Tables titled `FOCUSING <DISEASE> (WEEK 1 TO WEEK N, YYYY)` contain cumulative counts, not the incident cases of Week N.
- **Fix:** Add a regex detector for `(WEEK 1 TO WEEK \d+, \d{4})` or `CUMULATIVE` in table headings. Populate a boolean flag `is_cumulative` in `gold_disease_panel.parquet`. In `build.py`, expose cumulative status to the frontend so tooltips and headers can explicitly clarify: *"Cumulative Total (Weeks 1–31): 130 cases"*.

### Issue C: Global Week Slider Coupling & 2018–2020 Reporting Gap
- **Location:** `backend/app/data/build.py:391-400` (`weeks_dim`) and `dashboard/src/components/map/MapScreen.tsx`.
- **Cause:** `weeks_dim` was built as a naive union of climate weeks and disease weeks. The slider stepped linearly through array indices without showing the 2.5-year gap between PITB (2018) and NIH (2021).
- **Fix:** 
  1. Separate disease weeks from climate weeks in `/api/meta`.
  2. Implement a **Data Source Selector** in the UI (`All`, `NIH-IDSR`, `PITB-DSS`, `DHIS-2`). Clamping the timeline to the selected source prevents users from landing on orphan weeks.
  3. Render a visual gap indicator on the timeline slider between 2018 and 2021.

### Issue D: Color Saturation & Absence of Population Normalization
- **Location:** `dashboard/src/utils/color.ts` (`buildColorStops` and `computeDisplayValue`) and `geo/district_gazetteer.csv`.
- **Cause:** Linear interpolation against `max_value` washes out districts with low but non-zero counts. No population normalization exists.
- **Fix:**
  1. Add 2017/2023 census population figures to `geo/district_gazetteer.csv`.
  2. Support three color scale modes:
     - `Cases` (Raw absolute count)
     - `Rate / 100k` (Incidence rate per 100,000 population)
     - `% of Week Total` (District share of weekly observed cases)
  3. Implement logarithmic or quantile color stops in `color.ts` so low counts (1–10 cases) remain visually distinguishable from true 0-case areas.

### Issue E: Provincial Jurisdiction Masking & UI Header Provenance
- **Location:** `dashboard/src/components/map/MapScreen.tsx` and `dashboard/src/components/map/MapView.tsx`.
- **Cause:** 2015–2018 data only exists for Punjab, but the map renders the entire country with heavy hatched lines. Header does not state the data source.
- **Fix:**
  1. Dynamically update the header to display:  
     `[Source Name] · [Geographic Scope] · [Epiweek] · [Featured Disease / Note]`  
     *Example:* `Punjab ITB (PITB-DSS) · Punjab Province · Week 31, 2015 · Focusing Meningitis`
  2. When viewing Punjab-only data, automatically zoom the map to Punjab and render non-reporting provinces as neutral background polygons rather than prominent error hatches.

---

## 3. Step-by-Step Implementation Instructions for Claude

### Step 1: Re-extract Gold Disease Panel with 0-Case & Cumulative Handling
1. Modify `pipeline/gold/extract_gold_panel.py`:
   - In `parse_html_table()` / `process_table()`, if a table row contains `<td colspan="...">DistrictName</td>` without data cells in a PITB "Focusing" table:
     - Map `district_raw = DistrictName`
     - Set `value = 0.0`, `value_status = 'zero'`
   - In `resolve_pitb()`, extract caption text. If caption matches `WEEK 1 TO WEEK (\d+)`, set `is_cumulative = True` and record `cumulative_start_week = 1`, `cumulative_end_week = N`.
2. Run extraction:
   ```bash
   .venv/bin/python pipeline/gold/extract_gold_panel.py
   .venv/bin/python pipeline/gold/add_value_type.py
   ```

### Step 2: Update Backend Data Models & API Endpoints
1. In `geo/district_gazetteer.csv`, ensure population figures exist for all 160 districts.
2. In `backend/app/data/build.py`:
   - Include `population` in `districts_dim`.
   - Update `fact_dw` to include `is_cumulative`.
   - In `weeks_dim`, tag each week with the available data sources (`sources_available: ['PITB-DSS', 'NIH']`).
3. In `backend/app/modules/meta/service.py`:
   - Return available sources and source-specific week bounds in `/api/meta`.
4. In `backend/app/modules/map/service.py`:
   - Support `source` filter parameter (`?source=PITB-DSS`).
   - Return `population` and compute `rate_per_100k = (value / population) * 100000`.

### Step 3: Frontend Dashboard Overhaul
1. **Header & Provenance:**
   - In `dashboard/src/components/map/MapScreen.tsx`, render a dynamic banner displaying the active surveillance source, jurisdiction scope, and any contextual notes (e.g. *"Single featured disease week"*).
2. **Data Source Selector:**
   - Add a dropdown to select `All Sources`, `NIH IDSR (National 2021–2026)`, `PITB DSS (Punjab 2015–2018)`, or `DHIS-2`.
   - Automatically clamp the week slider to the selected source's time boundaries.
3. **Color Scaling & Per-Capita Mode:**
   - In `dashboard/src/utils/color.ts`, add logarithmic/quantile color binning.
   - Add `Rate / 100k` toggle to the `Colour Scale` segmented control.
4. **Map Auto-Focus & Styling:**
   - In `dashboard/src/components/map/MapView.tsx`, auto-fit map bounds to Punjab when a Punjab-only week/source is active. Style out-of-scope provinces as neutral background polygons.
5. **Timeline Gap Indicator:**
   - On the slider track, visually display the multi-year break between 2018 and 2021.

---

## 4. Verification & Acceptance Checklist

- [ ] **Zero-Case District Fix:** Inspect `2015-W31` on the map. Sheikhupura, Chakwal, Hafizabad, etc., must render with the solid white **Zero cases** style, NOT hatched "Not reported".
- [ ] **No Orphan Blank Weeks:** Selecting `NIH-IDSR` or `PITB-DSS` restricts the slider strictly to weeks containing disease data. `2020-W53` no longer displays an all-missing disease map.
- [ ] **Color Contrast Fix:** In `2015-W31`, districts with 1–4 cases (Faisalabad, Gujranwala, Sialkot) are visibly shaded and distinct from 0-case districts.
- [ ] **Source Provenance Banner:** Header clearly identifies the data source (PITB vs NIH vs DHIS) and warns when data represents a cumulative total or single-disease bulletin.
- [ ] **Population Normalization:** Toggling `Rate / 100k` accurately normalizes counts by district population.

> Is the When our automated reader scanned that page, it saw names with no numbers attached and guessed "data is
    missing/unparsed" instead of "confirmed 0 cases". consistent or was only in the case that you saw? Figure that out as well before doing anything

    the map is also showing as loading so fix that as well
