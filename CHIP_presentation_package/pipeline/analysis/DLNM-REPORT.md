# Distributed lag non-linear model (DLNM): precipitation/temperature vs. dengue and malaria

**Replaces:** the KG's `CORRELATES_WITH "precipitation, 2-week lag (Spearman ρ +0.208)"` edge, built
from `lag_1w`…`lag_4w` in the old `gold_climate_panel.parquet`. Per
[`docs/GROUNDING-AUDIT.md`](../../docs/GROUNDING-AUDIT.md) §5/§5b, that window is structurally too
short to see the published rainfall→dengue lag (8–15 weeks in most literature), and per-lag
correlation on autocorrelated lags invites false positives. This report documents what was built
instead, run 2026-08-28.

**Code:** `pipeline/climate/build_climate_panel.py` (lag features, now 0–26w), `pipeline/analysis/
censored_fact.py` (rank-censoring join), `pipeline/analysis/dlnm.py` (the model). Outputs:
`dlnm_results.json` (machine-readable), `dlnm_lag_response_dengue_baseline.png`,
`dlnm_lag_response_dengue_censored.png`, `dlnm_lag_response_malaria.png`.

---

## 1. What changed upstream

`gold_climate_panel.parquet` was rebuilt: 46,720 rows (160 districts × 292 weeks, unchanged),
71 columns (was 25). `precip_sum_mm_lag_1w`…`lag_4w` and `temp_mean_lag_1w`…`lag_4w` are unchanged
in value; `lag_5w`…`lag_26w` are new for both variables, plus `precip_sum_mm_roll8w_sum` and
`_roll12w_sum` (the existing `roll4w_sum` is unchanged). Lags are computed per district ordered by
`week_start_date` (not the string epiweek id), so the 2020-W53→2021-W01 year boundary is handled
correctly — this was already true of the original code and was preserved.

## 2. Model specification

### 2.1 Cross-basis

There is no maintained Python equivalent of R's `dlnm` package, so the cross-basis is built by
hand, following Gasparrini's formulation (Gasparrini, Armstrong & Kenward 2010, *Distributed lag
non-linear models*, Statistics in Medicine 29(21):2224–2234; Gasparrini 2011, *dlnm: An R Package
for Distributed Lag Non-Linear Models*, J. Stat. Softw. 43(8)):

1. For each district-week, an **exposure history** `Q[t, l]` is extracted: the climate variable's
   value at lag `l = 0` (same week) through `l = 26` weeks.
2. An **exposure basis** — a natural cubic spline (patsy's mgcv-style `cr()`, knots placed at
   quantiles of the pooled exposure distribution) — with `ve` degrees of freedom.
3. A **lag basis** — the same spline family over `lag = 0..26`, `vl` degrees of freedom.
4. The **cross-basis** is the tensor product, summed over lag:
   `CB[t,(j,k)] = Σ_l  B_e(Q[t,l])[j] · B_l(l)[k]`.

**Degrees of freedom used:** precipitation (primary exposure) `ve=4, vl=4`; temperature (control —
the literature reports a fast, short-lag temperature effect that would otherwise confound the
precipitation surface) `ve=3, vl=3`.

**Identifiability fix (a real defect found and corrected, not just noted).** patsy's `cr()` basis
satisfies partition-of-unity — empirically verified, its `df` columns sum to exactly 1 for *any*
input value — so its column space contains the constant function. Building the cross-basis and
fitting it alongside an intercept (as a first attempt did) is exactly rank-deficient: measured
`matrix_rank` on the fitted design was **26 of 34** columns. The fix, applied here and standard in
GAM software (mgcv applies an equivalent identifiability constraint automatically; patsy has no
such mechanism, so it is implemented by hand in `dlnm.py::_constant_complement`): project the
constant direction out of each marginal basis via its orthogonal complement (`scipy`/`numpy` SVD
null-space of the all-ones vector) *before* the tensor product, reducing each `df`-column marginal
basis to `df-1` columns that provably cannot reproduce a constant. Re-verified: the resulting
design matrix (21 columns after this reduction, was 34) is **full rank** with condition number
≈205 (was 1.7×10¹⁷). The reduction is applied identically at fit time and at prediction time
(`crossbasis_row_at`), so predictions are unaffected in shape, only in numerical identifiability.
The same fix is applied to the long-term trend spline (§2.2), which showed the identical collinearity
with the intercept.

