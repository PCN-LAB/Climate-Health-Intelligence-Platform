# Climate Reference Sample — Provenance

**Copied:** 2026-08-17 · **Origin:** `/home/usaid/Desktop/weather/` (read-only source, untouched;
full source is 23 files, 2.1G — only a 3-file format-reference subset is kept here)
**Destination:** `CHIP_full/Data_sources_2/climate_sample/`

## What this is

The source folder (`weather/`) is a one-week (2025-01-01..07) manual test download of
**ECMWF operational analysis** surface fields, in **GRIB edition 1** format, on ECMWF's
reduced Gaussian **N1280 grid** (~9km resolution) — global, HRES-resolution. Confirmed via
the `webread` script (a standard NCAR/UCAR GDEX `wget` downloader):

```
https://osdf-director.osg-htc.org/ncar/gdex/d113001/ec.oper.an.sfc/202501/ec.oper.an.sfc.128_167_2t.regn1280sc.20250101.grb
```

- **Product:** `ec.oper.an.sfc` = ECMWF operational analysis, surface fields.
- **Distribution:** NCAR GDEX dataset **`d113001`**, via OSG/OSDF director redistribution.
- **NOT ERA5.** ERA5 is a separate, coarser (~31km), longer-record ECMWF reanalysis product.
  This is the operational HRES analysis, redistributed through a different NCAR catalog
  entry. Filenames, grid tag (`regn1280sc`), and the GDEX URL path all confirm this
  distinction — there is no ERA5 branding or file-naming anywhere in the source.
- **Format:** GRIB1 (confirmed in the original survey via hex dump: byte offset 7 = `\x01`).
  Each full file is exactly 104,858,032 bytes.

## What was copied (and what was deliberately NOT)

Per task instruction, only **one file per variable** (3 of the original 21 GRIB files) was
copied, as a format reference — not the full one-week set, and not clipped/reprocessed in
any way (byte-identical copies of the originals).

| File | Variable | ECMWF param | Size |
|---|---|---|---|
| `ec.oper.an.sfc.128_167_2t.regn1280sc.20250101.grb` | 2-metre air temperature | 167 | 104,858,032 B |
| `ec.oper.an.sfc.128_168_2d.regn1280sc.20250101.grb` | 2-metre dewpoint temperature | 168 | 104,858,032 B |
| `ec.oper.an.sfc.128_235_skt.regn1280sc.20250101.grb` | Skin temperature | 235 | 104,858,032 B |

All three are the `2025-01-01` date. Plus:
- `summary_stats.json` — Python-computed per-day global min/mean/max (°C and K) for all 3
  variables × all 7 days (21 entries total; the file was copied whole, even though only
  day 1's 3 entries correspond to the GRIBs kept here — retained for reference against the
  full 7-day set still on `weather/` if it's ever revisited).
- `webread` — the original NCAR GDEX download script, copied verbatim (contains the full
  21-file URL list, useful if a fuller re-pull from GDEX is ever wanted).

**NOT copied:** the other 18 GRIB files (days 2025-01-02 through 2025-01-07 for all three
variables) — ~1.8G left on `weather/`, not duplicated here. This directory is explicitly a
**format reference sample**, not a working dataset.

**Total copied:** 3 × 104,858,032 B + 5,279 B (`summary_stats.json`) + 3,673 B (`webread`)
≈ **301M** (verified via `du -sh`: 301M).

## Verified 2025-01-01 stats (from `summary_stats.json`, Python-computed, not independently
recomputed from the GRIB binaries — no `pygrib`/`cfgrib`/`xarray` available in this
environment to parse GRIB1 directly)

| Var | min °C | max °C | mean °C |
|---|---|---|---|
| 2t (2m temp) | −61.49 | 44.06 | 4.88 |
| 2d (2m dewpoint) | −70.61 | 29.51 | 0.57 |
| skt (skin temp) | −61.54 | 68.05 | 5.17 |

The −61°C to −70°C minimums and 44–68°C maximums are global extremes (Antarctic/Siberian
winter lows, desert/skin-temperature highs) — confirming this is genuinely global,
unclipped data, not anything Pakistan-specific.

## Why this sample is NOT usable as CHIP's climate source, as-is

1. **Only 7 days** (2025-01-01..07 in the full source; this reference keeps only day 1) — a
   one-week test pull, not a climatology or a usable historical record for any
   epi-week-aligned panel.
2. **Global extent, wastefully so.** Pakistan is approximately **60–78°E, 23–38°N** — a
   small fraction of the global N1280 grid each 100MB file covers. No spatial clipping was
   ever applied to the source.
3. **No precipitation variable — this is the critical gap.** The only three variables
   present are all temperature-family fields (2t, 2d, skt). There is **no rainfall/
   precipitation field anywhere in this dataset.** CHIP's flagship explainability path (per
   the architecture docs) is the causal chain **rainfall → standing water → dengue vector
   breeding → dengue case counts**. A climate source with temperature but no precipitation
   **cannot support that chain at all** — it's not a matter of resolution or date range,
   the variable simply does not exist in this data.

## Orchestrator decision on climate sourcing

Given gap (3) above, **the primary climate source for CHIP is Open-Meteo's ERA5 archive
API** (`archive-api.open-meteo.com`), not this GDEX/`ec.oper.an.sfc` pull — Open-Meteo's ERA5
archive does include precipitation, is queryable directly by lat/lon (no manual GRIB
clipping/reprojection needed), and covers arbitrary historical date ranges rather than a
fixed 7-day test window. **This `climate_sample/` directory is retained solely as a GRIB1
format reference** — e.g. for anyone who later needs to understand GRIB1 structure, ECMWF
parameter-table codes, or the N1280 grid, or if operational-analysis-grade (rather than
reanalysis-grade) temperature fields are ever independently wanted as a supplementary
source. It is not wired into any pipeline and should not be treated as ingestible data.
