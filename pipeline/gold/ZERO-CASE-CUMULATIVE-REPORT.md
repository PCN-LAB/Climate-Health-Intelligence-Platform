# CHIP Gold Panel — Zero-Case District & Cumulative-YTD Fix Report

Scope: `pipeline/gold/**` only (per task boundary). Implements spec §2 Issue A / Issue B
and §3 Step 1 of `CLAUDE_TASK_SPECIFICATION.md`, built on orchestrator findings D1 and D3
in `ORCHESTRATOR-FINDINGS.md` (not re-derived).

## 1. What changed

`pipeline/gold/extract_gold_panel.py`:

1. **`ParsedTable`** gained a `row_span_flags` list (parallel to `rows`): `True` for any
   `<tr>` that is exactly one `<td>`/`<th>` with `colspan > 1` — the raw-HTML signature of
   a "spanning cell" row. Set in `parse_html_table()`, extended correctly by
   `stitch_blocks()` when cross-page fragments merge.
2. **Task 1 gate** (new code inside `process_table()`'s `district_rows` loop): for a row
   flagged `is_spanning_row` whose smeared text (`place_raw`) contains no digit and is not
   a total row, normalize it with `ontology/normalize_category.py`'s `normalize()` (which
   strips the leaked `U+0002` control chars) and check membership in a district vocabulary
   built from `geo/district_gazetteer.csv` (`district_en`) + `geo/district_crosswalk.csv`
   rows with `match_method != 'unmatched'` (`raw_string`). Only when it matches **and**
   the enclosing table's grain is district (`meta['grain'] in (None, 'district')`) does the
   row's cells get `value=0.0, value_status='zero'` instead of falling through to
   `parse_cell_value()` (which was producing `'unparsed'`, since the colspan smear left the
   district name text sitting in every data cell). Every candidate row — matched or not —
   is logged.
3. **Task 2 detector**: `WEEK_RANGE_RE` (`week\s*1\s*to\s*week\s*(\d+)`) and
   `CUMULATIVE_KEYWORD_RE` (`\bcumulative\b`). `TableBlock` gained
   `cumulative_start_week`/`cumulative_end_week`, propagated forward in
   `discover_table_blocks()`'s single-pass scan exactly like `current_focusing` already
   was: reset to `None` on each new `# FOCUSING <disease>` heading, set to `(1, N)` when a
   `WEEK_RANGE_RE` match is seen on a later line (covers PITB's
   `(WEEK 1 TO WEEK 31, 2015)` range line, which sits on its own line right after the
   `FOCUSING` heading and is *not* part of that heading's own regex capture). A per-table
   fallback also checks the table's own `caption_text` (its immediate caption, or the
   heading directly above it) and its flattened header text, for `CUMULATIVE_KEYWORD_RE` —
   this is what would catch a WHO-style `"Cumulative number of ... Epi-week 1 to N"`
   caption if such a table ever passed the orientation gate (none currently do — see §5).
   Three new columns, `is_cumulative` (bool), `cumulative_start_week` (float/null in
   parquet, since pandas has no nullable-int-by-default for a column with NaNs),
   `cumulative_end_week`, are stamped onto every emitted disease-panel row (both
   `district_rows` and `transposed` branches). **No de-cumulation was attempted** — rows
   keep the raw cumulative count with the flag set, per the task's explicit instruction not
   to fabricate weekly increments.
4. New output: `pipeline/gold/spanning_cell_log.csv` (columns: `source_file`, `table_no`,
   `cell_text`, `normalized`, `matched_district`, `action_taken`).

A false positive was found and fixed during development: an early version also OR'd
`block.current_heading` into the Task 2 per-table fallback check. `current_heading`
persists until the *next* markdown heading, so NIH's `### Cumulative Information` bullet
list (a "Highlights of the week" narrative section) was bleeding onto the unrelated Table 1
snapshot table that follows it later in the same file, mislabeling 1,661 ordinary
current-week rows as cumulative. Fixed by dropping that OR — `caption_text` already falls
back to `current_heading` on its own (only when there is no more specific immediate
caption), which is the correctly-scoped case. Final run: 0 NIH rows flagged cumulative.

## 2. Task 1 — gate accept/reject counts

