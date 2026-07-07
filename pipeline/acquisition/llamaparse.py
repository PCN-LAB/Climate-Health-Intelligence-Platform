"""Parse a document with the LlamaCloud SDK and write markdown + text to disk."""

import argparse
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

from llama_cloud import LlamaCloud

DEFAULT_KEYS_FILE = "keys.txt"
DEFAULT_EXTENSIONS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".txt"}
RETRY_DELAY_SECONDS = 10
MAX_RETRY_DELAY_SECONDS = 120

# Matches "...bulletin-<week>-<ddmmyyyy>..." e.g.
# "weekly-epidemiological-bulletin-52-01012014" -> week=52, dd=01, mm=01, yyyy=2014
BULLETIN_NAME_RE = re.compile(r"bulletin-(\d{1,2})-(\d{2})(\d{2})(\d{4})")


def build_output_stem(input_path: Path) -> str:
    """Turn a bulletin filename into a WeekNumber-Date-Year stem.

    e.g. "weekly-epidemiological-bulletin-52-01012014" -> "52-0101-2014"
    Falls back to the original filename stem if it doesn't match the
    expected bulletin naming convention.
    """
    match = BULLETIN_NAME_RE.search(input_path.stem)
    if not match:
        return input_path.stem
    week, day, month, year = match.groups()
    return f"{week}-{day}{month}-{year}"


def load_keys(keys_file: str) -> list[str]:
    """Read API keys from a plain text file, one per line.

    Blank lines and lines starting with '#' are ignored. Re-reading this file
    on every call is what gives us "hot reloading": edit keys.txt while the
    batch run is in progress and the next iteration will pick up the change.
    """
    path = Path(keys_file)
    if not path.is_file():
        return []
    keys = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#"):
            keys.append(line)
    return keys


def parse_document(
    input_path: str,
    output_dir: str = ".",
    tier: str = "agentic",
    version: str = "latest",
    api_key: str | None = None,
) -> tuple[Path, Path]:
    """Upload, parse, and persist a document.

    Returns the paths of the written markdown and text files.
    """
    api_key = api_key or os.environ.get("LLAMA_CLOUD_API_KEY")
    if not api_key:
        raise ValueError(
            "Missing API key. Pass --api-key or set LLAMA_CLOUD_API_KEY."
        )

    input_path = Path(input_path)
    if not input_path.is_file():
        raise FileNotFoundError(f"Input file not found: {input_path}")

    client = LlamaCloud(api_key=api_key)

    # Upload
    file_obj = client.files.create(file=str(input_path), purpose="parse")

    # Submit + poll + get (parsing.parse wraps create / wait_for_completion / get).
    # Raises on FAILED or CANCELLED. Tune polling_interval=, timeout= if needed.
    result = client.parsing.parse(
        file_id=file_obj.id,
        # The parsing tier. Options: fast, cost_effective, agentic, agentic_plus.
        tier=tier,
        # The version of the parsing tier to use. Use 'latest' for the most recent.
        version=version,
        # expand: which fields to materialize.
        expand=["markdown_full", "text_full"],
    )

    # Persist markdown and text to disk, split into MD/ and TXT/ subfolders,
    # renamed to the WeekNumber-Date-Year convention for clear differentiation.
    out_dir = Path(output_dir)
    md_dir = out_dir / "MD"
    txt_dir = out_dir / "TXT"
    md_dir.mkdir(parents=True, exist_ok=True)
    txt_dir.mkdir(parents=True, exist_ok=True)

    stem = build_output_stem(input_path)

    md_path = md_dir / f"{stem}.md"
    txt_path = txt_dir / f"{stem}.txt"

    md_path.write_text(result.markdown_full or "", encoding="utf-8")
    txt_path.write_text(result.text_full or "", encoding="utf-8")

    print(
        f"Wrote {len(result.markdown_full or '')} chars of markdown -> {md_path}\n"
        f"Wrote {len(result.text_full or '')} chars of text -> {txt_path}"
    )
    return md_path, txt_path


