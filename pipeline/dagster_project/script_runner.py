#!/usr/bin/env python3
"""
pipeline/dagster_project/script_runner.py — shared helpers for wrapping the existing,
already-working pipeline/{bronze,silver,gold,climate,forecast} scripts as Dagster asset
bodies, per the decision doc's instruction to "call into them rather than rewriting
their logic."

Two small utilities:
  - run_script(): invoke a script with the project's .venv interpreter as a subprocess,
    the same way a human runs these scripts today, capturing stdout/stderr for the
    Dagster UI and returning (exit_code, duration_s, stdout, stderr) without raising --
    callers decide what a nonzero exit means (e.g. the forecast asset must treat
    "script does not exist yet" as a warning, not a crash, per the task brief).
  - import_module_from_path(): load an existing script as a Python module *without*
    executing its `if __name__ == "__main__": main()` guard, so a Dagster asset can read
    a shared constant (e.g. extract_gold_panel.py's SOURCE_MD_DIRS) instead of hand-
    duplicating it and risking drift.
"""
from __future__ import annotations

import importlib.util
import subprocess
import sys
import time
from pathlib import Path
from types import ModuleType

REPO_ROOT = Path(__file__).resolve().parents[2]
VENV_PYTHON = REPO_ROOT / ".venv" / "bin" / "python"


class ScriptResult:
    def __init__(self, exit_code: int, duration_s: float, stdout: str, stderr: str, ok: bool, script_found: bool):
        self.exit_code = exit_code
        self.duration_s = duration_s
        self.stdout = stdout
        self.stderr = stderr
        self.ok = ok
        self.script_found = script_found


def run_script(script_path: Path, args: list[str] | None = None, cwd: Path | None = None,
               timeout: int | None = None) -> ScriptResult:
    """Run an existing pipeline script exactly as a human would from the shell:
    `.venv/bin/python <script_path> [args]`. Never raises on a missing script or a
    nonzero exit -- returns a ScriptResult so the calling Dagster asset can log a clear
    warning and continue (required for the forecast-retrain asset, whose target script
    may not exist yet; useful defensively everywhere else too)."""
    script_path = Path(script_path)
    if not script_path.exists():
        return ScriptResult(exit_code=-1, duration_s=0.0, stdout="", stderr="",
                             ok=False, script_found=False)

    cmd = [str(VENV_PYTHON), str(script_path)] + (args or [])
    t0 = time.monotonic()
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd or script_path.parent),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        duration = time.monotonic() - t0
        return ScriptResult(exit_code=proc.returncode, duration_s=duration,
                             stdout=proc.stdout, stderr=proc.stderr,
                             ok=(proc.returncode == 0), script_found=True)
    except subprocess.TimeoutExpired as e:
        duration = time.monotonic() - t0
        return ScriptResult(exit_code=-2, duration_s=duration,
                             stdout=e.stdout or "", stderr=(e.stderr or "") + "\n[TIMEOUT]",
                             ok=False, script_found=True)


def import_module_from_path(name: str, path: Path) -> ModuleType:
    """Load a standalone script as a module (running its top-level code, e.g. constant
    definitions and function defs, but NOT its __main__ guard) so callers can read a
    constant like SOURCE_MD_DIRS without copy-pasting it."""
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules.setdefault(name, module)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module
