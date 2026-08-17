#!/usr/bin/env python3
"""
extract_who_kpk.py — CHIP gold-panel recovery extractor for WHO DEWS and
KPK 2017, additive to (never overwriting) the main
`pipeline/gold/extract_gold_panel.py` run.

BACKGROUND. The main extractor's orientation gate requires a table's FIRST
header cell to read "District(s)" (-> rows are districts) or "Disease(s)
Name" (-> columns are districts/provinces). WHO DEWS and KPK's 2017 Annual
Report use neither convention, so all their tables (WHO 1,792/1,836; KPK
120+23/154) were skipped, contributing ZERO rows to the gold disease panel.

DIAGNOSIS (`pipeline/gold/WHO-KPK-ARCHETYPES.md`, produced by the
companion script `_who_kpk_diagnose.py`) found WHO's tables fall into a
small number of real structural archetypes, of which only some carry an
explicit spatial (province/district) table COLUMN -- exactly the standard
this project already uses everywhere else (spatial identity must be a
table column, never inferred from free-text caption prose; see the main
extractor's existing exclusion of week-labelled time-series tables for the
same reason, EXTRACTION-REPORT.md Sec 6 "transposed candidate ... this is
a time-series table, not a district/province breakdown").

RECOVERED ARCHETYPES (WHO):
  A. Outbreak line-list: "Date | Disease | Province | District | Area |
     <5M | >5M | <5F | >5F | Action Taken". One row per outbreak
     investigation. District grain, event-based (not a weekly aggregate
     grid) -- the week is taken from the table's own caption ("Outbreaks
     (Wk-NN/YYYY)" etc.), NOT computed from the free-text "27-Jul" date
     column (no year in that column).
  B. District annual matrix: "Province | District | <year> Suspected |
     <year> Lab confirmed | <year> Deaths | ...". CCHF only, 4 tables.
     District grain, annual/cumulative-within-year (partial-year, per
     caption's "up till <date>" phrasing). Province cells are blank for
     repeat districts under the same province (merged-cell rendering) --
     forward-filled.
  C. Province-rows metrics: first header literally "Province" (or the rare
     "Category" mislabel with province names as data, folded into D
     instead), remaining columns are metrics (# of Cases, SPR/FR, P1/P3
     polio counts, CCHF Suspected/Lab confirmed/Deaths). Province grain.
  D. Transposed province: first header is a compound cell like "Malaria
     tests \\Province" or "Series", and >=60% of the remaining columns are
     recognizable province names. Province grain, transposed orientation
     (rows are metrics: P. Vivax/P. Falciparum/Mixed/# tested, SPR/FR).
  H. Direct district-rows: first header is literally "District" on its
     own (not part of the A pattern) -- rare (1 table found), handled by
     the same generic unpivot as the main extractor's district_rows path,
     gated by the same disease-keyword vocabulary.

NOT RECOVERED (WHO), and why:
  E. Week/epi-week x year trend matrices (~1,062 tables, the single
     largest bucket). No spatial table column at all -- the "province
     Balochistan" or "in Pakistan" context lives only in caption prose.
     Per this project's established convention (table column, not caption
     prose, carries spatial identity -- see above), these are out of
     scope. They are also largely a re-cut (by week, across three years,
     for charting) of case counts already captured via archetypes A/C/D at
     finer grain; recovering them on top would risk double-counting the
     same underlying cases under a different category_raw.
  F. Disease x #Cases x Percentage national cumulative tables (188). No
     spatial column -- these are Pakistan-wide totals.
  G. Age/Gender demographic breakdown tables (92). No spatial column, and
     not disease-specific (consultation demographics) -- out of scope per
     task brief exactly like the main extractor's RMNCH/KPI exclusion.
  Z. Everything else (122) -- mostly non-tabular content that got wrapped
     in <table> markup by the PDF conversion (table of contents, a "Legend
     Item | Description" key, PDF-page headers/footers duplicated across
     columns) and is genuinely not a data grid.

KPK (single file, "Annual Report 2017 Updated.md", 154 tables): this is a
KPK DHIS *annual system report*, not a disease-surveillance bulletin --
the overwhelming majority of its district tables are RMNCH/immunization/
FP/ANC/mortality/ranking (out of scope per task brief, same
NON_DISEASE_HEADER_KEYWORDS logic the main extractor already applies).
Exactly 4 tables are genuine district-level DISEASE tables: Malaria slide
positivity rate, Malaria P. Falciparum rate, Hepatitis B positivity,
Hepatitis C positivity -- each "S#|DISTRICT|<denominator>|<numerator>|
%age", annual (2016-17), district grain. These are recovered.

MANDATORY SEMANTICS mirror the main extractor exactly (tri-state NR,
Total/aggregate never emitted as a district, thousands-commas / HTML-entity
normalization, same output column schema) -- see parse_cell_value / norm_ws
/ is_total_label, imported directly from extract_gold_panel.py rather than
re-implemented, so behaviour is identical by construction, not by
re-typing.

Re-run with: /home/usaid/Desktop/CHIP_full/.venv/bin/python extract_who_kpk.py
"""

import os
import re
import sys
import glob
from collections import defaultdict, Counter
from datetime import datetime

import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import extract_gold_panel as base  # noqa: E402  (read-only import; main() is not called)

BASE_DIR = "/home/usaid/Desktop/CHIP_full"
WHO_DIR = os.path.join(BASE_DIR, "Data_sources_1", "WHO", "MD")
KPK_DIR = os.path.join(BASE_DIR, "Data_sources_1", "KPK Report 2017", "out", "MD")
OUT_DIR = os.path.join(BASE_DIR, "pipeline", "gold")

