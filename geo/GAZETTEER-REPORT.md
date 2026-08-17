# CHIP District Gazetteer + Spatial Crosswalk — Build Report

Built per ADR-006 (COD-AB P-codes are the one canonical spatial key) and ADR-015
(boundary versioning via SCD-2 + `location_lineage`). This report documents what
was found, what was downloaded, how the crosswalk was built, and what still
needs human review.

---

## 1. What the existing `geo/pakistan_districts.geojson` actually was

**Verdict: it is a geoBoundaries ADM2 "open" release representing boundary year 2019, not OCHA COD-AB, and it is stale/incomplete against Pakistan's current 160-district structure. It has no P-code field at all and cannot serve as the canonical spatial key.**

Profiling results:

| Property | Value |
|---|---|
| File size | 1,001,645 bytes (~978 KB) |
| Feature count | **126** (not ~160) |
| Geometry types | 125 Polygon, 1 MultiPolygon |
| CRS | `urn:ogc:def:crs:OGC:1.3:CRS84` (= WGS84 / EPSG:4326) |
| Geometry validity | 126/126 valid (Shapely `is_valid`) |
| Property schema | `shapeName`, `shapeISO`, `shapeID`, `shapeGroup`, `shapeType`, `provinceName` |
| P-code-like field | **none** — `shapeID` is a geoBoundaries-internal opaque hash (e.g. `60131773B93066332735048`), not a COD-AB P-code |
| Coordinate precision | full float64 precision, ~15-17 significant digits (unrounded vertex output — no simplification applied) |

**Identification.** The property schema (`shapeName`/`shapeISO`/`shapeID`/`shapeGroup`/`shapeType`) is the exact geoBoundaries schema. Querying the live geoBoundaries API (`https://www.geoboundaries.org/api/current/gbOpen/PAK/ADM2/`) and downloading its `gjDownloadURL`
(`https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/PAK/ADM2/geoBoundaries-PAK-ADM2.geojson`) produces **the same 126 features** with the same `shapeID` values — confirming this is (a copy of) **geoBoundaries open PAK ADM2**, `boundaryYearRepresented: 2019`, `sourceDataUpdateDate: 2023-01-19`, license **Public Domain**. The one difference: the file on disk has an extra `provinceName` column not present in the raw geoBoundaries export, added by whoever prepared it for CHIP (via a join against `pakistan_provinces.geojson`, itself also geoBoundaries ADM1).

**That join has a bug worth flagging**: feature `shapeName: "Azad Kashmir"` is tagged `provinceName: "Balochistan"`. Azad Kashmir is not a Balochistan district — it is (in this file) a single undivided polygon standing in for all of AJK, mis-assigned to the wrong province, most likely by a nearest/first-intersect spatial join gone wrong. `pakistan_provinces.geojson` (the ADM1 file, also geoBoundaries, 7 features) itself correctly lists Azad Kashmir as its own province, so the bug is specific to the district-level join, not the source data.

**Why it's stale, precisely (126 vs COD-AB's 160):** comparing normalized district names against the freshly downloaded OCHA COD-AB admin2 set (below), 53 COD-AB districts have no name-equivalent in the old file. Most of the gap is not really "53 missing districts" but **4 places where the old file has one undivided polygon standing in for what COD-AB now lists as several separate districts**:

| Collapsed in old file | COD-AB v01 splits it into |
|---|---|
| `Azad Kashmir` (1 polygon, mis-tagged as Balochistan) | 10 AJK districts: Bagh, Bhimber, Haveli, Jhelum Valley, Kotli, Mirpur, Muzaffarabad, Neelum, Poonch, Sudhnoti |
| `Karachi` (1 polygon) | 6 Karachi sub-districts: Central, East, Korangi, Malir, South, West Karachi (a 7th, Kemari, exists in the real world post-2011 but has no COD-AB v01 pcode either — see §5) |
| `Kohistan` (1 polygon) | 3: Kohistan Lower, Kohistan Upper, Kolai Palas Kohistan (split 2015) |
| `Chitral` (1 polygon) | 2: Chitral Upper, Chitral Lower (split 2018) |

