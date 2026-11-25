"""The contract between a pipeline run and the eval harness: one RunOutput per bundle.

Values are plain (strings for money and dates, exactly as in the expected outputs) so grading is a direct
comparison; provenance for model-extracted values is carried alongside, keyed by field path.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

MoneyStr = str  # "-1234.56" two decimal places
_MONEY = r"^-?\d+\.\d{2}$"
_DATE = r"^\d{4}-\d{2}-\d{2}$"


class _M(BaseModel):
    model_config = ConfigDict(extra="forbid")


class OutAdj(_M):
    group: Literal["CO", "PR", "OA", "PI"]
    carc: str
    amount: str = Field(pattern=_MONEY)


class OutLine(_M):
    seq: int
    cpt: str | None
    modifiers: list[str] | None
    units: int | None
    charge: str | None = Field(pattern=_MONEY)
    allowed: str | None = Field(pattern=_MONEY)
    paid: str | None = Field(pattern=_MONEY)
    adjustments: list[OutAdj]


class OutClaim(_M):
    payer_claim_ref: str | None
    patient_ctrl_no: str | None
    patient_acct: str | None
    status: Literal["paid", "denied", "reversal"] | None
    charge: str | None = Field(pattern=_MONEY)
    paid: str | None = Field(pattern=_MONEY)
    patient_resp: str | None = Field(pattern=_MONEY)
    dos_from: str | None = Field(pattern=_DATE)
    claim_adjustments: list[OutAdj] = []
    lines: list[OutLine]


class OutPLB(_M):
    reason: str | None
    ref: str | None
    amount: str | None = Field(pattern=_MONEY)


class OutRemit(_M):
    doc_id: str
    format: Literal["835", "pdf"]
    payer_name: str | None
    payee_npi: str | None
    payment_method: Literal["EFT", "CHK"] | None
    payment_amount: str | None = Field(pattern=_MONEY)
    trace_number: str | None
    payment_date: str | None = Field(pattern=_DATE)
    claims: list[OutClaim]
    provider_adjustments: list[OutPLB] = []


class Cite(_M):
    page: int = Field(ge=1)
    span: tuple[int, int]


class OutException(_M):
    type: str = Field(pattern=r"^EX\d{2}$")
    entity: str
    dollars_at_risk: str = Field(pattern=_MONEY)
    disposition: Literal["REVIEW", "BLOCK"]
    rule_id: str
    age_days: int | None = None
    detail: str | None = None


class ClaimLink(_M):
    remit_id: str
    payer_claim_ref: str
    claim_id: str
    rule: str


class OffsetLink(_M):
    remit_id: str
    index: int
    claim_id: str


class DepositLink(_M):
    remit_id: str
    deposit_id: str
    rule: str


class Dispositions(_M):
    claim_payments: dict[str, Literal["AUTO_CLEAR", "REVIEW", "BLOCK"]]
    deposits: dict[str, Literal["AUTO_CLEAR", "REVIEW", "BLOCK"]]


class Usage(_M):
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0


class RunOutput(_M):
    bundle_id: str
    as_of: str = Field(pattern=_DATE)
    extraction: list[OutRemit]
    # provenance[doc_id][field_path] -> cite, for model-extracted values (field paths as in the grader)
    provenance: dict[str, dict[str, Cite]] = {}
    claim_links: list[ClaimLink]
    offset_links: list[OffsetLink] = []
    deposit_links: list[DepositLink]
    in_transit: list[str] = []
    exceptions: list[OutException]
    dispositions: Dispositions
    usage: list[Usage] = []
    latency_s: float | None = None
