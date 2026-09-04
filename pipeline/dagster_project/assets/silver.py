#!/usr/bin/env python3
"""
Silver-stage Dagster asset.

Reading the actual code (not assuming from HANDOFF.md's stage-name table) shows there
is no separately-runnable "silver normalization" step in CHIP's live pipeline today:

  - `pipeline/silver/parse_silver.py` writes wide raw tables into PostgreSQL
    (`psycopg2.connect(...)`, `CREATE TABLE tbl_<source>_<heading> (... TEXT)`). It
    requires a running Postgres instance and the `psycopg2` package. Neither exists on
    this machine (`psycopg2` is not installed in `.venv`; no local Postgres). It is also
    explicitly called out in docs/HANDOFF.md item 4 as producing WORSE data than the
    current path: "the legacy pipeline/silver/parse_silver.py destroys the NR
    tri-state (`clean_cell` collapses NR/-/"" to NULL). The new
    pipeline/gold/extract_gold_panel.py fixes this. Do not reintroduce the old path."
  - `extract_gold_panel.py` (the script that actually produces the 247,547-row gold
    panel) reads bronze bulletin Markdown files DIRECTLY and does its own HTML-table
    parsing, NR/zero/reported tri-state classification, orientation detection, and
    category/district normalization inline -- i.e. today's "silver normalization" logic
    lives fused inside the gold extractor, not as a separate stage.

Per the task brief's instruction to use judgment and not force unnecessary surgery on
working scripts (and not resurrect a legacy path HANDOFF.md says is actively worse):
this asset is a **thin, honest pass-through / validation stage**, not a reimplementation
of parse_silver.py. It exists so the asset graph still has an explicit bronze -> silver
-> gold lineage (matching the task brief's "at minimum" list) and so there is a place to
(a) record a silver-layer ledger watermark and (b) do a cheap sanity check that bronze
files are well-formed enough to parse (non-empty, contain at least one HTML <table>) --
catching a corrupt/truncated bulletin file before the expensive gold extraction run,
without duplicating extract_gold_panel.py's actual parsing logic.
"""
import sys
from pathlib import Path

from dagster import AssetExecutionContext, MaterializeResult, MetadataValue, asset

REPO_ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO_ROOT))

from pipeline.ingest_state import ledger  # noqa: E402
from pipeline.dagster_project.assets.bronze import (  # noqa: E402
    SOURCE_MD_DIRS,
    bronze_bulletin_sources,
)


@asset(
    group_name="silver",
    deps=[bronze_bulletin_sources],
    description=(
        "Thin validation/pass-through stage over the bronze bulletin files. Real "
        "normalization (NR tri-state, HTML table parsing, orientation detection) is "
        "fused into extract_gold_panel.py in this codebase -- see module docstring "
        "for why the legacy pipeline/silver/parse_silver.py (Postgres-backed) is not "
        "wrapped here. This asset does a cheap well-formedness check (file non-empty, "
        "contains at least one HTML <table>) per bronze file and records a silver-layer "
        "ledger watermark."
    ),
)
def silver_normalized_bulletins(context: AssetExecutionContext) -> MaterializeResult:
    total_checked = 0
    total_suspect = 0
    suspect_examples = []

    for source, dirs in SOURCE_MD_DIRS.items():
        for d in dirs:
            d = Path(d)
            if not d.exists():
                continue
            for f in sorted(d.iterdir()):
                if not f.is_file() or f.suffix.lower() != ".md":
                    continue
                total_checked += 1
                try:
                    text = f.read_text(encoding="utf-8", errors="ignore")
                except Exception as e:
                    total_suspect += 1
                    suspect_examples.append(f"{f}: read error {e}")
                    continue
                if not text.strip() or "<table" not in text.lower():
                    total_suspect += 1
                    if len(suspect_examples) < 20:
                        suspect_examples.append(str(f))

    ledger.upsert_watermark(
        source_id="silver:bulletins",
        cursor_type="file_set",
        cursor_value={"files_checked": total_checked},
        notes={
            "files_checked": total_checked,
            "files_suspect": total_suspect,
            "suspect_examples": suspect_examples,
            "note": "pass-through validation stage; real normalization happens inside "
                    "gold/extract_gold_panel.py -- see asset description",
        },
    )
    context.log.info(
        f"[silver:bulletins] checked {total_checked} bronze files, {total_suspect} "
        f"suspect (empty or no <table> markup)"
    )
    return MaterializeResult(
        metadata={
            "files_checked": MetadataValue.int(total_checked),
            "files_suspect": MetadataValue.int(total_suspect),
        }
    )