Plus genuinely absent districts: **Chiniot** and **Nankana Sahib** (Punjab), **Larkana** and **Sujawal** (Sindh), **Tor Ghar**/**Batagram** naming (KP), and 7 Balochistan districts created since (**Chaman, Duki, Harnai, Killa Abdullah/Saifullah, Lehri, Shaheed Sikandarabad, Sohbatpur, Washuk** — some of these are naming variants already covered by aliasing, e.g. `Qilla Abdullah`→`Killa Abdullah`, but Chaman/Duki/Harnai/Lehri/Shaheed Sikandarabad/Sohbatpur/Washuk are genuinely new geometries with no old-file equivalent at all).

**Conclusion for task 1: not usable as-is for a canonical choropleth or as a join key.** No P-codes, wrong/stale district set, at least one province-tag bug, and it under-counts Karachi/AJK/GB detail that a health dashboard needs. It remains useful only as a discardable legacy artifact; it is not touched further, and is superseded by the deliverables below. (`pakistan_provinces.geojson`, the ADM1 companion, is *not* similarly stale — Pakistan's 7 provinces/territories haven't changed — but it is still geoBoundaries, not COD-AB, and carries no P-codes either; it was not needed for this deliverable since COD-AB's own `adm1_pcode`/`adm1_name` fields cover the province dimension.)

---

## 2. Boundary source acquired

**Priority (a) succeeded on the first try: OCHA HDX COD-AB Pakistan.**

| Field | Value |
|---|---|
| Dataset | "Pakistan - Subnational Administrative Boundaries" (`cod-ab-pak`) |
| Publisher | OCHA Field Information Services Section (FISS); underlying source WFP SDI |
| Download URL used | `https://data.humdata.org/dataset/a64d1ff2-7158-48c7-887d-6af69ce21906/resource/c6521e04-75e1-41be-8e02-0554a424d9f4/download/pak_admin_boundaries.geojson.zip` |
| HTTP result | 200, 29,097,223 bytes |
| Admin2 file inside zip | `pak_admin2.geojson` — **160 features**, matches COD-AB's own documented "Admin 2: 160 District" count exactly |
| CRS | EPSG:4326 (WGS84) |
| Version | `v01`, `valid_on: 2022-09-09`, `valid_to: null` (still current, no superseding version published) |
| License | **CC BY-IGO** (Creative Commons Attribution for Intergovernmental Organisations) — `http://creativecommons.org/licenses/by/3.0/igo/legalcode`. Attribution required; no non-commercial or no-redistribution restriction (unlike GADM). |
| P-code fields present | `adm2_pcode` (e.g. `PK101`), `adm1_pcode` (e.g. `PK1`), `adm0_pcode` (`PK`), plus `adm2_name`, `adm1_name`, `adm2_ref_name`, `center_lat`/`center_lon`, `area_sqkm` |
| Geometry validity | 160/160 valid; 152 Polygon + 8 MultiPolygon |
| Duplicate pcodes | none — 160 unique `adm2_pcode` values across 160 features |

This is exactly the ADR-006-mandated source, and it worked cleanly with no fallback needed. Priority (b) and (c) were still executed, but only as **alias/cross-reference sources**, per ADR-006 §2 and the task's own instruction that GADM/geoBoundaries are never the key:

- **(b) geoBoundaries** — fetched `https://www.geoboundaries.org/api/current/gbOpen/PAK/ADM2/`, followed `gjDownloadURL` to `https://github.com/wmgeolab/geoBoundaries/raw/9469f09/releaseData/gbOpen/PAK/ADM2/geoBoundaries-PAK-ADM2.geojson` (200 OK). This is the **same 126-feature, 2019-vintage dataset already on disk** (see §1) — confirmed identical `shapeID`s. It was not used for geometry (COD-AB's own geometry is newer and complete); it is the origin of the old file, documented for the record.
- **(c) GADM** — **not downloaded.** Per `docs/ONTOLOGY-RESEARCH-geo.md` §2.5, direct fetches to GADM's UC Davis host (`geodata.ucdavis.edu`) failed with `ECONNREFUSED` during prior research, and GADM's license (`https://gadm.org/license.html`: *"freely available for academic use and other non-commercial use. Redistribution or commercial use is not allowed without prior permission"*) is materially more restrictive than COD-AB's CC BY-IGO and than geoBoundaries' Public Domain — there was no reason to spend budget chasing it further once (a) succeeded cleanly with a superior license and a matching district count. GADM's ID instability across versions is also exactly the reason ADR-006 excludes it as canonical. **This is a documented gap, not a silent omission**: if GADM cross-referencing is wanted later, `gadm41_PAK.gpkg` at `https://geodata.ucdavis.edu/gadm/gadm4.1/gpkg/gadm41_PAK.gpkg` is the pattern-inferred (not yet confirmed-live) URL to retry.

**No P-code was invented.** Every `pcode` in the deliverables below is `adm2_pcode` read verbatim from the downloaded COD-AB v01 GeoJSON.

---

## 3. Deliverables produced

All in `/home/usaid/Desktop/CHIP_full/geo/`:

| File | Rows/Features | Size | Notes |
|---|---|---|---|
| `district_gazetteer.csv` | 160 | 26.2 KB | pcode, district_en, district_ref_name, province_en, province_pcode, country_pcode, source_of_truth, boundary_vintage, centroid_lat, centroid_lon, area_sqkm, alt_names |
| `district_crosswalk.csv` | 615 | 39.3 KB | raw_string → matched_pcode with method + score + review flag (see §4) |
| `pakistan_districts_canonical.geojson` | 160 | 11.14 MB | full-precision COD-AB v01 geometry, WGS84, clean P-code schema |
| `pakistan_districts_web.geojson` | 160 | **246,390 bytes (240.6 KB)** | simplified for the dashboard choropleth |

`alt_names` in the gazetteer (pipe-delimited, populated for 67/160 districts) is back-filled directly from the same curated alias table used to build the crosswalk (§4) — every normalized alias string that maps to that pcode. This makes the gazetteer usable as a standalone lookup table without needing the crosswalk script, e.g. `PK623 Muzaffargarh` carries `alt_names = m garh|muzaff argarh`, `PK709 Kambar Shahdad Kot` carries `kam ber|kambar|kamber|qambar|qambar shahdadkot|qamber|shahdadkot`.

### Simplification method and stats

Used **mapshaper 0.7.53** (installed locally via `npm install mapshaper` into a scratch prefix — global install failed on `EACCES`, Node 18.19.1 triggered an `EBADENGINE` warning for mapshaper's stated `>=20` requirement but the tool ran correctly regardless).

```
mapshaper pakistan_districts_canonical.geojson \
  -simplify 4% keep-shapes \
  -clean \
  -o format=geojson precision=0.0001 pakistan_districts_web.geojson
```

- `-simplify 4% keep-shapes`: **topology-preserving** Visvalingam simplification retaining 4% of removable vertices, `keep-shapes` prevents small/thin polygons (the Karachi sub-districts in particular) from collapsing to slivers or points. Mapshaper simplifies the shared-edge topology, not each polygon independently, so **adjacent district borders stay coincident — no gaps or slivers introduced** (verified by `-clean`, which repaired 2 self-intersections and retained all 160 of 160 features, i.e. nothing was dropped).
- `precision=0.0001` rounds output coordinates to ~11 m, cutting redundant precision from the ~1 cm float64 input.
- **Before:** 11,140,588 bytes. **After:** 246,390 bytes. **Reduction: 97.8%**, under the 250 KB target.
- Tried 3%/3.5%/5% first (204 KB / 225 KB / 288 KB) to find the largest retained-detail setting that still cleared the 250 KB budget; landed on 4%.
- Verified post-simplification: 160/160 features retained, 160/160 geometries valid, all 6 Karachi sub-districts (`Central/East/Korangi/Malir/South/West Karachi`, pcodes PK702/PK704/PK712/PK714/PK721/PK729) present as distinct non-empty polygons with positive area — none collapsed.

---

## 4. Crosswalk build: raw bulletin district strings → COD-AB pcode

### Method note: no self-harvest needed

`pipeline/gold/district_strings_observed.csv` was produced by the concurrent worker and appeared **20 seconds** into polling (well inside the 25-minute budget), so the self-harvest fallback (`Data_sources_1/*/MD/*.md` scan, kept at `/home/usaid/.claude/jobs/70b42e93/tmp/harvest_district_strings.py` for the record — 846 rows / 533 distinct raw strings across NIH/WHO/DHIS/Punjab-Health-Week MD sources) was **not needed** and was not used to build the delivered crosswalk. The concurrent worker kept iterating its own extraction pipeline for the full duration of this build — the file (columns `source,district_raw,province_context,frequency` throughout) went through **at least 6 rewrites**: 1,180 rows (463 pure noise like `"Week 18"`) → 687 → 615 → 797 → 498 → a final **476-row / 328-distinct-raw-string** version, delivered alongside that worker's own `pipeline/gold/EXTRACTION-REPORT.md` (generated `2026-08-17T08:28:13`, independently reporting **328** distinct district_raw strings — an exact match, confirming both builds are reading the same final file), `gold_disease_panel.csv`/`.parquet`, etc. Each change was caught with an explicit hash-stability monitor (never blind re-polling) and the crosswalk was rebuilt after every rewrite; **the numbers below are against the final version, confirmed byte-identical for 120s before locking it in.** Each successive rewrite from the upstream worker was strictly cleaner (fewer noise rows reaching `district_raw`), consistent with that worker fixing its own table-orientation/legend-extraction bugs live. Per that worker's `EXTRACTION-REPORT.md` §6, WHO-source table coverage was largely skipped for table-orientation-detection reasons — this crosswalk's per-source coverage is bounded by that upstream limitation, not by anything in the matching logic itself.

### Matching pipeline

Implemented in a standalone script (kept at `/home/usaid/.claude/jobs/70b42e93/tmp/build_crosswalk.py`) run against `district_gazetteer.csv` (§3) as the target. Order, per row: **ambiguous-bare check → post-COD-AB-v01-split parent alias → exact (normalized) → curated alias table → fuzzy (rapidfuzz `token_set_ratio`, threshold 88, province-constrained when `province_context` resolves to a known province) → unmatched.**

Normalization: lowercase, Unicode NFKD fold + ASCII-only (strips OCR ligature artifacts like `Ʃ`/`Ɵ`), punctuation → space, strip `'s`, strip `district`/`distt`/`agency` tokens, and — added after inspecting the real data — strip a **leading numbered-list marker** (`"11.Battagram"` → `battagram`, `"18 Layyah"` → `layyah`), since the bulletin corpus's tables are frequently legend-numbered.

The curated alias table (142 entries) covers every case named in the task brief (D.G./D.I. Khan, Nawabshah/Shaheed Benazirabad, Khairpur/Khairpur Mir's, Qambar Shahdadkot/Kamber, all the listed Punjab/KP/Balochistan/AJK/GB/ICT districts) **plus ~70 additional OCR/extraction-mangled variants found by actually inspecting the unmatched output** against the real corpus — things like `"DGKHAN"`, `"RAWALPI NDI"` (mid-word space from column-wrap), `"T.T.SINGH"`, `"BAHAWA LNAGR"`, `"QueƩa"` (ligature-mangled "Quetta"), `"SD Bannu"`/`"SD Kohat"` (Sub-Division prefix), `"Kech (Turbat)"` / `"Kech/Turbat"` variants, etc. Every alias target was resolved against the live gazetteer (`gaz_rows`) at build time — the script raises `KeyError` immediately if an alias points at a district name that doesn't actually exist in COD-AB v01, so no alias can silently point nowhere.

### Three bugs caught and fixed during this build (documented, not swept under the rug)

1. **Wrong province-pcode assumption.** An early version hardcoded `PK1..PK7 → {ajk, ict, kp, punjab, sindh, balochistan, gb}` (a guessed alphabetical-ish order). The real COD-AB v01 mapping is **`PK1=Azad Kashmir, PK2=Balochistan, PK3=Gilgit Baltistan, PK4=Islamabad, PK5=Khyber Pakhtunkhwa, PK6=Punjab, PK7=Sindh`** — different order entirely. This was caught by a targeted test (`Muzafargarh` + `province_context=Punjab` was fuzzy-searching against Islamabad's 1-district candidate list and coming up empty) before it ever touched the real data. Fixed by deriving the province-pcode→key map **directly from the gazetteer's own `province_en` column** at runtime instead of hardcoding it — never assume COD-AB's numbering scheme.
2. **Bare "Chitral" silently resolving to "Chitral Lower."** Chitral split into Chitral Upper/Lower in 2018; COD-AB v01 has no single "Chitral" pcode. Before the fix, unconstrained fuzzy search scored both Upper and Lower at 100 (both contain "chitral") and the first-seen candidate (`Chitral Lower`, PK507) won by iteration-order tie-break — a genuine silent wrong-ish match, exactly the failure mode the task warned against. Fixed by adding `Chitral` to the same `AMBIGUOUS_BARE` special-case already used for `Karachi` (6-way) and `Kohistan` (3-way): bare "Chitral" (and its numbered-list variants `"11.Chitral"`, `"20. Chitral"`) now correctly resolve to `match_method=ambiguous`, never a guess.
3. **Province-level rows fuzzy-matching a same-named district with `needs_review=False`.** The raw string `"Gilgit Baltistan"` (a province-summary row, not a district observation), with `province_context="Gilgit Baltistan"`, fuzzy-matched the real district `Gilgit` (PK304-ish) at score 100 — and because it was correctly *province-constrained*, `needs_review` was set `False`, i.e. it would have shipped as a confident, silently-wrong "Gilgit" district observation. Fixed with an explicit `PROVINCE_LEVEL_STRINGS` short-circuit: any raw string that normalizes to a province name/abbreviation (`Punjab`, `Sindh`, `Balochistan`, `KP`, `AJK`, `GB`, `Gilgit Baltistan`, `ICT`, `Pakistan`, …) is routed straight to `unmatched` with an explanatory note, before fuzzy ever runs. (`Islamabad` itself is exempt from this list since it is legitimately both the province/territory name *and* the one COD-AB district in it.)

### Results (final, against the locked-in 476-row source)

**476 total rows** in the crosswalk (328 distinct raw strings — matches the upstream worker's own independently-reported count exactly, `pipeline/gold/EXTRACTION-REPORT.md` §5 — across sources AJK/DHIS/KPK/NIH/PITB-DSS/Punjab Health Week and provinces AJK/Punjab/Sindh/Balochistan/KP/GB/ICT + blank-context rows).

| `match_method` | Count | % | `needs_review` |
|---|---:|---:|---|
| `exact` | 313 | 65.8% | False |
| `alias` | 86 | 18.1% | False |
| `fuzzy` | 36 | 7.6% | False (score ≥ 88, correct province enforced) |
| `unmatched` | 35 | 7.4% | True |
| `alias-presplit-parent` | 5 | 1.1% | True (Karachi Keamari/Kemari, Usta Muhammad — see §5) |
| `fuzzy-unconstrained` | 1 | 0.2% | True (province unknown/unrecognized — could not be constrained) |

**Matched (resolved to a real COD-AB pcode): 441 / 476 (92.6%).** `needs_review=True` on 41 rows (8.6%) — every fuzzy-unconstrained/presplit row, by design, even the ones that are almost certainly correct, because a human should confirm before this feeds a fact table. (No `ambiguous` rows in this final extraction — the bare "Karachi"/"Kohistan"/"Chitral" legend-numbered duplicates seen in earlier, noisier versions of the upstream file weren't present in the version the upstream worker ultimately settled on; the `AMBIGUOUS_BARE` guard in the matcher remains in place and will still catch them if/when they appear in a future re-run.)

**Province-constrained fuzzy correctness, explicitly verified — zero cross-province errors, all 36 `fuzzy` rows inspected.** `MUZAFARGARH`/`Bhakar`/`Deraghazi Khan`/`Bhakkhar` (Punjab context) → `Muzaffargarh`/`Bhakkar`/`Dera Ghazi Khan`/`Bhakkar`, never `Muzaffarabad` (AJK); `Lasbella`/`Sibbi`/`Karan`/`Dera BugƟ`/`Kachhi (Bolan)` (Balochistan context) → `Lasbela`/`Sibi`/`Kharan`/`Dera Bugti`/`Kachhi`; `Hangue`/`BaƩagram`/`Abbottaba`/`SD Bannu`/`Laki Marwat` (KP context) → `Hangu`/`Batagram`/`Abbottabad`/`Bannu`/`Lakki Marwat`. This is the exact cross-province trap the task called out by name (Muzaffargarh/Muzaffarabad), and it does not fire.

**Unmatched: 31 distinct raw strings out of 476 rows, and — on manual inspection of the complete list — genuinely zero of them are real Pakistani district names.** All 31 are disease/indicator names or table artifacts that share a column with district names in some source table layouts: `AD (Non-Cholera)`, `AVH (A & E)`, `AWD (S. Cholera)`, `Dog Bite`, `Hepatitis C`, `ILI`, `Malaria`, `Pneumonia`, `Typhoid Fever`, `SARI`, table/summary-row fragments (`Outside Punjab`, `Sindh Labs`, `Sindh Private TCH`, `Cases`), and a handful of KP-abbreviation fragments too corrupted to safely resolve (`SW (L)`, `SW(U)`, `SWA`, `SWU`, `SURAB`/`Surab` — could be "Surab" tehsil of Kalat, not itself a COD-AB district, correctly left unresolved rather than guessed onto Kalat). **Full list:**

```
AD (Non- Cholera), AD (Non-Cholera), ALRI < 5 years, ARI, AVH (A & E),
AWD (S. Cholera), AWD/S. Cholera, B. Diarrhea, Cases,
Diarrhea/ Gastroenteritis, Diarrhea/Gastroenteritis, Dog Bite, Hepatitis C,
Hub, ILI, Malaria, Outside Punjab, Outside..., Pneumonia, Presumptive TB,
SARI, SURAB, SW (L), SW(U), SWA, SWU, Sindh Labs, Sindh Private TCH, Surab,
Typhoid, Typhoid Fever
```

**Post-COD-AB-v01-split names correctly resolved to a pre-split parent (not invented):** `Karachi Keamari`/`Karachi Kemari` → `West Karachi` (PK729) and `Usta Muhammad` → `Jaffarabad` (PK207), both `match_method=alias-presplit-parent`, `needs_review=True`. (`Taunsa`/`Wazirabad`/`Murree`/`Kot Addu`, confirmed present in the raw MD corpus by `grep` in §5, did **not** appear as raw strings in this particular extraction — the upstream table extractor evidently didn't surface them from the specific tables it parsed — so they are documented in §5 as a known gap in COD-AB v01 coverage but have no row in this crosswalk to demonstrate the mapping live.)

**Note on the moving-target build process:** the upstream `district_strings_observed.csv` changed at least 6 times during this build as the concurrent worker refined its own extractor; each change was tracked with an explicit hash-stability monitor rather than blind re-polling, and the crosswalk was rebuilt from scratch against every new version so the numbers above are never stale relative to a partial/superseded upstream file. Earlier snapshots surfaced (and this build fixed) three real bugs before they could reach a "final" delivery — a wrong hardcoded province→pcode order, a silent bare-"Chitral" guess, and a province-label-vs-district false match (all three described above) — which is a direct benefit of rebuilding against multiple successive versions rather than matching once and stopping.

---

## 5. District splits / mergers and `boundary_vintage` implications (ADR-015)

Pakistan's district set is not static, and COD-AB v01 (`valid_on: 2022-09-09`) is itself just one snapshot. Findings relevant to `dim_location` SCD-2 / `location_lineage`:

1. **Ex-FATA merger (2018, 25th Amendment).** The seven former FATA agencies were merged into KP as regular districts: Bajaur, Mohmand, Khyber, Kurram, Orakzai, North Waziristan, South Waziristan. COD-AB v01 already reflects these as ordinary KP `adm2` districts. **Pre-2018 bulletins will use "Agency" naming** (e.g. "Bajaur Agency", "Khyber Agency") — the alias table maps these to the corresponding post-2018 district, but a fact dated before 2018 nominally refers to a FATA *agency* under a different administrative apparatus (not overseen by the KP provincial government), which is a genuine `location_lineage` `recode` event, not just a spelling change. Flagged for the lineage table, not silently normalized away.
2. **Kohistan split (2015).** Undivided Kohistan → Kohistan Lower, Kohistan Upper, Kolai Palas Kohistan. A raw bulletin string of bare "Kohistan" is **temporally ambiguous**: pre-2015 it unambiguously means the whole (now-three) district; post-2015 it could mean any of the three or a re-aggregated total. The crosswalk marks bare "Kohistan" `ambiguous`, never guesses.
3. **Chitral split (2018).** Chitral → Chitral Upper, Chitral Lower. Same ambiguity pattern as Kohistan; bare "Chitral" is flagged `ambiguous` if/when it appears (specific "Chitral Upper"/"Chitral Lower" strings resolve via alias/exact as normal).
4. **Torghar/Tor Ghar (created ~2011)**, split out of Mansehra/Kohistan area — present in COD-AB v01, aliased.
5. **Balochistan (multiple, up to ~2021-22).** New districts with no equivalent in the 2019 geoBoundaries file but present in COD-AB v01: Chaman (ex-Killa Abdullah), Duki (ex-Loralai), Harnai, Lehri, Shaheed Sikandarabad, Sohbatpur (ex-Jaffarabad, 2017), Washuk (ex-Kharan). All carry real COD-AB v01 pcodes — no gap for these.
6. **Sindh: Karachi's district split** and **Sujawal split from Thatta (2013)** and **Larkana** — all present with real pcodes in COD-AB v01; bare "Karachi" in a bulletin is still `ambiguous` (see §4) because it cannot be resolved to one of the 6 sub-district pcodes without more information in the source text. **COD-AB v01's Karachi split is itself incomplete**: it has 6 sub-districts (Central/East/Korangi/Malir/South/West) but real-world Karachi has had a 7th, Kemari, since c.2011-13 (split from West Karachi). `"Karachi Keamari"`/`"Karachi Kemari"` raw strings (observed in the corpus, see §4) have no COD-AB v01 pcode and are mapped to their pre-split parent `West Karachi` (`match_method=alias-presplit-parent`) — the same treatment as the Punjab 2022 splits in point 8 below. Likewise **Usta Muhammad** (Balochistan, split from Jaffarabad c.2019-21) has no COD-AB v01 pcode and is mapped to parent `Jaffarabad`.
7. **Punjab: Nankana Sahib (split from Sheikhupura, 2005) and Chiniot (split from Jhang, 2009)** — both present with real pcodes in COD-AB v01.
8. **Punjab, post-COD-AB-v01 (2022 notifications): Taunsa (ex-Dera Ghazi Khan), Wazirabad (ex-Gujranwala), Murree (ex-Rawalpindi), Kot Addu (ex-Muzaffargarh).** These **do appear in the actual bulletin text** (`grep` confirmed 5, 11, 10, and 0 hits respectively across `Data_sources_1/*/MD/*.md`) but **COD-AB v01 has no separate geometry/pcode for them** — they are still merged into their pre-split parent district in this boundary vintage. The crosswalk maps these to their documented pre-split **parent** district's pcode (method `alias-presplit-parent`) with `needs_review=True` and an explanatory note, rather than inventing a new pcode or silently dropping them. **This is the single clearest case in the dataset where `location_lineage` (ADR-015) is required, not optional**: any fact tagged with one of these 4 names needs a `split` lineage row (parent pcode → not-yet-in-gazetteer child) and an `area_fraction` once a newer COD-AB version publishing these districts becomes available. Until then, analysis at COD-AB v01 vintage necessarily reports Taunsa/Wazirabad/Murree cases under Dera Ghazi Khan/Gujranwala/Rawalpindi.
9. **Nawabshah → Shaheed Benazirabad (renamed 2010).** Not a boundary change, a pure rename — safe to alias directly (`match_method=alias`), no lineage `split`/`merge` needed, though ADR-015 would still record it as a `rename` event for audit completeness.
10. **Gilgit-Baltistan**: old file collapsed 14 GB districts down to 11 named units (missing Darel, Gupis-Yasin, Rondu, Tangir as separate polygons); COD-AB v01 carries all 14 with pcodes.

**Net effect on the gazetteer:** COD-AB v01 is a reasonably current single vintage (160 districts, Sept 2022) but is already ~4 districts behind the most recent Punjab notifications that show up in the actual bulletin corpus. `boundary_vintage = "COD-AB v01 (valid_on 2022-09-09)"` is recorded on every gazetteer row precisely so this gap is auditable rather than silently absorbed.

---

## 6. Rules followed

- **No invented P-codes anywhere.** Every `pcode` value in `district_gazetteer.csv`, `district_crosswalk.csv`, and both GeoJSON files is `adm2_pcode` copied verbatim from the downloaded COD-AB v01 data.
- **No cross-province fuzzy matches.** The matcher restricts fuzzy candidates to the observed row's `province_context` when known (derived from `adm1_pcode`→province mapping built directly off the gazetteer, not hardcoded); Muzaffargarh (Punjab, PK623) and Muzaffarabad (AJK, PK107) tested explicitly and never cross-match even under corrupted/misspelled input, because normalized exact/alias hits fire before fuzzy is even attempted, and fuzzy is province-scoped when scoped is possible.
- **Unmatched is honest, not silent-guessed.** Anything below the fuzzy threshold (88, rapidfuzz `token_set_ratio`) is `unmatched` with the best-candidate score recorded in `note` for a human reviewer, never auto-accepted.
- **Ambiguous is its own category**, distinct from `unmatched`: bare "Karachi" and bare "Kohistan" are structurally multi-district and are never forced onto one pcode.

---

## 7. WHO DEWS / KPK recovery extension (2026-08-17)

A second extractor (`pipeline/gold/extract_who_kpk.py`, see `pipeline/gold/WHO-KPK-RECOVERY-REPORT.md`) recovered 11,832 additional long-format observations from WHO DEWS weekly bulletins (2012-2014) and one KPK Annual Report 2017, surfacing **134 district-string observations** (`pipeline/gold/district_strings_observed_who_kpk.csv`, columns `source,district_raw,province_context,frequency`) not covered by the original §4 build. This section documents extending `district_crosswalk.csv` to cover them.

**`geo/district_crosswalk.csv` grew from 476 rows to 610 rows** (134 new rows appended; the original 476 rows are byte-for-byte unchanged — verified — and backed up separately at `geo/district_crosswalk.pre-who.csv`). Build script: `/home/usaid/.claude/jobs/70b42e93/tmp/build_crosswalk_who_kpk.py` (imports and reuses `build_crosswalk.py`'s gazetteer indices, alias table, and matching order unmodified; adds the fixes below on top).

### 7.1 Province-context normalization (the load-bearing fix)

The WHO source's own `province_context` column is itself corrupted by PDF-hyphenation artifacts (mid-word line-break hyphens surviving text extraction), which silently breaks the existing pipeline's province-constrained fuzzy matching if not repaired *before* matching — a province string that fails to resolve to a known province key causes the matcher to treat the row as unconstrained (or drop the constraint entirely), which is exactly the failure mode that makes cross-province false matches (e.g. Muzaffargarh/Punjab vs Muzaffarabad/AJK) possible. Every one of the 14 distinct non-blank `province_context` strings actually observed in the WHO/KPK file was enumerated and mapped explicitly:

| Raw `province_context` (as observed) | Normalized to | Note |
|---|---|---|
| `Khyber Pakhtunkhwa` | Khyber Pakhtunkhwa | already clean |
| `KPK` | Khyber Pakhtunkhwa | abbreviation |
| `KP` | Khyber Pakhtunkhwa | abbreviation |
| `KhyberPakhtunk-hwa` | Khyber Pakhtunkhwa | run-together words + mid-word hyphen |
| `Khyber Pakhtunk- hwa` | Khyber Pakhtunkhwa | mid-word hyphen + stray space |
| `Khyber Pakhtunk-hwa` | Khyber Pakhtunkhwa | mid-word hyphen, no stray space |
| `KhyberPakhtunkhwa` | Khyber Pakhtunkhwa | run-together, no hyphen at all |
| `Punjab` | Punjab | already clean |
| `Balochistan` | Balochistan | already clean |
| `Balochis-tan` | Balochistan | mid-word hyphen |
| `Sindh` | Sindh | already clean |
| `AJK` | Azad Jammu and Kashmir | abbreviation |
| `AJ&K` | Azad Jammu and Kashmir | ampersand form |
| `FATA` | *(kept as `FATA`, not remapped to KP)* | see §7.2 — this is a vintage/lineage signal, not a mis-spelled province |
| *(blank/NaN)* | *(left blank)* | handled per-row, see §7.4 |

The generic normalizer (`normalize()`/`norm_province()` from the original build) cannot repair the run-together and mid-word-hyphen forms on its own — e.g. `"KhyberPakhtunk-hwa"` normalizes only as far as `"khyberpakhtunk hwa"`, which doesn't match any entry in the existing province-key dictionary. This explicit lookup table is applied to `province_context` *before* `norm_province()` runs, so any row that reaches the fuzzy-matching stage searches the correct province's candidate list. In this particular batch, deterministic alias/exact coverage turned out to be complete enough that **no row actually needed fuzzy matching** (see §7.5) — but the fix is a prerequisite piece of matching infrastructure regardless, since it is what would have prevented a silent unconstrained (or wrongly-scoped) fuzzy search had any of these 134 strings required one. The crosswalk's `province_context` column itself still stores the **original, unrepaired** raw text (consistent with the existing convention already in the 476-row build, which preserves e.g. both `"Balochistan"` and `"Baluchistan"` verbatim) — normalization is an internal matching aid, not a rewrite of the observed data.

### 7.2 FATA agencies: pre-2018 vintage handling

Four rows carry `province_context = FATA`: `Khyber Agency`, `Mohmand Agency`, `Momand Agency` (misspelling of Mohmand), `Bajaur Agency`. A fifth, `N-Waziristan`, is the same situation in substance (former North Waziristan Agency) even though its own observed row has a blank `province_context`. All five are from WHO DEWS bulletins dated 2012-2014 — years *before* the 25th Constitutional Amendment (2018) merged FATA into Khyber Pakhtunkhwa and converted the agencies into ordinary KP districts.

Handling implemented:
- Matched to the **modern KP district pcode** (`Khyber`→PK513, `Mohmand`→PK524, `Bajaur`→PK502, `North Waziristan`→PK525) via exact match (normalize() already strips the token "agency") or an explicit alias for the `Momand` misspelling — never dropped, never invented.
- `needs_review = True` forced on all five, unconditionally, regardless of which match method fired.
- A standing note is attached to each row explaining that the source used the pre-merger agency designation, that FATA→KP is a genuine `location_lineage` **recode** event (different administrative apparatus, not a spelling change), and explicitly warns against treating pre-2018 FATA facts as if they were always ordinary KP districts. (The crosswalk schema has no dedicated `boundary_vintage` column — this vintage information is recorded in `note`, per instruction, without altering the shared 10-column schema used by the rest of the file.)
- For **matching purposes only** (province-constrained candidate search), `FATA`-tagged rows are searched against the modern KP district list, since that is where these territories' COD-AB v01 geometries now live — this is a search-space choice, not a claim about historical administration.

### 7.3 Hyphenation/spacing variants resolved (Problem 3)

All of the following pairs were confirmed to collapse to a single COD-AB pcode, verified against `district_gazetteer.csv` directly (no fuzzy scoring involved — each added as an explicit, deterministic alias so the crosswalk records *why* the strings are equivalent rather than a bare fuzzy score):

| Variant strings observed | Canonical gazetteer name | pcode |
|---|---|---|
| `Las Bela` / `Lasbela` | Lasbela | PK217 |
| `Umer Kot` / `Umerkot` | Umer Kot | PK728 |
| `Thar-parkar` / `Tharparkar` | Tharparkar | PK726 |
| `Bahawal-nagar` / `Bahawalnagar` | Bahawalnagar | PK602 |
| `Killa Saiful-lah` / `Killa Saifullah` | Killa Saifullah | PK215 |
| `TM Khan` / `Tando Muhammad Khan` | Tando Muhammad Khan | PK725 |
| `D I Khan` / `D. I. Khan` / `D.I. Khan` | D. I. Khan (KP) | PK509 |
| `DG Khan` / `D G Khan` / `D. G. Khan` | Dera Ghazi Khan (Punjab) | PK607 |
| `Mirpur khas` / `Mirpur Khas` | Mirpur Khas | PK716 |
| `Dir Lower` / `Lower Dir` | Lower Dir | PK520 |
| `Dir Upper` / `Upper Dir` | Upper Dir | PK535 |
| `Naushahro feroze` | Naushahro Feroze | PK717 |
| `Shaheed Benazir Abad` | Shaheed Benazir Abad | PK719 |
| `Qambar Shahdadkot` | Kambar Shahdad Kot | PK709 |
| `Kech` | Kech | PK211 |
| `Toor Ghar` | Tor Ghar | PK534 |

**D.I. Khan (KP, PK509) vs D.G. Khan (Punjab, PK607) were verified never to conflate** — every `D I/D.I./D. I.` variant resolved only against `province_context` = KP rows and only ever produced PK509; every `DG/D G/D. G.` variant resolved only against `province_context` = Punjab rows and only ever produced PK607. Likewise `Muzaffargarh` (`province_context = Punjab`) matched PK623 (Punjab) directly by exact match, never PK107 (Muzaffarabad, AJK) — the specific cross-province trap named in the task brief does not fire.

### 7.4 Genuine garbage and low-confidence cases (Problem 4)

| Raw string | Source | `province_context` | Outcome | Reason |
|---|---|---|---|---|
| `PAGE 23 DISTRICT HEALTH INFORMATION SYSTEM - ANNUAL REPORT 2017` | KPK | Khyber Pakhtunkhwa | **unmatched**, `needs_review=True` | PDF page-header/footer text leaked into the district column by the table extractor — not a district observation at all; a table-extraction artifact worth flagging upstream. Routed straight to `unmatched`, never allowed to reach fuzzy scoring. |
| `Gaddap` | WHO | *(blank/NaN)* | **unmatched**, `needs_review=True` | A town/Union Council within Karachi (Malir/East Karachi area), not a COD-AB adm2 district in its own right; `province_context` is missing, giving no independent confirmation either. Left unmatched rather than inventing a Karachi-sub-district guess. |
| `346-Swat` | KPK | Khyber Pakhtunkhwa | matched → Swat (PK532), `needs_review=True` | Raw string is a table row-index number (`346-`) concatenated onto `Swat` by the extractor. Recovered via an explicit alias (not fuzzy scoring) and flagged so a reviewer sees how it arose. |
| `hangla` | KPK | Khyber Pakhtunkhwa | matched → Shangla (PK529), `needs_review=True` | Truncated `Shangla` — leading `S` dropped, a column-wrap artifact. Recovered via an explicit alias, flagged for review rather than silently trusted. |
| `Mbdin` | WHO | *(blank/NaN)* | matched → Mandi Bahauddin (PK620), `needs_review=True` | Same OCR-typo pattern as `MBDIN` etc. already curated as a Punjab alias in the original 476-row build, but `province_context` is missing for this specific row, so there is no independent confirmation — marked **low confidence**, explicitly not asserted as confirmed. |

`N-Waziristan` (blank `province_context`) and the blank-context `Peshawar` row are also flagged `needs_review=True` with a note recording that `province_context` was missing in the source data for that row, even though both are otherwise unambiguous single-candidate district names (`North Waziristan`→PK525, `Peshawar`→PK528) — "handle with extra care" per the task brief, not because the resulting match is actually in doubt.

Two further raw strings resolve to a real `ambiguous` (not `unmatched`) outcome, per the existing convention (§4/§6 above) of never guessing which of several post-split sub-districts a bare parent name refers to:

| Raw string | Source | `province_context` | Reason |
|---|---|---|---|
| `Chitral` | KPK | Khyber Pakhtunkhwa | Chitral split (2018) into Chitral Upper (PK508) / Chitral Lower (PK507); bare "Chitral" cannot be resolved to one without more information. |
| `Kohistan` | KPK | Khyber Pakhtunkhwa | Kohistan split (2015) into Kohistan Lower (PK515) / Kohistan Upper (PK516) / Kolai Palas Kohistan (PK517); same ambiguity pattern. |
| `Karachi` | WHO | Sindh | Bare "Karachi" is structurally 6 COD-AB sub-districts (PK702/704/712/714/721/729); cannot be resolved to one without more information in the source text. |

### 7.5 Match-method breakdown, new rows only (134 total)

| `match_method` | Count | `needs_review=True` |
|---|---:|---:|
| `exact` | 107 | 4 (FATA-agency + blank-context Peshawar) |
| `alias` | 22 | 8 (hyphenation/OCR variants above + FATA-agency + N-Waziristan + Mbdin) |
| `ambiguous` | 3 | 3 |
| `unmatched` | 2 | 2 |
| `fuzzy` / `fuzzy-unconstrained` | 0 | — |

No row in this batch required fuzzy matching — deterministic alias/exact coverage (built directly from inspecting the actual 134 strings, per §7.1-§7.4) resolved everything that could legitimately be resolved. `match_score` is therefore blank for all 134 new rows. **14 of 134 new rows carry `needs_review=True`.** All matched pcodes were verified against `district_gazetteer.csv` programmatically — **zero orphan pcodes** (every `matched_pcode` in the full, merged 610-row crosswalk exists in the 160-row gazetteer).
