"""Gate results. A gate is PASS, FAIL or SKIPPED; SKIPPED is never reported as passed."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Literal

Status = Literal["PASS", "FAIL", "SKIPPED"]


@dataclass
class Gate:
    gate_id: str
    description: str
    status: Status
    items: list[str] = field(default_factory=list)  # failing or skipped items, with reasons
    required: bool = True

    def to_json(self) -> dict:
        return asdict(self)


def summarize(gates: list[Gate]) -> dict:
    return {s: sum(g.status == s for g in gates) for s in ("PASS", "FAIL", "SKIPPED")}
