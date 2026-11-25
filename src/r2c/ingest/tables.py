"""Claims ledger and bank deposit loaders. The payer hint is parsed from the deposit description only."""

from __future__ import annotations

import csv
import datetime as dt
from decimal import Decimal
from pathlib import Path

from r2c.config import PAYER_DIRECTORY
from r2c.schema.entities import Claim, Deposit, ServiceLine


def _rows(p: Path) -> list[dict]:
    with p.open(newline="", encoding="utf-8") as fh:
        return list(csv.DictReader(fh))


def load_ledger(inputs: Path) -> dict[str, Claim]:
    lines: dict[str, list[ServiceLine]] = {}
    for r in _rows(inputs / "ledger_lines.csv"):
        lines.setdefault(r["claim_id"], []).append(
            ServiceLine(
                line_id=f"{r['claim_id']}#{r['seq']}",
                seq=int(r["seq"]),
                cpt=r["cpt"],
                modifiers=[m for m in r["modifiers"].split(":") if m],
                units=int(r["units"]),
                billed=Decimal(r["billed"]),
            )
        )
    claims: dict[str, Claim] = {}
    for r in _rows(inputs / "ledger_claims.csv"):
        claims[r["claim_id"]] = Claim(
            claim_id=r["claim_id"],
            patient_acct=r["patient_acct"],
            clinic_id=r["clinic_id"],
            payer_id=r["payer_id"],
            dos_from=dt.date.fromisoformat(r["dos_from"]),
            dos_to=dt.date.fromisoformat(r["dos_to"]),
            total_billed=Decimal(r["total_billed"]),
            prior_paid=Decimal(r["prior_paid"] or "0"),
            prior_payer_claim_ref=r["prior_payer_claim_ref"] or None,
            lines=sorted(lines.get(r["claim_id"], []), key=lambda x: x.seq),
        )
    return claims


def payer_hint(description: str) -> str | None:
    up = description.upper()
    hits = [pid for pid, p in PAYER_DIRECTORY.items() if p["bank_alias"] in up]
    return hits[0] if len(hits) == 1 else None


def load_deposits(inputs: Path) -> list[Deposit]:
    return [
        Deposit(
            deposit_id=r["deposit_id"],
            bank_account_id=r["bank_account_id"],
            date=dt.date.fromisoformat(r["date"]),
            amount=Decimal(r["amount"]),
            description=r["description"],
            trace_ref=r["trace_ref"] or None,
            payer_hint=payer_hint(r["description"]),
        )
        for r in _rows(inputs / "bank_deposits.csv")
    ]


def payer_id_for_name(name: str | None) -> str | None:
    if not name:
        return None
    norm = name.strip().lower()
    for pid, p in PAYER_DIRECTORY.items():
        if p["name"].lower() == norm:
            return pid
    return None
