# Finding: NIH district tables are rank-censored — absence is NOT zero

**Date:** 2026-08-17 · **Status:** verified by measurement · **Severity: high — affects the data model, the KG, and every analysis**

---

## The observation

NIH IDSR district tables carry a caption that says what they are, and it has been taken too
lightly:

> **Table 2: District-wise distribution of *most frequently reported* suspected cases during
> Week 05, Sindh.**

Measured across the 517 NIH district-grain tables in `gold_disease_panel.parquet`:

| # categories in table | tables |
|---:|---:|
| 10 | **409** |
| 11–15 | 45 |
| 16–20 | 39 |
| 21–36 | 22 |
| 7–9 | 7 |

**409 of 517 tables (79%) contain exactly ten disease columns.** These tables are a **top-10
ranking**, not a census of the reporting vocabulary. Corroboration: Dengue appears in only
**62 of 517 NIH district tables (12.0%)**, despite being a nationally notifiable disease that is
under surveillance every week of every year.

## Why this matters

There is a **fourth missing-data state** that the panel does not currently represent, and it is not
the same as any of the three we already handle:

| State | Meaning | Panel representation |
|---|---|---|
| `reported` | a number was published | row with value |
| `zero` | published as literally 0 | row with value 0 |
| `not_reported` | published as `NR` | row, value null, status `not_reported` |
| **rank-censored** | **the disease was under surveillance but did not make this table's top-N** | **no row at all** |

A rank-censored cell is **interval-censored**, not missing at random: the true value lies somewhere
in `[0, value_of_the_lowest_ranked_disease_in_that_table]`. We know a genuine upper bound. That is
real information, and it is currently thrown away.

### The failure mode this creates

Any consumer that reads the panel and treats "no row" as zero — a `LEFT JOIN … COALESCE(value, 0)`,
a pivot with `fill_value=0`, a choropleth rendering blanks as light-colored — will systematically
understate every low-incidence disease, and will do so **non-randomly**: the bias is largest exactly
where a disease is emerging from low baseline, which is precisely the signal an early-warning
platform exists to detect.

### It also attenuates the climate–health correlations

Measured on the joinable dengue subset (1,304 district-weeks, 141 districts):

| Predictor | Spearman ρ vs dengue cases |
|---|---|
| precipitation, same week | +0.167 |
| precipitation, **lag 2w** | **+0.208** |
| precipitation, lag 3w | +0.131 |
| precipitation, 4-week rolling sum | +0.194 |
| mean temperature, **lag 4w** | **+0.253** |

The lag structure is biologically coherent — rainfall leads by ~2 weeks (container filling →
larval development → biting adults) and temperature by ~4 weeks (development rate). But these
coefficients are computed on a **range-truncated sample**: dengue only appears in the data when it
was large enough to rank top-10, so the low-dengue weeks are absent. Truncating the range of the
dependent variable attenuates rank correlation. **The true association is likely stronger than
these numbers**, and they should not be quoted as the platform's measured effect size until
censoring is handled.

## Required changes

1. **Represent it explicitly.** For each (district, epiweek, table) emit the *censoring context*:
   the set of categories that table ranked, and the minimum reported value in it (the upper bound).
   Any category in the source's vocabulary but absent from that table is `rank_censored` with that
   upper bound.
2. **The KG needs a distinct class.** `chip:ReportingGap` (used for `NR`) is the wrong class:
   `NR` means the district failed to report, whereas rank-censoring means the district *did* report
   and the *publication* truncated. These are different epistemic states with different causes.
   Suggest `chip:RankCensoredObservation` carrying `chip:upperBound` and
   `chip:censoringRank` — this is squarely within the architecture's own epistemic-status discipline.
3. **Never `COALESCE(value, 0)`** anywhere in the serving layer or analytics.
4. **Analytics must use censoring-aware methods** (Tobit / interval regression, or restricting to
   district-weeks where the category was in-table) rather than naive correlation on observed rows.
5. Prefer **DHIS and PITB-DSS** for dengue-specific work in Punjab — they are not top-N truncated
   in the same way, and PITB additionally carries the entomological middle of the causal chain.

## Aside: surface-form normalization is visibly incomplete

Directly observable in the top-20 NIH category list, the same category appears under multiple
spellings that are currently counted separately:

- `AD (Non- Cholera)` 8,924 · `AD (non- cholera)` 2,351 · `AD (Non-Cholera)` 1,495
- `AWD (S. Cholera)` 2,221 · `AWD (S.Cholera)` 2,070
- `AVH (A & E)` 2,368 · `AVH (A&E)` 2,290
- `ALRI < 5 years` 11,800 · `ALRI <5 Years` 2,690

This is the 553-distinct-`category_raw` vs ~185-mapped-surface-form shortfall in concrete form.
Normalization must be whitespace- and punctuation-insensitive; splitting one category across
spellings both undercounts it and inflates the apparent size of the reporting vocabulary.
