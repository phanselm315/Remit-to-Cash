"""Balancing invariants R1 to R4 (spec 6.1). Tolerance $0.00; violations carry their residual, never absorbed."""

from __future__ import annotations

from r2c.recon.common import ZERO, Raised, cp_key, ln_key, v
from r2c.schema.entities import Remittance


def check_remit(r: Remittance) -> list[Raised]:
    out: list[Raised] = []
    rid = r.remit_id
    claim_paid_total = ZERO
    for c in r.claims:
        key = cp_key(r, c)
        line_adj_total = ZERO
        line_paid_total = ZERO
        pr_total = sum((v(a.amount) for a in c.claim_adjustments if a.group == "PR"), ZERO)
        for ln in c.lines:
            adj = sum((v(a.amount) for a in ln.adjustments), ZERO)
            line_adj_total += adj
            line_paid_total += v(ln.paid)
            pr_total += sum((v(a.amount) for a in ln.adjustments if a.group == "PR"), ZERO)
            resid = (v(ln.charge) - v(ln.paid)) - adj
            if resid:
                out.append(
                    Raised(
                        "EX05",
                        f"{ln_key(r, c, ln)}|R1",
                        abs(resid),
                        "R1",
                        ("cp", key),
                        [rid],
                        detail=f"line charge - paid - adjustments = {resid}",
                    )
                )
        claim_adj = sum((v(a.amount) for a in c.claim_adjustments), ZERO)
        resid = (v(c.charge) - v(c.paid)) - (claim_adj + line_adj_total)
        if not resid:
            resid = v(c.paid) - line_paid_total
        if resid:
            out.append(
                Raised("EX05", f"{key}|R2", abs(resid), "R2", ("cp", key), [rid], detail=f"claim residual {resid}")
            )
        if v(c.patient_resp) != pr_total:
            out.append(
                Raised(
                    "EX05",
                    f"{key}|R4",
                    abs(v(c.patient_resp) - pr_total),
                    "R4",
                    ("cp", key),
                    [rid],
                    detail="patient responsibility differs from PR adjustments",
                )
            )
        claim_paid_total += v(c.paid)
    plb_total = sum((v(p.amount) for p in r.provider_adjustments), ZERO)
    resid = v(r.payment_amount) - (claim_paid_total - plb_total)
    if resid:
        out.append(
            Raised("EX05", f"{rid}|R3", abs(resid), "R3", ("remit", rid), [rid], detail=f"payment residual {resid}")
        )
    return out