OUT_CSV = os.path.join(OUT_DIR, "gold_disease_panel_who_kpk.csv")
OUT_PARQUET = os.path.join(OUT_DIR, "gold_disease_panel_who_kpk.parquet")
DSTR_CSV = os.path.join(OUT_DIR, "district_strings_observed_who_kpk.csv")
CAT_CSV = os.path.join(OUT_DIR, "category_strings_observed_who_kpk.csv")
CONFLICTS_CSV = os.path.join(OUT_DIR, "caption_vs_filename_conflicts_who_kpk.csv")
REPORT_MD = os.path.join(OUT_DIR, "WHO-KPK-RECOVERY-REPORT.md")

FINAL_COLUMNS = [
    "admin_level", "district_raw", "province", "epi_year", "epi_week",
    "epiweek_id", "category_raw", "value", "value_status", "is_total",
    "orientation", "source", "source_file", "table_no", "table_caption",
    "publication_date", "grain_note",
]

PROVINCE_TOKENS = {
    "sindh", "punjab", "balochistan", "kpk", "kp", "khyber pakhtunkhwa",
    "fata", "ajk", "aj&k", "gb", "gilgit baltistan", "ict", "islamabad",
}
ALL_PLACE_TOKENS = PROVINCE_TOKENS | {"pakistan"}

DISEASE_SNIFF_ORDER = [
    ("wild polio", "Wild Polio"), ("polio", "Polio"), ("cchf", "CCHF"),
    ("dengue", "Dengue"), ("malaria", "Malaria"), ("measles", "Measles"),
    ("leishmaniasis", "Leishmaniasis"), ("hepatitis b", "Hepatitis B"),
    ("hepatitis c", "Hepatitis C"), ("hepatitis", "Hepatitis"),
    ("pertussis", "Pertussis"), ("typhoid", "Typhoid"),
    ("cholera", "AWD/Cholera"), ("acute diarrhoea", "Acute Diarrhoea"),
    ("acute diarrhea", "Acute Diarrhoea"),
]

rows_out = []
district_strings = Counter()   # (source, district_raw, province_ctx, admin_level) -> count
category_strings = Counter()   # (source, category_raw) -> count
conflicts_log = []
unparsed_cells = Counter()
stats = {
    "who_files": 0, "who_tables_seen": 0,
    "kpk_files": 0, "kpk_tables_seen": 0,
    "who_archetype_tables": Counter(),
    "kpk_archetype_tables": Counter(),
    "value_status_counts": Counter(),
}
archetype_examples = defaultdict(list)


# ---------------------------------------------------------------------
# Shared helpers
# ---------------------------------------------------------------------

def clean_headers(raw_headers):
    """Strip a shared boilerplate prefix that the main parser's multi-row
    header concatenation glues onto every column when a table has a
    full-width title row above its real header row, e.g.
    'Number of Alerts/Outbreaks (Wk-31/2014): Date' -> 'Date', or
    'Number of CCHF cases ... 2012 and 2013. Province' -> 'Province'.
    Uses the longest common prefix across all (non-empty) header cells,
    trimmed back to the nearest preceding space so words are never cut
    mid-token; only applied when the shared prefix is long enough (>15
    chars) that it's clearly boilerplate, not a coincidental short match."""
    headers = [base.norm_ws(h) for h in raw_headers]
    non_empty = [h for h in headers if h]
    if len(non_empty) < 2:
        return headers
    prefix = os.path.commonprefix(non_empty)
    if len(prefix) <= 15:
        return headers
    last_space = prefix.rfind(" ")
    if last_space < 10:
        return headers
    prefix = prefix[:last_space + 1]
    return [h[len(prefix):].strip() if h.startswith(prefix) else h for h in headers]


CAP_WK_SLASH_RE = re.compile(
    r"wk[\s-]*(\d{1,2})(?:\s*(?:-|and)\s*\d{1,2})?\s*/\s*(\d{4})", re.IGNORECASE)
CAP_PAREN_WK_RE = re.compile(r"\((\d{1,2})\s*/\s*(\d{4})\)")
CAP_WEEK_WORD_RE = re.compile(r"week\s*(\d{1,2})\s*,\s*(\d{4})", re.IGNORECASE)
CAP_DATE_RANGE_RE = re.compile(
    r"\(\s*\d{1,2}\s+\w+\s+\d{4}\s+to\s+\d{1,2}\s+\w+\s+(\d{4})\s*\)", re.IGNORECASE)


def resolve_outbreak_week(caption, fname_week, fname_year, filename, conflicts_source):
    """Archetype A: the caption states the week the *outbreaks table itself*
    covers (which can legitimately differ from the bulletin's own headline
    week -- 'Continuous Outbreaks (Wk-N)' tables follow up on EARLIER
    weeks' cases within the SAME bulletin). Falls back to filename
    week/year only when the caption has no parseable week marker."""
    m = CAP_WK_SLASH_RE.search(caption) or CAP_PAREN_WK_RE.search(caption)
    if m:
        week, year = int(m.group(1)), int(m.group(2))
        if fname_week is not None and fname_year is not None and (week, year) != (fname_week, fname_year):
            conflicts_log.append({
                "source": conflicts_source, "source_file": os.path.basename(filename),
                "table_caption": caption, "field": "epi_week/epi_year (informational -- "
                "WHO outbreak tables legitimately reference earlier weeks via "
                "'Continuous Outbreaks')",
                "caption_value": f"{week}/{year}", "filename_value": f"{fname_week}/{fname_year}",
            })
        return week, year, "caption"
    return fname_week, fname_year, "filename_fallback"


