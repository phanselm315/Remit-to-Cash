"""Spend cap (D-008). Every model call is appended to an append-only ledger when it returns; before a call, its
worst-case cost is checked against the cap using the ledger's running total. A call that could cross the cap is
refused, never made."""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

from r2c.config import LONG_PROMPT_PRICING_USD_PER_MTOK, LONG_PROMPT_TOKENS, PRICING_USD_PER_MTOK


class SpendCapExceeded(RuntimeError):
    pass


def price(model: str, prompt_tokens: int) -> tuple[float, float]:
    if model not in PRICING_USD_PER_MTOK:
        raise SpendCapExceeded(f"no price configured for model {model!r}; refusing an unpriced call")
    if prompt_tokens > LONG_PROMPT_TOKENS and model in LONG_PROMPT_PRICING_USD_PER_MTOK:
        return LONG_PROMPT_PRICING_USD_PER_MTOK[model]
    return PRICING_USD_PER_MTOK[model]


def call_cost(model: str, input_tokens: int, output_tokens: int, cache_read: int = 0, cache_write: int = 0) -> float:
    prompt = input_tokens + cache_read + cache_write
    p_in, p_out = price(model, prompt)
    return (input_tokens * p_in + cache_read * p_in * 0.1 + cache_write * p_in * 1.25 + output_tokens * p_out) / 1e6


class SpendLedger:
    def __init__(self, path: Path, cap_usd: float):
        self.path = path
        self.cap_usd = cap_usd

    def total(self) -> float:
        if not self.path.exists():
            return 0.0
        return sum(
            float(json.loads(ln).get("cost_usd", 0.0))
            for ln in self.path.read_text(encoding="utf-8").splitlines()
            if ln.strip()
        )

    def check(self, worst_case_usd: float, what: str) -> None:
        spent = self.total()
        if spent + worst_case_usd > self.cap_usd:
            raise SpendCapExceeded(
                f"{what}: refused; spent ${spent:.4f} + worst case ${worst_case_usd:.4f} exceeds the "
                f"${self.cap_usd:.2f} cap (D-008). Raising the cap needs Peter's approval."
            )

    def record(self, row: dict) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        row = {"at_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"), **row}
        with self.path.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(row) + "\n")
