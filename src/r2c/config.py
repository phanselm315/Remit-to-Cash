"""Run configuration. Model choices are config, recorded in every run manifest (D-007)."""

from __future__ import annotations

import hashlib
from pathlib import Path

MODELS = {
    "extraction": "claude-haiku-5-5",  # baseline; one candidate iteration is claude-sonnet-5-5
    "narratives": "claude-sonnet-5-5",
    "judge": "claude-opus-5-5",  # on the cut line; must differ from the extractor
}
SPEND_CAP_USD = 20.00  # D-008: whole build, dedicated key; exceeding it needs approval

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


def prompt_hashes() -> dict[str, str]:
    if not PROMPT_DIR.exists():
        return {}
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(PROMPT_DIR.glob("*"))}
