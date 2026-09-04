"""CHIP forecast model layer — decision-doc §2 scope only.

See docs/DECISION-ingestion-and-forecast-architecture.md §2 for the design
this package implements: a censoring-aware, dual-lag negative-binomial GLM
(L2), a seasonal-naive baseline (L1), fit on the deliberately-distorted
synthetic gold panel and validated against the withheld ground truth.

Explicitly out of scope here (per §2.9): real-time serving, online/
incremental learning, L4/L5 pooled or deep models, alerting.
"""
