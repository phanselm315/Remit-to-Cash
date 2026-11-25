"""Paper extraction (spec step 3) with a fake model call: no network. Covers cite resolution to text-layer offsets,
cite failure -> EX12 BLOCK, missing -> null and EX12 REVIEW, the spend cap, and API/stop failures."""

from __future__ import annotations

import copy
import json
from decimal import Decimal

import pytest
from helpers import GOLDEN

from evalkit.provenance import check_cite
from r2c import pipeline
from r2c.extract.paper import ExtractionError, PaperExtractor
from r2c.extract.spend import SpendCapExceeded, SpendLedger, call_cost
from r2c.ingest.pdf_text import number_lines, page_texts

CASE = GOLDEN / "dev" / "dev-016" / "inputs"
PDF = CASE / "remits" / "dev-016-r1.pdf"
SYN = {"CHK": ["CHECK"], "paid": ["PAID"]}


def c(value, line, quote):
    return {"value": value, "line": line, "quote": quote}


def n(value=None):
    return {"value": None, "line": None, "quote": None}


def adj(amount, line, group="CO", carc="45"):
    return {"group": group, "carc": carc, "amount": c(amount, line, amount)}


# A response in the shape the model returns for dev-016 (line ids are the text layer's, 1-based).
GOOD = {
    "payer_name": c("Pinecrest Auto Casualty Mutual (fictional)", 1, "Pinecrest Auto Casualty Mutual (fictional)"),
    "payee_npi": c("1653554951", 5, "Payee NPI: 1653554951"),
    "payment_method": c("CHK", 8, "Payment method: CHECK"),
    "payment_amount": c("226.31", 15, "Total payment: $226.31"),
    "trace_number": c("107465", 6, "Check number: 107465"),
    "payment_date": c("2026-10-13", 7, "Check date: 10/13/2026"),
    "claims": [
        {
            "payer_claim_ref": c("PCR00100712", 9, "Payer claim no: PCR00100712"),
            "patient_ctrl_no": c("CLM-100035", 9, "Patient control no: CLM-100035"),
            "patient_acct": c("PATIENT-0035", 9, "Patient account: PATIENT-0035"),
            "status": c("paid", 10, "Status: PAID"),
            "dos_from": c("2026-09-28", 10, "Service date: 09/28/2026"),
            "charge": c("291.00", 14, "Billed 291.00"),
            "paid": c("226.31", 14, "Paid 226.31"),
            "patient_resp": c("0.00", 14, "Patient resp 0.00"),
            "claim_adjustments": [],
            "lines": [
                {
                    "cpt": c("97161", 12, "97161"),
                    "modifiers": c("GP", 12, "GP"),
                    "units": c("1", 12, "1"),
                    "charge": c("135.00", 12, "135.00"),
                    "allowed": c("104.99", 12, "104.99"),
                    "paid": c("104.99", 12, "104.99"),
                    "adjustments": [adj("30.01", 12)],
                },
                {
                    "cpt": c("97530", 13, "97530"),
                    "modifiers": c("GP", 13, "GP"),
                    "units": c("3", 13, "3"),
                    "charge": c("156.00", 13, "156.00"),
                    "allowed": c("121.32", 13, "121.32"),
                    "paid": c("121.32", 13, "121.32"),
                    "adjustments": [adj("34.68", 13)],
                },
            ],
        }
    ],
    "provider_adjustments": [],
}

USAGE = {"input_tokens": 3000, "output_tokens": 4000, "stop_reason": "end_turn", "request_id": "req_test"}


class FakeCall:
    def __init__(self, data, usage=None):
        self.data, self.usage, self.calls = data, usage or USAGE, 0

    def __call__(self, system, user, schema):
        self.calls += 1
        assert "L15: Total payment: $226.31" in user  # the model sees the numbered text layer
        assert schema["type"] == "object"
        return copy.deepcopy(self.data), dict(self.usage)


def make(tmp_path, data, usage=None, cap=20.0):
    ledger = SpendLedger(tmp_path / "ledger.jsonl", cap)
    fake = FakeCall(data, usage)
    return PaperExtractor(fake, "claude-haiku-5-5", ledger, 32000, "medium"), fake, ledger


def test_text_layer_line_offsets_index_the_page_text():
    pages = page_texts(PDF)
    for ln in number_lines(pages):
        assert pages[ln.page - 1][ln.start : ln.start + len(ln.text)] == ln.text


