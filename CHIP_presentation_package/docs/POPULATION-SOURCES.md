# District population sourcing (`geo/district_gazetteer.csv`)

Added 2026-08-28 for CLAUDE_TASK_SPECIFICATION.md §2 Issue D / §3 Step 2 task 3
(population normalisation, `rate_per_100k`). Three columns were added to
`geo/district_gazetteer.csv`: `population`, `population_census_year`,
`population_source`. **No population was invented or estimated.** Where a
district could not be sourced with confidence, the three columns are left
blank (never a guessed number, never 0) — a blank means "unknown", exactly
like the platform's `not_reported` tri-state elsewhere; a fabricated
denominator would silently corrupt every `rate_per_100k` computed against it.

## Coverage

**159 / 164 districts have a real population figure. 5 are blank.**

- `population_source = PBS-2023`: Pakistan Bureau of Statistics, 7th
  Population and Housing Census (2023), district-wise results —
  `https://www.pbs.gov.pk/census-2017-district-wise` /
  `https://www.pbs.gov.pk/sites/default/files/population/2023/tables/...`.
  Used wherever PBS published a 2023 district figure (144 of the underlying
  170-district Wikipedia table rows). This is the preferred/default source.
- `population_source = PBS-2017`: PBS 6th Population and Housing Census
  (2017) — `https://www.pbs.gov.pk/sites/default/files/DISTRICT_WISE_CENSUS_RESULTS_CENSUS_2017.pdf`.
  Used only where PBS has not (yet) published a separate 2023 figure for
  that specific administrative unit (mostly Azad Kashmir, which PBS's
  national census does not cover in either year, plus a few Balochistan/KP
  districts — see per-district notes below).
- `population_source = GB-PND-2024`: Gilgit-Baltistan Planning &
  Development Department, *"GB at a Glance 2024"* (June 2025), Statistical
  & Research Cell — `https://portal.pnd.gog.pk/Content/Files/Reports/GB%20at%20a%20Glance%202024_250354808.pdf`.
  **Not a PBS census figure** — Gilgit-Baltistan is outside PBS's national
  census entirely (same as Azad Kashmir); this is GB's own government
  statistical publication, the best available source for GB districts. Used
  for 9 of 14 GB districts, cross-checked as internally consistent across
  independently-edited Wikipedia district articles that all cite the same
  report. The primary PDF itself could not be independently re-verified at
  build time: the source portal has a DNS resolution failure, and the
  Wayback Machine's own capture of the PDF is truncated at exactly 5,242,880
  bytes (of a reported 14,961,743-byte original) and will not parse as a
  valid PDF. The figures were taken as reported by Wikipedia's citation of
  that report; flagged here rather than presented as independently verified.

## Extraction method

