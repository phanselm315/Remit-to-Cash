"""Balancing invariants R1 to R4 (spec 6.1). Tolerance $0.00; violations carry their residual, never absorbed.

A check that needs a value the document does not show (a missing or unreadable amount) cannot be evaluated and is
skipped. The missing value is raised as EX12 by the missing-field rule, so the item can never auto-clear.
"""

from __future__ import annotations

from r2c.recon.common import ZERO, Raised, cp_key, ln_key, v
from r2c.schema.entities import Remittance


def _known(*xs) -> bool:
    return all(x is not None for x in xs)


def check_remit(r: Remittance) -> list[Raised]:
    out: list[Raised] = []
    rid = r.remit_id
    claim_paid_total = ZERO
    claims_known = True
    for c in r.claims:
        key = cp_key(r, c)
        line_adj_total = ZERO
        line_paid_total = ZERO
        lines_known = True
        pr_known = all(v(a.amount) is not None for a in c.claim_adjustments if a.group == "PR")
        pr_total = sum((v(a.amount) or ZERO for a in c.claim_adjustments if a.group == "PR"), ZERO)
        for ln in c.lines:
            amounts = [v(a.amount) for a in ln.adjustments]
            adj_known = all(x is not None for x in amounts)
            adj = sum((x for x in amounts if x is not None), ZERO)
            line_adj_total += adj
            line_paid_total += v(ln.paid) or ZERO
            lines_known = lines_known and adj_known and _known(v(ln.paid))
            pr_known = pr_known and all(v(a.amount) is not None for a in ln.adjustments if a.group == "PR")
            pr_total += sum((v(a.amount) or ZERO for a in ln.adjustments if a.group == "PR"), ZERO)
            if not (adj_known and _known(v(ln.charge), v(ln.paid))):
                continue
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
        claim_amounts = [v(a.amount) for a in c.claim_adjustments]
        claim_adj_known = all(x is not None for x in claim_amounts)
        claim_adj = sum((x for x in claim_amounts if x is not None), ZERO)
        if lines_known and claim_adj_known and _known(v(c.charge), v(c.paid)):
            resid = (v(c.charge) - v(c.paid)) - (claim_adj + line_adj_total)
            if not resid:
                resid = v(c.paid) - line_paid_total
            if resid:
                out.append(
                    Raised("EX05", f"{key}|R2", abs(resid), "R2", ("cp", key), [rid], detail=f"claim residual {resid}")
                )
        if pr_known and _known(v(c.patient_resp)) and v(c.patient_resp) != pr_total:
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
        claims_known = claims_known and _known(v(c.paid))
        claim_paid_total += v(c.paid) or ZERO
    plb = [v(p.amount) for p in r.provider_adjustments]
    if claims_known and all(x is not None for x in plb) and _known(v(r.payment_amount)):
        plb_total = sum((x for x in plb if x is not None), ZERO)
        resid = v(r.payment_amount) - (claim_paid_total - plb_total)
        if resid:
            out.append(
                Raised("EX05", f"{rid}|R3", abs(resid), "R3", ("remit", rid), [rid], detail=f"payment residual {resid}")
            )
    return out
