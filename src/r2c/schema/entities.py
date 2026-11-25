"""Domain entities with provenance on every material value (spec section 5)."""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from typing import Annotated, Generic, Literal, TypeVar

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

T = TypeVar("T")
Money = Annotated[Decimal, Field(max_digits=14, decimal_places=2)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=False)


class Source(_Strict):
    doc_id: str
    page: int | None = None
    span: tuple[int, int] | None = None
    segment: str | None = None


class Review(_Strict):
    status: Literal["none", "pending", "accepted", "overridden"] = "none"
    by: str | None = None
    at: dt.datetime | None = None
    reason: str | None = None


class Sourced(_Strict, Generic[T]):
    v: T | None
    src: Source
    conf: Literal["doc", "derived", "assumed", "missing"]
    method: Literal["x12_parse", "llm_extract", "computed", "config"]
    derivation: str | None = None
    review: Review | None = None

    @model_validator(mode="after")
    def _rules(self):
        if self.conf == "missing" and self.v is not None:
            raise ValueError("conf=missing requires v=None (never filled)")
        if self.conf != "missing" and self.v is None:
            raise ValueError("v=None requires conf=missing")
        if self.conf == "derived" and not self.derivation:
            raise ValueError("conf=derived must name its rule in derivation")
        if self.conf == "assumed" and self.method != "config":
            raise ValueError("conf=assumed is allowed only for config values")
        return self


class Adjustment(_Strict):
    group: Literal["CO", "PR", "OA", "PI"]
    carc: str
    amount: Sourced[Money]


class ServiceLine(_Strict):
    line_id: str
    seq: int
    cpt: str
    modifiers: list[str]
    units: int
    billed: Money

    @field_validator("cpt")
    @classmethod
    def _pt_code(cls, v: str) -> str:
        if not (v.startswith("97") and len(v) == 5 and v.isdigit()):
            raise ValueError("cpt must be in the 97xxx PT set")
        return v


class Claim(_Strict):
    claim_id: str
    patient_acct: str = Field(pattern=r"^PATIENT-\d{4}$")
    clinic_id: str
    payer_id: str
    dos_from: dt.date
    dos_to: dt.date
    total_billed: Money
    prior_paid: Money = Decimal("0.00")
    prior_payer_claim_ref: str | None = None
    lines: list[ServiceLine]


class LinePayment(_Strict):
    seq: int
    cpt: Sourced[str]
    modifiers: Sourced[list[str]]
    units: Sourced[int]
    charge: Sourced[Money]
    allowed: Sourced[Money]
    paid: Sourced[Money]
    adjustments: list[Adjustment]


class ClaimPayment(_Strict):
    payer_claim_ref: Sourced[str]
    patient_ctrl_no: Sourced[str]
    patient_acct: Sourced[str]
    status: Sourced[Literal["paid", "denied", "reversal"]]
    charge: Sourced[Money]
    paid: Sourced[Money]
    patient_resp: Sourced[Money]
    dos_from: Sourced[dt.date]
    claim_adjustments: list[Adjustment] = []
    lines: list[LinePayment]
    matched_claim_id: str | None = None


class ProviderAdjustment(_Strict):
    reason: Sourced[str]
    ref_claim: Sourced[str]
    amount: Sourced[Money]


class Remittance(_Strict):
    remit_id: str
    source_doc: str
    format: Literal["835", "pdf"]
    payer_name: Sourced[str]
    payer_id: str | None = None
    payee_npi: Sourced[str]
    payment_method: Sourced[Literal["EFT", "CHK"]]
    payment_amount: Sourced[Money]
    trace_number: Sourced[str]
    payment_date: Sourced[dt.date]
    claims: list[ClaimPayment]
    provider_adjustments: list[ProviderAdjustment] = []


class Deposit(_Strict):
    deposit_id: str
    bank_account_id: str
    date: dt.date
    amount: Money
    description: str
    trace_ref: str | None = None
    payer_hint: str | None = None  # parsed from description only


ExceptionCode = Literal["EX01", "EX03", "EX04", "EX05", "EX06", "EX07", "EX08", "EX09", "EX10", "EX11", "EX12"]
Disposition = Literal["AUTO_CLEAR", "REVIEW", "BLOCK"]


class ExceptionItem(_Strict):
    ex_id: str
    type: ExceptionCode
    entity: str
    dollars_at_risk: Money
    age_days: int
    disposition: Literal["REVIEW", "BLOCK"]
    evidence: list[str] = []
    rule_id: str
