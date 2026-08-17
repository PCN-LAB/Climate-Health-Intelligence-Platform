#!/usr/bin/env python3
"""
Add a derived `value_type` column to the gold disease panels.

WHY THIS EXISTS
---------------
Both panels put every measurement in a single `value` column with no unit. Most rows
are case COUNTS, but a minority are RATES or PERCENTAGES:

    main panel  :   216 / 245,961 rows  (e.g. "Malaria HW1 (%)")
    WHO/KPK     : 1,488 /  11,832 rows  (e.g. "Malaria | SPR", "Hepatitis B | %age")

Summing those together, or rendering them on one choropleth colour scale, silently adds
percentages to case counts. WHO's Malaria SPR ranges 0-43.75 while counts reach 1.3M, so
the error is invisible in aggregate but corrupts any per-category comparison.

This script is ADDITIVE and IDEMPOTENT: it never modifies the extractors, and re-running it
just recomputes the column. It writes `*_typed.parquet`/`.csv` alongside the originals so
the verified source artifacts stay byte-identical.

value_type values
-----------------
    count       a countable number of cases/events/tests  (safe to SUM)
    rate_pct    a percentage or positivity/frequency rate (NEVER SUM - weight or average)
    ratio       a per-N rate that is not a percentage      (NEVER SUM)
    unknown     could not be classified - treat as unsafe to aggregate

Usage:  python add_value_type.py
"""
from __future__ import annotations

import re
from pathlib import Path

import pandas as pd

GOLD = Path(__file__).resolve().parent

# --- classification rules, most specific first -------------------------------------------
# Matched against a whitespace-collapsed, lowercased category label.
RATE_PCT_PATTERNS = [
    r"%",                     # "Malaria HW1 (%)", "Hepatitis B | %age"
    r"\bpercent",
    r"\bpercentage\b",
    r"\bspr\b",               # slide positivity rate (malaria)
    r"\bfr\b",                # falciparum rate (malaria)
    r"\bpositivity\b",
    r"\bprevalence\b",
    r"\bcoverage\b",
    r"\brate\b",
]
RATIO_PATTERNS = [
    r"per\s*1?0{2,}",         # "per 100", "per 1000", "per 100,000"
    r"\bratio\b",
    r"\bindex\b",
    r"\bmean\b",
    r"\baverage\b",
]

_RATE_RE = re.compile("|".join(RATE_PCT_PATTERNS))
_RATIO_RE = re.compile("|".join(RATIO_PATTERNS))


def _norm(label: object) -> str:
    """Collapse whitespace and lowercase, so 'AD (Non- Cholera)' and 'AD (Non-Cholera)'
    normalize alike. Mirrors the normalization the ontology join needs."""
    if not isinstance(label, str):
        return ""
    return re.sub(r"\s+", " ", label).strip().lower()


def classify(label: object) -> str:
    s = _norm(label)
    if not s:
        return "unknown"
    # ratio checked before rate: "per 100,000" would otherwise match \brate\b in some labels
    if _RATIO_RE.search(s):
        return "ratio"
    if _RATE_RE.search(s):
        return "rate_pct"
    return "count"


def process(path: Path) -> None:
    if not path.exists():
        print(f"  SKIP (absent): {path.name}")
        return
    df = pd.read_parquet(path)
    if "category_raw" not in df.columns:
        print(f"  SKIP (no category_raw): {path.name}")
        return

    df["value_type"] = df["category_raw"].map(classify).astype("string")

    out_pq = path.with_name(path.stem + "_typed.parquet")
    out_csv = out_pq.with_suffix(".csv")
    df.to_parquet(out_pq, index=False)
    df.to_csv(out_csv, index=False)

    counts = df["value_type"].value_counts()
    print(f"  {path.name}: {len(df):,} rows -> {out_pq.name}")
    for k, v in counts.items():
        print(f"      {k:10s} {v:>8,}  ({100 * v / len(df):5.2f}%)")

    non_count = df[df["value_type"] != "count"]
    if not non_count.empty:
        labels = sorted(non_count["category_raw"].dropna().unique())
        print(f"      non-count labels ({len(labels)}): {labels[:12]}")


def main() -> None:
    print("Adding derived value_type to gold disease panels\n")
    for name in ("gold_disease_panel.parquet", "gold_disease_panel_who_kpk.parquet"):
        process(GOLD / name)
    print(
        "\nDone. Consumers MUST filter on value_type == 'count' before summing,\n"
        "and must not place rate_pct/ratio rows on a count colour scale."
    )


if __name__ == "__main__":
    main()
