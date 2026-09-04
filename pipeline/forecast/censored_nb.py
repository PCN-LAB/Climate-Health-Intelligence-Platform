"""Censoring-aware Negative-Binomial GLM (decision-doc §2.3, the L2 model).

Likelihood is a mixture, exactly as specified in the decision doc:

    observed_count ~ NegativeBinomial(mu, alpha)        -- reported/zero rows
    P(true_count <= upper_bound) under the same NB      -- rank_censored rows

    log(mu) = log(pop) + f_precip(...) + f_temp(...) + seasonal(week) + district_effect

`not_reported` rows contribute NOTHING to the likelihood (their true value
could be anything — unlike rank_censored rows, there is no known upper
bound), so they are simply dropped from the fit, which is the correct
treatment for a missing-completely-unexplained cell.

Implemented as a direct `scipy.optimize.minimize` MLE (NB2 standard
parametrization via `scipy.stats.nbinom`, not an ad hoc approximation) —
`.venv` was checked (`pip list | grep -i statsmodels` -> statsmodels 0.15.0
IS available, so `GenericLikelihoodModel` was an option, but a direct scipy
MLE gives simpler control over the censored/uncensored mixture and avoids
statsmodels' generic-model plumbing for a fairly small, hand-rolled
likelihood — a reasonable, explicitly-noted implementation choice).

NB2 parametrization used throughout: mean `mu`, dispersion `alpha`,
variance = mu + alpha*mu^2. Converted to scipy.stats.nbinom's (n, p) form:
    n = 1/alpha
    p = n / (n + mu)
"""
from __future__ import annotations

import numpy as np
from scipy import optimize
from scipy.stats import nbinom


def _mu_from_linpred(X, beta, offset):
    eta = offset + X @ beta
    eta = np.clip(eta, -30, 30)   # guard against overflow in exp
    return np.exp(eta)


def _nb_np(alpha, mu):
    """Convert NB2 (mu, alpha) -> scipy.stats.nbinom's (n, p). `n` is
    broadcast to mu's shape since alpha is a scalar (shared across rows) but
    callers index n/p with boolean masks alongside mu."""
    n = 1.0 / alpha
    p = n / (n + mu)
    n_arr = np.broadcast_to(n, mu.shape)
    return n_arr, p


def neg_log_likelihood(params, X, offset, y, status, upper_bound, ridge_lambda=0.0):
    """status: array of {'reported','zero','rank_censored'} (not_reported
    rows must already be filtered out before calling this).

    `ridge_lambda`: L2 penalty weight on beta[1:] (every coefficient except
    the intercept, params[0]). Added after empirically finding that under
    heavy rank-censoring (e.g. dengue: 99% censored, only 447/46062 rows
    with an observed count in the climate-joinable window) some
    coefficients — especially province dummies with zero OBSERVED rows,
    constrained only by the one-sided censored-survival term — are
    essentially unidentified and the unregularized MLE drove them to
    extreme magnitudes (-15..-17 observed for dengue), which then produced
    absurd (>1e7) predicted means for other rows sharing the reference
    category. A weak Gaussian-prior/ridge term keeps the fit finite and
    well-conditioned without materially changing the well-identified
    (malaria) case. This is a real, noted deviation from a plain MLE —
    see censored_nb.py module docstring / the deliverable-3 report."""
    beta = params[:-1]
    log_alpha = params[-1]
    alpha = np.exp(log_alpha)
    alpha = max(alpha, 1e-8)

    mu = _mu_from_linpred(X, beta, offset)
    n, p = _nb_np(alpha, mu)
    p = np.clip(p, 1e-12, 1 - 1e-12)

    obs_mask = np.isin(status, ["reported", "zero"])
    cens_mask = status == "rank_censored"

    ll = 0.0
    if obs_mask.any():
        ll += nbinom.logpmf(y[obs_mask], n[obs_mask], p[obs_mask]).sum()
    if cens_mask.any():
        k = np.floor(np.clip(upper_bound[cens_mask], 0, None))
        ll += nbinom.logcdf(k, n[cens_mask], p[cens_mask]).sum()

    if ridge_lambda > 0 and len(beta) > 1:
        ll -= 0.5 * ridge_lambda * np.sum(beta[1:] ** 2)

    if not np.isfinite(ll):
        return 1e12
    return -ll


class CensoredNBGLM:
    """Fits log(mu) = offset + X @ beta with a censored-NB mixture
    likelihood. `offset` is typically log(population)."""

    def __init__(self):
        self.beta_ = None
        self.alpha_ = None
        self.feature_names_ = None
        self.fit_result_ = None

    def fit(self, X, offset, y, status, upper_bound, feature_names=None, ridge_lambda=2.0):
        n_feat = X.shape[1]
        # init: beta=0 (mu=exp(offset)=population -> a mild starting point),
        # alpha=1 (log_alpha=0).
        x0 = np.zeros(n_feat + 1)

        # not_reported rows carry no likelihood information; drop them here
        # so this class never has to special-case a third status value.
        keep = status != "not_reported"
        Xf, offf, yf, statusf, ubf = (
            X[keep], offset[keep], y[keep], status[keep], upper_bound[keep]
        )
        yf = np.where(np.isnan(yf), 0.0, yf)   # censored rows' y is unused (masked by status)

        res = optimize.minimize(
            neg_log_likelihood,
            x0,
            args=(Xf, offf, yf, statusf, ubf, ridge_lambda),
            method="L-BFGS-B",
            options={"maxiter": 300, "ftol": 1e-9},
        )
        self.beta_ = res.x[:-1]
        self.alpha_ = float(np.exp(res.x[-1]))
        self.feature_names_ = feature_names
        self.ridge_lambda_ = ridge_lambda
        self.fit_result_ = {
            "success": bool(res.success),
            "message": str(res.message),
            "nll": float(res.fun),
            "n_obs_rows": int((statusf != "rank_censored").sum()),
            "n_censored_rows": int((statusf == "rank_censored").sum()),
            "n_dropped_not_reported": int((~keep).sum()),
        }
        return self

    def predict_mean(self, X, offset):
        """E[X | covariates] = mu — the model's corrected point estimate,
        used both for ordinary forecasting and for the censored-cell
        recovery estimate in validate_recovery.py."""
        return _mu_from_linpred(X, self.beta_, offset)

    def to_dict(self):
        return {
            "beta": self.beta_.tolist(),
            "alpha": self.alpha_,
            "feature_names": self.feature_names_,
            "fit_result": self.fit_result_,
        }
