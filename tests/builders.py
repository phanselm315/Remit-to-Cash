"""Tiny builders for unit tests of the deterministic core (synthetic values only)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from r2c.schema.entities import (
    Adjustment,
    Claim,
    ClaimPayment,
    Deposit,
    LinePayment,
    ProviderAdjustment,
    Remittance,
    ServiceLine,
    Source,
    Sourced,
)

D = Decimal


def S(v, doc="t"):  # noqa: N802
    return Sourced(v=v, src=Source(doc_id=doc), conf="doc" if v is not None else "missing", method="x12_parse")


def line(
    seq=1, charge="100.00", paid="70.00", adjs=(("CO", "45", "30.00"),), mods=("GP",), allowed="70.00", cpt="97110"
):
    return LinePayment(
        seq=seq,
        cpt=S(cpt),
        modifiers=S(list(mods)),
        units=S(1),
        charge=S(D(charge)),
        allowed=S(D(allowed) if allowed is not None else None),
        paid=S(D(paid)),
        adjustments=[Adjustment(group=g, carc=c, amount=S(D(a))) for g, c, a in adjs],
    )


def claim_pay(ref="R1", ctrl="CLM-1", acct="PATIENT-0001", dos=dt.date(2026, 10, 5), status="paid", lines=None):
    lines = lines or [line()]
    charge = sum((ln.charge.v for ln in lines), D("0"))
    paid = sum((ln.paid.v for ln in lines), D("0"))
    pr = sum((a.amount.v for ln in lines for a in ln.adjustments if a.group == "PR"), D("0"))
    return ClaimPayment(
        payer_claim_ref=S(ref),
        patient_ctrl_no=S(ctrl),
        patient_acct=S(acct),
        status=S(status),
        charge=S(charge),
        paid=S(paid),
        patient_resp=S(pr),
        dos_from=S(dos),
        lines=lines,
    )


def remit(
    rid="r1",
    claims=None,
    method="EFT",
    trace="T1",
    pay_date=dt.date(2026, 10, 5),
    payer="Lakeshore Mutual Health Plan (fictional)",
    plbs=(),
    amount=None,
):
    claims = claims if claims is not None else [claim_pay()]
    total = sum((c.paid.v for c in claims), D("0")) - sum((D(a) for _, _, a in plbs), D("0"))
    return Remittance(
        remit_id=rid,
        source_doc=f"{rid}.835",
        format="835",
        payer_name=S(payer),
        payee_npi=S("1000000000"),
        payment_method=S(method),
        payment_amount=S(D(amount) if amount else total),
        trace_number=S(trace),
        payment_date=S(pay_date),
        claims=claims,
        provider_adjustments=[ProviderAdjustment(reason=S(r), ref_claim=S(ref), amount=S(D(a))) for r, ref, a in plbs],
    )


def ledger_claim(
    cid="CLM-1", acct="PATIENT-0001", dos=dt.date(2026, 10, 5), billed="100.00", payer="P01", prior_ref=None
):
    return Claim(
        claim_id=cid,
        patient_acct=acct,
        clinic_id="C01",
        payer_id=payer,
        dos_from=dos,
        dos_to=dos,
        total_billed=D(billed),
        prior_payer_claim_ref=prior_ref,
        lines=[ServiceLine(line_id=f"{cid}#1", seq=1, cpt="97110", modifiers=["GP"], units=1, billed=D(billed))],
    )


def deposit(did="DEP-1", amount="70.00", date=dt.date(2026, 10, 6), trace=None, hint=None):
    return Deposit(
        deposit_id=did,
        bank_account_id="BA-01",
        date=date,
        amount=D(amount),
        description="x",
        trace_ref=trace,
        payer_hint=hint,
    )
