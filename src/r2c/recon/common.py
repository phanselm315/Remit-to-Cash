"""Shared pieces of the deterministic core: plain views of parsed remittances and the raised-exception record."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal

from r2c.config import WINDOW_BD
from r2c.schema.entities import ClaimPayment, LinePayment, Remittance

ZERO = Decimal("0.00")


def v(s):
    """Value of a Sourced field (None when missing)."""
    return None if s is None else s.v


def bdays(d: dt.date, n: int) -> dt.date:
    step = 1 if n > 0 else -1
    while n:
        d += dt.timedelta(days=step)
        if d.weekday() < 5:
            n -= step
    return d


def deposit_window(pay_date: dt.date) -> tuple[dt.date, dt.date]:
    return bdays(pay_date, WINDOW_BD[0]), bdays(pay_date, WINDOW_BD[1])


def cp_key(r: Remittance, c: ClaimPayment) -> str:
    """A claim payment's key: remit and payer claim number. A claim whose number could not be read is keyed by its
    position on the remit (`?1`, `?2`, ...), so two such claims stay two items (D-037 fix 4)."""
    ref = v(c.payer_claim_ref)
    if ref is None:
        pos = next((i for i, x in enumerate(r.claims, start=1) if x is c), None)
        if pos is None:  # an equal copy, not the same object
            pos = next(i for i, x in enumerate(r.claims, start=1) if x == c)
        return f"{r.remit_id}|?{pos}"
    return f"{r.remit_id}|{ref}"


def ln_key(r: Remittance, c: ClaimPayment, ln: LinePayment) -> str:
    return f"{cp_key(r, c)}|{ln.seq}"


@dataclass
class Raised:
    """An exception as raised by a rule, before dispositions and age are attached.

    scope says what it sits on: ("cp", key) a claim payment or one of its lines; ("remit", remit_id); or
    ("deposit", deposit_id). remits/deposits are the entities its age is measured from.
    """

    type: str
    entity: str
    dollars: Decimal
    rule: str
    scope: tuple[str, str]
    remits: list[str] = field(default_factory=list)
    deposits: list[str] = field(default_factory=list)
    detail: str = ""
