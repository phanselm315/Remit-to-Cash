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

    return {"commit": run("rev-parse", "HEAD") or None, "dirty": bool(run("status", "--porcelain"))}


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
) -> dict:
    return {
        "run_id": run_id,
        "created_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "code": git_commit(root),
        "dataset": dataset,
        "schema_version": schema_version,
        "models": models,
        "prompt_hashes": prompt_hashes,
        **(extra or {}),
    }