`geo/district_gazetteer.csv`'s 164 `district_en` names were matched against
a 170-row population table scraped from the raw wikitext of
`en.wikipedia.org/wiki/Districts_of_Pakistan` (`action=raw`, section "List of
all districts by population over the years"), which itself cites the PBS
2017 and 2023 district-wise result PDFs. Name aliasing handled spelling
variants (`Killa Abdullah` → `Qila Abdullah`, `Leiah` → `Layyah`, `Batagram` →
`Battagram`, `D. I. Khan` → `Dera Ismail Khan`, Karachi's `Central/East/
South/West Karachi` → `Karachi Central/East/South/West`, `Korangi Karachi` →
`Korangi`, `Malir Karachi` → `Malir`, etc.) and one genuine cross-province
name trap flagged in project memory: the gazetteer's Azad Kashmir district
**"Jhelum Valley" is Wikipedia's "Hattian Bala"** (Hattian Bala is the
current official name; Jhelum Valley was the original name at creation).
Where PBS published no 2023 figure for a matched district, its 2017 figure
was used instead (documented via `population_census_year`).

GB districts, Islamabad, and the districts absent from the big historical
table (Lehri, Shaheed Sikandarabad/Surab, the South Waziristan family, Hub)
were resolved individually against each district's own Wikipedia infobox —
see per-district notes below.

## Per-district notes (blanks and non-obvious resolutions)

- **`PK311` Darel, `PK312` Tangir, `PK313` Gupis-Yasin, `PK314` Rondu — left
  blank.** Their Wikipedia infobox population figures cite a UNOSAT
  *"Satellite detected water extents"* spreadsheet (a flood-mapping
  dataset) as the source — that cannot legitimately be a population figure;
  this is a Wikipedia citation error, not a real source. The primary GB P&D
  report (used for the other 9 GB districts, below) could not be
  independently fetched to find a real number for these four (see
  "Coverage" above). Rather than reproduce an apparently-fabricated figure,
  these are left blank.
- **`PK213A` Surab (provisional child of `PK213` Khuzdar) — left blank,
  genuinely ambiguous, not merely unsourced.** NIH IDSR bulletins report a
  "Surab" reporting unit distinct from Khuzdar (`geo/district_crosswalk.csv`
  documents it as "provisional child district of Khuzdar"). But the only
  sourceable **"Surab District"** on the public record is a different,
  unrelated administrative district in Kalat Division — formerly named
  **Shaheed Sikandarabad District**, split from Kalat District in 2017 —
  which this gazetteer already carries separately as `PK233` (see next
  bullet). Assigning that district's population to `PK213A` here would
  double-count it under two pcodes for two different real places that
  happen to share a name. Left blank rather than guess which (if either)
  the NIH "Surab" rows actually refer to geographically.
- **`PK233` Shaheed Sikandarabad = 279,038 (PBS 2023).** Per
  `en.wikipedia.org/wiki/Surab_District`: *"Surab District formerly
  (Shaheed Sikandarabad District)"* — a straight rename, not a split. PBS's
  2023 "Surab District" figure is used directly.
- **`PK217A` Hub = 382,885 (PBS 2023); `PK217` Lasbela = 680,977 (PBS
  2023).** Hub District was bifurcated from Lasbela in 2022 and, unlike the
  four blanked GB districts above, has its own independently-published PBS
  2023 census figure (not a guess or a split of Lasbela's total) — used
  directly. Lasbela's own PBS 2023 figure already excludes Hub's area, so
  the two numbers do not double-count each other.
- **`PK530` South Waziristan = 888,675 (PBS 2023); `PK530A` South
  Waziristan Upper = 367,364 (PBS 2017); `PK530B` South Waziristan Lower =
  307,851 (PBS 2017).** South Waziristan administratively split into Upper/
  Lower on 13 April 2022, but `geo/district_crosswalk.csv` still maps the
  pre-split abbreviation `"SWA"` used in older/undesignated NIH bulletins to
  the parent pcode `PK530` — so the parent code is still live in the served
  data, not merely historical. PBS's 2023 census nonetheless published South
  Waziristan as **one combined district table** (confirmed independently via
  both the Wikipedia infobox and citypopulation.de, which agree exactly:
  1998=429,841, 2017=675,215, 2023=888,675) despite the administrative
  split, so `PK530`'s 2023 figure is genuine PBS output, not a
  double-published aggregate that also appears attached to the two child
  codes. No separate 2023 PBS figure exists yet for Upper/Lower
  individually — their 2017 figures (which do sum to the 2017 parent total:
  367,364 + 307,851 = 675,215) are tehsil-level reaggregations of the single
  2017 census, cited in each district's own Wikipedia infobox, not this
  project's own arithmetic split.
- **`PK218` Lehri = 118,046 (PBS 2017).** No PBS 2023 district-wise table
  entry was found for Lehri (split from Sibi); PBS's 2017 figure (via
  Lehri District's Wikipedia infobox, citing the archived
  `DISTRICT_WISE_CENSUS_RESULTS_CENSUS_2017.pdf`) is used, flagged via
  `population_census_year=2017`.
- **`PK306` Hunza = 65,497 (GB-PND-2024), not the 2017 figure.** The large
  Wikipedia historical-series table shows an internally-inconsistent
  243,324 for "Hunza" in 2017 — almost certainly the undivided pre-2015
  Hunza-Nagar District total misfiled under Hunza alone (Hunza and Nagar
  were one district until 2015). The individual Hunza District page's more
  recent GB-P&D-sourced 2023 figure was used instead for consistency with
  the other 9 sourced GB districts.
- **`PK729` West Karachi.** `geo/district_gazetteer.csv`'s geometry (OCHA
  COD-AB v01, `valid_on 2022-09-09`) has six Karachi districts (Central,
  East, Korangi, Malir, South, West) with no separate "Keamari" polygon,
  even though Keamari was administratively split from Karachi West around
  2020. The population figure used here is PBS's **"Karachi West"** census
  unit as published — if the COD-AB v01 "West Karachi" polygon still spans
  what is now Keamari's territory (unverified — a geometry question outside
  this file's scope), this figure understates the true population inside
  that polygon. Flagged here for whoever owns `geo/pakistan_districts_web.geojson`
  boundary reconciliation.
- **`PK401` Islamabad = 2,363,863 (PBS 2023).** Islamabad Capital
  Territory, treated as a single-district "province" in this gazetteer;
  ordinary PBS 2023 census figure.

## Raw working files

The scraped/matched intermediate CSVs and the raw wikitext pull used to
build this are kept at
`/home/usaid/.claude/jobs/70b42e93/tmp/{districts_pk_raw.wiki,wiki_pop_raw.csv,population_final.csv,population_notes.txt}`
for anyone who wants to re-derive or spot-check a figure; not committed into
the repo proper since they're scratch/derivation artifacts, not source data.