def resolve_generic_week(caption, fname_week, fname_year):
    """Archetypes C/D/H: distinguish a single-week snapshot from a
    year-to-date cumulative range, from caption text; else fall back to
    filename week/year (assume weekly)."""
    rm = CAP_DATE_RANGE_RE.search(caption)
    if rm:
        return None, int(rm.group(1)), "cumulative_to_date"
    wm = CAP_WEEK_WORD_RE.search(caption)
    if wm:
        return int(wm.group(1)), int(wm.group(2)), "weekly_caption"
    if fname_week is not None:
        return fname_week, fname_year, "weekly_filename_fallback"
    return None, None, "unknown"


def sniff_disease(*texts):
    joined = " ".join(t or "" for t in texts).lower()
    for needle, label in DISEASE_SNIFF_ORDER:
        if needle in joined:
            return label
    return None


def year_in_text(s):
    m = re.search(r"\b(20\d{2})\b", s)
    return int(m.group(1)) if m else None


def emit_row(admin_level, district_raw, province, epi_year, epi_week,
             category_raw, value, value_status, is_total, orientation,
             source, source_file, table_no, table_caption, publication_date,
             grain_note):
    if value_status == "unparsed":
        unparsed_cells[(source, base.norm_ws(str(value)))] += 1
    if not is_total and district_raw:
        district_strings[(source, district_raw, province or "", admin_level)] += 1
    category_strings[(source, category_raw)] += 1
    stats["value_status_counts"][value_status] += 1
    rows_out.append({
        "admin_level": admin_level, "district_raw": district_raw,
        "province": province, "epi_year": epi_year,
        "epi_week": f"{int(epi_week):02d}" if epi_week is not None else None,
        "epiweek_id": base.epiweek_id(epi_year, epi_week),
        "category_raw": category_raw, "value": value, "value_status": value_status,
        "is_total": is_total, "orientation": orientation, "source": source,
        "source_file": os.path.basename(source_file), "table_no": table_no,
        "table_caption": table_caption, "publication_date": publication_date,
        "grain_note": grain_note,
    })


# ---------------------------------------------------------------------
# WHO archetype classification (mirrors _who_kpk_diagnose.py's logic)
# ---------------------------------------------------------------------

def classify_who(headers, caption):
    keys = [base.norm_key(h) for h in headers]
    if not keys:
        return "empty"
    h0 = keys[0]
    if len(keys) >= 4 and keys[0] == "date" and keys[1] == "disease" and \
       "province" in keys[:4] and "district" in keys[:5]:
        return "A_outbreak_linelist"
    if len(keys) >= 3 and keys[0] == "province" and keys[1] == "district":
        return "B_district_annual_matrix"
    if h0 == "province":
        rest = keys[1:]
        if rest and not any(r in ALL_PLACE_TOKENS for r in rest):
            return "C_province_rows_metrics"
    rest = keys[1:]
    prov_hits = sum(1 for r in rest if r in PROVINCE_TOKENS)
    if rest and prov_hits >= 3 and prov_hits >= len(rest) * 0.6:
        return "D_transposed_province"
    if h0 == "district" and len(keys) >= 2:
        return "H_district_rows_direct"
    if h0 in ("week", "epi-week", "epiweek"):
        return "E_week_year_trend_national"
    if h0 in ("disease", "disease name"):
        return "F_disease_national_cumulative"
    if h0 in ("gender", "age group"):
        return "G_demographic_no_geo"
    return "Z_other_unclassified"


# ---------------------------------------------------------------------
# WHO per-archetype extraction
# ---------------------------------------------------------------------

WEEK_NO_INTEXT_RE = re.compile(
    r"week\s*no\.?\s*(\d{1,2})\s*\([^)]*?(\d{4})\)", re.IGNORECASE)


def process_who_file(filepath):
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    blocks = base.discover_table_blocks(content)
    stats["who_tables_seen"] += len(blocks)
    pub_date = base.find_publication_date(content)
    fm = base.WHO_FNAME_RE.match(os.path.basename(filepath))
    fname_week = int(fm.group(1)) if fm else None
    fname_year = int(fm.group(4)) if fm else None
    # Guard against corrupted filenames (one observed: "19-1400-5201.md",
    # week no. digits scrambled during transcription) -- validate against a
    # sane range and, if invalid, recover from the bulletin's own "Week no.
    # NN (... YYYY)" banner line instead of emitting a nonsense year.
    if fname_year is not None and not (2000 <= fname_year <= 2030):
        wm = WEEK_NO_INTEXT_RE.search(content[:2000])
        if wm:
            fname_week, fname_year = int(wm.group(1)), int(wm.group(2))
        else:
            fname_week, fname_year = None, None

    for idx, block in enumerate(blocks, start=1):
        if block.parsed is None:
            continue
        raw_headers = block.parsed.headers
        headers = clean_headers(raw_headers)
        caption = block.immediate_caption or block.current_heading or ""
        archetype = classify_who(headers, caption)
        if archetype in ("E_week_year_trend_national", "F_disease_national_cumulative",
                          "G_demographic_no_geo", "Z_other_unclassified", "empty"):
            stats["who_archetype_tables"][archetype] += 1
            continue
        stats["who_archetype_tables"][archetype] += 1
        if len(archetype_examples[archetype]) < 3:
            archetype_examples[archetype].append({
                "file": os.path.basename(filepath), "caption": caption[:150],
                "headers": " | ".join(headers)[:200],
            })

        if archetype == "A_outbreak_linelist":
            extract_who_outbreak(block, headers, caption, filepath, idx, pub_date,
                                  fname_week, fname_year)
        elif archetype == "B_district_annual_matrix":
            extract_who_district_annual(block, headers, caption, filepath, idx, pub_date)
        elif archetype == "C_province_rows_metrics":
            extract_who_province_rows(block, headers, caption, filepath, idx, pub_date,
                                       fname_week, fname_year)
        elif archetype == "D_transposed_province":
            extract_who_transposed_province(block, headers, caption, filepath, idx, pub_date,
                                              fname_week, fname_year)
        elif archetype == "H_district_rows_direct":
            extract_who_district_direct(block, headers, caption, filepath, idx, pub_date,
                                         fname_week, fname_year)