### 2.2 Seasonality and long-term trend

**This is the single most important control** (task brief) — dengue and rainfall both cycle
annually, so an unconstrained model would show spurious "association" at lags near 52 weeks
purely from comparing one monsoon to the next.

- **Seasonality:** 2 Fourier harmonics of day-of-year (`sin`/`cos` at 1× and 2× the annual
  frequency, 4 columns) — the standard approach in environmental time-series regression
  (Bhaskaran et al. 2013, *Time series regression studies in environmental epidemiology*, Int J
  Epidemiol 42(4):1187–1195). Harmonics are orthogonal to the constant over a full cycle by
  construction and did not need the §2.1 identifiability fix.
- **Trend:** a natural cubic spline (`df=4`, reduced to 3 identifiable columns per §2.1) of
  continuous time (weeks since the panel's start), capturing secular drift (reporting-system
  changes, multi-year trend) independent of the annual cycle.

### 2.3 Family and district handling

**Quasi-Poisson-equivalent:** a Poisson GLM (`statsmodels`), fit with **cluster-robust (sandwich)
covariance clustered by district** (`pcode`). Measured Pearson dispersion on the dengue
complete-case baseline is **189.8** (variance ≈190× the Poisson mean) — using a robust covariance
estimator is not optional here. A negative-binomial GLM was fit as a robustness check: it converged
(`alpha=4.15`) and improved AIC dramatically (9,400 vs. 108,995 for Poisson), corroborating the
overdispersion diagnosis; the *reported* lag-response surface still uses the Poisson-with-
cluster-robust-SE fit, per the module's stated FAMILY rationale, because the cross-basis
delta-method machinery is simplest to keep uniform across the baseline and the custom censored
model (§3), and the NB fit's own Hessian-based SEs were not usable (see §3.3).

District is handled via **cluster-robust SE, not fixed effects**: 160 district dummies would
consume nearly all residual degrees of freedom on a complete-case N as small as 1,417 (§4). This is
the standard middle ground in the applied DLNM literature when a full multilevel (GLMM) model with
a crossbasis isn't tractable — statsmodels has no maintained path for that combination.

## 3. Censoring

Per `docs/FINDING-rank-censoring.md`, dengue district-weeks are heavily rank-censored: NIH tables
publish only the top-N ("most frequently reported") categories, and a category absent from a
specific table is not evidence of zero — it is `[0, upper_bound]` interval-censored.

### 3.1 Baseline (complete-case) — reported as biased, not as ground truth

Fit only on `value_status IN ('reported', 'zero')`. This is a **complete-case analysis over a
range-truncated sample**: dengue only has a row here when the count was large enough to make the
source table's top-10. Estimates below are **not** presented as an unbiased effect size.

### 3.2 A defect found in the inherited censoring bound, and how it was worked around

Task 3 asks for a censored-likelihood approach exploiting `[0, upper_bound]`. Attempting this
surfaced a real problem with the `upper_bound` this project's rank-censoring logic
(`backend/app/data/build.py`, mirrored read-only in `pipeline/analysis/censored_fact.py` — backend
itself was not modified) currently produces: it is the **minimum value of any single
(district, category) cell anywhere in the table**. Measured directly: **522/522 (100%)** of NIH
tables contain at least one district reporting a literal 0 for *some* included category (a rare
syndrome absent from one district that week is enough), so the per-table minimum is always 0, and
`[0, upper_bound]` collapses to `{0}` for every rank-censored cell — asserting the true value is
exactly zero, which is not what "failed to rank top-10" means, and unusable for a censored
likelihood.

The actual top-N selection criterion is a **province-wide weekly total per category**, not a
per-cell value. `censored_fact.py` computes a second, non-degenerate bound (`upper_bound_v2`,
used only by this analysis, not written back to the gold panel): for each table, the minimum
category-total (summed across all districts in that table) among the categories that *did* make
the table. Any excluded category's own total must be below that threshold — a valid, if loose
(province-wide, not district-specific), upper bound. Measured on dengue: only **3/522 (0.6%)** of
table-thresholds are degenerate at 0 (median ≈206, mean ≈248) — usable.

### 3.3 Censored-likelihood model

Uses `value_status IN ('reported', 'zero', 'rank_censored')` (excludes `not_reported`, which
carries no bound at all), maximising a right-censored (Tobit-style) Poisson log-likelihood:

