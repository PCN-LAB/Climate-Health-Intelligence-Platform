#!/usr/bin/env python3
"""retrain_weekly.py — weekly-retrain entrypoint (decision-doc §2.6/§1.2).

Fixed-path, no-required-arguments contract: the parallel Dagster-orchestration
worker (decision-doc §1) invokes this as a subprocess/asset op. Must be
runnable standalone:

    .venv/bin/python pipeline/forecast/retrain_weekly.py

Exits 0 on success (every in-scope disease fit without error), non-zero if
any disease failed to fit. Always logs to stdout which categories were
(re)fit, skipped, or regressed.

SYNTHETIC-MODE NOTICE
---------------------
Real-data retraining is not possible yet (real data isn't wired into this
pipeline's forecast layer — decision-doc §2.5 step 4 is "full retrain from
scratch on real data once available", not today). This script currently
operates on the DISTORTED SYNTHETIC panel
(pipeline/gold_synthetic/gold_disease_panel_synthetic_distorted.parquet) as
a stand-in, and says so loudly below, every run, so nobody mistakes a
synthetic-mode run for a real retrain in a log stream.
"""
from __future__ import annotations

import os
os.environ.setdefault("OMP_NUM_THREADS", "1")
os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
os.environ.setdefault("MKL_NUM_THREADS", "1")
os.environ.setdefault("NUMEXPR_NUM_THREADS", "1")

import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from pipeline.forecast import config
from pipeline.forecast.fit_models import fit_all

REGRESSION_TOLERANCE = 0.02   # allow up to 2% worse normalized NLL before flagging


def _prior_card(disease_key: str):
    path = config.MODELS_DIR / f"{disease_key}_model_card.json"
    if not path.exists():
        return None
    try:
        with open(path) as fh:
            return json.load(fh)
    except Exception:
        return None


def main() -> int:
    print("=" * 72)
    print("CHIP forecast weekly retrain — SYNTHETIC MODE")
    print("(real-data retraining not yet wired in; operating on the "
          "distorted synthetic panel as a stand-in — see module docstring)")
    print("=" * 72)
    t0 = time.time()

    diseases = list(config.DISEASE_CATEGORY.keys())
    priors = {d: _prior_card(d) for d in diseases}

    print(f"\nrefitting L1 (seasonal-naive, always) + L2 (censored NB-GLM) for: "
          f"{', '.join(diseases)}")
    results = fit_all(diseases)

    fitted, failed, regressed = [], [], []
    for r in results:
        d = r["disease"]
        if "error" in r:
            failed.append(d)
            continue
        fitted.append(d)
        prior = priors.get(d)
        if prior is None:
            print(f"  [{d}] first fit — no prior model card to compare against")
            continue
        new_nll = r["card"]["l2_fit"]["nll"] / max(r["card"]["coverage_at_fit_time"]["n_rows"], 1)
        try:
            prior_nll = prior["l2_fit"]["nll"] / max(prior["coverage_at_fit_time"]["n_rows"], 1)
        except (KeyError, TypeError):
            print(f"  [{d}] prior model card present but not comparable (older format) — skipping regression check")
            continue
        if new_nll > prior_nll * (1 + REGRESSION_TOLERANCE):
            regressed.append(d)
            print(f"  [{d}] REGRESSION: normalized NLL {new_nll:.4f} worse than "
                  f"prior {prior_nll:.4f} by >{REGRESSION_TOLERANCE:.0%} — "
                  f"flagging, NOT auto-promoting over the standing artifact")
        else:
            print(f"  [{d}] OK: normalized NLL {new_nll:.4f} vs prior {prior_nll:.4f}")

    print(f"\n{'-'*72}")
    print(f"summary: fitted={fitted} failed={failed} regressed={regressed}")
    print(f"elapsed: {time.time()-t0:.1f}s")
    print(f"{'-'*72}")

    if failed:
        print(f"EXIT 1: {len(failed)}/{len(diseases)} disease(s) failed to fit: {failed}")
        return 1
    print("EXIT 0: all in-scope diseases fit successfully "
          "(regressed diseases, if any, keep serving their standing artifact — "
          "not implemented as an automatic rollback here, only flagged; see "
          "decision-doc §2.6 promotion-gate semantics for the full mechanism)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
