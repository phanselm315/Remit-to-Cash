"""Small helpers shared by the generator. Independent of src/r2c by design (spec section 8)."""

from __future__ import annotations

import datetime as dt
import random
from decimal import ROUND_HALF_UP, Decimal

CENT = Decimal("0.01")


def money(x: object) -> Decimal:
    return Decimal(str(x)).quantize(CENT, rounding=ROUND_HALF_UP)


def add_business_days(d: dt.date, n: int) -> dt.date:
    """Move n business days (Mon-Fri, no holidays) from d. n may be negative."""
    step = 1 if n >= 0 else -1
    remaining = abs(n)
    cur = d
    while remaining:
        cur += dt.timedelta(days=step)
        if cur.weekday() < 5:
            remaining -= 1
    return cur


def business_day_window(payment_date: dt.date) -> tuple[dt.date, dt.date]:
    """Spec 6.3.1: deposit date within payment_date -1 to +5 business days."""
    return add_business_days(payment_date, -1), add_business_days(payment_date, 5)


def npi_check_digit(first9: str) -> int:
    """Luhn check digit for an NPI, computed with the 80840 prefix."""
    digits = [int(c) for c in "80840" + first9]
    total = 0
    for i, dgt in enumerate(reversed(digits)):
        if i % 2 == 0:
            dgt *= 2
            if dgt > 9:
                dgt -= 9
        total += dgt
    return (10 - total % 10) % 10


def npi_is_valid(npi: str) -> bool:
    return len(npi) == 10 and npi.isdigit() and npi_check_digit(npi[:9]) == int(npi[9])


def invalid_npi(rng: random.Random) -> str:
    """A 10-digit NPI-shaped number that deliberately FAILS the check digit (D-017)."""
    first9 = "1" + "".join(str(rng.randint(0, 9)) for _ in range(8))
    good = npi_check_digit(first9)
    bad = (good + rng.randint(1, 9)) % 10
    npi = first9 + str(bad)
    assert not npi_is_valid(npi)
    return npi


def weekday_on_or_after(d: dt.date) -> dt.date:
    while d.weekday() >= 5:
        d += dt.timedelta(days=1)
    return d