def parse_directory(
    input_dir: str,
    output_dir: str = ".",
    tier: str = "agentic",
    version: str = "latest",
    keys_file: str = DEFAULT_KEYS_FILE,
) -> None:
    """Parse every document in input_dir, keys.txt entries in parallel.

    On each iteration keys_file is re-read so keys can be added, removed, or
    swapped mid-run without stopping the flow. A batch of up to len(keys)
    documents is dispatched at once, one document per key, via a thread pool
    so the parses run concurrently. Any document that fails (API error, key
    revoked, timeout, etc.) is requeued and retried with backoff instead of
    being dropped, so the run doesn't stop until every document has parsed
    successfully.
    """
    pending = sorted(
        p for p in Path(input_dir).iterdir()
        if p.is_file() and p.suffix.lower() in DEFAULT_EXTENSIONS
    )
    if not pending:
        print(f"No documents found in {input_dir}")
        return

    total = len(pending)
    done = 0
    retry_counts: dict[Path, int] = {}
    print(f"Found {total} document(s) to parse in {input_dir}")

    while pending:
        keys = load_keys(keys_file)
        if not keys:
            print(
                f"No API keys available in {keys_file}. "
                "Add at least one key to continue. Retrying in 5s..."
            )
            time.sleep(5)
            continue

        batch, pending = pending[: len(keys)], pending[len(keys) :]
        print(f"Dispatching batch of {len(batch)} document(s) across {len(keys)} key(s)")

        failures: list[Path] = []
        with ThreadPoolExecutor(max_workers=len(batch)) as executor:
            futures = {
                executor.submit(
                    parse_document,
                    input_path=str(doc),
                    output_dir=output_dir,
                    tier=tier,
                    version=version,
                    api_key=keys[i],
                ): doc
                for i, doc in enumerate(batch)
            }
            for future in as_completed(futures):
                doc = futures[future]
                try:
                    future.result()
                    done += 1
                    retry_counts.pop(doc, None)
                except Exception as exc:  # noqa: BLE001 - keep the flow going
                    retry_counts[doc] = retry_counts.get(doc, 0) + 1
                    print(
                        f"Error parsing {doc} (attempt {retry_counts[doc]}): {exc} "
                        "-- will retry",
                        file=sys.stderr,
                    )
                    failures.append(doc)

        if failures:
            # Retry failed docs first in the next round, with backoff that
            # grows per-document the more times it keeps failing.
            pending = failures + pending
            delay = min(
                RETRY_DELAY_SECONDS * max(retry_counts[d] for d in failures),
                MAX_RETRY_DELAY_SECONDS,
            )
            print(f"{len(failures)} document(s) failed; retrying in {delay}s")
            time.sleep(delay)

    print(f"Done: {done}/{total} document(s) parsed")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Parse a document with the LlamaCloud SDK."
    )
    parser.add_argument(
        "input", help="Path to a document, or a directory of documents (with --batch)"
    )
    parser.add_argument(
        "-o", "--output-dir", default=".", help="Directory for the output files"
    )
    parser.add_argument(
        "-t",
        "--tier",
        default="agentic",
        choices=["fast", "cost_effective", "agentic", "agentic_plus"],
        help="Parsing tier",
    )
    parser.add_argument("-v", "--version", default="latest", help="Parsing tier version")
    parser.add_argument(
        "--api-key",
        default=None,
        help="LlamaCloud API key (defaults to LLAMA_CLOUD_API_KEY env var). "
        "Ignored in --batch mode.",
    )
    parser.add_argument(
        "--batch",
        action="store_true",
        help="Treat input as a directory and parse all documents in it, "
        "running one document per key in parallel per batch.",
    )
    parser.add_argument(
        "--keys-file",
        default=DEFAULT_KEYS_FILE,
        help=f"Path to the hot-reloaded API keys file (default: {DEFAULT_KEYS_FILE})",
    )
    args = parser.parse_args(argv)

    try:
        if args.batch:
            parse_directory(
                input_dir=args.input,
                output_dir=args.output_dir,
                tier=args.tier,
                version=args.version,
                keys_file=args.keys_file,
            )
        else:
            parse_document(
                input_path=args.input,
                output_dir=args.output_dir,
                tier=args.tier,
                version=args.version,
                api_key=args.api_key,
            )
    except Exception as exc:  # noqa: BLE001 - surface a clean CLI error
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

