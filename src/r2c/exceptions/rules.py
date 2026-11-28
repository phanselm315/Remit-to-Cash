"""Rule table (spec section 7): line-level denial rules, missing fields, dispositions, age and queue ranking.

Dispositions come from rules, never from a model. A rule miss defaults to REVIEW, never AUTO_CLEAR.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from r2c.config import PAYER_DIRECTORY, THRESHOLD_CARCS
from r2c.recon.common import Raised, cp_key, ln_key, v
from r2c.schema.entities import Deposit, Remittance

DISPOSITION = {
    "EX01": "REVIEW",
    "EX03": "REVIEW",
    "EX04": "REVIEW",
    "EX05": "BLOCK",
    "EX06": "REVIEW",
    "EX07": "REVIEW",
    "EX08": "BLOCK",
    "EX09": "BLOCK",
    "EX10": "REVIEW",
    "EX11": "REVIEW",
}


def denial_rules(live: list[Remittance], payer_of: dict[str, str | None]) -> list[Raised]:
    out: list[Raised] = []
    for r in live:
        threshold = bool(PAYER_DIRECTORY.get(payer_of.get(r.remit_id) or "", {}).get("threshold"))
        for c in r.claims:
            for ln in c.lines:
                charge, paid = v(ln.charge), v(ln.paid)
                carcs = {a.carc for a in ln.adjustments if a.group in ("CO", "PI", "OA") and a.carc != "45"}
                if not (charge is not None and charge > 0 and paid == 0 and carcs):
                    continue
                mods = v(ln.modifiers) or []
                key = ln_key(r, c, ln)
                if threshold and carcs & THRESHOLD_CARCS and "KX" not in mods:
                    out.append(
                        Raised(
                            "EX10",
                            key,
                            charge,
                            "EX10",
                            ("cp", cp_key(r, c)),
                            [r.remit_id],
                            detail="threshold denial, KX missing, rebill candidate (system never adds it)",
                        )
                    )
                else:
                    out.append(
                        Raised(
                            "EX03",
                            key,
                            charge,
                            "EX03",
                            ("cp", cp_key(r, c)),
                            [r.remit_id],
                            detail=f"denied, CARC {', '.join(sorted(carcs))}",
                        )
                    )
    return out


# Required values on a paper remit (scanned-paper scope, D-032/D-033). A value left blank because the document does not
# show it, or because OCR could not read it, is EX12 (REVIEW) and keeps its item out of AUTO_CLEAR. The trace number
# and a line's allowed amount keep their v1 handling below. The blank-value sweep (D-034) added the values a paper
# remit always prints but that were not listed: payee NPI, patient account, service date, line modifiers (a line with
# no modifiers reads as an empty list, not a blank), claim-level adjustment amounts, and a provider adjustment's
# reason and reference.
PAPER_REMIT_FIELDS = ("payer_name", "payee_npi", "payment_method", "payment_amount", "payment_date")
PAPER_CLAIM_FIELDS = (
    "payer_claim_ref",
    "patient_ctrl_no",
    "patient_acct",
    "status",
    "dos_from",
    "charge",
    "paid",
    "patient_resp",
)
PAPER_LINE_FIELDS = ("cpt", "modifiers", "units", "charge", "paid")
PAPER_PLB_FIELDS = ("reason", "ref_claim", "amount")


def _paper_missing(r: Remittance) -> list[Raised]:
    out: list[Raised] = []
    pay = abs(v(r.payment_amount) or Decimal(0))
    for f in PAPER_REMIT_FIELDS:
        if v(getattr(r, f)) is None:
            out.append(
                Raised(
                    "EX12",
                    f"{r.remit_id}|{f}",
                    pay,
                    "EX12-missing",
                    ("remit", r.remit_id),
                    [r.remit_id],
                    detail=f"{f.replace('_', ' ')} missing or unreadable",
                )
            )
    for c in r.claims:
        paid = abs(v(c.paid) or Decimal(0))
        for f in PAPER_CLAIM_FIELDS:
            if v(getattr(c, f)) is None:
                out.append(
                    Raised(
                        "EX12",
                        f"{cp_key(r, c)}|{f}",
                        paid,
                        "EX12-missing",
                        ("cp", cp_key(r, c)),
                        [r.remit_id],
                        detail=f"claim {f.replace('_', ' ')} missing or unreadable",
                    )
                )
        for j, a in enumerate(c.claim_adjustments, start=1):
            if v(a.amount) is None:
                out.append(
                    Raised(
                        "EX12",
                        f"{cp_key(r, c)}|adj{j}.amount",
                        paid,
                        "EX12-missing",
                        ("cp", cp_key(r, c)),
                        [r.remit_id],
                        detail="claim adjustment amount missing or unreadable",
                    )
                )
        for ln in c.lines:
            charge = abs(v(ln.charge) or Decimal(0))
            for f in PAPER_LINE_FIELDS:
                if v(getattr(ln, f)) is None:
                    out.append(
                        Raised(
                            "EX12",
                            f"{ln_key(r, c, ln)}|{f}",
                            charge,
                            "EX12-missing",
                            ("cp", cp_key(r, c)),
                            [r.remit_id],
                            detail=f"line {f} missing or unreadable",
                        )
                    )
            for j, a in enumerate(ln.adjustments, start=1):
                if v(a.amount) is None:
                    out.append(
                        Raised(
                            "EX12",
                            f"{ln_key(r, c, ln)}|adj{j}.amount",
                            charge,
                            "EX12-missing",
                            ("cp", cp_key(r, c)),
                            [r.remit_id],
                            detail="adjustment amount missing or unreadable",
                        )
                    )
    for i, pa in enumerate(r.provider_adjustments, start=1):
        for f in PAPER_PLB_FIELDS:
            if v(getattr(pa, f)) is None:
                name = "ref" if f == "ref_claim" else f  # the entity names the field as the document shows it
                out.append(
                    Raised(
                        "EX12",
                        f"{r.remit_id}|PLB{i}|{name}",
                        pay,
                        "EX12-missing",
                        ("remit", r.remit_id),
                        [r.remit_id],
                        detail=f"provider adjustment {name} missing or unreadable",
                    )
                )
    return out


def missing_field_rules(live: list[Remittance]) -> list[Raised]:
    out: list[Raised] = []
    for r in live:
        if r.format == "pdf":
            out += _paper_missing(r)
        if v(r.trace_number) is None:
            out.append(
                Raised(
                    "EX12",
                    f"{r.remit_id}|trace_number",
                    abs(v(r.payment_amount) or Decimal(0)),
                    "EX12-missing",
                    ("remit", r.remit_id),
                    [r.remit_id],
                    detail="check/trace number missing",
                )
            )
        for c in r.claims:
            for ln in c.lines:
                if v(ln.allowed) is None:
                    out.append(
                        Raised(
                            "EX12",
                            f"{ln_key(r, c, ln)}|allowed",
                            abs(v(ln.charge) or Decimal(0)),
                            "EX12-missing",
                            ("cp", cp_key(r, c)),
                            [r.remit_id],
                            detail="allowed amount missing",
                        )
                    )
    return out


def ex_disposition(x: Raised) -> str:
    if x.type == "EX12":
        # missing -> REVIEW; failed cite, or a repaired identifier without exactly one ledger claim (D-037) -> BLOCK
        return "BLOCK" if x.rule in ("EX12-cite", "EX12-repair") else "REVIEW"
    return DISPOSITION.get(x.type, "REVIEW")  # a rule miss defaults to REVIEW, never AUTO_CLEAR


def disposition_of(raised: list[Raised]) -> str:
    return "BLOCK" if any(ex_disposition(x) == "BLOCK" for x in raised) else "REVIEW"


def dispose(
    remits: list[Remittance],
    duplicates: list[Remittance],
    deposits: list[Deposit],
    raised: list[Raised],
    match_rule: dict[str, str],
    cash_links: list[dict],
) -> tuple[dict, dict]:
    deps_of: dict[str, set[str]] = {}
    remits_of: dict[str, set[str]] = {}
    for lk in cash_links:
        deps_of.setdefault(lk["remit_id"], set()).add(lk["deposit_id"])
        remits_of.setdefault(lk["deposit_id"], set()).add(lk["remit_id"])
    on_cp: dict[str, list[Raised]] = {}
    on_remit: dict[str, list[Raised]] = {}
    on_dep: dict[str, list[Raised]] = {}
    for x in raised:
        kind, ref = x.scope
        {"cp": on_cp, "remit": on_remit, "deposit": on_dep}[kind].setdefault(ref, []).append(x)
        for dep_id in x.deposits:  # EX08 also sits on its deposit
            if kind != "deposit":
                on_dep.setdefault(dep_id, []).append(x)

    cps: dict[str, str] = {}
    for r in remits:
        dep_ex = [x for d in deps_of.get(r.remit_id, ()) for x in on_dep.get(d, [])]
        for c in r.claims:
            key = cp_key(r, c)
            linked = on_cp.get(key, []) + on_remit.get(r.remit_id, []) + dep_ex
            clear = match_rule.get(key) in ("6.2.1", "6.2.2") and r.remit_id in deps_of and not linked
            cps[key] = "AUTO_CLEAR" if clear else disposition_of(linked)
    for r in duplicates:
        for c in r.claims:
            cps[cp_key(r, c)] = "BLOCK"
    deps: dict[str, str] = {}
    for d in deposits:
        linked = on_dep.get(d.deposit_id, []) + [
            x for rid in remits_of.get(d.deposit_id, ()) for x in on_remit.get(rid, [])
        ]
        clear = d.deposit_id in remits_of and not linked
        deps[d.deposit_id] = "AUTO_CLEAR" if clear else disposition_of(linked)
    return cps, deps


def age_days(
    x: Raised,
    as_of: dt.date,
    pay_dates: dict[str, dt.date | None],
    dep_dates: dict[str, dt.date],
    cash_links: list[dict],
) -> int | None:
    deps = set(x.deposits) | {lk["deposit_id"] for lk in cash_links if lk["remit_id"] in x.remits}
    dates = [d for d in (pay_dates.get(rid) for rid in x.remits) if d is not None]
    dates += [dep_dates[d] for d in deps if d in dep_dates]
    return (as_of - min(dates)).days if dates else None


def rank_queue(exceptions: list[dict]) -> list[dict]:
    """Deterministic queue order: BLOCK before REVIEW, dollars desc, age desc, then id."""
    return sorted(
        exceptions,
        key=lambda e: (
            0 if e["disposition"] == "BLOCK" else 1,
            -Decimal(e["dollars_at_risk"]),
            -(e.get("age_days") or 0),
            e["ex_id"],
        ),
    )