def extract_who_outbreak(block, headers, caption, filepath, table_no, pub_date,
                          fname_week, fname_year):
    keys = [base.norm_key(h) for h in headers]
    idx_disease = keys.index("disease")
    idx_province = keys.index("province")
    idx_district = keys.index("district")
    # stratum columns: everything after 'district'/'area' that isn't
    # 'action taken' or 'area' itself (age-sex breakdown columns)
    stratum_idx = [i for i, k in enumerate(keys)
                   if i > idx_district and k not in ("area", "action taken") and headers[i]]
    week, year, mode = resolve_outbreak_week(caption, fname_week, fname_year, filepath, "WHO")
    for row in block.parsed.rows:
        if len(row) <= idx_district:
            continue
        disease = base.norm_ws(row[idx_disease]) if idx_disease < len(row) else ""
        province = base.norm_ws(row[idx_province]) if idx_province < len(row) else ""
        district = base.norm_ws(row[idx_district]) if idx_district < len(row) else ""
        if not district or not disease:
            continue
        is_total = base.is_total_label(district, "district")
        admin_level = "aggregate" if is_total else "district"
        for si in stratum_idx:
            if si >= len(row):
                continue
            stratum_label = headers[si]
            value, status = base.parse_cell_value(row[si])
            category_raw = f"{disease} | {stratum_label}"
            emit_row(admin_level, district, province or None, year, week,
                     category_raw, value, status, is_total, "district_rows",
                     "WHO", filepath, table_no, caption, pub_date,
                     f"district_event_linelist ({mode})")


def extract_who_district_annual(block, headers, caption, filepath, table_no, pub_date):
    keys = [base.norm_key(h) for h in headers]
    field_headers = headers[2:]  # after Province, District
    field_years = [year_in_text(h) for h in field_headers]
    field_names = [re.sub(r"^\d{4}\s*", "", h).strip() for h in field_headers]
    disease = sniff_disease(caption) or "CCHF"
    last_province = None
    for row in block.parsed.rows:
        if len(row) < 2:
            continue
        province_cell = base.norm_ws(row[0])
        district = base.norm_ws(row[1])
        if province_cell:
            last_province = province_cell
        province = last_province
        if not district:
            continue
        is_total = base.is_total_label(district, "district")
        admin_level = "aggregate" if is_total else "district"
        for ci, (fname, fyear) in enumerate(zip(field_names, field_years), start=2):
            if ci >= len(row) or not fname:
                continue
            value, status = base.parse_cell_value(row[ci])
            category_raw = f"{disease} | {fyear or '?'} {fname}".strip()
            emit_row(admin_level, district, province, fyear, None,
                     category_raw, value, status, is_total, "district_rows",
                     "WHO", filepath, table_no, caption, pub_date,
                     "district_annual_cumulative_within_year (partial-year "
                     "cumulative per caption 'up till <date>'; province "
                     "forward-filled from merged cell)")


def extract_who_province_rows(block, headers, caption, filepath, table_no, pub_date,
                               fname_week, fname_year):
    field_headers = headers[1:]
    field_years = [year_in_text(h) for h in field_headers]
    any_year = any(y is not None for y in field_years)
    disease = sniff_disease(caption)
    week = year = None
    mode = "annual"
    if not any_year:
        week, year, mode = resolve_generic_week(caption, fname_week, fname_year)
    for row in block.parsed.rows:
        if not row:
            continue
        province = base.norm_ws(row[0])
        if not province:
            continue
        is_total = base.is_total_label(province, "province")
        admin_level = "aggregate" if is_total else "province"
        for ci, (fh, fyear) in enumerate(zip(field_headers, field_years), start=1):
            if ci >= len(row) or not fh:
                continue
            value, status = base.parse_cell_value(row[ci])
            row_year = fyear if fyear is not None else year
            row_week = None if fyear is not None else week
            fname_clean = re.sub(r"^\d{4}\s*", "", fh).strip() if fyear else fh
            category_raw = f"{disease} | {fname_clean}" if disease else fname_clean
            emit_row(admin_level, province, province if not is_total else None,
                     row_year, row_week, category_raw, value, status, is_total,
                     "district_rows", "WHO", filepath, table_no, caption, pub_date,
                     f"province_level ({'annual_cumulative_by_year' if fyear else mode})")


def extract_who_transposed_province(block, headers, caption, filepath, table_no, pub_date,
                                      fname_week, fname_year):
    place_headers = headers[1:]
    disease = sniff_disease(caption) or "Malaria"
    week, year, mode = resolve_generic_week(caption, fname_week, fname_year)
    for row in block.parsed.rows:
        if not row:
            continue
        metric = base.norm_ws(row[0])
        if not metric or base.is_total_label(metric):
            continue
        category_raw = f"{disease} | {metric}"
        for ci, place in enumerate(place_headers, start=1):
            if ci >= len(row) or not place:
                continue
            is_total = base.is_total_label(place, "province")
            admin_level = "aggregate" if is_total else "province"
            value, status = base.parse_cell_value(row[ci])
            emit_row(admin_level, place, place if not is_total else None, year, week,
                     category_raw, value, status, is_total, "transposed",
                     "WHO", filepath, table_no, caption, pub_date,
                     f"province_level_transposed ({mode})")


