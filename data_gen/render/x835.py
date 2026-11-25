"""Render a world remittance as 835-style X12 text (simplified; not a compliance-validated X12 file)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal

from data_gen.truth.world import Remit

STATUS = {"paid": "1", "denied": "4", "reversal": "22"}
PAYER_TIN = {
    "P01": "071234560",
    "P02": "072345671",
    "P03": "073456782",
    "P04": "074567893",
    "P05": "075678904",
    "P06": "076789015",
}  # unassigned EIN prefix 07 (D-017)


def _d(x: dt.date) -> str:
    return x.strftime("%Y%m%d")


def _a(x: Decimal) -> str:
    return f"{x:.2f}"


def render_835(r: Remit, control: int) -> str:
    segs: list[str] = []
    tin = PAYER_TIN[r.payer_id]
    segs.append(
        f"ISA*00*          *00*          *ZZ*{r.payer_id:<15}*ZZ*{r.payee_npi:<15}*"
        f"{r.payment_date.strftime('%y%m%d')}*0900*^*00501*{control:09d}*0*T*:"
    )
    segs.append(f"GS*HP*{r.payer_id}*{r.payee_npi}*{_d(r.payment_date)}*0900*{control}*X*005010X221A1")
    body: list[str] = []
    body.append("ST*835*0001")
    body.append(
        f"BPR*I*{_a(r.payment_amount)}*C*ACH*CTX*01*999000001*DA*123456789*{tin}**01*999000002*DA*"
        f"987654321*{_d(r.payment_date)}"
    )
    body.append(f"TRN*1*{r.trace_number or ''}*{tin}")
    body.append(f"DTM*405*{_d(r.payment_date)}")
    body.append(f"N1*PR*{r.payer_name}")
    body.append(f"N1*PE*{r.payee_name}*XX*{r.payee_npi}")
    body.append("LX*1")
    for c in r.claims:
        body.append(
            f"CLP*{c.patient_ctrl_no or ''}*{STATUS[c.status]}*{_a(c.charge)}*{_a(c.paid)}*"
            f"{_a(c.patient_resp)}*12*{c.payer_claim_ref}*11*1"
        )
        for a in c.claim_adjs:
            body.append(f"CAS*{a.group}*{a.carc}*{_a(a.amount)}")
        body.append(f"NM1*QC*1*******MI*{c.patient_acct}")
        body.append(f"DTM*232*{_d(c.dos_from)}")
        for lp in c.lines:
            proc = ":".join(["HC", lp.cpt, *lp.modifiers])
            body.append(f"SVC*{proc}*{_a(lp.charge)}*{_a(lp.paid)}**{lp.units}")
            body.append(f"DTM*472*{_d(lp.dos)}")
            for a in lp.adjs:
                body.append(f"CAS*{a.group}*{a.carc}*{_a(a.amount)}")
            if lp.allowed is not None:
                body.append(f"AMT*B6*{_a(lp.allowed)}")
            body.append(f"REF*6R*{lp.seq}")
    for p in r.plbs:
        body.append(f"PLB*{r.payee_npi}*{r.payment_date.year}1231*{p.reason}:{p.ref or ''}*{_a(p.amount)}")
    body.append(f"SE*{len(body) + 1}*0001")
    segs.extend(body)
    segs.append(f"GE*1*{control}")
    segs.append(f"IEA*1*{control:09d}")
    return "~\n".join(segs) + "~\n"