def test_good_response_is_doc_sourced_with_verified_spans(tmp_path):
    ex, fake, ledger = make(tmp_path, GOOD)
    remit, raised, usage = ex(PDF)
    assert raised == []
    assert remit.format == "pdf" and remit.payment_amount.v == Decimal("226.31")
    assert remit.payment_method.v == "CHK" and remit.payment_date.v.isoformat() == "2026-10-13"
    pages = page_texts(PDF)
    cites = pipeline.provenance_of(remit)
    assert cites, "pdf values must carry cites"
    flat = pipeline.to_output_remit(remit)
    assert flat["claims"][0]["lines"][1]["units"] == 3
    # every cite the pipeline emits passes the grader's provenance check
    assert check_cite(pages, *cites["dev-016-r1::remit.trace_number"].values(), "107465", SYN)[0]
    assert check_cite(pages, *cites["dev-016-r1|PCR00100712|2::line.paid"].values(), "121.32", SYN)[0]
    for s in (remit.trace_number, remit.claims[0].lines[0].paid):
        assert s.conf == "doc" and s.method == "llm_extract" and s.src.span is not None and s.review is None
    # cost is recorded per call, in the usage row and the ledger
    assert usage[0]["cost_usd"] == pytest.approx(call_cost("claude-haiku-5-5", 3000, 4000))
    assert usage[0]["model"] == "claude-haiku-5-5"
    row = json.loads((tmp_path / "ledger.jsonl").read_text().splitlines()[0])
    assert row["doc_id"] == "dev-016-r1" and len(row["prompt_sha256"]) == 64 and row["effort"] == "medium"
    assert ledger.total() == pytest.approx(usage[0]["cost_usd"]) and fake.calls == 1


def test_failed_cite_is_ex12_block_and_never_doc_verified(tmp_path):
    bad = copy.deepcopy(GOOD)
    bad["claims"][0]["lines"][0]["paid"] = c("140.99", 12, "104.99")  # value not in its cited span
    bad["payee_npi"] = c("1653554951", 99, "Payee NPI: 1653554951")  # line does not exist
    ex, _, _ = make(tmp_path, bad)
    remit, raised, _ = ex(PDF)
    by_entity = {r.entity: r for r in raised}
    assert set(by_entity) == {"dev-016-r1|PCR00100712|1|paid", "dev-016-r1|payee_npi"}
    assert all(r.type == "EX12" and r.rule == "EX12-cite" for r in raised)
    assert by_entity["dev-016-r1|PCR00100712|1|paid"].dollars == Decimal("135.00")  # line charge at risk
    s = remit.claims[0].lines[0].paid
    assert s.src.span is None and s.review is not None and s.review.status == "pending"
    assert "dev-016-r1|PCR00100712|1::line.paid" not in pipeline.provenance_of(remit)
    from r2c.exceptions.rules import ex_disposition

    assert {ex_disposition(r) for r in raised} == {"BLOCK"}


def test_missing_value_stays_null_and_raises_ex12_review_in_the_pipeline(tmp_path):
    data = copy.deepcopy(GOOD)
    data["trace_number"] = n()
    ex, _, _ = make(tmp_path, data)
    out = pipeline.run_bundle(CASE, extract_paper=ex).model_dump(mode="json")
    assert out["extraction"][0]["trace_number"] is None
    ex12 = [e for e in out["exceptions"] if e["type"] == "EX12"]
    assert [(e["entity"], e["disposition"], e["rule_id"]) for e in ex12] == [
        ("dev-016-r1|trace_number", "REVIEW", "EX12-missing")
    ]
    assert out["usage"] and out["usage"][0]["model"] == "claude-haiku-5-5"


def test_bad_format_value_is_not_kept(tmp_path):
    data = copy.deepcopy(GOOD)
    data["payment_date"] = c("13 Oct 2026", 7, "Check date: 10/13/2026")
    ex, _, _ = make(tmp_path, data)
    remit, raised, _ = ex(PDF)
    assert remit.payment_date.v is None and [r.entity for r in raised] == ["dev-016-r1|payment_date"]


def test_spend_cap_refuses_the_call_before_it_is_made(tmp_path):
    ex, fake, ledger = make(tmp_path, GOOD, cap=0.01)
    ledger.record({"cost_usd": 0.005})
    with pytest.raises(SpendCapExceeded):
        ex(PDF)
    assert fake.calls == 0


def test_truncated_or_refused_response_raises_and_spend_is_still_recorded(tmp_path):
    for stop in ("max_tokens", "refusal"):
        ex, _, ledger = make(tmp_path / stop, GOOD, {**USAGE, "stop_reason": stop})
        with pytest.raises(ExtractionError):
            ex(PDF)
        assert ledger.total() > 0


def test_api_error_is_raised_not_swallowed():
    import anthropic

    from r2c.extract.paper import AnthropicCaller

    class Boom:
        class messages:  # noqa: N801
            @staticmethod
            def stream(**kw):
                raise anthropic.APIConnectionError(request=None)  # type: ignore[arg-type]

    with pytest.raises(ExtractionError):
        AnthropicCaller("claude-haiku-5-5", "medium", 1000, client=Boom())("s", "u", {})


def test_without_a_key_paper_extraction_is_not_configured():
    with pytest.raises(pipeline.PaperExtractionUnavailable):
        pipeline.run_bundle(CASE)


def test_prompt_and_schema_are_hashed_into_run_manifests():
    from r2c.config import prompt_hashes

    h = prompt_hashes()
    assert {"paper_extract_v1.md", "paper_extract_schema_v1.json"} <= set(h)
    json.loads((pipeline.Path(__file__).parents[1] / "src/r2c/prompts/paper_extract_schema_v1.json").read_text())
