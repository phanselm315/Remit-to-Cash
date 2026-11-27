"""Run manifest: what produced a run (code commit, dataset hash, schema, models, prompt hashes)."""

from __future__ import annotations

import datetime as dt
import hashlib
import subprocess
from pathlib import Path


def git_commit(root: Path) -> dict:
    def run(*args: str) -> str:
        try:
            return subprocess.run(["git", *args], cwd=root, capture_output=True, text=True, check=True).stdout.strip()
        except Exception:
            return ""

    # The run's own output folder (runs/) is not code: a tracked release run must not mark its own commit dirty.
    status = run("status", "--porcelain", "--", ".", ":(exclude)runs")
    return {"commit": run("rev-parse", "HEAD") or None, "dirty": bool(status)}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def build_manifest(
    run_id: str,
    root: Path,
    dataset: dict,
    schema_version: str,
    models: dict,
    prompt_hashes: dict,
    extra: dict | None = None,
    code_at_start: dict | None = None,
) -> dict:
    """code_at_start: the git state taken when the run began. The manifest records that state, since it is the code
    that ran; if the tree changed during the run, the run is marked dirty and both states are kept."""
    end = git_commit(root)
    code = dict(code_at_start or end)
    if code_at_start is not None and end != code_at_start:
        code = {**code, "dirty": True, "changed_during_run": end}
    return {
        "run_id": run_id,
        "created_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "code": code,
        "dataset": dataset,
        "schema_version": schema_version,
        "models": models,
        "prompt_hashes": prompt_hashes,
        **(extra or {}),
    }
