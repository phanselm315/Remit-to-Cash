"""The remittance-to-cash pipeline: one bundle (an inputs/ folder) in, one RunOutput out.

Steps (spec section 4): inventory -> parse 835 / extract paper remits -> remit recon -> cash recon ->
rules and dispositions. Narratives (step 7) and reports (step 8) are separate steps.
"""

from __future__ import annotations

import datetime as dt
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from r2c.exceptions.rules import age_days, denial_rules, dispose, ex_disposition, missing_field_rules
from r2c.ingest.inventory import take_inventory
from r2c.ingest.tables import load_deposits, load_ledger, payer_id_for_name
from r2c.ingest.x835 import parse_835
from r2c.recon.cash import reconcile_cash
from r2c.recon.common import Raised, v
from r2c.recon.invariants import check_remit
from r2c.recon.remit import match_claims
from r2c.schema import RunOutput
from r2c.schema.entities import Remittance

# A paper extractor returns the remittance, any cite failures (as Raised EX12), and usage rows.
PaperExtractor = Callable[[Path], tuple[Remittance, list[Raised], list[dict]]]


class PaperExtractionUnavailable(NotImplementedError):
    pass


def _no_extractor(path: Path):
    raise PaperExtractionUnavailable(f"paper remit {path.name}: extraction not configured (Phase 3)")


def _m(x) -> str | None:
    return None if x is None else f"{Decimal(x):.2f}"


def to_output_remit(r: Remittance) -> dict:
    def adjs(a_list):
        # an adjustment whose amount could not be read is left out of the output (it is raised as EX12 instead)
        return [
            {"group": a.group, "carc": a.carc, "amount": _m(v(a.amount))} for a in a_list if v(a.amount) is not None
        ]

    return {
        "doc_id": r.remit_id,
        "format": r.format,
        "payer_name": v(r.payer_name),
        "payee_npi": v(r.payee_npi),
        "payment_method": v(r.payment_method),
        "payment_amount": _m(v(r.payment_amount)),
        "trace_number": v(r.trace_number),
        "payment_date": v(r.payment_date).isoformat() if v(r.payment_date) else None,
        "claims": [
            {
                "payer_claim_ref": v(c.payer_claim_ref),
                "patient_ctrl_no": v(c.patient_ctrl_no),
                "patient_acct": v(c.patient_acct),
                "status": v(c.status),
                "charge": _m(v(c.charge)),
                "paid": _m(v(c.paid)),
                "patient_resp": _m(v(c.patient_resp)),
                "dos_from": v(c.dos_from).isoformat() if v(c.dos_from) else None,
                "claim_adjustments": adjs(c.claim_adjustments),
                "lines": [
                    {
                        "seq": ln.seq,
                        "cpt": v(ln.cpt),
                        "modifiers": v(ln.modifiers),
                        "units": v(ln.units),
                        "charge": _m(v(ln.charge)),
                        "allowed": _m(v(ln.allowed)),
                        "paid": _m(v(ln.paid)),
                        "adjustments": adjs(ln.adjustments),
                    }
                    for ln in c.lines
                ],
            }
            for c in r.claims
        ],
        "provider_adjustments": [
            {"reason": v(p.reason), "ref": v(p.ref_claim), "amount": _m(v(p.amount))} for p in r.provider_adjustments
        ],
    }


def provenance_of(r: Remittance) -> dict[str, dict]:
    """Cites for model-extracted values, keyed as the grader keys them (record::field)."""
    if r.format != "pdf":
        return {}
    out: dict[str, dict] = {}

    def put(key: str, field: str, s) -> None:
        if s is not None and s.v is not None and s.src.page and s.src.span:
            out[f"{key}::{field}"] = {"page": s.src.page, "span": list(s.src.span)}

    rid = r.remit_id
    for f in ("payer_name", "payee_npi", "payment_method", "payment_amount", "trace_number", "payment_date"):
        put(rid, f"remit.{f}", getattr(r, f))
    for c in r.claims:
        ck = f"{rid}|{v(c.payer_claim_ref)}"
        for f in ("patient_ctrl_no", "patient_acct", "status", "charge", "paid", "patient_resp", "dos_from"):
            put(ck, f"claim.{f}", getattr(c, f))
        for ln in c.lines:
            for f in ("cpt", "units", "charge", "allowed", "paid"):
                put(f"{ck}|{ln.seq}", f"line.{f}", getattr(ln, f))
    for i, p in enumerate(r.provider_adjustments, start=1):
        for f, s in (("reason", p.reason), ("ref", p.ref_claim), ("amount", p.amount)):
            put(f"{rid}|PLB{i}", f"plb.{f}", s)
    return out


def run_bundle(inputs_dir: Path, extract_paper: PaperExtractor | None = None) -> RunOutput:
    t0 = time.perf_counter()
    inv = take_inventory(inputs_dir)
    as_of = dt.date.fromisoformat(inv.as_of)
    ledger = load_ledger(inputs_dir)
    deposits = load_deposits(inputs_dir)
    if extract_paper is None and any(p.suffix == ".pdf" for p in inv.remits):
        from r2c.extract.paper import default_extractor

        extract_paper = default_extractor()  # None when ANTHROPIC_API_KEY is not set
    extract_paper = extract_paper or _no_extractor

    remits: list[Remittance] = []
    raised: list[Raised] = []
    usage: list[dict] = []
    for p in inv.remits:
        if p.suffix == ".835":
            remits.append(parse_835(p))
        else:
            r, cite_fail, u = extract_paper(p)
            remits.append(r)
            raised += cite_fail
            usage += u
    payer_of = {r.remit_id: payer_id_for_name(v(r.payer_name)) for r in remits}

    rr = match_claims(remits, ledger, payer_of)
    raised += rr.raised
    for r in rr.live:
        raised += check_remit(r)
    raised += denial_rules(rr.live, payer_of)
    raised += missing_field_rules(rr.live)
    cr = reconcile_cash(rr.live, deposits, as_of, payer_of)
    raised += cr.raised

    cps, deps = dispose(rr.live, rr.duplicates, deposits, raised, rr.match_rule, cr.links)
    pay_dates = {r.remit_id: v(r.payment_date) for r in remits}
    dep_dates = {d.deposit_id: d.date for d in deposits}
    raised.sort(key=lambda x: (x.type, x.entity))
    exceptions = [
        {
            "type": x.type,
            "entity": x.entity,
            "dollars_at_risk": f"{x.dollars:.2f}",
            "disposition": ex_disposition(x),
            "rule_id": x.rule,
            "detail": x.detail,
            "age_days": age_days(x, as_of, pay_dates, dep_dates, cr.links),
        }
        for x in raised
    ]

    return RunOutput.model_validate(
        {
            "bundle_id": inv.bundle_id,
            "as_of": inv.as_of,
            "extraction": [to_output_remit(r) for r in sorted(remits, key=lambda x: x.remit_id)],
            "provenance": {r.remit_id: provenance_of(r) for r in remits if r.format == "pdf"},
            "claim_links": rr.claim_links,
            "offset_links": rr.offset_links,
            "deposit_links": cr.links,
            "in_transit": sorted(cr.in_transit),
            "exceptions": exceptions,
            "dispositions": {"claim_payments": cps, "deposits": deps},
            "usage": usage,
            "latency_s": time.perf_counter() - t0,
        }
    )