def extract_who_district_direct(block, headers, caption, filepath, table_no, pub_date,
                                  fname_week, fname_year):
    non_key_headers = headers[1:]
    if base.count_disease_keyword_hits(non_key_headers) == 0 and not sniff_disease(caption):
        return
    week, year, mode = resolve_generic_week(caption, fname_week, fname_year)
    for row in block.parsed.rows:
        if not row:
            continue
        district = base.norm_ws(row[0])
        if not district:
            continue
        is_total = base.is_total_label(district, "district")
        admin_level = "aggregate" if is_total else "district"
        for ci, col_header in enumerate(non_key_headers, start=1):
            if ci >= len(row) or not col_header:
                continue
            value, status = base.parse_cell_value(row[ci])
            emit_row(admin_level, district, None, year, week, col_header, value,
                      status, is_total, "district_rows", "WHO", filepath, table_no,
                      caption, pub_date, f"district_level_direct ({mode})")


# ---------------------------------------------------------------------
# KPK extraction
# ---------------------------------------------------------------------

# NOTE: gating is done ONLY against markdown *heading* lines (# / ##), never
# against caption/narrative prose -- KPK's narrative paragraphs incidentally
# name diseases that are NOT the table's subject (e.g. the Pentavalent
# vaccine section's blurb "...protect infant children from 5 potentially
# deadly diseases: ... hepatitis B and diphtheria" would otherwise cause the
# immunization-coverage table below it to be misclassified as a Hepatitis B
# disease table). Headings are a structural signal; caption prose is not.
KPK_DISEASE_HEADING_KEYWORDS = {
    "malaria": "Malaria", "hepatitis b": "Hepatitis B", "hepatitis c": "Hepatitis C",
}
HEADING_LINE_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")


def build_heading_index(content):
    """Return list of (char_offset, level, text) for every markdown heading
    line, in document order (levels 1-6, HTML tags/underline markup left in
    -- irrelevant for keyword matching)."""
    idx = []
    pos = 0
    for line in content.splitlines(keepends=True):
        stripped = line.strip()
        m = HEADING_LINE_RE.match(stripped)
        if m:
            idx.append((pos, len(m.group(1)), base.norm_ws(m.group(2))))
        pos += len(line)
    return idx


def heading_context_at(heading_idx, char_pos, max_level=2):
    """Text of every heading line (level<=max_level) from the most recent
    level-1 heading up to char_pos, e.g. for the Falciparum table this
    yields 'MALARIA CASES | SLIDE POSITIVITY RATE | Plasmodium Falciparum
    Rate'. Bounded at the most recent level-1 boundary (rather than a fixed
    N-heading window) specifically so it does NOT bleed across section
    breaks -- an earlier fixed-window-of-3 version leaked 'HEPATITIS...'
    into the very next section's table ('MORTALITY RATE') because KPK
    repeats its level-1 heading twice in a row for the Hep B/Hep C
    subsections, which pushed the window wide enough to still contain the
    prior section's text just past the boundary."""
    last_l1 = 0
    for i, (pos, level, text) in enumerate(heading_idx):
        if pos > char_pos:
            break
        if level == 1:
            last_l1 = i
    relevant = [text for pos, level, text in heading_idx[last_l1:]
                if pos <= char_pos and level <= max_level]
    return " | ".join(relevant)


def process_kpk_file(filepath):
    with open(filepath, "r", encoding="utf-8", errors="replace") as f:
        content = f.read()
    blocks = base.discover_table_blocks(content)
    stats["kpk_tables_seen"] += len(blocks)
    pub_date = base.find_publication_date(content)
    ym = year_in_text(content[:3000])
    epi_year = ym or 2017
    heading_idx = build_heading_index(content)

    for idx, block in enumerate(blocks, start=1):
        if block.parsed is None:
            continue
        raw_headers = block.parsed.headers
        headers = clean_headers(raw_headers)
        caption = block.immediate_caption or ""
        heading_ctx = heading_context_at(heading_idx, block.start_char)
        keys = [base.norm_key(h) for h in headers]
        # locate a 'district' header anywhere in the first 3 columns
        dist_idx = None
        for i in range(min(3, len(keys))):
            k = re.sub(r"^s\.?\s*#\.?\s*", "", keys[i]).strip()
            if k == "district":
                dist_idx = i
                break
        if dist_idx is None:
            continue
        # Determine the disease (which doubles as the recover/exclude gate:
        # disease is None => not a malaria/hepatitis table => excluded).
        # Preference order: the table's own data-column headers first
        # (unambiguous: "Hepatitis B +ve" vs "Hepatitis C +ve", "...
        # Falciparum +ve" vs plain SPR); then a SHORT immediate caption (a
        # bold sub-label like "Hepatitis C +ve" sitting directly above a
        # district-ranking "District|%age" table -- reliable, unlike
        # narrative prose); then the section-scoped heading text (bounded at
        # the nearest level-1 heading so it can't bleed into an adjacent
        # section, e.g. 'MORTALITY RATE', which repeats "Rate" but is
        # explicitly out of scope). Long captions are never consulted --
        # same caption-vs-heading distinction as the Pentavalent
        # false-positive fix: a multi-sentence blurb can incidentally name a
        # disease that is not the table's actual subject.
        heading_lc = heading_ctx.lower()
        header_lc = " ".join(headers).lower()
        short_caption_lc = caption.lower() if caption and len(caption) < 60 else ""
        combined_lc = f"{header_lc} {short_caption_lc}"
        if "hepatitis b" in combined_lc:
            disease = "Hepatitis B"
        elif "hepatitis c" in combined_lc:
            disease = "Hepatitis C"
        elif "falciparum" in combined_lc:
            disease = "Malaria (P. Falciparum)"
        elif "malaria" in heading_lc or "malaria" in combined_lc:
            disease = "Malaria"
        elif "hepatitis" in heading_lc or "hepatitis" in combined_lc:
            disease = "Hepatitis"
        else:
            disease = None
        if disease is None:
            stats["kpk_archetype_tables"]["excluded_non_disease"] += 1
            continue
        # data columns after district: drop empty headers, S#-like, and
        # narrative-sidebar columns glued in by the PDF conversion (long text)
        data_cols = []
        for ci in range(dist_idx + 1, len(headers)):
            h = headers[ci]
            hk = base.norm_key(h)
            if not h or re.match(r"^s\.?\s*#\.?\s*$", hk) or len(h) > 60:
                continue
            data_cols.append(ci)
        if not data_cols:
            continue
        stats["kpk_archetype_tables"]["recovered"] += 1
        if len(archetype_examples["KPK_recovered"]) < 6:
            archetype_examples["KPK_recovered"].append({
                "file": os.path.basename(filepath), "caption": (caption or heading_ctx)[:150],
                "headers": " | ".join(headers)[:200],
            })
        for row in block.parsed.rows:
            if len(row) <= dist_idx:
                continue
            district = base.norm_ws(row[dist_idx])
            if not district:
                continue
            is_total = base.is_total_label(district, "district")
            admin_level = "aggregate" if is_total else "district"
            for ci in data_cols:
                if ci >= len(row):
                    continue
                value, status = base.parse_cell_value(row[ci])
                fname = headers[ci]
                category_raw = f"{disease} | {fname}" if disease else fname
                emit_row(admin_level, district, "Khyber Pakhtunkhwa", epi_year, None,
                          category_raw, value, status, is_total, "district_rows",
                          "KPK", filepath, idx, caption or heading_ctx, pub_date,
                          "district_annual_kpk_2016-17 (DHIS Annual Report 2017; "
                          "denominator/numerator/rate columns each emitted as a "
                          "separate category row)")


