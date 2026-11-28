"""Reconciliation 1: remittance to claims ledger (spec 6.2). Separate from cash reconciliation by design (D-004)."""

from __future__ import annotations

from dataclasses import dataclass, field

from r2c.recon.common import ZERO, Raised, cp_key, v
from r2c.schema.entities import Claim, Remittance


@dataclass
class RemitRecon:
    live: list[Remittance]
    duplicates: list[Remittance]
    claim_links: list[dict] = field(default_factory=list)
    offset_links: list[dict] = field(default_factory=list)
    match_rule: dict[str, str] = field(default_factory=dict)  # claim-payment key -> rule
    matched_claim: dict[str, str] = field(default_factory=dict)
    raised: list[Raised] = field(default_factory=list)


def split_duplicates(remits: list[Remittance]) -> tuple[list[Remittance], list[Remittance], list[Raised]]:
    """6.2.5: a remit whose trace number and payment amount were already seen is a duplicate (document order)."""
    seen: set = set()
    live, dups, raised = [], [], []
    for r in sorted(remits, key=lambda x: x.remit_id):
        key = (v(r.trace_number), v(r.payment_amount))
        if key[0] is not None and key in seen:
            dups.append(r)
            raised.append(
                Raised(
                    "EX09",
                    r.remit_id,
                    abs(v(r.payment_amount) or ZERO),
                    "6.2.5",
                    ("remit", r.remit_id),
                    [r.remit_id],
                    detail="duplicate remittance, not counted again",
                )
            )
            continue
        seen.add(key)
        live.append(r)
    return live, dups, raised


def match_claims(remits: list[Remittance], ledger: dict[str, Claim], payer_of: dict[str, str | None]) -> RemitRecon:
    live, dups, raised = split_duplicates(remits)
    rr = RemitRecon(live, dups, raised=raised)
    claims = list(ledger.values())
    for r in live:
        payer = payer_of.get(r.remit_id)
        for c in r.claims:
            key = cp_key(r, c)
            ctrl, acct, dos, charge = v(c.patient_ctrl_no), v(c.patient_acct), v(c.dos_from), v(c.charge)
            hit, rule = None, ""
            if ctrl and ctrl in ledger:
                hit, rule = ledger[ctrl], "6.2.1"
            else:
                exact = [
                    k
                    for k in claims
                    if k.patient_acct == acct and k.dos_from == dos and k.total_billed == charge and k.payer_id == payer
                ]
                if len(exact) == 1:
                    hit, rule = exact[0], "6.2.2"
                else:
                    near = [
                        k
                        for k in claims
                        if k.patient_acct == acct
                        and k.payer_id == payer
                        and dos is not None
                        and abs((k.dos_from - dos).days) <= 3
                    ]
                    if len(near) == 1 and near[0].total_billed == charge:
                        hit, rule = near[0], "6.2.3"
                        why = "fallback match on account, payer and DOS within 3 days; confirm"
                    else:
                        why = "ambiguous: several ledger claims fit" if len(near) > 1 else "no ledger claim fits"
                    rr.raised.append(
                        Raised("EX01", key, abs(v(c.paid) or ZERO), "6.2.3", ("cp", key), [r.remit_id], detail=why)
                    )
            repaired = [
                f
                for f in ("payer_claim_ref", "patient_ctrl_no", "patient_acct")
                if getattr(c, f).derivation == "ocr_id_repair"
            ]
            if repaired:
                # Peter's rule (D-037): an identifier OCR misread and code repaired must lead to exactly one ledger
                # claim, by a unique rule, and agree with it on every repaired ledger field; otherwise BLOCK.
                why = ""
                if hit is None or rule not in ("6.2.1", "6.2.2"):
                    why = "does not match exactly one ledger claim"
                elif "patient_ctrl_no" in repaired and hit.claim_id != ctrl:
                    why = f"control number disagrees with the matched ledger claim {hit.claim_id}"
                elif "patient_acct" in repaired and hit.patient_acct != acct:
                    why = f"patient account disagrees with the matched ledger claim {hit.claim_id}"
                if why:
                    rr.raised.append(
                        Raised(
                            "EX12",
                            f"{key}|id_repair",
                            abs(v(c.paid) or ZERO),
                            "EX12-repair",
                            ("cp", key),
                            [r.remit_id],
                            detail=f"repaired {', '.join(f.replace('_', ' ') for f in repaired)} {why}",
                        )
                    )
            if hit is not None:
                # a claim whose payer claim number could not be read still matches (and is raised as EX12), but has
                # no reportable link: a link is keyed by that number
                if v(c.payer_claim_ref) is not None:
                    rr.claim_links.append(
                        {
                            "remit_id": r.remit_id,
                            "payer_claim_ref": v(c.payer_claim_ref),
                            "claim_id": hit.claim_id,
                            "rule": rule,
                        }
                    )
                rr.match_rule[key] = rule
                rr.matched_claim[key] = hit.claim_id
        for i, p in enumerate(r.provider_adjustments, start=1):
            ref = v(p.ref_claim)
            if ref in ledger:
                rr.offset_links.append({"remit_id": r.remit_id, "index": i, "claim_id": ref})
            rr.raised.append(
                Raised(
                    "EX04",
                    f"{r.remit_id}|PLB{i}",
                    abs(v(p.amount) or ZERO),
                    "EX04-PLB",
                    ("remit", r.remit_id),
                    [r.remit_id],
                    detail=f"provider-level {v(p.reason)} offset"
                    + (f" against {ref}" if ref else "")
                    + "; not an underpayment of this remit",
                )
            )

    # 6.2.4 reversals: pair with the original by payer claim ref; need a corrected payment in the bundle
    paid_claims = {
        rr.matched_claim[cp_key(r, c)]
        for r in live
        for c in r.claims
        if v(c.status) == "paid" and cp_key(r, c) in rr.matched_claim
    }
    for r in live:
        for c in r.claims:
            if v(c.status) != "reversal":
                continue
            key = cp_key(r, c)
            cid = rr.matched_claim.get(key)
            original = cid is not None and ledger[cid].prior_payer_claim_ref == v(c.payer_claim_ref)
            if not original:
                why = "reversal does not pair with an original payment"
            elif cid not in paid_claims:
                why = "reversal without a corrected payment in the bundle"
            else:
                continue
            reversed_amt = abs(v(c.paid) or ZERO)
            rr.raised.append(Raised("EX04", key, reversed_amt, "6.2.4", ("cp", key), [r.remit_id], detail=why))
    return rr