```
Σ_{reported,zero}  log Poisson(y; μ)
+ Σ_{rank_censored} log P(Y ≤ upper_bound_v2 | μ)      [= log Poisson-CDF(upper_bound_v2; μ)]
```

implemented as a custom MLE (`scipy.optimize.minimize`, L-BFGS-B) with an **analytic gradient**
(derived from the Poisson-CDF telescoping-sum identity `dF(x;μ)/dμ = -pmf(x;μ)`; see
`dlnm.py::fit_censored_poisson`), and a cluster-robust sandwich covariance built from the same
analytic per-row score. **Converged** (`CONVERGENCE: RELATIVE REDUCTION OF F <= FACTR*EPSMCH`) on
12,560 rows. Cites: [BMC Public Health 2014, comparison of under-reporting-correction
methods](https://link.springer.com/article/10.1186/1471-2458-14-147);
[censored/truncated surveillance regression](https://pubmed.ncbi.nlm.nih.gov/7787003/).

**Honesty caveat on this model's confidence intervals.** The censored model's lag-response CIs
(§4) are dramatically tighter than the baseline's (e.g. heavy-rain peak: baseline 1.06–1.63,
censored 1.323–1.328) — a far larger reduction than the ~9× sample-size increase (1,417→12,560)
would explain. The likely cause: `upper_bound_v2` is shared across every district within the same
NIH table/week, so rank-censored rows are correlated **by table-week**, not only by district; the
cluster-robust-by-district sandwich does not capture that correlation, and the BHHH
(outer-product-of-gradients) approximation to the curvature is a rougher approximation than
statsmodels' IRLS-based covariance used for the baseline. **The censored model's point estimates
(which closely reproduce the baseline's bimodal shape and peak lags) are the meaningful result;
its nominal 95% CIs are likely anti-conservative and should not be read as precise.** A per-table
cluster or a bootstrap over tables would be the correct fix and is future work, not attempted here
given the session's scope.

### 3.4 Malaria: censoring not material

Malaria rank-censoring is negligible (2 of 12,812 joinable district-weeks — 0.02%; 12,520 of 12,812,
97.7%, are `reported`/`zero`). The censored-likelihood model was **not** run for malaria — the
baseline complete-case already covers effectively the whole panel, so the correction would not
change the estimate.

## 4. Effective sample size

| Disease | Joinable district-weeks (climate + full 26w lag history) | Districts | Baseline complete-case N (`reported`/`zero`) | Rank-censored | Censored-model N | `not_reported` (always excluded) |
|---|---:|---:|---:|---:|---:|---:|
| Dengue | 12,860 | 145 | **1,417 (11.0%)** | 11,143 (86.7%) | 12,560 (97.7%) | 300 (2.3%) |
| Malaria | 12,812 | 135 | **12,520 (97.7%)** | 2 (0.02%) | not run (unnecessary) | 290 (2.3%) |

For dengue, the complete-case baseline retains **11% of the eligible panel**; the censored
likelihood recovers 88 further percentage points of it via the interval information, leaving only
the genuinely-uninformative `not_reported` rows (2.3%) excluded. Date range both diseases:
2021-07-05 to 2026-05-11 (dengue) / 2026-03-16 (malaria). 145/160 gazetteer districts have any
dengue observation across the whole span; the baseline model uses 140 of those (5 districts
contribute rank-censored information only, never a `reported`/`zero` row).

## 5. Fitted lag–response surface

RR relative to a within-sample dry reference (empirical 5th percentile of weekly precipitation,
≈2mm for dengue / similar for malaria), by lag and by exposure level (labels name the mm value
actually used). Selected lags shown; full 0–26w surface for all three exposure levels is in
`dlnm_results.json`.

### 5.1 Dengue — baseline (complete-case, biased, N=1,417)

| Lag (wk) | Moderate rain (35mm) | Heavy rain (85mm) | 90th pct (32.9mm) |
|---|---|---|---|
| 0  | 1.03 (0.84–1.26) | 0.94 (0.60–1.48) | 1.03 (0.83–1.27) |
| 4  | 1.03 (0.91–1.17) | 1.16 (0.86–1.58) | 1.03 (0.91–1.16) |
| 8  | 1.06 (0.88–1.28) | **1.31 (1.02–1.68)** | 1.05 (0.87–1.26) |
| **9**  | 1.08 (0.88–1.31) | **1.31 (1.06–1.63)** ← peak | 1.06 (0.87–1.29) |
| 12 | 1.13 (0.91–1.41) | 1.24 (1.08–1.42) | 1.12 (0.89–1.40) |
| **15** | **1.16 (0.92–1.48)** ← peak | 1.10 (0.79–1.54) | **1.16 (0.91–1.48)** ← peak |
| 18 | 1.13 (0.91–1.42) | 0.98 (0.63–1.52) | 1.14 (0.91–1.42) |
| 22 | 0.98 (0.87–1.11) | 0.88 (0.64–1.20) | 0.99 (0.87–1.12) |
| 26 | 0.79 (0.62–1.02) | 0.81 (0.48–1.34) | 0.80 (0.62–1.03) |

**Peak lag: heavy rain (85mm) → 9 weeks, RR 1.31 (95% CI 1.06–1.63)**, statistically distinguishable
from 1. **Moderate rain (35mm) → 15 weeks, RR 1.16 (95% CI 0.92–1.48)**, not statistically
distinguishable from 1 at α=0.05 in this small, biased complete-case sample.

### 5.2 Dengue — censored-likelihood (N=12,560; point estimates trusted, CIs anti-conservative — §3.3)

| Lag (wk) | Moderate rain (35mm) | Heavy rain (85mm) | 90th pct (32.9mm) |
|---|---|---|---|
| 0  | 1.01 | 1.01 | 1.01 |
| 4  | 1.05 | 1.21 | 1.04 |
| 8  | 1.09 | 1.33 | 1.07 |
| **9**  | 1.10 | **1.33 ← peak** | 1.09 |
| 12 | 1.13 | 1.25 | 1.12 |
| **14** | **1.15 ← peak** | 1.16 | **1.14 ← peak (also lag 15, tied)** |
| 18 | 1.11 | 0.98 | 1.11 |
| 22 | 0.97 | 0.85 | 0.98 |
| 26 | 0.81 | 0.75 | 0.82 |

**Peak lag: heavy rain → 9 weeks (RR 1.33), moderate rain → 14 weeks (RR 1.15)** — within one week
of the baseline's 9/15, on ~9× more data. This cross-model agreement on the *shape and peak
location* (despite the two models using different subsets and a different likelihood) is the
strongest evidence in this analysis that the bimodal structure is real rather than a small-sample
artefact — even though the censored model's own CI widths should not be taken at face value.

### 5.3 Malaria — baseline (near-complete-case, N=12,520)

| Lag (wk) | Moderate rain (35mm) | Heavy rain (85mm) | 90th pct (33.1mm) |
|---|---|---|---|
| 0  | 1.02 (0.94–1.11) | 0.88 (0.80–0.97) | 1.03 (0.94–1.12) |
| 6  | 0.97 (0.92–1.03) | 1.02 (0.97–1.08) | 0.97 (0.92–1.03) |
| **12** | 1.01 (0.93–1.10) | **1.08 (1.00–1.17)** ← peak | 1.01 (0.93–1.09) |
| **18** | **1.06 (0.99–1.13)** ← peak | 1.05 (0.98–1.13) | **1.06 (0.99–1.13)** ← peak |
| 24 | 0.98 (0.93–1.05) | 1.02 (0.96–1.08) | 0.98 (0.93–1.04) |
| 26 | 0.95 (0.87–1.03) | 1.01 (0.93–1.10) | 0.95 (0.87–1.03) |

All malaria peak RRs are close to 1 (1.06–1.08) with confidence intervals that touch or straddle 1
throughout almost the entire curve. **Malaria shows no statistically robust precipitation-lag
effect in this data at any point in the 0–26 week window.** This is reported as a negative result,
not tuned away. Two honest candidate explanations: (a) malaria in these surveillance data is
dominated by *P. vivax*, which relapses from a hypnozoite reservoir largely independent of
concurrent rainfall, unlike dengue's tight vector-breeding dependence; (b) at Pakistan's
district-week resolution with a Poisson dispersion of **1,202** (six times higher than dengue's
190 — malaria case counts are far noisier relative to their mean), the signal-to-noise ratio may
simply be too low for this design to detect a real but smaller effect. The negative-binomial
robustness check did **not** converge for malaria (reported honestly, not silently substituted);
the cluster-robust Poisson SEs remain the primary, valid inference tool here regardless.

## 6. Comparison against the published literature

| Source | Claim | CHIP (this run) |
|---|---|---|
| [India, PMC6518529](https://www.ncbi.nlm.nih.gov/pmc/articles/PMC6518529/) | rainfall lag 8–15 weeks, peak RR at 60mm / 12-week lag | **Both arms (9wk, 15wk) bracket the India study's 12-week peak almost exactly** |
| [Spectral analysis, arXiv 1611.05741](https://arxiv.org/pdf/1611.05741) | mean lag ≈9 weeks | **Heavy-rain arm peaks at exactly 9 weeks** |
| [Pakistan 2006–2017, BMC Public Health](https://bmcpublichealth.biomedcentral.com/articles/10.1186/s12889-020-08846-8) | 1–2 months (≈4–8 weeks) after heavy rainfall | Close — CHIP's heavy-rain peak (9wk) is one week outside this range; same country, later years, different data source (NIH vs. this study's own surveillance) |
| [Bangkok DLNM](https://link.springer.com/article/10.1186/s12889-025-25420-2) | **bimodal**: >70mm at 1–5wk, 20–50mm at 10–20wk | **Bimodal structure replicated directionally** (heavy rain peaks earlier than moderate rain, both models agree), but **CHIP's heavy-rain arm peaks at 9 weeks, not 1–5** |

**Overall: strong agreement on the central published range (8–15 weeks) and on the qualitative
bimodal shape (heavy rain acts sooner than moderate rain); disagreement on where exactly the
"short" arm sits** — Bangkok's heavy-rain peak (1–5wk) is a genuinely fast, direct
container-filling response, whereas CHIP's "heavy rain" arm still peaks at 9 weeks, closer to the
literature's *typical* single-peak estimate than to Bangkok's fast arm. Most likely explanations,
in order of plausibility:

1. **Different exposure operationalisation.** Bangkok's bins are almost certainly built from daily
   rainfall events; CHIP's "heavy rain" (85mm) is a *weekly sum*, a coarser, slower-varying signal
   that structurally cannot show a same-week or 1-week response the way a daily-event bin can —
   the fastest true signal here is bounded below by the weekly aggregation itself, which likely
   also explains why CHIP's lag-0 RRs are all ≈1 (no instantaneous effect is representable at
   weekly grain).
2. **Reporting delay stacks on top of the biological lag.** NIH IDSR district tables are a
   *published bulletin*, with its own compilation/dissemination delay on top of case-detection and
   care-seeking delay, unlike Bangkok's presumably more direct clinical/laboratory feed. This would
   shift every peak later by some constant, which is consistent with CHIP's peaks landing a few
   weeks later than Bangkok's fast arm while still matching the single-peak literature (India,
   spectral analysis) closely.
3. **Real ecological/climatic difference** (monsoon dynamics, container ecology, Aedes population
   dynamics) between Bangkok and Pakistani districts cannot be ruled out, but is a weaker
   explanation given how closely CHIP's peaks track the *other* literature (India, spectral, which
   are not Bangkok-specific either).

Temperature was included as a cross-basis control (`ve=3, vl=3`) per the literature's fast, short
temperature-lag claim, but was not the focus of this report; its fitted coefficients are in
`dlnm_results.json` for anyone who wants to extend this analysis.

## 7. What this replaces in the KG

The KG's dengue `CORRELATES_WITH` edges should be updated to cite the peak lag and RR from §5
(with the §3.3/§4 caveats attached) instead of the window-limited ρ=+0.208 at 2 weeks — that
number was measured on a 4-week-max window that could not see either arm of the structure found
here, on a censoring-blind complete-case sample. This report does not modify the KG or backend
(out of scope for this task); `dlnm_results.json` is the machine-readable handoff for whoever does.

## 8. Where this could be strengthened next (explicitly out of scope here)

- Cluster the censored-model's robust SEs by **NIH table** (or bootstrap over tables), not just
  district, to fix the anti-conservative CIs noted in §3.3.
- A joint temperature × precipitation interaction surface (currently additive: two separate
  cross-bases, no cross-term).
- Extend to other diseases with adequate coverage (e.g. typhoid, AWD) if their censoring profile
  turns out to resemble malaria's rather than dengue's — not attempted here per the task's explicit
  instruction not to mass-fit across all 39 categories.
