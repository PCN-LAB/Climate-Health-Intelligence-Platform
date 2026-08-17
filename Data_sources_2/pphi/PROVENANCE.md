# PPHI Sindh Data — Provenance

**Copied:** 2026-08-17 · **Origin:** `/home/usaid/Desktop/PPHI_DATA/` (read-only source,
untouched) · **Destination:** `CHIP_full/Data_sources_2/pphi/`

## Decision: relevant, new, not a duplicate — copied whole

79 files, 1.7G, all copied verbatim (`cp -r`), no filtering. Verified against
`Data_sources_1` by filename search (`find ... -iname "*pphi*"`) — zero matches. PPHI
(People's Primary Healthcare Initiative, Sindh) does not appear anywhere in `Data_sources_1`
(AJK, DHIS, KPK, NIH, PITB-DSS, Punjab, WHO) — it is a distinct organization and a distinct
report genre.

## What it is

Flat folder of unparsed PDFs (no code, no `LlamaParsing.py`, no `out/MD`/`out/TXT` — raw
source documents only, one stray `Untitled.html` (107 B) and one `kmc.png` image). Sampled
`Annual Report 2025.pdf` (172 pages) and `Monthly Progress Report (June-25).pdf`:
publisher is PPHI Sindh (`www.pphisindh.org`), content is **facility-performance and
service-delivery reporting** — counts of health facilities managed (1,438 total: Secondary
care/RHCs, BHU Plus, MCH, BHU, Others), free-OPD patient volumes (3.2M), malnutrition case
counts, and disease/symptom case counts (e.g. Diarrhea 76,790, Dysentery — sampled from the
June 2025 monthly report). This confirms the survey's characterization: it is **facility
operations + MNCH (maternal/newborn/child health) performance data with embedded disease
case counts**, not IDSR/DEWS-style epidemiological surveillance bulletins like the existing
seven `Data_sources_1` sources. It would need its own extraction schema (facility-metric
grain, not district×epiweek×disease grain) rather than a drop-in extension of the existing
DHIS/NIH/WHO parsing pipeline.

## Contents by category (of 79 files)

| Category | Count (approx, by filename pattern) |
|---|---|
| Monthly Progress Reports | 35 |
| Quarterly Reports/Bulletins | 26 (overlaps with "Performance Bulletin" naming for older years) |
| Performance Bulletins (2015-16 vintage) | 13 |
| Annual Reports | 5 (2017, 2018, 2019-2020, 2024, 2025) |
| Other (MNCH/COVID trend analyses, warehouse assessment, TB screening camp report, IAS finding report, CSA report, IWD booklet, family planning summary) | remainder |
| Non-PDF | `kmc.png` (image), `Untitled.html` (107 B stub) |

## Notable sizes

- **`PPHI Sindh_Annual Report 2024.pdf` is 1,203,811,347 bytes (1.2G)** — by far the largest
  file in the corpus and the majority of the 1.7G total. `pdfinfo` shows 172 pages,
  Adobe Illustrator/PDF-library-produced — almost certainly a heavily-image/graphics-laden
  design export (annual reports of this kind are typically infographic-style), not a
  172-page text document scaled normally. Confirmed present and copied in full; flagged
  here so its size doesn't surprise anyone browsing the directory.
- Next largest: `56-performance-bulletin-Jan-Mar-2015.pdf` (43M), `PPHI Annual Report
  2019-2020.pdf` (88M), `PPHI-Quarterly-Bulletin-Spuer-Final_julSep2019.pdf` (33M),
  `Quarterly Report (JAN - MAR 2021).pdf` (24M).

## What was NOT done

- **No extraction.** These are raw, unparsed PDFs — no `LlamaParsing.py` run, no MD/TXT
  output. Unlike `Data_sources_1`'s seven sources, PPHI has never been through the
  bronze/silver pipeline. If PPHI is brought into scope, it needs the parser run against it
  (and, per above, likely a different target schema given the facility-metric grain).
- **No dedup/cleanup.** File naming is inconsistent (mixed "Bulletin" vs "Performance
  Bulletin" vs "Quarterly Report" naming across years, inconsistent date formats) — left
  as-is, matching the source exactly.

## Size

```
1.7G   Data_sources_2/pphi/  (79 files, verified byte-identical count/size to source)
```
