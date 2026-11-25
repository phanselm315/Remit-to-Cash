"""World objects: what actually happened, before any document is rendered.

The world records the payer's remittance *as issued* (including payer-side defects a scenario injects),
the practice-management claims ledger, and the cash that actually moved (fundings). Expected outputs are
derived from these objects by data_gen/expected, never from rendered documents and never from src/r2c.
"""

from __future__ import annotations

import datetime as dt
from dataclasses import dataclass, field
from decimal import Decimal


@dataclass
class Adj:
    group: str  # CO, PR, OA, PI
    carc: str
    amount: Decimal


@dataclass
class LedgerLine:
    seq: int
    cpt: str
    modifiers: list[str]
    units: int
    billed: Decimal


@dataclass
class LedgerClaim:
    claim_id: str
    patient_acct: str
    clinic_id: str
    payer_id: str
    dos_from: dt.date
    dos_to: dt.date
    lines: list[LedgerLine]
    prior_paid: Decimal = Decimal("0.00")  # cash previously posted against this claim
    prior_payer_claim_ref: str | None = None

    @property
    def total_billed(self) -> Decimal:
        return sum((ln.billed for ln in self.lines), Decimal("0.00"))


@dataclass
class LinePay:
    seq: int
    cpt: str
    modifiers: list[str]
    units: int
    charge: Decimal
    allowed: Decimal | None  # None only when a scenario makes it missing on the document
    paid: Decimal
    adjs: list[Adj]
    dos: dt.date


@dataclass
class ClaimPay:
    patient_ctrl_no: str | None  # as printed by the payer (may be wrong or missing)
    payer_claim_ref: str
    patient_acct: str
    status: str  # paid | denied | reversal
    charge: Decimal  # as printed
    paid: Decimal  # as printed
    patient_resp: Decimal  # as printed
    dos_from: dt.date  # as printed
    lines: list[LinePay]
    claim_adjs: list[Adj] = field(default_factory=list)
    true_claim_id: str | None = None  # truth: which ledger claim this payment is really for


@dataclass
class ProviderAdj:
    reason: str  # WO (overpayment offset) | FB | OTHER
    ref: str | None  # claim id the offset relates to, as printed
    amount: Decimal  # positive reduces cash (X12 PLB convention)
    true_claim_id: str | None = None


@dataclass
class Remit:
    doc_id: str
    fmt: str  # "835" | "pdf"
    payer_id: str
    payer_name: str
    clinic_id: str
    payee_npi: str
    payee_name: str
    method: str  # EFT | CHK
    payment_amount: Decimal  # as printed
    trace_number: str | None  # EFT trace or check number, as printed (None = missing on document)
    payment_date: dt.date
    claims: list[ClaimPay]
    plbs: list[ProviderAdj] = field(default_factory=list)
    render: dict = field(default_factory=dict)  # degraded, multi_page, label variants
    true_trace: str | None = None


@dataclass
class Deposit:
    deposit_id: str
    bank_account_id: str
    date: dt.date
    amount: Decimal
    description: str
    trace_ref: str | None
    payer_hint: str | None  # payer_id the description names, or None (truth of what the description says)


@dataclass
class Funding:
    """Cash that actually moved: part of a payment landing in a deposit."""

    doc_id: str
    deposit_id: str
    amount: Decimal


@dataclass
class Case:
    case_id: str
    split: str
    path: str  # 835 | pdf
    scenario: str
    tags: list[str]
    rationale: str
    as_of: dt.date
    ledger: list[LedgerClaim]
    remits: list[Remit]
    deposits: list[Deposit]
    fundings: list[Funding]
    # Declared, intended departures from "everything balances and ties out". Truth invariants allow only these.
    intended: dict = field(default_factory=dict)
    expected_gate_behavior: list[str] = field(default_factory=list)
