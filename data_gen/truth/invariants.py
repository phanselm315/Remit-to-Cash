"""Truth invariants, checked on the world before any pipeline runs (spec section 8, step 5).

A case may depart from "balanced and fully tied out" only where it declares the departure in case.intended.
"""

from __future__ import annotations

import re
from collections import defaultdict
from decimal import Decimal

from data_gen import config
from data_gen.common import npi_is_valid
from data_gen.truth.world import Case

ZERO = Decimal("0.00")


def _sum(xs) -> Decimal:
    return sum(xs, ZERO)


def check_case(case: Case) -> list[str]:
    errs: list[str] = []
    it = case.intended
    imbalanced_docs = {d["doc_id"] for d in it.get("imbalanced", [])}
    unfunded = set(it.get("unfunded_remits", []))
    short = set(it.get("short_funded", []))
    dups = set(it.get("duplicates", []))
    unapplied = set(it.get("unapplied_deposits", []))
    ledger = {c.claim_id: c for c in case.ledger}

    # identity / uniqueness
    if len(ledger) != len(case.ledger):
        errs.append("duplicate claim_id in ledger")
    doc_ids = [r.doc_id for r in case.remits]
    if len(set(doc_ids)) != len(doc_ids):
        errs.append("duplicate doc_id")
    dep_ids = {d.deposit_id for d in case.deposits}
    for r in case.remits:
        if npi_is_valid(r.payee_npi):
            errs.append(f"{r.doc_id}: payee NPI passes the check digit (must be invalid by construction)")
        if not (r.payer_name.endswith("(fictional)") or r.payer_name.endswith("(simulated)")):
            errs.append(f"{r.doc_id}: payer name not marked fictional")
        refs = [c.payer_claim_ref for c in r.claims]
        if len(set(refs)) != len(refs):
            errs.append(f"{r.doc_id}: payer_claim_ref not unique within remit")
    for c in case.ledger:
        if not re.fullmatch(r"PATIENT-\d{4}", c.patient_acct):
            errs.append(f"{c.claim_id}: patient account not synthetic pattern")
        if c.payer_id not in config.PAYERS or c.clinic_id not in config.CLINICS:
            errs.append(f"{c.claim_id}: unknown payer or clinic")

    # balancing (R1-R4) on every remit not declared imbalanced
    for r in case.remits:
        bad: list[str] = []
        for cp in r.claims:
            for lp in cp.lines:
                if lp.charge - lp.paid != _sum(a.amount for a in lp.adjs):
                    bad.append(f"R1 {cp.payer_claim_ref}#{lp.seq}")
            all_adj = _sum(a.amount for a in cp.claim_adjs) + _sum(a.amount for lp in cp.lines for a in lp.adjs)
            if cp.charge - cp.paid != all_adj or cp.paid != _sum(lp.paid for lp in cp.lines):
                bad.append(f"R2 {cp.payer_claim_ref}")
            pr = _sum(a.amount for lp in cp.lines for a in lp.adjs if a.group == "PR") + _sum(
                a.amount for a in cp.claim_adjs if a.group == "PR"
            )
            if cp.patient_resp != pr:
                bad.append(f"R4 {cp.payer_claim_ref}")
            if cp.true_claim_id not in ledger:
                errs.append(f"{r.doc_id}/{cp.payer_claim_ref}: true claim not in ledger")
            elif cp.status != "reversal":
                lc = ledger[cp.true_claim_id]
                if lc.total_billed != cp.charge and r.doc_id not in imbalanced_docs:
                    errs.append(f"{r.doc_id}/{cp.payer_claim_ref}: charge differs from ledger billed")
        if r.payment_amount != _sum(c.paid for c in r.claims) - _sum(p.amount for p in r.plbs):
            bad.append("R3")
        for p in r.plbs:
            if p.true_claim_id is not None and p.true_claim_id not in ledger:
                errs.append(f"{r.doc_id}: provider adjustment references a claim not in the ledger")
        if bad and r.doc_id not in imbalanced_docs:
            errs.append(f"{r.doc_id}: undeclared imbalance {bad}")
        if not bad and r.doc_id in imbalanced_docs:
            errs.append(f"{r.doc_id}: declared imbalanced but balances")

    # cash: every deposit is explained by fundings or is declared unapplied
    by_dep: dict[str, Decimal] = defaultdict(lambda: ZERO)
    by_doc: dict[str, Decimal] = defaultdict(lambda: ZERO)
    for f in case.fundings:
        if f.deposit_id not in dep_ids:
            errs.append(f"funding to unknown deposit {f.deposit_id}")
        if f.doc_id not in doc_ids:
            errs.append(f"funding from unknown doc {f.doc_id}")
        by_dep[f.deposit_id] += f.amount
        by_doc[f.doc_id] += f.amount
    for d in case.deposits:
        if d.deposit_id in unapplied:
            if by_dep[d.deposit_id] != 0:
                errs.append(f"{d.deposit_id}: declared unapplied but funded")
        elif by_dep[d.deposit_id] != d.amount:
            errs.append(f"{d.deposit_id}: deposit not fully explained by world payments")
    for r in case.remits:
        if r.doc_id in dups:
            if by_doc[r.doc_id] != 0:
                errs.append(f"{r.doc_id}: duplicate copy carries cash")
            continue
        if r.doc_id in unfunded:
            if by_doc[r.doc_id] != 0:
                errs.append(f"{r.doc_id}: declared unfunded but funded")
        elif r.doc_id in short:
            if by_doc[r.doc_id] >= r.payment_amount:
                errs.append(f"{r.doc_id}: declared short-funded but fully funded")
        elif by_doc[r.doc_id] != r.payment_amount:
            errs.append(f"{r.doc_id}: payment {r.payment_amount} funded {by_doc[r.doc_id]}")
    return errs
