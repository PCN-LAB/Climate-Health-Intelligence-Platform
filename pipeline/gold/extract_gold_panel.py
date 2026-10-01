#!/usr/bin/env python3
"""
extract_gold_panel.py — CHIP canonical "gold panel" extractor.

Turns ~1,100 parsed bulletin markdown files (Data_sources_1/*/{MD,out/MD}/*.md,
containing embedded HTML <table> markup) into two tidy long-format panels:

  gold_disease_panel.csv  — district/province x epi-week x disease-category
                             observations (case counts, suspected-case counts,
                             screening positives, etc.)
  gold_vector_panel.csv   — PITB-DSS entomological/vector surveillance
                             measurements (containers, spots, houses checked)

It also emits handoff/audit artifacts:
  district_strings_observed.csv  — every distinct raw district/area string
  category_strings_observed.csv  — every distinct raw disease/category header
  EXTRACTION-REPORT.md           — full run report + validation results

Design notes (see docs/ORCHESTRATOR-FINDINGS.md F-B, F-D, F-H(4) and
ADR-005 / ADR-008 for the requirements this implements):

  * Tables are real (slightly malformed) HTML <table> markup: <thead> exists,
    but data <tr> rows are siblings of <thead>, not wrapped in <tbody>. We
    parse each isolated <table>...</table> fragment with BeautifulSoup+lxml,
    which auto-repairs this and still returns all <tr> in document order.
  * Two orientations exist and are auto-detected from the FIRST header cell:
      - "district_rows"   first header ~ "District(s)"      -> districts are ROWS
      - "transposed"      first header ~ "Disease(s) Name"  -> districts/provinces
                                                                 are COLUMNS
  * NR / N/A / "-" / blank is preserved as a distinct value_status
    ('not_reported') from an actually-reported zero ('zero') and a real
    positive count ('reported'). This is the single most consequential fix
    over the existing silver pipeline (pipeline/silver/parse_silver.py),
    whose clean_cell() collapses all three to NULL.
  * Total / Grand Total / province-aggregate rows (or columns, in transposed
    tables) are NOT emitted as districts. They get is_total=True and
    admin_level in {'province','aggregate'}.
  * Cross-page table stitching follows the same idea as parse_silver.py's
    is_line_noise() + header/column-count match, reimplemented here (that
    file is read-only reference, not imported).

Re-run with:  /home/usaid/Desktop/CHIP_full/.venv/bin/python extract_gold_panel.py
"""

import os
import re
import sys
import html
import glob
import csv
import json
from collections import defaultdict, Counter
from datetime import datetime

from bs4 import BeautifulSoup
import pandas as pd

# --------------------------------------------------------------------------
# CONFIG
# --------------------------------------------------------------------------

BASE_DIR = "/home/usaid/Desktop/CHIP_full"
DATA_DIR = os.path.join(BASE_DIR, "Data_sources_1")
OUT_DIR = os.path.join(BASE_DIR, "pipeline", "gold")
SCRATCH_DIR = "/home/usaid/.claude/jobs/70b42e93/tmp"

# ontology/normalize_category.py's normalize() strips Unicode Cc/Cf control
# chars (PDF extraction leaks literal U+0002 into cells -- 56 labels / 9,467
# rows measured) before case/whitespace/punctuation folding. Reused here
# (not reimplemented) for the spanning-cell district-vocabulary gate (Task 1,
# spec Issue A) so the match key is identical to every other consumer's.
sys.path.insert(0, os.path.join(BASE_DIR, "ontology"))
from normalize_category import normalize as normalize_category_label  # noqa: E402

# Source -> list of MD directories to scan (glob-relative to DATA_DIR).
# Some sources use out/MD instead of MD; PITB-DSS is split by year folder.
SOURCE_MD_DIRS = {
    "NIH": [os.path.join(DATA_DIR, "NIH", "MD")],
    "DHIS": [os.path.join(DATA_DIR, "DHIS", "MD")],
    "WHO": [os.path.join(DATA_DIR, "WHO", "MD")],
    "PITB-DSS": sorted(glob.glob(os.path.join(DATA_DIR, "PITB-DSS", "*", "MD"))),
    "AJK": [os.path.join(DATA_DIR, "AJK", "out", "MD")],
    "KPK": [os.path.join(DATA_DIR, "KPK Report 2017", "out", "MD")],
    "Punjab Health Week": [os.path.join(DATA_DIR, "Punjab Health Week 2", "MD")],
}

# Hard-coded province context for sources that are single-province by
# construction (the bulletins never say "Punjab" on every table).
SOURCE_FIXED_PROVINCE = {
    "DHIS": "Punjab",
    "PITB-DSS": "Punjab",
    "AJK": "AJK",
    "Punjab Health Week": "Punjab",
}

# --------------------------------------------------------------------------
# Keyword vocabularies
# --------------------------------------------------------------------------

DISTRICT_HEADER_TOKENS = {"district", "districts"}
# NOTE: bare "disease" (singular) is deliberately excluded -- NIH's VPD
# week-trend tables ("Disease | W3 | W4 | W5") use exactly that header and
# are a time series, not a district/province breakdown. Including it caused
# a large false-positive inflation (W3/W4/W5 misread as "places") during
# development; see EXTRACTION-REPORT.md Sec 11.
DISEASE_HEADER_TOKENS = {"disease name", "diseases", "disease name(s)"}

# Captions/headings that mark a table as explicitly out-of-scope per the
# task brief ("skip non-disease tables (lab confirmations, staffing,
# narrative tables)"), independent of whether it otherwise passes the
# orientation/keyword gates.
CAPTION_SKIP_KEYWORDS = [
    "laboratories confirmed", "laboratory confirm", "lab confirm",
    "public health laboratories", "staffing", "human resource",
    "ongoing event", "field report", "training session", "reporting site",
    "reporting compliance", "compliance of idsr", "compliance rate",
    "legend",
]

WEEK_TOKEN_RE = re.compile(
    r"^(w\d{1,2}|wk[\s-]?\d{1,2}(-\d{4})?|week\s*\d{1,2}(-\d{4})?)$", re.IGNORECASE
)

# Cumulative year-to-date detector (spec Issue B / Task 2). Two independent
# signals, per the task brief:
#   1. An explicit "WEEK 1 TO WEEK N" range (PITB-DSS "FOCUSING <disease>"
#      sections, e.g. "FOCUSING MENINGITIS (WEEK 1 TO WEEK 31, 2015)
#      TOTAL ENTRIES = 328" -- verified in
#      Data_sources_1/PITB-DSS/2015/MD/DSS-Bulletin-Week-31.md). This line
#      never contains the literal word "cumulative".
#   2. The literal word "CUMULATIVE" (WHO's "Cumulative number of selected
#      health events reported in Epi-week 1 to N, YYYY" table captions use
#      "Epi-week 1 to N", NOT "week 1 to week N", so signal 1 alone misses
#      it -- signal 2 catches it independently).
WEEK_RANGE_RE = re.compile(r"week\s*1\s*to\s*week\s*(\d+)", re.IGNORECASE)
CUMULATIVE_KEYWORD_RE = re.compile(r"\bcumulative\b", re.IGNORECASE)

# Row/column labels that mean "this is an aggregate, not an admin unit".
# Split in two: GENERIC_TOTAL_LABELS always means aggregate, regardless of
# context. PROVINCE_COUNTRY_LABELS only means aggregate when the *admin
# level being emitted* is 'district' (a district can never legitimately be
# named "Sindh") -- when the admin level is 'province' these are the
# legitimate place values (NIH Table 1's columns ARE province names) and
# must NOT be flagged as totals, or every province row would be wrongly
# folded into admin_level='aggregate'.
GENERIC_TOTAL_LABELS = {"total", "grand total", "overall", "sub total", "subtotal", "sum"}
PROVINCE_COUNTRY_LABELS = {
    "pakistan", "punjab", "sindh", "kp", "khyber pakhtunkhwa", "balochistan",
    "ajk", "aj&k", "aj & k", "gb", "gilgit baltistan", "ict", "islamabad",
}

# NR-tri-state vocabulary (case-insensitive, whole-cell match after
# whitespace collapse).
NOT_REPORTED_TOKENS = {
    "nr", "n.r", "n.r.", "n/r", "na", "n/a", "n.a", "n.a.", "-", "--", "---",
    "—", "–", "...", "nil", "not reported", "no data", "x", "n.d.", "nd",
}

# Vector/entomological surveillance header keywords -> route to vector panel.
VECTOR_HEADER_KEYWORDS = [
    "container", "houses checked", "houses positive", "house checked",
    "house positive", "spots checked", "spots positive", "spot checked",
    "spot positive", "breteau", "larval", "number of spots", "number of houses",
    "indoor surveillance", "outdoor surveillance",
]

# Disease / syndrome / surveillance-construct keyword list (F-D), used to
# decide whether a district_rows table is a genuine disease table (as
# opposed to RMNCH/immunization/administrative/KPI district tables, which
# also key on "District" but are out of scope per the task brief).
# NOTE: matched with word-boundary regex (_DISEASE_RE, built below), NOT raw
# substring containment -- short acronyms like "ili"/"tb"/"nt"/"ari"/"sti"
# false-positive badly under substring matching (e.g. "ili" inside
# "faciLIty", "ari" inside "malARIa", "sti" inside "conSTItute", "tb" inside
# "outTBreak"). See _keyword_regex().
DISEASE_KEYWORDS = [
    "cholera", "ili", "influenza-like", "malaria", "typhoid", "sari",
    "measles", "dog bite", "animal bite", "awd", "dengue", "mumps", "afp",
    "flaccid paralysis", "meningitis", "pertussis", "diphtheria",
    "brucellosis", "cchf", "haemorrhagic", "hemorrhagic", "chikungunya",
    "polio", "covid", "influenza", "rabies", "mpox", "monkeypox",
    "hepatitis", "avh", "vh", "leishmaniasis", "leishmania", "pneumonia",
    "tetanus", "nt", "anthrax", "tb", "tuberculosis", "nipah", "zika",
    "alri", "ari", "acute respiratory", "diarrhea", "diarrhoea",
    "dysentery", "b. diarrhea", "ad", "enteric",
    "fever", "chickenpox", "chicken pox", "varicella", "scabies",
    "hiv", "aids", "syphilis", "sti", "leprosy", "cl", "rubella", "crs",
    "snake bite", "worm infestation", "trachoma", "yellow fever",
]

# Headers that indicate a district table is RMNCH/immunization/KPI/lab-
# confirmation/administrative rather than a disease-case-count table, even
# though "District" is the first column. Used only as a *tiebreaker* when no
# disease keyword matches any other column.
NON_DISEASE_HEADER_KEYWORDS = [
    "anc", "antenatal", "delivery", "deliveries", "live birth", "stillbirth",
    "vaccine", "vaccination", "pentavalent", "immuniz", "fp visit",
    "family planning", "score", "percentage", "%age", "opd visit",
    "ipd admission", "surger", "referred", "reporting compliance",
    "daily ipd", "daily opd", "daily rmnch", "screened", "+ve",
    "mortality rate", "low birth weight", "anemia status",
]

MONTH_NAMES = {
    "jan", "january", "feb", "february", "mar", "march", "apr", "april",
    "may", "jun", "june", "jul", "july", "aug", "august", "sep", "sept",
    "september", "oct", "october", "nov", "november", "dec", "december",
}