Raw-HTML lone-spanning-cell rows are much more numerous than the 133 orchestrator finding
D1 counted (which was a corpus-wide raw regex scan over **all** tables, not filtered by
which tables the extractor's orientation/keyword gates actually let through). Restricted to
tables whose first header is literally "District" — the only shape that ever reaches this
extractor's `district_rows` row-processing loop — there are exactly **48**, matching D1's
"46 known districts" figure precisely:

| action_taken | count |
|---|---:|
| `zero_fill` (matched a known district, table is district-grain) | **46** |
| `kept_unparsed` (no match — existing `unparsed` behaviour preserved) | **2** |

The other rows D1 counted (season labels, disease names, legend/abbreviation headings) live
inside tables with first headers like `LEGEND`, `Disease / Condition`, `Week`,
`Disease Abbreviations`, `Residential district of the patients` — every one of these tables
is *already* excluded upstream by the existing orientation gate (`classify_first_header()`
returns `None` for anything not exactly "District(s)"/"Disease(s) Name"), the
`CAPTION_SKIP_KEYWORDS` legend/staffing filter, or the bare-"Week"/bare-"Disease" header
exclusions documented in the file's own header comments. None of those tables ever emitted
rows into the panel before or after this change, so they were never part of the 161
`unparsed` baseline and are correctly outside this gate's scope.

**Examples — accepted (zero_fill):**

| source_file | table_no | cell_text | normalized | matched | action |
|---|---:|---|---|---|---|
| DSS-Bulletin-Week-12.md | 5 | Attock | attock | True | zero_fill |
| DSS-Bulletin-Week-31.md | 5 | Sheikhupura | sheikhupura | True | zero_fill |
| DSS-Bulletin-Week-31.md | 5 | Mandi Bahauddin | mandi bahauddin | True | zero_fill |
| DSS-Bulletin-Week-35.md | 6 | Rahim Yar Khan | rahim yar khan | True | zero_fill |

**Examples — rejected (kept_unparsed):**

| source_file | table_no | cell_text | normalized | matched | action |
|---|---:|---|---|---|---|
| DSS-Bulletin-Week-12.md | 5 | `Outside...` | `outside..` | False | kept_unparsed |
| DSS-Bulletin-Week-35.md | 6 | Outside Punjab | outside punjab | False | kept_unparsed |

"Outside Punjab" is a real residual bucket used by PITB-DSS (also appears as an ordinary
numeric row elsewhere in the same tables, e.g. `DSS-Bulletin-Week-31.md`'s "Outside Punjab"
row with 5/5 counts) but is not a district — correctly rejected by the gazetteer/crosswalk
gate rather than fabricated as a zero-case district.

All 48 rows come from exactly 3 files: `DSS-Bulletin-Week-12.md` (18 rows),
`DSS-Bulletin-Week-31.md` (15 rows), `DSS-Bulletin-Week-35.md` (15 rows) — each is a
"DISTRICT WISE DISTRIBUTION" table under a `# FOCUSING <disease>` section, sorted
descending by value with the zero-case districts trailing after the run of 1s (matching the
D1-verified convention). `DSS-Bulletin-Week-31.md`'s table is the exact one cited in D1 as
evidence (Sheikhupura/Chakwal/Hafizabad/Jhelum/Kasur all present and correctly zero-filled).

Full detail: `pipeline/gold/spanning_cell_log.csv` (48 rows).

## 3. Task 2 — cumulative rows found

**4,962 rows** flagged `is_cumulative=True`, all from PITB-DSS (0 from NIH/DHIS/AJK/WHO/
Punjab Health Week — WHO's own cumulative-captioned tables never pass the orientation gate
at all, see §5). Spread across **68 distinct source files** and epi-weeks 02–53, years
2015–2017.

Rows affected per disease/category prefix (from `category_raw`, format
`"<FOCUSING DISEASE> | <column>"`), top entries:

| disease (category prefix) | rows |
|---|---:|
| HIV/AIDS | 296 |
| NEONATAL TETANUS | 296 |
| DIPHTHERIA | 296 |
| ACUTE FLACCID PARALYSIS | 259 |
| MENINGITIS | 222 |
| BLOODY DIARRHEA / DYSENTERY | 222 |
| SEXUALLY TRANSMITTED INFECTIONS | 222 |
| PNEUMONIA | 222 |
| PERTUSSIS | 152 |
| DOG BITE / Measles / MALARIA / CUTANEOUS LEISHMANIASIS / SCABIES / ACUTE VIRAL HEPATITIS | 148 each |

(37 distinct disease-name spellings total appear as prefixes — surface-form variants like
`ACUTE WATERY DIARRHEA` / `ACUTE WATERY DIARRHEA / CHOLERA` / `ACUTE WATERY DIARRHEA/
CHOLERA` are left as-is; category normalization is out of this task's scope.)

The exact example from the task brief and from D1's evidence table
(`DSS-Bulletin-Week-31.md`, "FOCUSING MENINGITIS (WEEK 1 TO WEEK 31, 2015) TOTAL ENTRIES =
328") verifies end-to-end: `district_raw="Sheikhupura"`,
`category_raw="MENINGITIS | Total No. of Males"`, `value=0.0`, `value_status='zero'`,
`is_cumulative=True`, `cumulative_start_week=1`, `cumulative_end_week=31` — Task 1 and
Task 2 correctly co-fire on the same rows in this table, since the zero-case reading and
the cumulative-scope reading are independent, compatible facts about the same cell.

No de-cumulation was performed (per instruction) — `value` still holds the raw cumulative
count as extracted; the three new flag columns let the serving layer explain it rather than
silently plot it as a single-week spike.

## 4. Regression checks (mandatory)

| Check | Required | Result |
|---|---|---|
| Row count | must not drop from 247,547 | **247,547** (unchanged — no rows added/removed, only `value`/`value_status` corrected on existing rows and 3 columns added) |
| `unparsed` before | 161 (PITB 96, NIH 50, DHIS 15) | confirmed at baseline |
| `unparsed` after | should fall by ~gate-accepted rows, not to 0 | **69** (PITB **4**, NIH 50, DHIS 15) — fell by exactly 92 = 46 accepted rows × 2 data columns ("Total No. of Males"/"Total No. of Females") each |
| `zero` before → after | — | 45,863 → **45,955** (+92, matching the 92 cells above) |
| `reported` / `not_reported` | unchanged | 184,573 / 16,950 — both unchanged |
| Axis cross-check | 21 corrections, 0 rejections | **21 corrections (13 transposed→district_rows, 8 district_rows→transposed), 0 rejections** — unchanged, guard not touched |
| District-name-in-category-column leakage | 0 | **0** (checked by normalizing `category_raw` and testing membership in the gazetteer+crosswalk vocabulary — no hits) |
| Vector panel (`gold_vector_panel.parquet`) | not in scope, should be unaffected | 31,296 rows, value_status counts unchanged (`emit_vector_table()` was not modified) |
| Backup | `cp gold_disease_panel.parquet pre-zerofix_gold_disease_panel.parquet` | done before any code ran, at the 247,547-row / 161-unparsed baseline |

## 5. Value_status breakdown, before vs after

| value_status | before | after | delta |
|---|---:|---:|---:|
| reported | 184,573 | 184,573 | 0 |
| zero | 45,863 | 45,955 | +92 |
| not_reported | 16,950 | 16,950 | 0 |
| unparsed | 161 | 69 | −92 |
| **total** | **247,547** | **247,547** | **0** |

## 6. `add_value_type.py` re-run

Re-ran after the extractor. `gold_disease_panel_typed.parquet`: 247,547 rows, 247,307
`count` (99.90%), 240 `rate_pct` (0.10%, unchanged non-count label set — this task did not
touch category classification). WHO/KPK typed panel also re-emitted unchanged (separate
extractor, `pipeline/gold/extract_who_kpk.py`, not in scope and not modified).

## 7. What could not be / was not resolved

- **WHO's own "Cumulative number of ... Epi-week 1 to N" tables never enter the panel** —
  confirmed by checking `gold_disease_panel.parquet`'s `source` breakdown: WHO contributes
  **0** rows (matches the pre-existing `EXTRACTION-REPORT.md` §11 finding that WHO has no
  clean district×disease matrix; its only district-keyed table type is an outbreak
  line-list whose first header is "Date", not "District"/"Disease", so it fails the
  orientation gate regardless of this task). The Task 2 detector's caption/header fallback
  path is exercised and correct for this pattern (verified by direct regex test against the
  raw file), but has no live rows to prove it on in the current panel — it is defensive
  code for if/when a future WHO table shape passes the gate.
- **Category-label surface-form variance among cumulative rows** (e.g. `ACUTE WATERY
  DIARRHEA` vs `ACUTE WATERY DIARRHEA / CHOLERA` vs `ACUTE WATERY DIARRHEA/ CHOLERA`) was
  left untouched — that is `ontology/normalize_category.py` / `surveillance_category_map.csv`
  territory (curated by hand per that module's own docstring), not something this
  extraction-layer task should silently fold.
- **De-cumulation into weekly increments was deliberately not attempted**, per explicit
  task instruction — differencing across bulletins would fabricate values the source data
  does not support.
- Two spanning-cell rows ("Outside...", "Outside Punjab") were correctly left as
  `unparsed` rather than zero-filled since they are not districts; no further action taken
  on them.

## 8. Files touched

- `pipeline/gold/extract_gold_panel.py` (modified — see §1)
- `pipeline/gold/spanning_cell_log.csv` (new)
- `pipeline/gold/gold_disease_panel.{csv,parquet}` (regenerated)
- `pipeline/gold/gold_disease_panel_typed.{csv,parquet}` (regenerated by `add_value_type.py`)
- `pipeline/gold/gold_vector_panel.{csv,parquet}`, `district_strings_observed.csv`,
  `category_strings_observed.csv`, `skipped_tables_log.csv`, `axis_corrections_log.csv`,
  `caption_vs_filename_conflicts.csv`, `unparsed_cell_values.csv`, `EXTRACTION-REPORT.md`
  (all regenerated as normal side effects of re-running the extractor; none required manual
  editing)
- `pipeline/gold/pre-zerofix_gold_disease_panel.parquet` (new — pre-change backup, per
  mandatory instruction)
- Not touched: `geo/**` (read-only), `backend/**`, `dashboard/**`, `ontology/**` (only
  imported `normalize()`, not modified)
