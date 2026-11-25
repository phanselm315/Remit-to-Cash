"""Reconciliation 2: remittance payment to bank deposit (spec 6.3). Results come only from deposit records;
an 835 payment amount is never proof of a deposit (D-004)."""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from itertools import combinations

from r2c.config import MAX_SHAPE_ITEMS
from r2c.recon.common import ZERO, Raised, deposit_window, v
from r2c.schema.entities import Deposit, Remittance


@dataclass
class CashRecon:
    links: list[dict] = field(default_factory=list)
    in_transit: list[str] = field(default_factory=list)
    raised: list[Raised] = field(default_factory=list)
    linked_remits: set[str] = field(default_factory=set)
    linked_deposits: set[str] = field(default_factory=set)


def _inside(r: Remittance, d: Deposit) -> bool:
    pd = v(r.payment_date)
    if pd is None:
        return False
    lo, hi = deposit_window(pd)
    return lo <= d.date <= hi


def _hint_fits(d: Deposit, rs, payer_of: dict) -> bool:
    return d.payer_hint is None or all(payer_of.get(r.remit_id) == d.payer_hint for r in rs)


def reconcile_cash(
    live: list[Remittance], deposits: list[Deposit], as_of: dt.date, payer_of: dict[str, str | None]
) -> CashRecon:
    cr = CashRecon()
    held_remits: set[str] = set()  # trace matched but amounts differ (EX08): neither matched nor unmatched
    held_deps: set[str] = set()

    # 6.3.1 EFT by trace
    for r in live:
        if v(r.payment_method) != "EFT" or v(r.trace_number) is None:
            continue
        cands = [
            d
            for d in deposits
            if d.trace_ref == v(r.trace_number) and _inside(r, d) and d.deposit_id not in cr.linked_deposits
        ]
        if len(cands) != 1:
            continue
        d = cands[0]
        if v(r.payment_amount) is None:  # unreadable amount: no link, no EX08; the missing-field rule raises EX12
            continue
        if d.amount == v(r.payment_amount):
            cr.links.append({"remit_id": r.remit_id, "deposit_id": d.deposit_id, "rule": "6.3.1"})
            cr.linked_remits.add(r.remit_id)
            cr.linked_deposits.add(d.deposit_id)
        else:
            resid = v(r.payment_amount) - d.amount
            cr.raised.append(
                Raised(
                    "EX08",
                    f"{r.remit_id}|{d.deposit_id}",
                    abs(resid),
                    "6.3.5",
                    ("remit", r.remit_id),
                    [r.remit_id],
                    [d.deposit_id],
                    detail=f"trace matched; remit {v(r.payment_amount)} vs deposit {d.amount}",
                )
            )
            held_remits.add(r.remit_id)
            held_deps.add(d.deposit_id)

    # 6.3.2 checks: unique exact shapes only
    open_r = [
        r
        for r in live
        if v(r.payment_method) == "CHK" and r.remit_id not in cr.linked_remits and v(r.payment_amount) is not None
    ]
    open_d = [d for d in deposits if d.trace_ref is None and d.deposit_id not in cr.linked_deposits]
    shapes: list[tuple[frozenset, frozenset, str]] = []
    if len(open_r) <= MAX_SHAPE_ITEMS and len(open_d) <= MAX_SHAPE_ITEMS:
        for d in open_d:
            pool = [r for r in open_r if _inside(r, d) and _hint_fits(d, [r], payer_of)]
            for k in range(1, len(pool) + 1):
                for combo in combinations(pool, k):
                    if sum((v(r.payment_amount) for r in combo), ZERO) == d.amount:
                        shapes.append(
                            (
                                frozenset(r.remit_id for r in combo),
                                frozenset({d.deposit_id}),
                                "6.3.2-1:1" if k == 1 else "6.3.2-n:1",
                            )
                        )
        for r in open_r:
            pool_d = [d for d in open_d if _inside(r, d) and _hint_fits(d, [r], payer_of)]
            for k in range(2, len(pool_d) + 1):
                for dcombo in combinations(pool_d, k):
                    if sum((d.amount for d in dcombo), ZERO) == v(r.payment_amount):
                        shapes.append((frozenset({r.remit_id}), frozenset(d.deposit_id for d in dcombo), "6.3.2-1:n"))
    for idx, (rs, ds, rule) in enumerate(shapes):
        if any(j != idx and (rs & o_rs or ds & o_ds) for j, (o_rs, o_ds, _) in enumerate(shapes)):
            continue  # not the unique exact solution: leave for a person
        for rid in sorted(rs):
            for did in sorted(ds):
                cr.links.append({"remit_id": rid, "deposit_id": did, "rule": rule})
        cr.linked_remits |= rs
        cr.linked_deposits |= ds

    # 6.3.3 / 6.3.4 leftovers
    for r in live:
        if r.remit_id in cr.linked_remits or r.remit_id in held_remits:
            continue
        pd = v(r.payment_date)
        if pd is not None and as_of <= deposit_window(pd)[1]:
            cr.in_transit.append(r.remit_id)
            continue
        cr.raised.append(
            Raised(
                "EX06",
                r.remit_id,
                abs(v(r.payment_amount) or ZERO),
                "6.3.3",
                ("remit", r.remit_id),
                [r.remit_id],
                detail="no deposit inside the window",
            )
        )
    for d in deposits:
        if d.deposit_id in cr.linked_deposits or d.deposit_id in held_deps:
            continue
        cr.raised.append(
            Raised(
                "EX07",
                d.deposit_id,
                abs(d.amount),
                "6.3.4",
                ("deposit", d.deposit_id),
                [],
                [d.deposit_id],
                detail="unapplied cash: no remittance for this deposit",
            )
        )
    return cr
