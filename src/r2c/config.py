"""Run configuration. Model choices are config, recorded in every run manifest (D-007)."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

MODELS = {
    "extraction": "claude-haiku-5-5",  # baseline; one candidate iteration is claude-sonnet-5-5
    "narratives": "claude-sonnet-5-5",
    "judge": "claude-opus-5-5",  # on the cut line; must differ from the extractor
}
SPEND_CAP_USD = 20.00  # D-008: whole build, dedicated key; exceeding it needs approval
# Every model call is appended here at call time; the cap is enforced against its running total (gitignored).
SPEND_LEDGER = Path(__file__).resolve().parents[2] / "runs" / "spend_ledger.jsonl"
# USD per million tokens (input, output) for prompts up to 100K tokens; cache reads are 0.1x input.
PRICING_USD_PER_MTOK: dict[str, tuple[float, float]] = {
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-sonnet-5-5": (2.00, 10.00),
    "claude-opus-5-5": (4.00, 20.00),
}
# Long-prompt rate card (Haiku 5.5 above 100K prompt tokens); extraction prompts stay far below it.
LONG_PROMPT_TOKENS = 100_000
LONG_PROMPT_PRICING_USD_PER_MTOK: dict[str, tuple[float, float]] = {"claude-haiku-5-5": (0.50, 2.50)}
# OCR for scanned paper remits (D-032): a word read below the floor is printed as '?' characters. The floor can be
# overridden for dev-only tuning runs (D-034); every run manifest records the floor it used. 40 was chosen on dev:
# against 60 it reads 71% of scanned fields instead of 52% with no rise in wrong values (docs/OCR_V2_TUNING.md).
OCR_DPI = 300
OCR_CONF_FLOOR = int(os.environ.get("R2C_OCR_CONF_FLOOR", "40"))
EXTRACTION_EFFORT = "medium"  # output_config.effort; recorded in every usage row
EXTRACTION_MAX_TOKENS = 32_000
NARRATIVE_EFFORT = "low"  # short prose from given facts
NARRATIVE_MAX_TOKENS = 2_000

PROMPT_DIR = Path(__file__).resolve().parent / "prompts"


def prompt_hashes() -> dict[str, str]:
    if not PROMPT_DIR.exists():
        return {}
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(PROMPT_DIR.glob("*"))}


# The practice's payer master (operational config, maintained by the revenue cycle team; not ground truth).
# bank_alias: the token banks print in deposit descriptions, used to parse a payer hint.
# threshold: payer applies the simulated therapy-threshold rule (EX10 when CARC 119 and no KX).
PAYER_DIRECTORY: dict[str, dict[str, Any]] = {
    "P01": {"name": "Lakeshore Mutual Health Plan (fictional)", "bank_alias": "LAKESHORE MUT", "threshold": False},
    "P02": {"name": "Great Plains Care Alliance (fictional)", "bank_alias": "GRT PLAINS CA", "threshold": False},
    "P03": {"name": "Federal Senior Benefit Program (simulated)", "bank_alias": "FED SR BENEFIT", "threshold": True},
    "P04": {"name": "Harborview Workers Comp Trust (fictional)", "bank_alias": "HARBORVIEW WC", "threshold": False},
    "P05": {"name": "Pinecrest Auto Casualty Mutual (fictional)", "bank_alias": "PINECREST AUTO", "threshold": False},
    "P06": {"name": "Silverline Senior Advantage Plan (fictional)", "bank_alias": "SILVERLINE SR", "threshold": True},
}
THRESHOLD_CARCS = {"119"}
MATERIAL_USD = "500.00"
MAX_SHAPE_ITEMS = 8  # spec 6.3.2 search bound
WINDOW_BD = (-1, 5)  # spec 6.3.1 deposit window in business days


def load_dotenv(path: Path | None = None) -> None:
    """Read KEY=VALUE lines from the repo-root .env (gitignored) into the environment, without overriding
    variables already set. The key is never logged or written anywhere else."""
    import os

    p = path or Path(__file__).resolve().parents[2] / ".env"
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, _, val = line.partition("=")
        os.environ.setdefault(k.strip(), val.strip().strip('"').strip("'"))
