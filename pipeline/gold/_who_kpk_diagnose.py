#!/usr/bin/env python3
"""
_who_kpk_diagnose.py — one-off diagnostic pass over WHO + KPK tables.

Classifies every table discovered in WHO's 94 MD files and KPK's 1 MD file
into a small number of real archetypes (by structural shape, not by the
literal skip-log header string), and quantifies tables + data rows per
archetype. Writes results to WHO-KPK-ARCHETYPES.md so the analysis survives
even if the extractor-building step is interrupted.

Run with: /home/usaid/Desktop/CHIP_full/.venv/bin/python pipeline/gold/_who_kpk_diagnose.py
"""
import os
import sys
import re
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract_gold_panel as base  # noqa: E402

BASE_DIR = "/home/usaid/Desktop/CHIP_full"
WHO_DIR = os.path.join(BASE_DIR, "Data_sources_1", "WHO", "MD")
KPK_DIR = os.path.join(BASE_DIR, "Data_sources_1", "KPK Report 2017", "out", "MD")
OUT_MD = os.path.join(BASE_DIR, "pipeline", "gold", "WHO-KPK-ARCHETYPES.md")

PROVINCE_TOKENS = {
    "sindh", "punjab", "balochistan", "kpk", "kp", "khyber pakhtunkhwa",
    "fata", "ajk", "aj&k", "gb", "gilgit baltistan", "ict", "islamabad",
    "pakistan",
}


def clean_header(h):
    """Strip a repeated group-title prefix glued on by multi-row header
    concatenation, e.g. 'Number of Alerts/Outbreaks (Wk-31/2014): Date' -> 'Date'."""
    h = base.norm_ws(h)
    if ": " in h:
        h = h.rsplit(": ", 1)[-1].strip()
    return h


def archetype_of(headers, caption):
    """Return a short archetype tag for a table given its (cleaned) headers
    and caption/heading text."""
    clean = [clean_header(h) for h in headers]
    keys = [base.norm_key(h) for h in clean]
    if not keys:
        return "empty"
    h0 = keys[0]

    # A. Outbreak line-list
    if len(keys) >= 4 and keys[0] == "date" and keys[1] == "disease" and \
       "province" in keys[:4] and "district" in keys[:5]:
        return "A_outbreak_linelist"

    # B. District CCHF-style: Province | District | <year columns...>
    if len(keys) >= 3 and keys[0] == "province" and keys[1] == "district":
        return "B_district_annual_matrix"

    # C. Province-rows disease breakdown: first header is exactly "province"
    #    (or "province " variants), non-first columns are metrics (not
    #    province names, not week labels)
    if h0 == "province":
        rest = keys[1:]
        if rest and not any(r in PROVINCE_TOKENS for r in rest):
            return "C_province_rows_metrics"

    # D. Transposed province table: first header cell is a category/metric
    #    label (contains 'province' as part of a compound header, e.g.
    #    "Malaria tests \Province", "Series"), and >=3 of the remaining
    #    column headers are recognizable province names.
    rest = keys[1:]
    prov_hits = sum(1 for r in rest if r in PROVINCE_TOKENS)
    if rest and prov_hits >= 3 and prov_hits >= len(rest) * 0.6:
        return "D_transposed_province"

    # E. Week/epi-week x year trend matrix (time series, no spatial column)
    if h0 in ("week", "epi-week", "epiweek"):
        return "E_week_year_trend_national"

    # F. Disease x cases/percentage national cumulative (no spatial column)
    if h0 in ("disease", "disease name"):
        return "F_disease_national_cumulative"

    # G. Age/Gender demographic breakdown (no spatial column)
    if h0 in ("gender", "age group"):
        return "G_demographic_no_geo"

    return "Z_other_unclassified"


def scan_dir(source, directory, results, examples, row_counts, header_samples):
    if not os.path.isdir(directory):
        return
    for fp in sorted(__import__("glob").glob(os.path.join(directory, "*.md"))):
        with open(fp, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
        blocks = base.discover_table_blocks(content)
        for block in blocks:
            if block.parsed is None:
                continue
            headers = block.parsed.headers
            caption = block.immediate_caption or block.current_heading or ""
            tag = archetype_of(headers, caption)
            results[tag] += 1
            row_counts[tag] += len(block.parsed.rows)
            if len(examples[tag]) < 3:
                examples[tag].append({
                    "file": os.path.basename(fp),
                    "caption": caption[:160],
                    "headers": " | ".join(clean_header(h) for h in headers)[:200],
                    "n_rows": len(block.parsed.rows),
                })
            header_samples[tag][tuple(clean_header(h) for h in headers)] += 1


def main():
    results = Counter()
    row_counts = Counter()
    examples = defaultdict(list)
    header_samples = defaultdict(Counter)

    scan_dir("WHO", WHO_DIR, results, examples, row_counts, header_samples)
    n_who_tables = sum(results.values())
    who_results = dict(results)
    who_row_counts = dict(row_counts)

    results2 = Counter()
    row_counts2 = Counter()
    examples2 = defaultdict(list)
    header_samples2 = defaultdict(Counter)
    scan_dir("KPK", KPK_DIR, results2, examples2, row_counts2, header_samples2)

    lines = []
    a = lines.append
    a("# WHO / KPK Table Archetype Diagnosis")
    a("")
    a("Generated by `pipeline/gold/_who_kpk_diagnose.py` — structural "
      "classification of every table discovered in WHO's 94 MD files and "
      "KPK's 1 MD file (Annual Report 2017), independent of the main "
      "extractor's skip-log grouping (which groups by literal raw header "
      "string and over-splits what are structurally the same archetype).")
    a("")
    a("## WHO")
    a("")
    a(f"Total tables discovered: **{n_who_tables}**")
    a("")
    a("| Archetype | Tables | Data rows (raw table rows, pre-unpivot) |")
    a("|---|---:|---:|")
    for tag, n in sorted(who_results.items(), key=lambda x: -x[1]):
        a(f"| {tag} | {n} | {who_row_counts[tag]} |")
    a("")
    for tag in sorted(who_results.keys()):
        a(f"### {tag}")
        a("")
        for ex in examples[tag]:
            a(f"- `{ex['file']}` ({ex['n_rows']} rows): caption=\"{ex['caption']}\" "
              f"headers=\"{ex['headers']}\"")
        a("")
        top_headers = header_samples[tag].most_common(8)
        a("Top header signatures:")
        for hh, cnt in top_headers:
            a(f"  - ({cnt}x) {' | '.join(hh)[:180]}")
        a("")

    a("## KPK (Annual Report 2017)")
    a("")
    a(f"Total tables discovered: **{sum(results2.values())}**")
    a("")
    a("| Archetype | Tables | Data rows |")
    a("|---|---:|---:|")
    for tag, n in sorted(results2.items(), key=lambda x: -x[1]):
        a(f"| {tag} | {n} | {row_counts2[tag]} |")
    a("")
    for tag in sorted(results2.keys()):
        a(f"### {tag}")
        a("")
        for ex in examples2[tag]:
            a(f"- `{ex['file']}` ({ex['n_rows']} rows): caption=\"{ex['caption']}\" "
              f"headers=\"{ex['headers']}\"")
        a("")

    with open(OUT_MD, "w") as f:
        f.write("\n".join(lines))
    print(f"Wrote {OUT_MD}")
    print("WHO:", who_results)
    print("KPK:", dict(results2))


if __name__ == "__main__":
    main()
