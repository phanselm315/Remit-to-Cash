"""Deterministic 835 parser (spec section 4, step 2). Every value carries its segment as provenance.

Covers the subset of 835 used here: BPR, TRN, DTM*405, N1*PR/PE, CLP, CAS (claim and line level), NM1*QC,
DTM*232/472, SVC, AMT*B6, REF*6R, PLB. Not an X12 compliance validator.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Literal, cast

from r2c.schema.entities import (
    Adjustment,
    ClaimPayment,
    LinePayment,
    ProviderAdjustment,
    Remittance,
    Source,
    Sourced,
)

STATUS = {
    "1": "paid",
    "2": "paid",
    "3": "paid",
    "19": "paid",
    "20": "paid",
    "21": "paid",
    "4": "denied",
    "22": "reversal",
}


GroupCode = Literal["CO", "PR", "OA", "PI"]
GROUPS = ("CO", "PR", "OA", "PI")


class ParseError(Exception):
    pass


def _d(s: str) -> dt.date:
    return dt.date(int(s[:4]), int(s[4:6]), int(s[6:8]))


def _m(s: str) -> Decimal:
    try:
        return Decimal(s).quantize(Decimal("0.01"))
    except InvalidOperation as e:
        raise ParseError(f"bad amount {s!r}") from e


def parse_835(path: Path) -> Remittance:
    doc = path.stem
    raw = path.read_text(encoding="utf-8")
    segs = [s.strip() for s in raw.replace("\r", "").replace("\n", "").split("~") if s.strip()]

    def S(v, i: int, seg: str):  # noqa: N802
        src = Source(doc_id=doc, segment=f"{i}:{seg}")
        if v is None or v == "":
            return Sourced(v=None, src=src, conf="missing", method="x12_parse")
        return Sourced(v=v, src=src, conf="doc", method="x12_parse")

    head: dict = {}
    claims: list[dict] = []
    plbs: list[ProviderAdjustment] = []
    cur_claim: dict | None = None
    cur_line: dict | None = None

    for i, seg in enumerate(segs):
        el = seg.split("*")
        tag = el[0]
        if tag == "BPR":
            head["payment_amount"] = S(_m(el[2]), i, "BPR02")
            method = {"ACH": "EFT", "CHK": "CHK"}.get(el[4])
            head["payment_method"] = S(method, i, "BPR04")
            if len(el) > 16 and el[16]:
                head.setdefault("payment_date", S(_d(el[16]), i, "BPR16"))
        elif tag == "TRN":
            head["trace_number"] = S(el[2] if len(el) > 2 else None, i, "TRN02")
        elif tag == "DTM" and el[1] == "405":
            head["payment_date"] = S(_d(el[2]), i, "DTM405")
        elif tag == "N1" and el[1] == "PR":
            head["payer_name"] = S(el[2], i, "N1PR02")
        elif tag == "N1" and el[1] == "PE":
            head["payee_npi"] = S(el[4] if len(el) > 4 else None, i, "N1PE04")
        elif tag == "CLP":
            cur_line = None
            cur_claim = {
                "patient_ctrl_no": S(el[1], i, "CLP01"),
                "status": S(STATUS.get(el[2]), i, "CLP02"),
                "charge": S(_m(el[3]), i, "CLP03"),
                "paid": S(_m(el[4]), i, "CLP04"),
                "patient_resp": S(_m(el[5]) if el[5] else Decimal("0.00"), i, "CLP05"),
                "payer_claim_ref": S(el[7], i, "CLP07"),
                "claim_adjustments": [],
                "lines": [],
                "patient_acct": None,
                "dos_from": None,
            }
            claims.append(cur_claim)
        elif tag == "NM1" and el[1] == "QC" and cur_claim is not None:
            # ID follows its qualifier (NM108 = MI). Read it by qualifier, not fixed position, so an extra
            # empty element before the qualifier (seen in these generated files) does not shift the value.
            acct = el[el.index("MI") + 1] if "MI" in el[2:] and el.index("MI") + 1 < len(el) else None
            cur_claim["patient_acct"] = S(acct, i, "NM1QC09")
        elif tag == "DTM" and el[1] == "232" and cur_claim is not None:
            cur_claim["dos_from"] = S(_d(el[2]), i, "DTM232")
        elif tag == "SVC" and cur_claim is not None:
            proc = el[1].split(":")
            cur_line = {
                "cpt": S(proc[1], i, "SVC01-2"),
                "modifiers": S(proc[2:], i, "SVC01-3"),
                "charge": S(_m(el[2]), i, "SVC02"),
                "paid": S(_m(el[3]), i, "SVC03"),
                "units": S(int(el[5]) if len(el) > 5 and el[5] else 1, i, "SVC05"),
                "allowed": None,
                "seq": None,
                "adjustments": [],
            }
            cur_claim["lines"].append(cur_line)
        elif tag == "CAS":
            target = (
                cur_line["adjustments"]
                if cur_line is not None
                else (cur_claim["claim_adjustments"] if cur_claim is not None else None)
            )
            if target is None:
                raise ParseError(f"CAS outside a claim at segment {i}")
            for k in range(2, len(el), 3):
                if el[k] == "":
                    continue
                if el[1] not in GROUPS:
                    raise ParseError(f"CAS group {el[1]!r} not one of {GROUPS} at segment {i}")
                target.append(
                    Adjustment(group=cast(GroupCode, el[1]), carc=el[k], amount=S(_m(el[k + 1]), i, f"CAS{k:02d}"))
                )
        elif tag == "AMT" and el[1] == "B6" and cur_line is not None:
            cur_line["allowed"] = S(_m(el[2]), i, "AMTB6")
        elif tag == "REF" and el[1] == "6R" and cur_line is not None:
            cur_line["seq"] = int(el[2])
        elif tag == "PLB":
            cur_claim, cur_line = None, None
            for k in range(3, len(el) - 1, 2):
                reason, _, ref = el[k].partition(":")
                plbs.append(
                    ProviderAdjustment(
                        reason=S(reason, i, f"PLB{k:02d}"),
                        ref_claim=S(ref or None, i, f"PLB{k:02d}"),
                        amount=S(_m(el[k + 1]), i, f"PLB{k + 1:02d}"),
                    )
                )

    for key in ("payment_amount", "payment_method", "trace_number", "payment_date", "payer_name", "payee_npi"):
        if key not in head:
            head[key] = S(None, 0, "missing")
    cps = []
    for c in claims:
        lines = []
        for n, ln in enumerate(c["lines"], start=1):
            seq = ln["seq"] or n
            allowed = ln["allowed"] or Sourced(
                v=None, src=Source(doc_id=doc, segment="AMTB6"), conf="missing", method="x12_parse"
            )
            lines.append(
                LinePayment(
                    seq=seq,
                    cpt=ln["cpt"],
                    modifiers=ln["modifiers"],
                    units=ln["units"],
                    charge=ln["charge"],
                    allowed=allowed,
                    paid=ln["paid"],
                    adjustments=ln["adjustments"],
                )
            )
        miss: Sourced[Any] = Sourced(v=None, src=Source(doc_id=doc), conf="missing", method="x12_parse")
        cps.append(
            ClaimPayment(
                payer_claim_ref=c["payer_claim_ref"],
                patient_ctrl_no=c["patient_ctrl_no"],
                patient_acct=c["patient_acct"] or miss,
                status=c["status"],
                charge=c["charge"],
                paid=c["paid"],
                patient_resp=c["patient_resp"],
                dos_from=c["dos_from"] or miss,
                claim_adjustments=c["claim_adjustments"],
                lines=lines,
            )
        )
    return Remittance(
        remit_id=doc,
        source_doc=path.name,
        format="835",
        payer_name=head["payer_name"],
        payee_npi=head["payee_npi"],
        payment_method=head["payment_method"],
        payment_amount=head["payment_amount"],
        trace_number=head["trace_number"],
        payment_date=head["payment_date"],
        claims=cps,
        provider_adjustments=plbs,
    )