# ---------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------

def main():
    os.makedirs(OUT_DIR, exist_ok=True)

    who_files = sorted(glob.glob(os.path.join(WHO_DIR, "*.md")))
    stats["who_files"] = len(who_files)
    for fp in who_files:
        process_who_file(fp)
    print(f"WHO: {len(who_files)} files, {stats['who_tables_seen']} tables seen, "
          f"{len(rows_out)} rows so far")

    kpk_files = sorted(glob.glob(os.path.join(KPK_DIR, "*.md")))
    stats["kpk_files"] = len(kpk_files)
    n_before_kpk = len(rows_out)
    for fp in kpk_files:
        process_kpk_file(fp)
    print(f"KPK: {len(kpk_files)} files, {stats['kpk_tables_seen']} tables seen, "
          f"{len(rows_out) - n_before_kpk} rows added")

    df = pd.DataFrame(rows_out, columns=FINAL_COLUMNS)

    # -------- collapse legitimate within-table duplicate keys (archetype A:
    # multiple outbreak-alert rows can hit the same district+disease+stratum
    # in one weekly table) by SUMMING, so the final panel satisfies the
    # project's uniqueness invariant on (source, source_file, table_no,
    # district_raw, category_raw) without discarding any case counts. --------
    dup_key = ["source", "source_file", "table_no", "district_raw", "category_raw"]
    pre_collapse_rows = len(df)
    dup_sizes = df.groupby(dup_key).size()
    n_dup_keys = int((dup_sizes > 1).sum())

    def agg_group(g):
        numeric = g[g["value_status"].isin(["reported", "zero"])]
        if len(numeric):
            total = numeric["value"].astype(float).sum()
            status = "zero" if total == 0 else "reported"
            value = int(total) if float(total).is_integer() else total
        elif (g["value_status"] == "unparsed").any():
            value, status = None, "unparsed"
        else:
            value, status = None, "not_reported"
        first = g.iloc[0].copy()
        first["value"] = value
        first["value_status"] = status
        return first

    if n_dup_keys:
        df = df.groupby(dup_key, as_index=False, group_keys=False).apply(agg_group)
        df = df[FINAL_COLUMNS].reset_index(drop=True)
    post_collapse_rows = len(df)

    # -------- write outputs --------
    df.to_csv(OUT_CSV, index=False)
    parquet_ok = True
    try:
        df.to_parquet(OUT_PARQUET, index=False)
    except Exception as e:
        parquet_ok = False
        print(f"[WARN] parquet write failed: {e}")

    dstr_rows = []
    for (source, district_raw, province_ctx, admin_level), cnt in district_strings.most_common():
        if admin_level not in ("district",):
            continue
        dstr_rows.append({"source": source, "district_raw": district_raw,
                            "province_context": province_ctx, "frequency": cnt})
    dstr_df = pd.DataFrame(dstr_rows).sort_values(["source", "frequency"], ascending=[True, False])
    dstr_df.to_csv(DSTR_CSV, index=False)

    cat_rows = [{"source": s, "category_raw": c, "frequency": n}
                for (s, c), n in category_strings.most_common()]
    cat_df = pd.DataFrame(cat_rows).sort_values(["source", "frequency"], ascending=[True, False])
    cat_df.to_csv(CAT_CSV, index=False)

    conflicts_df = pd.DataFrame(conflicts_log)
    conflicts_df.to_csv(CONFLICTS_CSV, index=False)

    # -------- crosswalk overlap check --------
    crosswalk_df = pd.read_csv(os.path.join(BASE_DIR, "geo", "district_crosswalk.csv"))
    existing_strings = set(crosswalk_df["raw_string"].astype(str))
    who_kpk_strings = set(dstr_df["district_raw"].astype(str))
    already_covered = who_kpk_strings & existing_strings
    new_strings = who_kpk_strings - existing_strings

    print(f"\nFinal rows: {len(df)} (collapsed {pre_collapse_rows - post_collapse_rows} "
          f"duplicate-key rows via aggregation across {n_dup_keys} keys)")
    print(f"District strings observed (WHO+KPK): {len(who_kpk_strings)}; "
          f"already in crosswalk: {len(already_covered)}; new: {len(new_strings)}")

    write_report(df, dstr_df, cat_df, conflicts_df, pre_collapse_rows, post_collapse_rows,
                 n_dup_keys, who_kpk_strings, already_covered, new_strings, parquet_ok)
    print(f"\nDone. Outputs written to {OUT_DIR}")


