"""Step 1: inventory. Every input file is hashed, typed and parse-checked; an unknown or unparseable file stops
the run (spec section 4, exit 2)."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path

EXPECTED_TABLES = ("ledger_claims.csv", "ledger_lines.csv", "bank_deposits.csv", "bundle.json")


class InventoryError(Exception):
    exit_code = 2


@dataclass
class Inventory:
    as_of: str
    bundle_id: str
    remits: list[Path]
    files: dict[str, dict]


def take_inventory(inputs: Path) -> Inventory:
    if not inputs.is_dir():
        raise InventoryError(f"inputs folder not found: {inputs}")
    files: dict[str, dict] = {}
    remits: list[Path] = []
    for p in sorted(inputs.rglob("*")):
        if p.is_dir():
            continue
        rel = p.relative_to(inputs).as_posix()
        data = p.read_bytes()
        if rel in EXPECTED_TABLES:
            kind = "table"
        elif rel.startswith("remits/") and p.suffix == ".835":
            kind = "x12_835"
            if not data.startswith(b"ISA*") or b"ST*835" not in data:
                raise InventoryError(f"unparseable 835: {rel}")
        elif rel.startswith("remits/") and p.suffix == ".pdf":
            kind = "pdf"
            if not data.startswith(b"%PDF"):
                raise InventoryError(f"unparseable PDF: {rel}")
        else:
            raise InventoryError(f"unknown input file: {rel}")
        if kind != "table":
            remits.append(p)
        files[rel] = {"sha256": hashlib.sha256(data).hexdigest(), "type": kind, "bytes": len(data)}
    missing = [t for t in EXPECTED_TABLES if t not in files]
    if missing:
        raise InventoryError(f"missing required inputs: {missing}")
    meta = json.loads((inputs / "bundle.json").read_text())
    return Inventory(meta["as_of"], meta["bundle_id"], remits, files)