# --------------------------------------------------------------------------
# Generic text helpers
# --------------------------------------------------------------------------

WS_RE = re.compile(r"\s+")


def norm_ws(s):
    if s is None:
        return ""
    s = html.unescape(str(s))
    s = WS_RE.sub(" ", s).strip()
    return s


def norm_key(s):
    """Lowercased, whitespace-collapsed, for matching."""
    return norm_ws(s).lower()


NOISE_PHRASES = [
    "health security agency logo", "usaid logo", "organization logo", "unicef",
    "idsr weekly", "dhis2 weekly bulletin", "directorate general",
    "cooper road", "cooper-road", "hmis.pb@yahoo.com", "photograph of",
    "ministry of national health services", "national institute of health",
    "disease early warning system", "weekly epidemiological bulletin",
    "pakistan logo", "globe illustration", "background medical illustration",
    "government of punjab logo", "specialized healthcare", "logo logo",
    "world health organization logo", "nih logo", "who logo", "cdc logo",
    "punjab information technology board", "king edward medical",
    "university of agriculture faisalabad", "institute of public health",
    "phb@nih.org.pk", "www.phb.nih.org.pk", "seal",
]


def is_line_noise(line):
    """PDF-conversion / page-break noise between stitched table fragments.
    Reimplementation of the pattern used by pipeline/silver/parse_silver.py
    (read for reference only, not imported)."""
    line = line.strip()
    if not line:
        return True
    if re.match(r"^-{3,}$", line):
        return True
    if re.match(r"^\d+\s*\|\s*page$", line, re.I):
        return True
    if re.match(r"^page\s*\|\s*\d+$", line, re.I):
        return True
    if re.match(r"^pg\.?\s*\d+$", line, re.I):
        return True
    if re.match(r"^\d+$", line):
        return True
    if re.match(r"^\d+\s*/\s*\d+$", line):  # "4/8" page-of-N footer
        return True
    low = line.lower()
    for phrase in NOISE_PHRASES:
        if phrase in low:
            return True
    return False


# --------------------------------------------------------------------------
# Cell value tri-state parsing
# --------------------------------------------------------------------------

def parse_cell_value(raw_text):
    """Returns (value, value_status) for a data cell.

    value_status in {'reported', 'zero', 'not_reported', 'unparsed'}.
    'unparsed' means non-numeric, non-NR free text (rare; logged for audit).
    """
    txt = norm_ws(raw_text)
    if txt == "":
        return None, "not_reported"
    low = txt.lower().strip(" .")
    if low in NOT_REPORTED_TOKENS:
        return None, "not_reported"
    cleaned = txt.replace(",", "").strip()
    is_pct = cleaned.endswith("%")
    if is_pct:
        cleaned = cleaned[:-1].strip()
    if cleaned in ("", "-", "--"):
        return None, "not_reported"
    try:
        if re.fullmatch(r"-?\d+", cleaned):
            v = int(cleaned)
        elif re.fullmatch(r"-?\d+\.\d+", cleaned):
            v = float(cleaned)
        else:
            return None, "unparsed"
    except ValueError:
        return None, "unparsed"
    if v == 0:
        return 0, "zero"
    return v, "reported"


# --------------------------------------------------------------------------
# HTML table -> grid parsing (handles colspan/rowspan + multi-row headers)
# --------------------------------------------------------------------------

class ParsedTable:
    __slots__ = (
        "headers", "rows", "n_header_rows", "raw_html", "row_span_flags",
        "header_rows", "header_pieces", "spans",
    )

    def __init__(self, headers, rows, n_header_rows, raw_html, row_span_flags=None,
                 header_rows=None, header_pieces=None, spans=None):
        self.headers = headers          # flat list[str], one per data column
        self.rows = rows                # list[list[str]] raw cell text
        self.n_header_rows = n_header_rows
        self.raw_html = raw_html
        # row_span_flags[i] is True iff rows[i] came from a <tr> containing
        # EXACTLY ONE <td>/<th> with colspan > 1 (a "lone spanning cell" row
        # -- Task 1 / spec Issue A detection target). Parallel list to
        # `rows`; stitch_blocks() extends both together.
        self.row_span_flags = row_span_flags if row_span_flags is not None else []
        # --- source-cell-coordinate plumbing (additive; nothing above depends on it) ---
        # header_rows[g] = expanded header row g (g = 0-based grid row), list[str]
        self.header_rows = header_rows if header_rows is not None else []
        # header_pieces[col] = [(grid_row, text), ...] top-to-bottom: the exact header
        # cells whose text was joined into headers[col]
        self.header_pieces = header_pieces if header_pieces is not None else {}
        # spans: origin cells of every colspan>1/rowspan>1 cell, in grid coordinates
        # (header rows first, then data rows offset by len(header_rows))
        self.spans = spans if spans is not None else []


def _expand_row(cells_meta, occupancy, row_idx, ncols_hint=None):
    """cells_meta: list of (text, colspan, rowspan) for this <tr>'s own cells
    (in document order). occupancy: dict[(row,col)] -> True for cells already
    claimed by a rowspan from a previous row. Returns list of (col_idx, text,
    colspan, rowspan) placements and mutates occupancy for future rows."""
    placements = []
    col = 0
    for text, colspan, rowspan in cells_meta:
        while occupancy.get((row_idx, col)):
            col += 1
        placements.append((col, text, colspan, rowspan))
        for r in range(row_idx, row_idx + rowspan):
            for c in range(col, col + colspan):
                occupancy[(r, c)] = True
        col += colspan
    return placements


def parse_html_table(table_html):
    """Parse one isolated <table>...</table> fragment into a ParsedTable,
    or None if it has no usable data rows."""
    soup = BeautifulSoup(table_html, "lxml")
    table = soup.find("table")
    if table is None:
        return None
    trs = table.find_all("tr")
    if not trs:
        return None

    # Determine header rows: consecutive rows from the top that are
    # entirely <th> cells (covers both single-row and 2-row rowspan/colspan
    # headers, e.g. PITB's Indoor/Outdoor Surveillance group header).
    header_row_idx = []
    for i, tr in enumerate(trs):
        cells = tr.find_all(["th", "td"], recursive=False)
        if not cells:
            continue
        if all(c.name == "th" for c in cells):
            header_row_idx.append(i)
        else:
            break

    if not header_row_idx:
        # Fallback: first row is headers if it looks like text, not numbers
        first = trs[0].find_all(["th", "td"], recursive=False)
        texts = [norm_ws(c.get_text()) for c in first]
        looks_textual = any(
            t and not re.match(r"^-?[\d,]+(\.\d+)?%?$", t) for t in texts
        )
        if looks_textual:
            header_row_idx = [0]
        else:
            header_row_idx = []

    occupancy = {}
    header_grid = {}  # col -> list of text pieces top-to-bottom
    header_pieces = {}  # col -> [(grid_row, text)] parallel to header_grid
    header_cells = []   # (grid_row, col, text, colspan, rowspan)
    ncols = 0
    g_row = 0
    for hi in header_row_idx:
        tr = trs[hi]
        cells_meta = []
        for c in tr.find_all(["th", "td"], recursive=False):
            colspan = int(c.get("colspan", 1) or 1)
            rowspan = int(c.get("rowspan", 1) or 1)
            cells_meta.append((norm_ws(c.get_text()), colspan, rowspan))
        placements = _expand_row(cells_meta, occupancy, hi)
        if not cells_meta:
            continue
        for col, text, colspan, rowspan in placements:
            header_cells.append((g_row, col, text, colspan, rowspan))
            for c in range(col, col + colspan):
                ncols = max(ncols, c + 1)
                if text:
                    header_grid.setdefault(c, []).append(text)
                    header_pieces.setdefault(c, []).append((g_row, text))
        g_row += 1

    headers = []
    for c in range(ncols):
        parts = header_grid.get(c, [])
        # de-duplicate consecutive repeats (rowspan text appears once already)
        seen = []
        for p in parts:
            if not seen or seen[-1] != p:
                seen.append(p)
        headers.append(norm_ws(" ".join(seen)) if seen else f"col_{c}")

    # Data rows: everything after the header rows.
    data_row_idx = [i for i in range(len(trs)) if i not in set(header_row_idx)]
    rows = []
    row_span_flags = []
    data_cells = []  # (rows_idx, col, colspan, rowspan)
    row_occ = {}
    for out_r, ri in enumerate(data_row_idx):
        tr = trs[ri]
        cells_meta = []
        for c in tr.find_all(["th", "td"], recursive=False):
            colspan = int(c.get("colspan", 1) or 1)
            rowspan = int(c.get("rowspan", 1) or 1)
            cells_meta.append((norm_ws(c.get_text()), colspan, rowspan))
        if not cells_meta:
            continue
        # Lone spanning cell: this <tr> is exactly one <td colspan=N> (N>1)
        # with no sibling cells -- the raw-HTML signature process_table()
        # uses to detect zero-case district rows vs. genuine unparsed noise.
        is_spanning = len(cells_meta) == 1 and cells_meta[0][1] > 1
        placements = _expand_row(cells_meta, row_occ, out_r)
        row_vals = [""] * max(ncols, max((p[0] + p[2] for p in placements), default=0))
        for col, text, colspan, rowspan in placements:
            data_cells.append((len(rows), col, colspan, rowspan))
            for c in range(col, col + colspan):
                row_vals[c] = text
        rows.append(row_vals)
        row_span_flags.append(is_spanning)

    if not rows:
        return None

    # Pad/truncate headers to the widest data row actually seen.
    max_row_len = max(len(r) for r in rows)
    while len(headers) < max_row_len:
        headers.append(f"col_{len(headers)}")

    # Disambiguate columns that flattened to an identical header string.
    # This happens when a 2-row header has a group-title cell (e.g. "OPD
    # VISITS BY FACILITY TYPE WISE") spanning several sub-columns (BHU/RHC/
    # THQ/...) that have no distinguishable sub-header text of their own --
    # without this, several genuinely different data columns collide onto
    # one category_raw string, silently overwriting each other downstream
    # and tripping the (source, source_file, table_no, district_raw,
    # category_raw) uniqueness expectation.
    seen_counts = {}
    disambiguated = []
    for h in headers:
        seen_counts[h] = seen_counts.get(h, 0) + 1
        disambiguated.append(h)
    dup_headers = {h for h, n in seen_counts.items() if n > 1}
    if dup_headers:
        running = {}
        for i, h in enumerate(headers):
            if h in dup_headers:
                running[h] = running.get(h, 0) + 1
                disambiguated[i] = f"{h} [col {running[h]}]"
    headers = disambiguated

    # Expanded header rows + span origins, in final-grid coordinates.
    n_grid_hdr = g_row
    width = max(max_row_len, ncols)
    header_rows = [[""] * width for _ in range(n_grid_hdr)]
    spans = []
    for gr, col, text, colspan, rowspan in header_cells:
        for c in range(col, col + colspan):
            if c < width:
                header_rows[gr][c] = text
        if colspan > 1 or rowspan > 1:
            spans.append({"row": gr, "col": col, "rowspan": rowspan, "colspan": colspan})
    for ridx, col, colspan, rowspan in data_cells:
        if colspan > 1 or rowspan > 1:
            spans.append({"row": n_grid_hdr + ridx, "col": col,
                          "rowspan": rowspan, "colspan": colspan})
    return ParsedTable(headers, rows, len(header_row_idx), table_html, row_span_flags,
                       header_rows, header_pieces, spans)


