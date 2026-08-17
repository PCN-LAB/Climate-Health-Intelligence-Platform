# CHIP climate pipeline

Builds the district x epi-week climate panel that feeds CHIP's climate-health
analytics (in particular the rainfall -> standing water -> Aedes breeding ->
dengue causal chain, and heat-stress indicators).

## Source decision: Open-Meteo ERA5 archive, not the local GRIB sample

The only climate data present on this machine outside of this pipeline is
`/home/usaid/Desktop/weather/`: 7 days of global ECMWF forecast GRIB files with
variables `2t` (2m temperature), `2d` (2m dewpoint) and `skt` (skin temperature)
only. Two disqualifying problems for CHIP:

1. **No precipitation variable at all.** CHIP's flagship causal narrative is
   heavy rainfall -> standing water -> *Aedes* mosquito breeding -> dengue
   transmission. Without precipitation there is no way to build that feature,
   full stop.
2. **7 days of coverage.** The disease surveillance corpus this platform joins
   against spans roughly 2022-2026. Seven days of forecast data cannot support
   a multi-year epidemiological panel, and forecast GRIB is not analogous to a
   historical reanalysis in any case (different purpose, different accuracy
   characteristics).

Instead this pipeline uses the **Open-Meteo Historical Weather (ERA5 archive)
API**, `https://archive-api.open-meteo.com/v1/archive`. It is:

- Free and keyless for non-commercial use.
- Daily-resolution, derived from ECMWF ERA5 / ERA5-Land reanalysis, available
  back to 1940 — comfortably covers the 2021-01-01 to 2026-07-31 window this
  pipeline fetches (one year of lead-in before the disease corpus starts, for
  lag-feature construction).
- Directly exposes `precipitation_sum` as a daily variable, which is exactly
  what the dengue causal chain needs.

This was verified working from this machine before building the pipeline
around it; see the exact call in `fetch_era5.py`'s docstring.

## Licensing / attribution (Open-Meteo)

Per https://open-meteo.com/en/licence and https://open-meteo.com/en/pricing
(checked 2026-08-17):

- **API data licence:** Creative Commons Attribution 4.0 International
  (CC BY 4.0). Free to share and adapt, **attribution required**: give
  appropriate credit, link to the licence, and indicate if changes were made.
  Open-Meteo's suggested attribution, to be shown anywhere the data is
  displayed in CHIP (dashboards, reports, API docs):

  > Weather data by [Open-Meteo.com](https://open-meteo.com/)

- **Free tier is for non-commercial use only.** Commercial use of CHIP (or any
  commercial redistribution of this data) requires a paid Open-Meteo
  subscription and API key (`customer-api.open-meteo.com`) — see
  https://open-meteo.com/en/pricing. This pipeline uses the free, keyless
  tier and CHIP is a research/public-health platform; if CHIP is ever
  commercialized, revisit this before shipping.
- **Free-tier rate limits** (as published on the pricing page): 600
  calls/minute, 5,000/hour, 10,000/day, 300,000/month, no uptime guarantee.
  Open-Meteo's own FAQ notes that a single HTTP request can be weighted as
  *more* than one call against these limits when it spans many locations,
  many variables, or a long date range — consistent with a 429
  ("Minutely API request limit exceeded") observed during manual testing of a
  20-location/6-variable/5.5-year batch. `fetch_era5.py` is deliberately
  conservative (batch size 10, 2s delay between batches, exponential backoff
  on 429/5xx) to stay well under these limits for what is a one-time
  historical backfill of ~160 districts.
- Underlying reanalysis: ERA5 / ERA5-Land from the Copernicus Climate Change
  Service (C3S) / ECMWF, itself carrying its own attribution requirements
  (see the "Data Sources" section of the Open-Meteo licence page); Open-Meteo
  re-publishes it under the CC BY 4.0 terms above.
- Open-Meteo also encourages citing: Zippenfenig, P. (2023). *Open-Meteo.com
  Weather API* [Computer software]. Zenodo. https://doi.org/10.5281/ZENODO.7970649

## Pipeline

```
pipeline/climate/
  fetch_era5.py          # step 1: district-centroid daily fetch, cached + resumable
  build_climate_panel.py  # step 2: aggregate daily cache -> district x epiweek gold panel
  cache/<pcode>.json      # one file per district: full daily series 2021-01-01..2026-07-31
  logs/fetch_log.jsonl    # append-only log of every API call, retry, and failure
  cache/_manifest.json    # summary written at the end of each fetch_era5.py run
```

Output lands in `pipeline/gold/`:

```
pipeline/gold/
  gold_climate_panel.csv
  gold_climate_panel.parquet
  CLIMATE-REPORT.md
```

## Re-running

```bash
cd /home/usaid/Desktop/CHIP_full
.venv/bin/pip install requests pandas pyarrow shapely geopandas epiweeks   # once
.venv/bin/python pipeline/climate/fetch_era5.py        # resumable — safe to Ctrl-C and rerun
.venv/bin/python pipeline/climate/build_climate_panel.py
```

`fetch_era5.py` skips any district that already has a valid cache file, so
re-running after an interruption (or to pick up newly-added districts in the
gazetteer) only fetches what's missing — it never re-downloads completed
districts and never fabricates data for districts that failed to fetch (those
rows are simply absent from the daily cache and therefore from the weekly
panel, rather than being interpolated or invented).

To force a full refetch (e.g. after Open-Meteo updates ERA5 or you change the
variable list/date range), delete `pipeline/climate/cache/*.json` first.

### Centroids

District centroids come from `geo/district_gazetteer.csv` (produced by a
separate gazetteer-building step; source: OCHA HDX COD-AB Pakistan v01). If
that file is ever missing, the documented fallback is `representative_point()`
(not `.centroid`) on `geo/pakistan_districts.geojson`, via geopandas/shapely —
`representative_point()` is guaranteed to fall inside the polygon, which
matters for concave and coastal districts (e.g. Gwadar, Thatta) where a true
centroid can land in the sea.

### Epi-week convention

Weeks are WHO/ISO, Monday-start (week 1 contains the year's first Thursday),
per ADR-008 (`docs/architecture_v1/architecture/adr/008-epiweek-convention.md`),
implemented via the `epiweeks` package with `system="iso"`. This must stay in
lockstep with whatever the disease panel uses — if ADR-008's open validation
item (OQ-1) ever flips the platform default to MMWR/CDC, this pipeline needs
the same flip.
