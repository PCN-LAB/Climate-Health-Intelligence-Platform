# Finding: censoring-aware recompute of the climate <-> dengue association

**Supersedes:** the Spearman rho=+0.208 (precipitation, lag 2w) and rho=+0.253 (temperature, lag 4w) figures in `docs/FINDING-rank-censoring.md` and hard-coded in `backend/app/modules/graph/service.py`'s `CORRELATES_WITH` edges.

**Method:** `pipeline/analysis/censored_correlation.py` -- interval-censored (Tobit-style) maximum likelihood on log1p(dengue count), treating NIH district-weeks where dengue fell outside that week's top-N reporting table as bounded in `[0, upper]` rather than dropping them. Standard errors and p-values come from a 300-resample cluster bootstrap over districts. See the module docstring for the full method and its known limitation (the per-district upper bound is an approximation of the true province/national rank cutoff).

---

## Precipitation, lag 2w

- Sample: **1023 exact** + **10905 rank-censored** district-weeks across **99 districts** (old analysis used only the exact rows).
- Old published number: rho = **+0.208**
- Naive Spearman recomputed on this script's exact-only rows (sanity check against the old number): rho = **+0.147** (p=2.5e-06)
- Same MLE model, exact-only (isolates model-form vs censoring-awareness): standardized beta1 = **+0.280**
- **Full censoring-aware fit: standardized beta1 = +0.037**, 95% CI [-0.005, +0.085], bootstrap p = 0.0733 (n_boot=300, 35.0s)

## Temperature, lag 4w

- Sample: **1023 exact** + **10905 rank-censored** district-weeks across **99 districts** (old analysis used only the exact rows).
- Old published number: rho = **+0.253**
- Naive Spearman recomputed on this script's exact-only rows (sanity check against the old number): rho = **+0.125** (p=6.3e-05)
- Same MLE model, exact-only (isolates model-form vs censoring-awareness): standardized beta1 = **+0.357**
- **Full censoring-aware fit: standardized beta1 = +0.134**, 95% CI [+0.074, +0.203], bootstrap p < 0.00333 (n_boot=300, 36.1s)

## Verdict

- **Precipitation**: is NOT statistically distinguishable from zero once rank-censored district-weeks are properly included -- the old rho appears to have been inflated by only ever measuring the high tail of dengue counts.
- **Temperature**: remains a statistically real association after correcting for rank censoring, though smaller than the old figure.

This directly contradicts the assumption in `docs/FINDING-rank-censoring.md` that "the true association is likely stronger than these numbers" for *every* predictor -- that assumption holds for one predictor here and not the other. Selection bias from truncation does not have a predictable direction once the excluded values are mostly near zero rather than uniformly distributed; it has to be measured, not assumed.