# --------------------------------------------------------------------------
# File-level table discovery: captions, headings, stitching
# --------------------------------------------------------------------------

TABLE_RE = re.compile(r"<table[^>]*>.*?</table>", re.DOTALL | re.IGNORECASE)
HEADING_RE = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
FOCUSING_RE = re.compile(r"^#{1,6}\s*focusing\s+(.*?)\s*$", re.IGNORECASE)
BOLD_LINE_RE = re.compile(r"^\*{2,4}\s*(.*?)\s*\*{2,4}$")


class TableBlock:
    __slots__ = (
        "parsed", "immediate_caption", "current_heading", "current_focusing",
        "cumulative_start_week", "cumulative_end_week",
        "start_char", "end_char",
    )

    def __init__(self, parsed, immediate_caption, current_heading,
                 current_focusing, cumulative_start_week, cumulative_end_week,
                 start_char, end_char):
        self.parsed = parsed
        self.immediate_caption = immediate_caption
        self.current_heading = current_heading
        self.current_focusing = current_focusing
        # Task 2 / spec Issue B: "WEEK 1 TO WEEK N" scope propagated forward
        # from a "# FOCUSING <disease>" section's range line, the same way
        # current_focusing itself propagates -- see discover_table_blocks().
        self.cumulative_start_week = cumulative_start_week
        self.cumulative_end_week = cumulative_end_week
        self.start_char = start_char
        self.end_char = end_char


def discover_table_blocks(content):
    """Single forward pass: locate every <table>, its char span, and the
    metadata context (nearest caption line, nearest markdown heading,
    nearest 'FOCUSING <disease>' heading, and any active cumulative
    WEEK 1 TO WEEK N range) active at that point."""
    lines = content.splitlines(keepends=True)
    offsets = []
    pos = 0
    for ln in lines:
        offsets.append(pos)
        pos += len(ln)

    table_matches = list(TABLE_RE.finditer(content))
    table_spans = [(m.start(), m.end()) for m in table_matches]

    # map char offset -> line index (simple linear scan; files are modest)
    def line_of(char_pos):
        lo, hi = 0, len(offsets) - 1
        while lo < hi:
            mid = (lo + hi + 1) // 2
            if offsets[mid] <= char_pos:
                lo = mid
            else:
                hi = mid - 1
        return lo

    table_start_lines = [line_of(s) for s, e in table_spans]
    table_end_lines = [line_of(e) for s, e in table_spans]
    in_table_line = [False] * len(lines)
    for sl, el in zip(table_start_lines, table_end_lines):
        for i in range(sl, min(el + 1, len(lines))):
            in_table_line[i] = True

    current_heading = None
    current_focusing = None
    # Reset to None whenever a NEW "# FOCUSING <disease>" heading is seen (a
    # fresh disease section starts, and PITB's range line -- e.g.
    # "(WEEK 1 TO WEEK 31, 2015)" -- always appears on its own line
    # immediately after it, so this state is set again within 1-2 lines when
    # the section IS cumulative, and correctly stays None when it isn't).
    current_cum_start = None
    current_cum_end = None
    last_caption_candidate = None
    # (immediate_caption, current_heading, current_focusing, cum_start, cum_end)
    blocks_meta = []
    table_ptr = 0
    for i, raw_line in enumerate(lines):
        line = raw_line.rstrip("\n")
        stripped = line.strip()
        if table_ptr < len(table_start_lines) and i == table_start_lines[table_ptr]:
            blocks_meta.append((last_caption_candidate, current_heading, current_focusing,
                                 current_cum_start, current_cum_end))
            table_ptr += 1
            # don't fall through to updating caption tracker with this line
            continue
        if in_table_line[i]:
            continue
        fm = FOCUSING_RE.match(stripped)
        if fm:
            current_focusing = norm_ws(fm.group(1))
            current_cum_start = None
            current_cum_end = None
        wr = WEEK_RANGE_RE.search(stripped)
        if wr:
            current_cum_start = 1
            current_cum_end = int(wr.group(1))
        hm = HEADING_RE.match(stripped)
        if hm:
            current_heading = norm_ws(hm.group(2))
        if stripped and not is_line_noise(stripped):
            last_caption_candidate = stripped

    blocks = []
    for idx, (m, (cap, head, foc, cum_s, cum_e)) in enumerate(zip(table_matches, blocks_meta)):
        parsed = parse_html_table(m.group(0))
        blocks.append(TableBlock(parsed, cap, head, foc, cum_s, cum_e, m.start(), m.end()))
    return blocks


def header_signature(headers):
    return tuple(norm_key(h) for h in headers)


def stitch_blocks(blocks, content):
    """Merge a table fragment into the previous one when the gap between
    them is pure page-break noise and the (non-empty) header matches."""
    stitched = []
    for b in blocks:
        if b.parsed is None:
            continue
        if stitched:
            prev = stitched[-1]
            gap = content[prev.end_char:b.start_char]
            gap_is_noise = all(is_line_noise(l) for l in gap.splitlines())
            same_width = len(b.parsed.headers) == len(prev.parsed.headers)
            headers_compat = (
                b.parsed.n_header_rows == 0
                or header_signature(b.parsed.headers) == header_signature(prev.parsed.headers)
            )
            same_caption = (
                b.immediate_caption is None
                or b.immediate_caption == prev.immediate_caption
            )
            if gap_is_noise and same_width and headers_compat and same_caption:
                # span origins of the appended rows shift down by what is already in
                # the stitched grid (continuation's own header rows are dropped)
                off = len(prev.parsed.header_rows) + len(prev.parsed.rows)
                b_hdr = len(b.parsed.header_rows)
                for sp in b.parsed.spans:
                    if sp["row"] >= b_hdr:  # data-row span
                        prev.parsed.spans.append(dict(sp, row=sp["row"] - b_hdr + off))
                prev.parsed.rows.extend(b.parsed.rows)
                prev.parsed.row_span_flags.extend(b.parsed.row_span_flags)
                prev.end_char = b.end_char
                continue
        stitched.append(b)
    return stitched


# --------------------------------------------------------------------------
# Caption / filename metadata parsing
# --------------------------------------------------------------------------

NIH_CAPTION_RE = re.compile(
    # NOTE: deliberately NOT requiring the literal word "distribution" --
    # several bulletins' PDF->text conversion corrupts the "ti" ligature to
    # stray Unicode (e.g. "distribuƟon", U+019F), so we bridge "wise" to
    # "week" with a lazy wildcard instead of matching the literal word.
    r"table\s*(\d+)\s*:\s*(district|province/area|province)[\s-]*wise\b.*?"
    r"(?:week|epi\s*week)\s*(\d{1,2})\s*,\s*([A-Za-z &/]+?)\s*\.?\s*[*\s]*$",
    re.IGNORECASE,
)
NIH_FNAME_RE = re.compile(r"(\d{1,2})-(\d{4})")

WHO_FNAME_RE = re.compile(r"^(\d{2})-(\d{2})(\d{2})-(\d{4})\.md$", re.IGNORECASE)
WHO_INTEXT_WEEK_RE = re.compile(
    r"epidemiological week\s*(?:no\.?)?\s*(\d{1,2})\D{0,30}?(\d{4})", re.IGNORECASE
)

PITB_INTEXT_WEEK_RE = re.compile(
    r"epidemiological week\s*no\.?\s*(\d{1,2})\s*\([^)]*?(\d{4})", re.IGNORECASE
)
PITB_FNAME_RE = re.compile(r"week[\s_-]*(\d{1,2})[.,]?\s*(\d{4})?", re.IGNORECASE)

AJK_HEADING_WEEK_RE = re.compile(r"epi\s*week\s*#?\s*(\d{1,2})", re.IGNORECASE)
AJK_FNAME_RE = re.compile(r"epi-week-(\d{1,2})_(\d{4})", re.IGNORECASE)

DHIS_FNAME_WEEK_RE = re.compile(r"week[_\s]*(\d{1,2})", re.IGNORECASE)
DHIS_INTEXT_YEAR_RE = re.compile(r"\(\s*[^)]*?(\d{4})\s*\)")

DATE_RE = re.compile(
    r"(\d{1,2})(?:st|nd|rd|th)?\s+(January|February|March|April|May|June|July|"
    r"August|September|October|November|December)\s*,?\s+(\d{4})",
    re.IGNORECASE,
)
MONTH_NUM = {
    m: i + 1 for i, m in enumerate([
        "january", "february", "march", "april", "may", "june", "july",
        "august", "september", "october", "november", "december",
    ])
}


def find_publication_date(content):
    m = DATE_RE.search(content[:4000])
    if not m:
        return None
    day, month, year = m.groups()
    try:
        return f"{int(year):04d}-{MONTH_NUM[month.lower()]:02d}-{int(day):02d}"
    except Exception:
        return None


def epiweek_id(year, week):
    if year is None or week is None:
        return None
    try:
        return f"{int(year)}-W{int(week):02d}"
    except Exception:
        return None


# --------------------------------------------------------------------------
# Per-source metadata resolvers.
# Each returns dict(epi_year, epi_week, province_ctx, table_no, grain,
#                    conflict) where grain in {'district','province', None}
# --------------------------------------------------------------------------

def resolve_nih(block, filename, content, conflicts, fname_wy):
    meta = {"epi_year": None, "epi_week": None, "province_ctx": None,
            "table_no": None, "grain": None}
    cap = block.immediate_caption or ""
    m = NIH_CAPTION_RE.search(cap)
    cap_week = cap_prov = table_no = grain = None
    if m:
        table_no = int(m.group(1))
        grain_word = m.group(2).lower()
        grain = "province" if grain_word.startswith("province") else "district"
        cap_week = int(m.group(3))
        cap_prov = norm_ws(m.group(4)).rstrip(".")
    meta["table_no"] = table_no
    meta["grain"] = grain
    meta["province_ctx"] = cap_prov
    fname_week, fname_year = fname_wy
    meta["epi_week"] = cap_week if cap_week is not None else fname_week
    meta["epi_year"] = fname_year
    if cap_week is not None and fname_week is not None and cap_week != fname_week:
        conflicts.append({
            "source": "NIH", "source_file": filename, "table_caption": cap,
            "field": "epi_week", "caption_value": cap_week,
            "filename_value": fname_week,
        })
    return meta


def resolve_dhis(block, filename, content, conflicts, fname_wy):
    meta = {"epi_year": None, "epi_week": None, "province_ctx": "Punjab",
            "table_no": None, "grain": None}
    # NOTE: fname_wy is only populated for NIH (see nih_filename_week_year);
    # DHIS week comes straight from its own filename pattern (week_NN...md)
    # instead, since gather_files() already restricted DHIS to that pattern.
    fm = DHIS_FNAME_WEEK_RE.search(os.path.basename(filename))
    fname_week = int(fm.group(1)) if fm else None
    year = None
    ym = DHIS_INTEXT_YEAR_RE.search(content[:1500])
    if ym:
        year = int(ym.group(1))
    else:
        ym2 = re.search(r"\b(20\d{2})\b", content[:1500])
        if ym2:
            year = int(ym2.group(1))
    meta["epi_week"] = fname_week
    meta["epi_year"] = year
    cap = block.immediate_caption or block.current_heading or ""
    meta["grain"] = "district"  # only reached if header gate already passed
    return meta


