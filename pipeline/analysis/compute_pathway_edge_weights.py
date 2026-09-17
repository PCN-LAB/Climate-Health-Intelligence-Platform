#!/usr/bin/env python3
"""
compute_pathway_edge_weights.py — produces the versioned, provenance-carrying
artifact that replaces the two hardcoded CORRELATES_WITH literals
(weight=0.208 / weight=0.253) in backend/app/modules/graph/service.py's
flagship pathway.

This is the "wire the real computation into the chain we already have" step
discussed in docs/CAUSAL-CHAIN-GENERALIZATION.md Part B.5, step 1 — scoped to
exactly the two edges that are actually backed by two jointly-measured
variables (precipitation/temperature vs. dengue), not a general engine.

WHY THIS IS A SEPARATE OFFLINE SCRIPT RATHER THAN service.py IMPORTING
censored_correlation.py / dlnm.py DIRECTLY AT REQUEST TIME:
  - Consistent with how every other heavy artifact in this repo works (the
    Oxigraph store, the concept catalog's source parquet files, the gazetteer)
    -- compute once, write a small static artifact, let the backend do a
    cheap read. service.py's concept catalog is itself "built once, cached
    forever" (see its module docstring); this fits the same shape.
  - The interval-censored MLE + 300-resample cluster bootstrap takes ~35s
    per predictor (measured below) -- acceptable for an offline/CI step,
    not for blocking a request or even a lazy first-request cache fill.
  - It keeps the *decision* of what the edge should say (significant vs.
    not, what caveat to show) auditable as a file in version control,
    separate from and reviewable independently of the request-serving code.

Reuses pipeline/analysis/censored_correlation.py's model unchanged (import,
not reimplementation) -- that script is literally "censoring-aware recompute
of the climate <-> dengue association ... hard-coded into
backend/app/modules/graph/service.py" per its own docstring. Also reads
pipeline/analysis/dlnm_results.json (produced by dlnm.py) if present, to
attach the DLNM lag-response peak as corroborating context -- NOT as the
edge weight itself (DLNM's output is a whole RR(lag, exposure) surface, not
a single comparable number; see docs/CAUSAL-CHAIN-GENERALIZATION.md B.2
Stage 2 on why that's a separate, harder wiring problem).

Usage:
    .venv/bin/python pipeline/analysis/compute_pathway_edge_weights.py

Writes:
    pipeline/analysis/pathway_edge_weights.json
"""
from __future__ import annotations

import datetime
import json
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
ANALYSIS_DIR = REPO_ROOT / "pipeline" / "analysis"
sys.path.insert(0, str(ANALYSIS_DIR))

from censored_correlation import (  # noqa: E402
    PREDICTORS,
    build_dengue_panel,
    analyze_predictor,
)

N_BOOT = 300
SEED = 42
SIGNIFICANCE_ALPHA = 0.05


def _git_commit() -> str | None:
    try:
        out = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=REPO_ROOT,
            capture_output=True, text=True, timeout=5,
        )
        return out.stdout.strip() if out.returncode == 0 else None
    except Exception:
        return None


def _dlnm_precip_context(dlnm_results_path: Path) -> dict | None:
    """Pulls the Dengue precipitation lag-response peak from dlnm.py's
    output, if it has been run -- corroborating context only, not a
    substitute weight (see module docstring)."""
    if not dlnm_results_path.exists():
        return None
    data = json.loads(dlnm_results_path.read_text())
    dengue = data.get("results", {}).get("dengue")
    if not dengue:
        return None
    baseline_peaks = dengue.get("baseline_complete_case", {}).get("peak_lag_by_exposure_level", [])
    censored_block = dengue.get("censored_likelihood", {})
    return {
        "note": (
            "DLNM (pipeline/analysis/dlnm.py) fits a full 0-26 week lag-response "
            "surface, deseasonalized and detrended, instead of testing a single "
            "fixed lag -- included here as corroborating context, not as this "
            "edge's weight (a whole RR(lag) curve isn't a single comparable "
            "number). It finds the precipitation effect on dengue peaks well "
            "past this edge's 2-week lag, consistent with "
            "docs/GROUNDING-AUDIT.md §5's finding that a 4-week feature "
            "window is too short to see the literature-reported effect."
        ),
        "baseline_complete_case_peak_lag_by_exposure_level": baseline_peaks,
        "censored_likelihood_converged": censored_block.get("converged"),
        "censored_likelihood_peak_lag_by_exposure_level": censored_block.get("peak_lag_by_exposure_level"),
        "source_script": "pipeline/analysis/dlnm.py",
        "source_file": str(dlnm_results_path.relative_to(REPO_ROOT)),
    }


def main() -> None:
    computed_at = datetime.datetime.now(datetime.timezone.utc).isoformat()
    commit = _git_commit()
    dlnm_context = _dlnm_precip_context(ANALYSIS_DIR / "dlnm_results.json")

    panel = build_dengue_panel()
    edges = {}
    for name, spec in PREDICTORS.items():
        r = analyze_predictor(panel, name, spec, n_boot=N_BOOT, seed=SEED)
        lo, hi = r["ci_95"]
        significant = not (lo <= 0 <= hi)
        edges[name] = {
            "predictor": name,
            "lag_weeks": r["lag_weeks"],
            "method": "interval-censored (Tobit-style) MLE on log1p(dengue count), "
                      "cluster bootstrap (by district) for SE/CI/p",
            "script": "pipeline/analysis/censored_correlation.py",
            "params": {"n_boot": N_BOOT, "seed": SEED},
            "n_exact": r["n_exact"],
            "n_censored": r["n_censored"],
            "n_districts": r["n_districts"],
            "old_hardcoded_rho": r["old_rho"],
            "naive_spearman_rho_exact_only": round(float(r["naive_rho_exact_only"]), 4),
            "beta1_standardized": round(float(r["b1_full_censored_aware"]), 4),
            "ci95": [round(float(lo), 4), round(float(hi), 4)],
            "p_bootstrap": None if r["p_bootstrap"] != 0 else f"< {1 / r['boot_n']:.3g}",
            "p_bootstrap_value": round(float(r["p_bootstrap"]), 5) if r["p_bootstrap"] else 0.0,
            "significant_at_0.05": bool(significant),
            "boot_n": r["boot_n"],
        }

    artifact = {
        "_provenance": {
            "generated_by": "pipeline/analysis/compute_pathway_edge_weights.py",
            "computed_at_utc": computed_at,
            "git_commit": commit,
            "note": "Regenerate by re-running the generating script whenever "
                    "pipeline/gold/gold_climate_panel.parquet or "
                    "gold_disease_panel.parquet change. Never hand-edit the "
                    "numeric fields below.",
        },
        "edges": edges,
        "dlnm_corroborating_context": dlnm_context,
    }

    out_path = ANALYSIS_DIR / "pathway_edge_weights.json"
    out_path.write_text(json.dumps(artifact, indent=2))
    print(f"wrote {out_path}")
    for name, e in edges.items():
        print(f"  {name}: beta1={e['beta1_standardized']:+.3f} ci95={e['ci95']} "
              f"significant={e['significant_at_0.05']}")


if __name__ == "__main__":
    main()