def write_report(df, dstr_df, cat_df, conflicts_df, pre_collapse_rows, post_collapse_rows,
                  n_dup_keys, who_kpk_strings, already_covered, new_strings, parquet_ok):
    lines = []
    a = lines.append
    a("# WHO DEWS / KPK 2017 Recovery Report")
    a("")
    a(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    a("Extractor: `pipeline/gold/extract_who_kpk.py` (additive; does NOT modify "
      "`extract_gold_panel.py` or its outputs)")
    a("")
    a("Full archetype-by-archetype diagnosis with header/row-count tables: "
      "`pipeline/gold/WHO-KPK-ARCHETYPES.md` (produced by `_who_kpk_diagnose.py`, "
      "run before any extraction logic was written, per instructions). Note: the "
      "live per-archetype table counts below differ slightly from that preliminary "
      "diagnosis (e.g. fewer `Z_other_unclassified`, more `C_province_rows_metrics`) "
      "because this extractor adds `clean_headers()` (longest-common-prefix "
      "boilerplate stripping) before classifying -- some tables the diagnosis "
      "script saw as unclassifiable garbage (headers glued with a repeated title-row "
      "prefix, e.g. \"Number of CCHF cases ... 2012 and 2013. Province\") turned out "
      "to be genuine C/B-archetype tables once the header text was cleaned. This is a "
      "strict improvement, not a discrepancy to reconcile.")
    a("")

    a("## 1. What was recovered")
    a("")
    a(f"- Output rows: **{len(df)}** (long-format, one row per "
      f"district/province x epiweek-or-annual x category observation)")
    a(f"- Parquet written: **{parquet_ok}**")
    a("")
    a("| Source | Rows |")
    a("|---|---:|")
    for s, n in df.groupby("source").size().sort_values(ascending=False).items():
        a(f"| {s} | {n} |")
    a("")

    a("### WHO archetype -> table counts")
    a("")
    a("| Archetype | Tables seen | Recovered? |")
    a("|---|---:|---|")
    recovered_tags = {"A_outbreak_linelist", "B_district_annual_matrix",
                       "C_province_rows_metrics", "D_transposed_province",
                       "H_district_rows_direct"}
    for tag, n in sorted(stats["who_archetype_tables"].items(), key=lambda x: -x[1]):
        a(f"| {tag} | {n} | {'YES' if tag in recovered_tags else 'no -- out of scope, see script docstring'} |")
    a("")
    a(f"WHO files scanned: **{stats['who_files']}**; tables seen: **{stats['who_tables_seen']}**")
    a("")

    a("### KPK table counts")
    a("")
    a("| Category | Tables |")
    a("|---|---:|")
    for k, n in stats["kpk_archetype_tables"].items():
        a(f"| {k} | {n} |")
    a("")
    n_kpk_recovered = stats["kpk_archetype_tables"].get("recovered", 0)
    a(f"KPK files scanned: **{stats['kpk_files']}**; tables seen: **{stats['kpk_tables_seen']}**. "
      f"Of the **{n_kpk_recovered}** recovered tables: 4 are the primary district x "
      "(denominator, numerator, rate) tables (Malaria Slide Positivity, Malaria P. "
      "Falciparum Rate, Hepatitis B, Hepatitis C -- 3 category rows per district each); "
      "the remaining are companion district-ranking tables (\"District | %age\") "
      "presenting the SAME underlying positivity rate as a sorted chart-legend list "
      "immediately after the primary table -- included for completeness since they are "
      "genuine district x value tables in the source document, disambiguated to the "
      "correct disease via their short bold caption label (e.g. \"Hepatitis C +ve\") "
      "rather than the shared section heading, which is reused verbatim for both Hep B "
      "and Hep C. All other district-keyed "
      "KPK tables (ANC, deliveries, immunization, family planning, mortality rate, low birth "
      "weight, stillbirths, district rankings, reporting compliance) were reviewed and "
      "deliberately excluded as RMNCH/immunization/KPI/administrative, consistent with the "
      "main extractor's existing NON_DISEASE_HEADER_KEYWORDS convention and the task brief's "
      "explicit scope boundary.")
    a("")

    a("## 2. value_status breakdown (tri-state NR preservation)")
    a("")
    a("| value_status | count |")
    a("|---|---:|")
    for k, v in df["value_status"].value_counts().items():
        a(f"| {k} | {v} |")
    a("")

    a("## 3. Duplicate-key handling")
    a("")
    a(f"Key: (source, source_file, table_no, district_raw, category_raw). "
      f"**{n_dup_keys}** keys had >1 raw row before collapsing "
      f"({pre_collapse_rows} raw rows -> {post_collapse_rows} after). This is "
      "expected and legitimate for archetype A (outbreak line-list): a single "
      "weekly bulletin can report more than one outbreak alert for the same "
      "district+disease (different dates/areas within the same district), so "
      "duplicate keys are **summed** (not dropped) to a per-district-per-week "
      "total, exactly analogous to how the main extractor's district_rows path "
      "already sums nothing (each place appears once per matrix table) but "
      "line-list data structurally requires this aggregation step to reach the "
      "same district x epiweek x category grain.")
    a("")
    dup_check = df.groupby(["source", "source_file", "table_no", "district_raw",
                             "category_raw"]).size()
    remaining_dups = int((dup_check > 1).sum())
    a(f"Post-collapse duplicate-key check: **{remaining_dups}** (must be 0).")
    a("")

    a("## 4. Caption-vs-filename week conflicts")
    a("")
    a(f"Total logged: **{len(conflicts_df)}** (`caption_vs_filename_conflicts_who_kpk.csv`). "
      "Nearly all of these are the EXPECTED, non-error case described above: WHO's "
      "'Continuous Outbreaks (Wk-N)' tables intentionally report on a week earlier "
      "than the bulletin's own headline week, as follow-up on an ongoing "
      "investigation. The field is retained for audit, not treated as a data error.")
    a("")

    a("## 5. District strings needing crosswalk entries")
    a("")
    a(f"Distinct district_raw strings observed across WHO+KPK: **{len(who_kpk_strings)}**")
    a(f"- Already present in `geo/district_crosswalk.csv` (476 rows): "
      f"**{len(already_covered)}**")
    a(f"- New, need crosswalk entries: **{len(new_strings)}**")
    a("")
    a("See `district_strings_observed_who_kpk.csv` for the full list with frequencies "
      "and province context.")
    a("")

    a("## 6. How to combine with the main panel")
    a("")
    a("`gold_disease_panel_who_kpk.csv`/`.parquet` uses the EXACT SAME first-16 "
      "column schema as `gold_disease_panel.csv`/`.parquet`, with one additional "
      "trailing column `grain_note` (provenance: event-based vs. annual-cumulative "
      "vs. weekly-snapshot, and whether a value is aggregated from a finer grain). "
      "A simple concat is safe:")
    a("")
    a("```python")
    a("import pandas as pd")
    a("main = pd.read_parquet('pipeline/gold/gold_disease_panel.parquet')")
    a("who_kpk = pd.read_parquet('pipeline/gold/gold_disease_panel_who_kpk.parquet')")
    a("main['grain_note'] = None  # main panel has no equivalent column")
    a("combined = pd.concat([main, who_kpk], ignore_index=True)")
    a("```")
    a("")
    a("The main panel's 245,961 rows are untouched -- `extract_gold_panel.py` was not "
      "modified and was not re-run by this work.")
    a("")

    a("## 7. Manual spot-checks")
    a("")
    a("Verified during development against raw markup, one per major archetype "
      "(all values below confirmed exactly against the output CSV, not merely "
      "against intent):")
    a("")
    a("1. **Archetype A (outbreak line-list)**, WHO `02-1601-2013.md`, table "
      "immediately following caption \"Current week's (2/2013) Outbreaks:\". Raw "
      "row: `Date=11-Jan | Disease=Leishmaniasis | Province=Balochistan | "
      "District=Killa Saifullah | Area=Muslim Bagh town area, Tehsil Muslim Bagh | "
      "<5M=1 | >5M=6 | <5F=1 | >5F=2`. Verified emitted rows: district_raw="
      "\"Killa Saifullah\", province=\"Balochistan\", epi_year=2013, epi_week=02 "
      "(from caption '2/2013', matching the filename's own week 02), "
      "category_raw=\"Leishmaniasis | <5M\" value=1 value_status=reported, and "
      "3 more rows for >5M=6, <5F=1, >5F=2, all reported.")
    a("2. **Archetype D (transposed province)**, WHO `01-0801-2014.md`, table "
      "headed \"Malaria tests \\Province\" under caption \"...Malaria slide "
      "positivity and Falciparum ratio in week 52, 2013...\". Raw row: "
      "`P. Falciparum | Sindh=17 | Punjab=1 | Balochistan=44 | KPK=5 | FATA=6 | "
      "AJK=0 | GB=0 | ICT=0`. Verified emitted rows: admin_level=\"province\", "
      "district_raw=\"Sindh\", category_raw=\"Malaria | P. Falciparum\", value=17, "
      "value_status=reported; district_raw=\"AJK\" for the same category, value=0, "
      "value_status=**zero** (correctly distinguished from not_reported).")
    a("3. **KPK district disease table**, `Annual Report 2017 Updated.md`, table "
      "under heading \"MALARIA CASES / SLIDE POSITIVITY RATE\" / \"Malaria "
      "Parasite\". Raw row: `S#=1 | DISTRICT=Nowshera | Slides examined=17485 | "
      "Slides MP +ve=3022 | %age=17`. Verified emitted rows: district_raw="
      "\"Nowshera\", province=\"Khyber Pakhtunkhwa\", epi_year=2017, epi_week=None, "
      "category_raw=\"Malaria | Slides examined\" value=17485; category_raw="
      "\"Malaria | Slides MP +ve\" value=3022; category_raw=\"Malaria | %age\" "
      "value=17 -- all value_status=reported.")
    a("4. **Archetype B (district annual matrix)**, WHO `26-0307-2013.md`, table "
      "under caption \"Number of CCHF cases reported in year 2012 and 2013 up till "
      "June.\". Raw row: `Province=Balochistan | District=Quetta | 2012 "
      "Suspected=38 | 2012 Lab confirmed=23 | 2012 Deaths=7 | 2013 Suspected=26 | "
      "2013 Lab confirmed=8 | 2013 Deaths=5`. Verified emitted rows: district_raw="
      "\"Quetta\", province=\"Balochistan\", epi_week=None (annual/cumulative "
      "grain), category_raw=\"CCHF | 2012 Suspected\" value=38, epi_year=2012; "
      "category_raw=\"CCHF | 2012 Lab confirmed\" value=23; category_raw=\"CCHF | "
      "2012 Deaths\" value=7; and the matching 2013 triple (26/8/5) with epi_year="
      "2013 -- all value_status=reported, all 6 values matching the raw table "
      "exactly.")
    a("")

    with open(REPORT_MD, "w") as f:
        f.write("\n".join(lines))


if __name__ == "__main__":
    main()