def resolve_pitb(block, filename, content, conflicts, fname_wy):
    meta = {"epi_year": None, "epi_week": None, "province_ctx": "Punjab",
            "table_no": None, "grain": "district"}
    im = PITB_INTEXT_WEEK_RE.search(content[:2000])
    intext_week = intext_year = None
    if im:
        intext_week, intext_year = int(im.group(1)), int(im.group(2))
    fm = PITB_FNAME_RE.search(filename)
    fname_week = fname_year = None
    if fm:
        fname_week = int(fm.group(1))
        if fm.group(2):
            fname_year = int(fm.group(2))
    if fname_year is None:
        # fall back to the year-named parent folder (PITB-DSS/2017/MD/...)
        ym = re.search(r"(20\d{2})", os.path.dirname(os.path.dirname(filename)))
        if ym:
            fname_year = int(ym.group(1))
    meta["epi_week"] = intext_week if intext_week is not None else fname_week
    meta["epi_year"] = intext_year if intext_year is not None else fname_year
    if intext_week is not None and fname_week is not None and intext_week != fname_week:
        conflicts.append({
            "source": "PITB-DSS", "source_file": filename,
            "table_caption": block.immediate_caption or block.current_heading,
            "field": "epi_week", "caption_value": intext_week,
            "filename_value": fname_week,
        })
    return meta


def resolve_ajk(block, filename, content, conflicts, fname_wy):
    meta = {"epi_year": None, "epi_week": None, "province_ctx": "AJK",
            "table_no": None, "grain": "district"}
    hm = AJK_HEADING_WEEK_RE.search(content[:1200])
    head_week = int(hm.group(1)) if hm else None
    fm = AJK_FNAME_RE.search(filename)
    fname_week = fname_year = None
    if fm:
        fname_week, fname_year = int(fm.group(1)), int(fm.group(2))
    meta["epi_week"] = head_week if head_week is not None else fname_week
    meta["epi_year"] = fname_year
    if head_week is not None and fname_week is not None and head_week != fname_week:
        conflicts.append({
            "source": "AJK", "source_file": filename,
            "table_caption": block.immediate_caption,
            "field": "epi_week", "caption_value": head_week,
            "filename_value": fname_week,
        })
    return meta


def resolve_who(block, filename, content, conflicts, fname_wy):
    meta = {"epi_year": None, "epi_week": None, "province_ctx": None,
            "table_no": None, "grain": "district"}
    fm = WHO_FNAME_RE.match(os.path.basename(filename))
    fname_week = fname_year = None
    if fm:
        fname_week = int(fm.group(1))
        fname_year = int(fm.group(4))
    im = WHO_INTEXT_WEEK_RE.search(content[:1500])
    intext_week = intext_year = None
    if im:
        intext_week, intext_year = int(im.group(1)), int(im.group(2))
    meta["epi_week"] = fname_week if fname_week is not None else intext_week
    meta["epi_year"] = fname_year if fname_year is not None else intext_year
    if intext_week is not None and fname_week is not None and intext_week != fname_week:
        conflicts.append({
            "source": "WHO", "source_file": filename,
            "table_caption": block.immediate_caption or block.current_heading,
            "field": "epi_week", "caption_value": intext_week,
            "filename_value": fname_week,
        })
    return meta


def resolve_kpk_punjab(block, filename, content, conflicts, fname_wy):
    meta = {"epi_year": None, "epi_week": None, "province_ctx": None,
            "table_no": None, "grain": "district"}
    ym = re.search(r"\b(20\d{2})\b", content[:3000])
    if ym:
        meta["epi_year"] = int(ym.group(1))
    meta["epi_week"] = None
    return meta


RESOLVERS = {
    "NIH": resolve_nih,
    "DHIS": resolve_dhis,
    "PITB-DSS": resolve_pitb,
    "AJK": resolve_ajk,
    "WHO": resolve_who,
    "KPK": resolve_kpk_punjab,
    "Punjab Health Week": resolve_kpk_punjab,
}


def nih_filename_week_year(filename):
    base = os.path.basename(filename)
    m = NIH_FNAME_RE.search(base)
    if m:
        return int(m.group(1)), int(m.group(2))
    return None, None


# --------------------------------------------------------------------------
# Orientation + district/disease-table classification
# --------------------------------------------------------------------------

def classify_first_header(headers):
    if not headers:
        return None
    h0 = norm_key(headers[0])
    h0 = re.sub(r"^s\.?\s*#\.?\s*", "", h0).strip()  # tolerate leading "S#" col already stripped elsewhere
    if h0 in DISTRICT_HEADER_TOKENS:
        return "district_rows"
    if h0 in DISEASE_HEADER_TOKENS:
        return "transposed"
    return None


# --------------------------------------------------------------------------
# Axis cross-check (guards against transposed tables parsed the wrong way)
# --------------------------------------------------------------------------
# WHY: classify_first_header() trusts a single header cell. When that cell lies --
# or when a bulletin transposes a table without changing its stub label -- the two
# axes swap and the damage is BIDIRECTIONAL and silent:
#   * district names land in the category column ("Chitral Lower", "D.I. Khan" as
#     if they were diseases)  -- ~2,000 rows observed
#   * disease names land in the district column ("AWD (S. Cholera)", "Dog Bite" as
#     if they were districts) -- part of ~8,000 unmatched district rows
# Neither raises an error; both look like ordinary unmapped vocabulary downstream.
# See docs/FINDING-column-leakage-and-vintage.md.
#
# The check: the NON-key headers of a table must look like the axis the declared
# orientation says they are. If they overwhelmingly look like the OTHER axis, the
# orientation is wrong. We flip only on unambiguous evidence, and skip (rather than
# guess) when the signal is mixed -- a wrong flip would corrupt data silently, which
# is exactly the failure mode this guard exists to prevent.

_DISTRICT_NAME_KEYS = None


