"""Raw model responses, saved per run (runs/<id>/raw/, gitignored with the rest of runs/) so a failure can be
diagnosed from the run's own files. The harness sets the folder for the duration of a run; outside a run nothing
is written."""

from __future__ import annotations

import json
import re
from pathlib import Path

_RAW_DIR: Path | None = None


def set_raw_dir(path: Path | None) -> None:
    global _RAW_DIR
    _RAW_DIR = path
    if path is not None:
        path.mkdir(parents=True, exist_ok=True)


def raw_dir() -> Path | None:
    return _RAW_DIR


def save_raw(name: str, record: dict) -> Path | None:
    if _RAW_DIR is None:
        return None
    stem = re.sub(r"[^A-Za-z0-9._-]+", "_", name)
    p = _RAW_DIR / f"{stem}.json"
    n = 1
    while p.exists():
        n += 1
        p = _RAW_DIR / f"{stem}.{n}.json"
    p.write_text(json.dumps(record, indent=1, default=str) + "\n", encoding="utf-8")
    return p