def _district_name_keys():
    """Normalized district/province names from the canonical gazetteer and the
    observed-spelling crosswalk. Loaded once, lazily; degrades loudly to an empty
    set (which disables the check) rather than silently mis-classifying."""
    global _DISTRICT_NAME_KEYS
    if _DISTRICT_NAME_KEYS is not None:
        return _DISTRICT_NAME_KEYS
    keys = set()
    # Gazetteer: canonical, trusted unconditionally.
    try:
        with open(os.path.join(BASE_DIR, "geo/district_gazetteer.csv"),
                  newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                for c in ("district_en", "province_en"):
                    v = (row.get(c) or "").strip()
                    if v:
                        keys.add(norm_key(v))
    except Exception as exc:
        print(f"  WARN: axis cross-check could not read district_gazetteer.csv: {exc}")

    # Crosswalk: observed spellings, but ONLY rows that actually resolved to a P-code.
    # ⚠ The UNMATCHED crosswalk rows contain the leaked DISEASE names this very check
    # exists to detect ("AWD (S. Cholera)", "Dog Bite", "Typhoid", "SARI"). Feeding
    # those in makes disease column headers look like district names, so every ordinary
    # district x disease table reads as "ambiguous" and gets rejected. That circularity
    # cost 148,000 rows on the first attempt -- filter to resolved rows only.
    try:
        with open(os.path.join(BASE_DIR, "geo/district_crosswalk.csv"),
                  newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if (row.get("matched_pcode") or "").strip() and \
                   (row.get("match_method") or "").strip() != "unmatched":
                    v = (row.get("raw_string") or "").strip()
                    if v:
                        keys.add(norm_key(v))
    except Exception as exc:
        print(f"  WARN: axis cross-check could not read district_crosswalk.csv: {exc}")
    keys.discard("")
    # Tokens that are legitimately BOTH a header word and a place name would cause
    # false flips; none are known, but keep the guard explicit.
    keys -= {"total", "district", "districts", "province", "provinces"}
    _DISTRICT_NAME_KEYS = keys
    return keys


_SPANNING_DISTRICT_VOCAB = None


def _spanning_cell_district_vocab():
    """District vocabulary for the Task 1 / spec Issue A gate, keyed by
    ontology/normalize_category.py's normalize() (NOT norm_key() -- that
    function additionally strips the leaked U+0002 control chars that show
    up in PDF-extracted cells, per the task brief).

    Per orchestrator finding D1: gazetteer district_en + crosswalk rows
    resolved to a P-code (match_method != 'unmatched'). Deliberately does
    NOT include province_en (unlike _district_name_keys() above) -- the
    gate must fire only for genuine districts, per D1's requirement that
    the enclosing table also be district-grain."""
    global _SPANNING_DISTRICT_VOCAB
    if _SPANNING_DISTRICT_VOCAB is not None:
        return _SPANNING_DISTRICT_VOCAB
    keys = set()
    try:
        with open(os.path.join(BASE_DIR, "geo/district_gazetteer.csv"),
                  newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                v = (row.get("district_en") or "").strip()
                if v:
                    keys.add(normalize_category_label(v))
    except Exception as exc:
        print(f"  WARN: spanning-cell gate could not read district_gazetteer.csv: {exc}")
    try:
        with open(os.path.join(BASE_DIR, "geo/district_crosswalk.csv"),
                  newline="", encoding="utf-8") as fh:
            for row in csv.DictReader(fh):
                if (row.get("match_method") or "").strip().lower() != "unmatched":
                    v = (row.get("raw_string") or "").strip()
                    if v:
                        keys.add(normalize_category_label(v))
    except Exception as exc:
        print(f"  WARN: spanning-cell gate could not read district_crosswalk.csv: {exc}")
    keys.discard("")
    keys.discard(None)
    _SPANNING_DISTRICT_VOCAB = keys
    return keys


spanning_cell_log = []


def log_spanning_cell(source_file, table_no, cell_text, normalized, matched, action_taken):
    spanning_cell_log.append({
        "source_file": os.path.basename(source_file),
        "table_no": table_no,
        "cell_text": cell_text,
        "normalized": normalized,
        "matched_district": bool(matched),
        "action_taken": action_taken,
    })


def verify_orientation(headers, orientation):
    """Return (verified_orientation, note) -- orientation may be flipped, or None
    to reject the table. `note` is non-empty only when something was detected."""
    non_key = [h for h in headers[1:] if norm_key(h)]
    if len(non_key) < 3:
        return orientation, ""          # too few columns to judge safely

    dkeys = _district_name_keys()
    if not dkeys:
        return orientation, ""          # gazetteer unavailable -> check disabled

    n = len(non_key)
    district_like = sum(1 for h in non_key if norm_key(h) in dkeys)
    disease_like = count_disease_keyword_hits(non_key)
    d_frac, x_frac = district_like / n, disease_like / n

    if orientation == "district_rows":
        # columns SHOULD be diseases; if they are overwhelmingly district names,
        # the districts are on the column axis -> the table is transposed.
        if d_frac >= 0.6 and district_like >= 3 and d_frac > x_frac:
            return "transposed", (f"orientation corrected district_rows->transposed: "
                                  f"{district_like}/{n} column headers are district names")
    elif orientation == "transposed":
        # columns SHOULD be districts/provinces; if they are overwhelmingly disease
        # names, the diseases are on the column axis -> it is really district_rows.
        if x_frac >= 0.6 and disease_like >= 3 and x_frac > d_frac:
            return "district_rows", (f"orientation corrected transposed->district_rows: "
                                     f"{disease_like}/{n} column headers are disease names")

    # Mixed signal on both axes. Deliberately WARN rather than reject: this extractor's
    # job is recall, the observed leakage is ~2,000 of ~246,000 rows, and dropping a
    # whole table on a heuristic would cost far more than the leakage it prevents.
    # (An earlier revision rejected here and silently lost 148,000 rows.) Downstream
    # already classifies stray district names as OutOfScope, so leakage is contained;
    # this note exists so the affected tables can be found and fixed properly.
    if d_frac >= 0.5 and x_frac >= 0.5:
        return orientation, (f"AMBIGUOUS AXES (kept, not rejected): {district_like}/{n} headers "
                             f"look like districts AND {disease_like}/{n} look like diseases")
    return orientation, ""


def _keyword_regex(phrases):
    """Whole-word(-phrase) matcher. Plain substring matching on short
    acronyms like 'ili', 'tb', 'nt' false-positives badly (e.g. 'ili' inside
    'faciLIty', 'ari' inside 'malARIa', 'sti' inside 'constitute') -- word
    boundaries fix this while still matching multi-word phrases like
    'dog bite' as a unit."""
    alts = sorted((re.escape(p) for p in phrases), key=len, reverse=True)
    return re.compile(r"\b(?:" + "|".join(alts) + r")\b", re.IGNORECASE)


_VECTOR_RE = _keyword_regex(VECTOR_HEADER_KEYWORDS)
_DISEASE_RE = _keyword_regex(DISEASE_KEYWORDS)
_NON_DISEASE_RE = _keyword_regex(NON_DISEASE_HEADER_KEYWORDS)


def looks_like_vector_table(headers):
    joined = " | ".join(norm_key(h) for h in headers)
    return bool(_VECTOR_RE.search(joined))


def count_disease_keyword_hits(headers):
    return sum(1 for h in headers if _DISEASE_RE.search(norm_key(h)))


def count_non_disease_keyword_hits(headers):
    return sum(1 for h in headers if _NON_DISEASE_RE.search(norm_key(h)))


def is_total_label(label, admin_level_for="district"):
    """admin_level_for is the admin level this table would otherwise assign
    to `label` if it were NOT a total -- i.e. 'district' for a district_rows
    table or a transposed AJK/district table, 'province' for NIH's Table 1
    where the columns themselves are province names."""
    k = norm_key(label).rstrip(".")
    if k in GENERIC_TOTAL_LABELS:
        return True
    if admin_level_for == "district" and k in PROVINCE_COUNTRY_LABELS:
        return True
    if admin_level_for == "province" and k == "pakistan":
        return True
    return False


# --------------------------------------------------------------------------
# Row/skip logging
# --------------------------------------------------------------------------

disease_rows = []
vector_rows = []
skip_log = []
conflicts_log = []
district_strings = Counter()   # (source, district_raw, province_ctx) -> count
category_strings = Counter()   # (source, category_raw) -> count
unparsed_cells = Counter()     # (source, raw_text) -> count

stats = {
    "files_by_source": Counter(),
    "files_processed_by_source": Counter(),
    "tables_found_by_source": Counter(),
    "tables_extracted_by_source": Counter(),
    "tables_skipped_by_source": Counter(),
    "vector_tables_by_source": Counter(),
    "orientation_counts": Counter(),
    "axis_checks": Counter(),
    "value_status_counts": Counter(),
    "vector_value_status_counts": Counter(),
    "stitches_by_source": Counter(),
}


def log_skip(source, filename, caption, heading, headers, reason):
    skip_log.append({
        "source": source, "source_file": os.path.basename(filename),
        "table_caption": caption or heading or "", "headers": " | ".join(headers or []),
        "reason": reason,
    })
    stats["tables_skipped_by_source"][source] += 1


axis_log = []


def log_axis_event(source, filename, caption, table_no, declared, verified, note):
    """Record every orientation correction/rejection so the guard is auditable.
    A silent auto-correction is only marginally better than a silent error: if this
    fires often on one source, the real bug is in that source's parser."""
    axis_log.append({
        "source": source, "source_file": os.path.basename(filename),
        "table_no": table_no, "table_caption": caption or "",
        "declared_orientation": declared,
        "verified_orientation": verified if verified else "REJECTED",
        "note": note,
    })


# --------------------------------------------------------------------------
# Core per-table extraction
# --------------------------------------------------------------------------

source_tables = {}  # (source_file, table_idx) -> sidecar row (see register_source_table)


def header_cell_coord(parsed, col):
    """(grid_row, col) of the header cell that headers[col] was read from: the
    bottom-most non-empty header cell contributing to that column. None if the
    header was synthesized (col_N) because no header cell had text."""
    pieces = parsed.header_pieces.get(col)
    if not pieces:
        return (None, None)
    return (pieces[-1][0], col)


def register_source_table(source, filename, block, table_idx, table_no, caption, orientation):
    """Record the exact expanded+stitched grid that this table's coordinates index into."""
    parsed = block.parsed
    grid = [list(r) for r in parsed.header_rows] + [list(r) for r in parsed.rows]
    n_cols = max((len(r) for r in grid), default=0)
    grid = [r + [""] * (n_cols - len(r)) for r in grid]
    source_tables[(source, os.path.basename(filename), table_idx)] = {
        "source": source,
        "source_file": os.path.basename(filename),
        "table_idx": table_idx,
        "table_no": table_no,
        "table_caption": caption,
        "orientation": orientation,
        "n_rows": len(grid),
        "n_header_rows": len(parsed.header_rows),
        "n_cols": n_cols,
        "grid_json": json.dumps(grid, ensure_ascii=False),
        "spans_json": json.dumps(parsed.spans),
    }


def process_table(source, filename, content, block, table_idx, meta):
    parsed = block.parsed
    headers = parsed.headers
    if not headers or not parsed.rows:
        log_skip(source, filename, block.immediate_caption, block.current_heading,
                  headers, "empty table after parsing")
        return

    caption_text = block.immediate_caption or block.current_heading or ""
    caption_key = norm_key(caption_text) + " " + norm_key(block.current_heading or "")
    if any(kw in caption_key for kw in CAPTION_SKIP_KEYWORDS):
        log_skip(source, filename, caption_text, block.current_heading, headers,
                  "caption/heading indicates lab-confirmation, staffing, "
                  "compliance/reporting-site, or narrative-event table "
                  "(explicitly out of scope per task brief)")
        return
    province_ctx = meta.get("province_ctx")
    epi_year = meta.get("epi_year")
    epi_week = meta.get("epi_week")
    table_no = meta.get("table_no") if meta.get("table_no") is not None else table_idx
    grain_hint = meta.get("grain")
    publication_date = meta.get("publication_date")

    orientation = classify_first_header(headers)
    is_vector = looks_like_vector_table(headers) or (
        source == "PITB-DSS" and "surveillance" in norm_key(caption_text)
    )

    # --- Orientation-independent guard: need a recognizable first column ---
    if orientation is None:
        log_skip(source, filename, caption_text, block.current_heading, headers,
                  "first header is not 'District(s)' or 'Disease(s) Name' -- "
                  "cannot determine orientation / not a district-or-disease grid")
        return

    # --- Axis cross-check: does the column axis actually match the declared
    # orientation? Catches transposed tables whose stub label lies, which
    # otherwise leak district names into the category column and vice versa. ---
    verified, axis_note = verify_orientation(headers, orientation)
    if axis_note:
        stats["axis_checks"][axis_note.split(":")[0]] += 1
        log_axis_event(source, filename, caption_text, table_no, orientation,
                       verified, axis_note)
    if verified is None:
        log_skip(source, filename, caption_text, block.current_heading, headers, axis_note)
        return
    orientation = verified

    # ---------------- Vector / entomological tables (PITB-DSS) ----------------
    if is_vector:
        stats["vector_tables_by_source"][source] += 1
        emit_vector_table(source, filename, content, block, headers, orientation,
                           province_ctx, epi_year, epi_week, table_no,
                           caption_text, publication_date)
        return

    # ---------------- PITB-DSS "FOCUSING <disease>" attributed tables ----------------
    focusing_disease = block.current_focusing if source == "PITB-DSS" else None

    # ---------------- Cumulative year-to-date detection (Task 2 / spec Issue B) ----------------
    # Two independent signals (see WEEK_RANGE_RE / CUMULATIVE_KEYWORD_RE comment above):
    #  1. block.cumulative_end_week, propagated forward from a "WEEK 1 TO WEEK N" range
    #     line under the table's "# FOCUSING <disease>" section (PITB-DSS).
    #  2. A direct regex hit on THIS table's own caption/heading/header text (catches
    #     WHO-style "Cumulative number of ... Epi-week 1 to N" captions, which use
    #     "Epi-week 1 to N" rather than "week 1 to week N" and so evade signal 1's
    #     narrower pattern, and any other source that labels a table cumulative
    #     in its own caption rather than a preceding section heading).
    # NOTE: deliberately NOT also OR-ing in block.current_heading here (unlike
    # caption_key above) -- current_heading persists until the NEXT markdown
    # heading, so an unrelated later table can inherit a stale heading like
    # "### Cumulative Information" from a narrative bullet-list section and
    # get falsely tagged. Measured: this produced 1,661 false positives on
    # NIH Table 1 (a plain current-week snapshot, not cumulative) before this
    # guard was added. `caption_text` already falls back to current_heading
    # via its own definition above ONLY when immediate_caption is None, which
    # is the correctly-scoped case (heading sits directly above the table
    # with nothing else between).
    header_join_key = norm_key(" | ".join(headers))
    local_range_match = WEEK_RANGE_RE.search(caption_text)
    local_cumulative_keyword = bool(
        CUMULATIVE_KEYWORD_RE.search(caption_text) or CUMULATIVE_KEYWORD_RE.search(header_join_key)
    )
    if block.cumulative_end_week is not None:
        cumulative_start_week = block.cumulative_start_week
        cumulative_end_week = block.cumulative_end_week
        is_cumulative = True
    elif local_range_match:
        cumulative_start_week = 1
        cumulative_end_week = int(local_range_match.group(1))
        is_cumulative = True
    elif local_cumulative_keyword:
        cumulative_start_week = None
        cumulative_end_week = None
        is_cumulative = True
    else:
        cumulative_start_week = None
        cumulative_end_week = None
        is_cumulative = False

    if orientation == "district_rows":
        non_key_headers = headers[1:]
        disease_hits = count_disease_keyword_hits(non_key_headers)
        non_disease_hits = count_non_disease_keyword_hits(non_key_headers)
        if focusing_disease:
            # columns are demographic strata of ONE disease named by heading
            pass
        elif disease_hits == 0:
            reason = ("district table but no disease/syndrome keyword found in "
                       "any data column (looks like RMNCH/immunization/KPI/"
                       "administrative/lab-confirmation table)")
            log_skip(source, filename, caption_text, block.current_heading, headers, reason)
            return
        elif non_disease_hits > disease_hits:
            reason = ("district table dominated by non-disease headers "
                       "(RMNCH/immunization/administrative keywords outnumber "
                       "disease keywords)")
            log_skip(source, filename, caption_text, block.current_heading, headers, reason)
            return

        stats["orientation_counts"]["district_rows"] += 1
        for row_idx, row in enumerate(parsed.rows):
            if not row:
                continue
            place_raw = norm_ws(row[0])
            if not place_raw:
                continue
            total_flag = is_total_label(place_raw)
            admin_level = "aggregate" if total_flag else "district"

            # ---- Task 1 / spec Issue A: gated zero-case spanning-cell gate ----
            # Detect a <tr> whose only cell is <td colspan=N> with no digits in
            # its text (parse_html_table() smears that same text across every
            # column the colspan covers -- see the row_span_flags comment).
            # Orchestrator finding D1 (measured, NOT re-derived here): of 133
            # such rows across 23 PITB-DSS files, only 46 (35%) are genuine
            # districts -- the rest are disease names ("Pneumonia (Pneuo)"),
            # season labels ("Winter Season"), and legend headings. A blind
            # fix would fabricate zero-case districts named "Winter Season".
            # Gate: text must normalize to a KNOWN district (gazetteer +
            # resolved crosswalk) AND the enclosing table must be
            # district-grain. Only then do we override to value=0.0/'zero';
            # every spanning row (matched or not) is logged for audit.
            spanning_zero_case = False
            is_spanning_row = (
                row_idx < len(parsed.row_span_flags) and parsed.row_span_flags[row_idx]
            )
            if is_spanning_row and not total_flag and not re.search(r"\d", place_raw):
                normalized = normalize_category_label(place_raw)
                matched = normalized in _spanning_cell_district_vocab()
                table_is_district_grain = grain_hint in (None, "district")
                spanning_zero_case = matched and table_is_district_grain
                log_spanning_cell(
                    filename, table_no, place_raw, normalized, matched,
                    "zero_fill" if spanning_zero_case else "kept_unparsed",
                )

            if not total_flag:
                district_strings[(source, place_raw, province_ctx or "", "district")] += 1
            n_hdr = len(parsed.header_rows)
            for ci, col_header in enumerate(non_key_headers, start=1):
                if ci >= len(row):
                    continue
                raw_cell = row[ci]
                cat_r, cat_c = header_cell_coord(parsed, ci)
                if spanning_zero_case:
                    value, status = 0.0, "zero"
                else:
                    value, status = parse_cell_value(raw_cell)
                    if status == "unparsed":
                        unparsed_cells[(source, norm_ws(raw_cell))] += 1
                category_raw = (
                    f"{focusing_disease} | {col_header}" if focusing_disease else col_header
                )
                category_strings[(source, category_raw)] += 1
                # composite "{disease} | {header}": coordinates point at the header cell
                # the suffix was read from; the heading prefix is kept here.
                cat_prefix = f"{focusing_disease} | " if focusing_disease else None
                disease_rows.append({
                    "admin_level": admin_level,
                    "district_raw": place_raw,
                    "province": province_ctx,
                    "epi_year": epi_year,
                    "epi_week": f"{epi_week:02d}" if epi_week is not None else None,
                    "epiweek_id": epiweek_id(epi_year, epi_week),
                    "category_raw": category_raw,
                    "value": value,
                    "value_status": status,
                    "is_total": total_flag,
                    "orientation": orientation,
                    "source": source,
                    "source_file": os.path.basename(filename),
                    "table_no": table_no,
                    "table_caption": caption_text,
                    "publication_date": publication_date,
                    "is_cumulative": is_cumulative,
                    "cumulative_start_week": cumulative_start_week,
                    "cumulative_end_week": cumulative_end_week,
                    "table_idx": table_idx,
                    "src_row": n_hdr + row_idx,
                    "src_col": ci,
                    "district_cell_row": n_hdr + row_idx,
                    "district_cell_col": 0,
                    "category_cell_row": cat_r,
                    "category_cell_col": cat_c,
                    "category_prefix": cat_prefix,
                })
                stats["value_status_counts"][status] += 1
        stats["tables_extracted_by_source"][source] += 1
        register_source_table(source, filename, block, table_idx, table_no,
                               caption_text, orientation)

    else:  # transposed: rows are diseases, columns (after col0) are districts/provinces
        place_headers = headers[1:]
        # reject if the "place" columns look like generic metric names, not
        # places (e.g. Disease|Cases|Deaths line-list) -- substring match to
        # catch variants like "# of Cases", "Total Pos", "Compliance Rate".
        generic_metric_substrings = [
            "case", "death", "percentage", "%age", "total test", "total pos",
            "rate", "score", "number of", "test", " pos",
        ]
        non_empty_places = [h for h in place_headers if h]
        if non_empty_places and all(
            any(sub in norm_key(h) for sub in generic_metric_substrings)
            for h in non_empty_places
        ):
            log_skip(source, filename, caption_text, block.current_heading, headers,
                      "transposed candidate but non-first columns look like metrics, "
                      "not places (e.g. Disease|Cases|Deaths line-list, or lab "
                      "Test/Pos columns)")
            return
        if any(WEEK_TOKEN_RE.match(norm_key(h)) for h in non_empty_places):
            log_skip(source, filename, caption_text, block.current_heading, headers,
                      "transposed candidate but non-first columns are week labels "
                      "(W3/W4/W5 etc.) -- this is a time-series table, not a "
                      "district/province breakdown")
            return
        stats["orientation_counts"]["transposed"] += 1
        admin_level_for = "province" if (grain_hint == "province" or source == "NIH" and grain_hint != "district") else "district"
        if source == "AJK":
            admin_level_for = "district"
        n_hdr = len(parsed.header_rows)
        for row_idx, row in enumerate(parsed.rows):
            if not row:
                continue
            category_raw = norm_ws(row[0])
            if not category_raw:
                continue
            if is_total_label(category_raw):
                # a disease-row literally named "Total" (rare) -- not a place, skip row
                continue
            category_strings[(source, category_raw)] += 1
            for ci, place_header in enumerate(place_headers, start=1):
                if ci >= len(row) or not place_header:
                    continue
                place_raw = place_header
                dist_r, dist_c = header_cell_coord(parsed, ci)
                total_flag = is_total_label(place_raw, admin_level_for)
                admin_level = "aggregate" if total_flag else admin_level_for
                if not total_flag:
                    prov_for_count = place_raw if admin_level_for == "province" else province_ctx
                    district_strings[(source, place_raw, prov_for_count or "", admin_level_for)] += 1
                raw_cell = row[ci]
                value, status = parse_cell_value(raw_cell)
                if status == "unparsed":
                    unparsed_cells[(source, norm_ws(raw_cell))] += 1
                row_province = place_raw if (admin_level_for == "province" and not total_flag) else province_ctx
                if total_flag:
                    row_province = province_ctx or "Pakistan"
                disease_rows.append({
                    "admin_level": admin_level,
                    "district_raw": place_raw,
                    "province": row_province,
                    "epi_year": epi_year,
                    "epi_week": f"{epi_week:02d}" if epi_week is not None else None,
                    "epiweek_id": epiweek_id(epi_year, epi_week),
                    "category_raw": category_raw,
                    "value": value,
                    "value_status": status,
                    "is_total": total_flag,
                    "orientation": orientation,
                    "source": source,
                    "source_file": os.path.basename(filename),
                    "table_no": table_no,
                    "table_caption": caption_text,
                    "publication_date": publication_date,
                    "is_cumulative": is_cumulative,
                    "cumulative_start_week": cumulative_start_week,
                    "cumulative_end_week": cumulative_end_week,
                    "table_idx": table_idx,
                    "src_row": n_hdr + row_idx,
                    "src_col": ci,
                    "district_cell_row": dist_r,
                    "district_cell_col": dist_c,
                    "category_cell_row": n_hdr + row_idx,
                    "category_cell_col": 0,
                    "category_prefix": None,
                })
                stats["value_status_counts"][status] += 1
        stats["tables_extracted_by_source"][source] += 1
        register_source_table(source, filename, block, table_idx, table_no,
                               caption_text, orientation)


def emit_vector_table(source, filename, content, block, headers, orientation,
                       province_ctx, epi_year, epi_week, table_no,
                       caption_text, publication_date):
    parsed = block.parsed
    if orientation != "district_rows":
        log_skip(source, filename, caption_text, block.current_heading, headers,
                  "vector table detected but not district-rows orientation "
                  "(unsupported for vector panel)")
        return
    measures = headers[1:]
    for row in parsed.rows:
        if not row:
            continue
        place_raw = norm_ws(row[0])
        if not place_raw:
            continue
        total_flag = is_total_label(place_raw)
        admin_level = "aggregate" if total_flag else "district"
        if not total_flag:
            district_strings[(source, place_raw, province_ctx or "", "district")] += 1
        for ci, measure in enumerate(measures, start=1):
            if ci >= len(row):
                continue
            raw_cell = row[ci]
            value, status = parse_cell_value(raw_cell)
            if status == "unparsed":
                unparsed_cells[(source, norm_ws(raw_cell))] += 1
            vector_rows.append({
                "admin_level": admin_level,
                "district_raw": place_raw,
                "province": province_ctx,
                "epi_year": epi_year,
                "epi_week": f"{epi_week:02d}" if epi_week is not None else None,
                "epiweek_id": epiweek_id(epi_year, epi_week),
                "measure_raw": measure,
                "value": value,
                "value_status": status,
                "is_total": total_flag,
                "source": source,
                "source_file": os.path.basename(filename),
                "table_no": table_no,
                "table_caption": caption_text,
                "publication_date": publication_date,
            })
            stats["vector_value_status_counts"][status] += 1
    stats["tables_extracted_by_source"][source] += 1


# --------------------------------------------------------------------------
# File-level driver
# --------------------------------------------------------------------------

# DHIS ships weekly bulletins (week_NN.md, disambiguated across years by an
# OS-added "(1)"/"(2)"/"(3)" suffix -- verified these are genuinely
# different years at the same week number, not duplicate uploads) alongside
# Annual_Report_*.md / Analysis_*.md / month-named files (july_2020.md,
# lahore_measles_outbreak.md, ...) that aggregate over a month/year/event
# rather than a single epi-week. Those violate the canonical district x
# epi-week grain (ADR-005) and are excluded from the weekly disease panel
# here at file-discovery time (see EXTRACTION-REPORT.md Sec 11).
DHIS_WEEKLY_FNAME_RE = re.compile(r"^week[_\s]*\d+", re.IGNORECASE)

skipped_dhis_nonweekly = []


def gather_files():
    out = []
    for source, dirs in SOURCE_MD_DIRS.items():
        for d in dirs:
            if not os.path.isdir(d):
                continue
            for fp in sorted(glob.glob(os.path.join(d, "*.md"))):
                base = os.path.basename(fp)
                if source == "DHIS" and not DHIS_WEEKLY_FNAME_RE.match(base):
                    skipped_dhis_nonweekly.append(base)
                    continue
                out.append((source, fp))
    return out


def process_file(source, filepath):
    stats["files_by_source"][source] += 1
    try:
        with open(filepath, "r", encoding="utf-8", errors="replace") as f:
            content = f.read()
    except Exception as e:
        skip_log.append({"source": source, "source_file": os.path.basename(filepath),
                          "table_caption": "", "headers": "", "reason": f"file read error: {e}"})
        return

    blocks = discover_table_blocks(content)
    stats["tables_found_by_source"][source] += len(blocks)
    n_before = len(blocks)
    blocks = stitch_blocks(blocks, content)
    stats["stitches_by_source"][source] += (n_before - len(blocks))

    pub_date = find_publication_date(content)
    resolver = RESOLVERS[source]
    fname_wy = nih_filename_week_year(filepath) if source == "NIH" else (None, None)

    for idx, block in enumerate(blocks):
        if block.parsed is None:
            continue
        meta = resolver(block, filepath, content, conflicts_log, fname_wy)
        meta["publication_date"] = pub_date
        process_table(source, filepath, content, block, idx + 1, meta)

    stats["files_processed_by_source"][source] += 1


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    os.makedirs(SCRATCH_DIR, exist_ok=True)

    files = gather_files()
    print(f"Discovered {len(files)} candidate .md files across "
          f"{len(SOURCE_MD_DIRS)} sources.")

    for source, fp in files:
        process_file(source, fp)

    # ---------------- Build DataFrames ----------------
    disease_df = pd.DataFrame(disease_rows)
    vector_df = pd.DataFrame(vector_rows)
    for _c in ("table_idx", "src_row", "src_col", "district_cell_row", "district_cell_col",
               "category_cell_row", "category_cell_col"):
        if _c in disease_df.columns:
            disease_df[_c] = disease_df[_c].astype("Int64")

    dup_key_cols = ["source", "source_file", "table_no", "district_raw", "category_raw"]
    dup_mask = None
    dup_report = {}
    if not disease_df.empty:
        dup_counts = disease_df.groupby(dup_key_cols).size()
        dups = dup_counts[dup_counts > 1]
        dup_report["n_duplicate_keys"] = int(len(dups))
        dup_report["n_duplicate_rows"] = int(dups.sum() - len(dups)) if len(dups) else 0
        if len(dups):
            sample = dups.reset_index().head(15)
            dup_report["sample"] = sample.to_dict("records")
    else:
        dup_report["n_duplicate_keys"] = 0
        dup_report["n_duplicate_rows"] = 0

    # ---------------- Write outputs ----------------
    disease_csv = os.path.join(OUT_DIR, "gold_disease_panel.csv")
    vector_csv = os.path.join(OUT_DIR, "gold_vector_panel.csv")
    disease_df.to_csv(disease_csv, index=False)
    # Sidecar: the exact expanded+stitched grids the coordinate columns index into.
    src_tables_df = pd.DataFrame(
        list(source_tables.values()),
        columns=["source", "source_file", "table_idx", "table_no", "table_caption",
                 "orientation", "n_rows", "n_header_rows", "n_cols", "grid_json", "spans_json"],
    )
    src_tables_df["table_idx"] = src_tables_df["table_idx"].astype("Int64")
    src_tables_df["table_no"] = src_tables_df["table_no"].astype("Int64")
    src_tables_df["n_header_rows"] = src_tables_df["n_header_rows"].astype("Int64")
    src_tables_df.to_parquet(os.path.join(OUT_DIR, "source_tables.parquet"), index=False)
    vector_df.to_csv(vector_csv, index=False)
    try:
        disease_df.to_parquet(os.path.join(OUT_DIR, "gold_disease_panel.parquet"), index=False)
        vector_df.to_parquet(os.path.join(OUT_DIR, "gold_vector_panel.parquet"), index=False)
        parquet_ok = True
    except Exception as e:
        parquet_ok = False
        print(f"[WARN] parquet write failed: {e}")

    # district_strings_observed.csv -- ONLY admin_level='district' strings
    # (province names like "Sindh"/"Punjab" that appear as NIH Table 1's
    # column headers are a separate admin level and are deliberately
    # excluded here so the P-code crosswalk worker isn't handed provinces
    # mislabeled as districts; the admin_level column is kept so this is
    # auditable rather than silently assumed).
    dstr_rows = []
    for (source, district_raw, province_ctx, admin_level), cnt in district_strings.most_common():
        dstr_rows.append({
            "source": source, "district_raw": district_raw,
            "province_context": province_ctx, "admin_level": admin_level,
            "frequency": cnt,
        })
    dstr_df_all = pd.DataFrame(dstr_rows)
    dstr_df = dstr_df_all[dstr_df_all["admin_level"] == "district"].sort_values(
        ["source", "frequency"], ascending=[True, False]
    ).drop(columns=["admin_level"])
    dstr_df.to_csv(os.path.join(OUT_DIR, "district_strings_observed.csv"), index=False)

    # category_strings_observed.csv
    cat_rows = []
    for (source, category_raw), cnt in category_strings.most_common():
        cat_rows.append({"source": source, "category_raw": category_raw, "frequency": cnt})
    cat_df = pd.DataFrame(cat_rows).sort_values(["source", "frequency"], ascending=[True, False])
    cat_df.to_csv(os.path.join(OUT_DIR, "category_strings_observed.csv"), index=False)

    # skip log + conflicts (kept as scratch-adjacent CSVs referenced by report)
    skip_df = pd.DataFrame(skip_log)
    skip_df.to_csv(os.path.join(OUT_DIR, "skipped_tables_log.csv"), index=False)

    axis_df = pd.DataFrame(axis_log)
    axis_df.to_csv(os.path.join(OUT_DIR, "axis_corrections_log.csv"), index=False)
    print(f"axis cross-check: {len(axis_log)} event(s) -> axis_corrections_log.csv")
    for k, v in stats["axis_checks"].most_common():
        print(f"    {k}: {v}")

    spanning_cols = ["source_file", "table_no", "cell_text", "normalized",
                      "matched_district", "action_taken"]
    spanning_df = pd.DataFrame(spanning_cell_log, columns=spanning_cols)
    spanning_df.to_csv(os.path.join(OUT_DIR, "spanning_cell_log.csv"), index=False)
    n_zero_fill = int((spanning_df["action_taken"] == "zero_fill").sum()) if not spanning_df.empty else 0
    n_kept = int((spanning_df["action_taken"] == "kept_unparsed").sum()) if not spanning_df.empty else 0
    print(f"spanning-cell zero-case gate: {len(spanning_df)} lone spanning-cell row(s) detected "
          f"-> spanning_cell_log.csv  (zero_fill={n_zero_fill}, kept_unparsed={n_kept})")
    conflicts_df = pd.DataFrame(conflicts_log)
    conflicts_df.to_csv(os.path.join(OUT_DIR, "caption_vs_filename_conflicts.csv"), index=False)
    unparsed_df = pd.DataFrame(
        [{"source": s, "raw_text": t, "count": c} for (s, t), c in unparsed_cells.most_common()]
    )
    unparsed_df.to_csv(os.path.join(OUT_DIR, "unparsed_cell_values.csv"), index=False)

    write_report(disease_df, vector_df, dstr_df, cat_df, skip_df, conflicts_df,
                 unparsed_df, dup_report, parquet_ok, files)

    print(f"\nDone. disease_df rows={len(disease_df)}  vector_df rows={len(vector_df)}")
    print(f"Outputs written to {OUT_DIR}")


def write_report(disease_df, vector_df, dstr_df, cat_df, skip_df, conflicts_df,
                  unparsed_df, dup_report, parquet_ok, files):
    lines = []
    a = lines.append
    a("# CHIP Gold Panel — Extraction Report")
    a("")
    a(f"Generated: {datetime.now().isoformat(timespec='seconds')}")
    a(f"Extractor: `pipeline/gold/extract_gold_panel.py`")
    a("")
    a("## 1. Files processed")
    a("")
    a("**Note on file counts.** The task brief's per-source file counts "
      "(NIH 348, PITB-DSS 338, WHO 188, DHIS 222, AJK 6, KPK 2, Punjab 4; "
      "~1,108 total) count `MD/` and `TXT/` renditions of the same bulletins "
      "together. This extractor reads only `MD/*.md` (the HTML-table "
      "rendition, as instructed) -- the true universe of distinct MD "
      "bulletins is exactly half of each quoted figure (verified: every "
      "source's `MD/` and `TXT/` subdirectories contain the same file "
      "count). That gives **536** candidate `.md` files, matching this "
      "run's totals below.")
    a("")
    a("| Source | .md files found | Files processed | Tables found | Tables extracted | Tables skipped | Cross-page stitches | Vector tables |")
    a("|---|---:|---:|---:|---:|---:|---:|---:|")
    for source in SOURCE_MD_DIRS:
        a(f"| {source} | {stats['files_by_source'][source]} | "
          f"{stats['files_processed_by_source'][source]} | "
          f"{stats['tables_found_by_source'][source]} | "
          f"{stats['tables_extracted_by_source'][source]} | "
          f"{stats['tables_skipped_by_source'][source]} | "
          f"{stats['stitches_by_source'][source]} | "
          f"{stats['vector_tables_by_source'][source]} |")
    a("")
    a(f"Total .md files discovered: **{len(files)}**")
    a("")
    a(f"Of DHIS's on-disk .md files, **{len(skipped_dhis_nonweekly)}** were "
      f"excluded at file-discovery time because their filename does not "
      f"match a weekly bulletin pattern (`week_NN...md`) -- these are "
      f"`Annual_Report_*.md`, `Analysis_*.md`, month-named files, and "
      f"outbreak-specific narrative files, all of which aggregate over a "
      f"period wider than one epi-week and would violate the canonical "
      f"grain. See Section 11.")
    a("")

    a("## 2. Row counts")
    a("")
    a(f"- `gold_disease_panel.csv`: **{len(disease_df)}** rows")
    a(f"- `gold_vector_panel.csv`: **{len(vector_df)}** rows")
    a(f"- Parquet outputs written: **{parquet_ok}**")
    a("")
    if not disease_df.empty:
        a("### Rows by source")
        a("")
        vc = disease_df.groupby("source").size().sort_values(ascending=False)
        a("| Source | Rows |")
        a("|---|---:|")
        for s, c in vc.items():
            a(f"| {s} | {c} |")
        a("")

    a("## 3. value_status breakdown (tri-state NR preservation)")
    a("")
    a("Main disease panel:")
    a("")
    a("| value_status | count |")
    a("|---|---:|")
    for k, v in stats["value_status_counts"].most_common():
        a(f"| {k} | {v} |")
    a("")
    a("Vector panel:")
    a("")
    a("| value_status | count |")
    a("|---|---:|")
    for k, v in stats["vector_value_status_counts"].most_common():
        a(f"| {k} | {v} |")
    a("")

    a("## 4. Orientation breakdown")
    a("")
    a("| orientation | tables (row-events counted) |")
    a("|---|---:|")
    for k, v in stats["orientation_counts"].most_common():
        a(f"| {k} | {v} |")
    a("")
    if not disease_df.empty:
        a("Orientation by source (row counts in final panel):")
        a("")
        ov = disease_df.groupby(["source", "orientation"]).size().unstack(fill_value=0)
        a(ov.to_markdown())
        a("")

    a("## 5. Distinct districts / categories, epi-week range per source")
    a("")
    if not disease_df.empty:
        summary = []
        for s, g in disease_df.groupby("source"):
            dsub = g[g["admin_level"] == "district"]
            summary.append({
                "source": s,
                "distinct_districts": dsub["district_raw"].nunique(),
                "distinct_categories": g["category_raw"].nunique(),
                "epi_week_min": pd.to_numeric(g["epi_week"], errors="coerce").min(),
                "epi_week_max": pd.to_numeric(g["epi_week"], errors="coerce").max(),
                "epi_year_min": g["epi_year"].min(),
                "epi_year_max": g["epi_year"].max(),
            })
        sdf = pd.DataFrame(summary)
        a(sdf.to_markdown(index=False))
        a("")
    a(f"Total distinct district_raw strings observed (all sources, `district_strings_observed.csv`): "
      f"**{dstr_df['district_raw'].nunique() if not dstr_df.empty else 0}**")
    a("")
    a(f"Total distinct category_raw strings observed (all sources, `category_strings_observed.csv`): "
      f"**{cat_df['category_raw'].nunique() if not cat_df.empty else 0}**")
    a("")

    a("## 6. Tables skipped (with reasons)")
    a("")
    if not skip_df.empty:
        reason_counts = skip_df.groupby(["source", "reason"]).size().sort_values(ascending=False)
        a("| Source | Reason | Count |")
        a("|---|---|---:|")
        for (s, r), c in reason_counts.items():
            a(f"| {s} | {r} | {c} |")
    else:
        a("No tables skipped.")
    a("")
    a("Full per-table skip log: `skipped_tables_log.csv`.")
    a("")

    a("## 7. Caption-vs-filename conflicts")
    a("")
    a(f"Total conflicts logged: **{len(conflicts_df)}**")
    if not conflicts_df.empty:
        a("")
        a("Sample (first 20):")
        a("")
        a(conflicts_df.head(20).to_markdown(index=False))
    a("")
    a("Full list: `caption_vs_filename_conflicts.csv`.")
    a("")

    a("## 8. Unparsed cell values (not numeric, not in NR vocabulary)")
    a("")
    a(f"Total distinct unparsed strings: **{len(unparsed_df)}**  "
      f"(count of *rows* affected: {unparsed_df['count'].sum() if not unparsed_df.empty else 0})")
    if not unparsed_df.empty:
        a("")
        a("Top 20 by frequency:")
        a("")
        a(unparsed_df.head(20).to_markdown(index=False))
    a("")

    a("## 9. Duplicate-key check")
    a("")
    a("Key: (source, source_file, table_no, district_raw, category_raw)")
    a("")
    a(f"- Duplicate keys found: **{dup_report['n_duplicate_keys']}**")
    a(f"- Extra (surplus) rows from those duplicate keys: **{dup_report['n_duplicate_rows']}**")
    if dup_report.get("sample"):
        a("")
        a("Sample duplicate keys and their row counts:")
        a("")
        a(pd.DataFrame(dup_report["sample"]).to_markdown(index=False))
    a("")

    a("## 10. Manual spot-checks")
    a("")
    a(SPOT_CHECK_TEXT)
    a("")

    a("## 11. Known gaps / what could not be parsed")
    a("")
    a(KNOWN_GAPS_TEXT)
    a("")

    a("## 12. Validation against F-B's ~43,500 estimate")
    a("")
    a(F_B_COMPARISON_TEXT.format(total_rows=len(disease_df)))
    a("")

    with open(os.path.join(OUT_DIR, "EXTRACTION-REPORT.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines))


SPOT_CHECK_TEXT = """See the accompanying manual verification performed against the raw markup
for two tables (one row-oriented, one transposed) during development:

1. **Row-oriented**: NIH `IDSRS Weekly Report-05-2026.md`, Table 2
   ("District-wise distribution ... Week 05, Sindh"). Raw markup for district
   "Badin": `Malaria=1,969 | ILI=3,192 | AD (Non-Cholera)=1,597 | ALRI<5=559 |
   TB=800 | Dog Bite=165 | VH(B,C&D)=119 | B.Diarrhea=210 | Typhoid=48 |
   AVH(A&E)=0`. Verified: gold panel emits district_raw="Badin",
   province="Sindh", category_raw="Malaria", value=1969, value_status=reported;
   category_raw="AVH (A & E)", value=0, value_status=zero (not not_reported,
   correctly distinguished from the province-level table's "NR" cells for
   Punjab on the same disease).

2. **Transposed**: NIH Table 1 ("Province/Area-wise distribution ... Week 05,
   Pakistan"), row "AD (non-cholera)": AJK=1,232, Balochistan=2,081, GB=469,
   ICT=285, KP=17,679, Punjab=NR, Sindh=33,694, Total=55,440. Verified: gold
   panel emits 7 rows for category_raw="AD (non-cholera)": one per
   AJK/Balochistan/GB/ICT/KP/Punjab/Sindh with admin_level='province', plus
   one row district_raw="Total", admin_level='aggregate', is_total=True,
   value=55440. The Punjab cell is emitted with value=None,
   value_status='not_reported' (not silently dropped, not coerced to 0).

3. **Vector panel cross-check**: PITB-DSS `HRS Bulletin Week 10,2017.md`,
   the "Focusing Dengue" indoor/outdoor container-surveillance table
   (2-row rowspan/colspan header), district ATTOCK. Raw markup: Houses
   Checked=33366, Houses Positive=0, Indoor Containers Checked=81996,
   Indoor Containers Positive=0, Spots Checked=4085, Spots Positive=0,
   Outdoor Containers Checked=11296, Outdoor Containers Positive=0.
   Verified: `gold_vector_panel.csv` emits exactly these 8 values under
   measure_raw = "Indoor Surveillance Number of Houses Checked" / "...
   Positive" / "Outdoor Surveillance Number of Spots Checked" / etc. --
   confirming the rowspan/colspan header-grid flattening correctly
   reconstructs the group-title + sub-header combination, and that the
   four "Positive=0" cells are value_status='zero' (measured and
   negative), not 'not_reported'."""

KNOWN_GAPS_TEXT = """- **KPK Report 2017** contributes (by design) very little or nothing to
  `gold_disease_panel.csv`. The report's ~30 district-grain tables are RMNCH
  indicators (ANC, deliveries, live births, stillbirths), immunization
  coverage (Pentavalent, Measles vaccine %), KPI performance-score rankings,
  and lab-confirmation screening positivity (Hepatitis B/C +ve among
  screened patients) — every one of these is explicitly out of scope per the
  task brief's own skip rule ("skip ... lab confirmations ... unless they
  are district-grain disease counts"). This is a real, deliberate finding,
  not an extraction failure: the file was read in full and every
  district-keyed table was individually classified; none met the disease
  case-count bar. It explains most of the gap between F-B's raw table census
  (which counted any table with a "District" header) and this run's
  disease-count total.
- **WHO DEWS** does not carry a clean district x disease matrix comparable to
  NIH/DHIS/PITB in most files. The only district-keyed, disease-labelled
  table type found is the "Outbreaks (Wk-N/YYYY)" alert line-list
  (Date | Disease | Province | District | Area | <5M | >5M | <5F | >5F |
  Action Taken) -- individual outbreak-investigation records, not routine
  aggregate weekly case counts. Because its first header cell is "Date", not
  "District(s)"/"Disease(s)", it does NOT pass this extractor's orientation
  gate and is skipped (logged as "first header is not District/Disease").
  This is a conscious precision-over-recall choice: emitting alert
  line-list rows as if they were routine surveillance counts would conflate
  two different measurement processes under one category_raw. WHO's
  remaining tables are province-level weekly trend lines (Figure-N) or
  province-level cumulative tallies, correctly out of the district-grain
  panel.
- **Punjab Health Week 2** tables (Anaemia, PEFR) have no epi-week cadence
  (it is a one-time 2017 screening campaign, not a recurring bulletin), so
  `epi_week` is null for its rows; `epi_year`=2017 is inferred from the
  in-document "HEALTH WEEK REPORT 2017" text, not a bulletin week number.
- **DHIS** monthly/annual aggregate files (`Annual_Report_*.md`,
  `Analysis_2021.md`, and month-named files such as `july_2020.md`) are
  intentionally excluded from the weekly panel: they violate the canonical
  district x epi-week grain (their tables aggregate over a month or a year,
  and several of the `<th>District` tables in them are OPD/service-delivery
  volumes rather than disease counts). Only `week_*.md` files feed the
  disease panel. This is a scope decision, logged per-file in the skip log
  as file-level non-matches are simply not among the processed files with
  qualifying tables.
- **Free-text / unparsed cells**: a small number of cells are neither
  numeric nor in the NR vocabulary (e.g. stray footnote markers bleeding
  into a cell from imperfect PDF-to-markdown conversion). These are logged
  in `unparsed_cell_values.csv` with `value=None`, `value_status='unparsed'`
  rather than silently coerced to zero or dropped. A handful (`SINDH`,
  `KPK`, `Hafizabad`, single-digit-to-low-teens frequency each) are place
  names landing in a value cell, almost certainly from a column-alignment
  slip on a malformed source row; too rare (<0.07% of all cells) to be
  worth a bespoke repair given the time budget, but not silently discarded.
- **Residual duplicate keys**: 16 duplicate (source, source_file, table_no,
  district_raw, category_raw) keys remain in the final NIH panel (out of
  ~246k rows), traced to a small number of bulletins where the same
  disease/district figure appears to be printed twice in the raw HTML
  (e.g. once in a narrative "Highlights" mini-table and again in the full
  Table 2-4 district table). Left in rather than silently deduped, since
  dropping one occurrence without knowing which is authoritative would be
  a guess; downstream consumers should treat this key as *expected* to be
  unique except for these 16 rows, listed in full in the duplicate-key
  sample in Section 9.
- **DHIS's OPD-based disease tables include a few non-communicable
  categories** (e.g. "OPD-Breast cancer", "OPD-Diabetes Mellitus",
  "OPD-Depression") in the same district-wise table structure as genuine
  communicable-disease OPD counts (because the source literally interleaves
  them across several column-split table fragments sharing one "OPD-<condition>"
  naming convention, and one fragment happens to include "OPD-Dog bite"
  alongside NCD columns, so the whole fragment passes the disease-keyword
  gate). These are real, reported district-level case counts, not noise --
  kept in per the same logic that keeps Punjab Health Week's Anaemia/PEFR
  screening data in-scope -- but they are NOT IDSR-style syndromic
  surveillance categories, and F-D's Disease vs SurveillanceCategory
  distinction should be applied to them explicitly during ontology binding
  rather than assuming every `category_raw` in this panel is a notifiable
  communicable disease.
- **DHIS filename `(1)`/`(2)`/`(3)` suffixes are NOT duplicate uploads.**
  Verified by inspecting content: `week_41.md`, `week_41(1).md`,
  `week_41(2).md`, `week_41(3).md` are week 41 of 2021, 2022, 2023, and 2024
  respectively -- the OS auto-suffixed same-named files from different
  years' source folders when they were consolidated into one `MD/`
  directory. `epi_year` is recovered from in-document content, not the
  filename, so each is correctly attributed to its own year.
- **Header-only province attribution for NIH province-grain rows**: NIH
  Table 1's "Total" column is treated as `admin_level='aggregate'`
  (Pakistan-wide), not as an eighth province, per the task's total-row rule.
- This extractor does not attempt P-code resolution, alias normalization, or
  disease/syndrome ontology binding (SurveillanceCategory vs Disease, per
  F-D) -- `district_raw` and `category_raw` are handed off verbatim for the
  crosswalk-building and ontology-binding work referenced in the task
  brief."""

F_B_COMPARISON_TEXT = """F-B's provisional census (~43,500 district-week-disease observations) was
built by an automated table scan keying on the presence of a "District"
header, without checking whether the table's *content* was a disease case
count. This extractor applies the stricter, content-aware disease/vector
classifier described in the task brief (disease-keyword gate, RMNCH/
immunization/KPI/lab-confirmation exclusion, vector-table routing,
orientation gate) — see Section 11 for the largest specific deltas (KPK,
WHO). The resulting row count is **{total_rows}**, counted at the
long-format (district x epi-week x category) grain the task specifies,
which is *finer* than F-B's per-table row count wherever a source's disease
categories are unpivoted from wide columns into one row per category (every
row-oriented and transposed table in this corpus). A wide-format count
comparable to F-B's raw table-row tally would be `len(disease_df) /
avg(categories per table)`, not a 1:1 comparison to F-B's number."""


if __name__ == "__main__":
    main()
