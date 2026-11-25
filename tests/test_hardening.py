"""Phase 6 hardening: failure modes behave as specified (spec sections 4 and 11). No network: fake model calls only.

- Missing, unknown or unparseable input stops the run (exit 2); a malformed or text-less PDF never reaches the model.
- An API failure on extraction is a recorded case error (G1 FAIL), never a pass, and no fallback model is used.
- The spend cap refuses calls mid-run; refused cases are errors, not passes.
- A check that could not run is SKIPPED, never PASS.
- A model value that is not on the page is BLOCKed, never auto-cleared.
- Raw model responses are saved per run; request ids are captured on streamed calls.
"""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import pytest
from helpers import GOLDEN, dev_cases, oracle_output, write_predictions
from test_paper_extract import GOOD

from r2c import cli, pipeline
from r2c.evaluation import evaluate
from r2c.extract import paper
from r2c.extract.paper import AnthropicCaller, ExtractionError, PaperExtractor
from r2c.extract.raw import raw_dir
from r2c.extract.spend import SpendLedger
from r2c.ingest.inventory import InventoryError

CASES = {c["case_id"]: c for c in dev_cases()}
CASE_835 = next(cid for cid, c in CASES.items() if c["path"] == "835")
CASE_PDF = "dev-016"


def bundle(tmp_path: Path, cid: str) -> Path:
    dst = tmp_path / cid / "inputs"
    shutil.copytree(GOLDEN / "dev" / cid / "inputs", dst)
    return dst


def gate(sc: dict, gid: str) -> dict:
    return next(g for g in sc["gates"] if g["gate_id"].startswith(gid))


# ---------------------------------------------------------------- missing, unknown, malformed input


@pytest.mark.parametrize("missing", ["bank_deposits.csv", "ledger_claims.csv", "bundle.json"])
def test_missing_required_input_stops_the_run_with_exit_2(tmp_path, missing, capsys):
    inputs = bundle(tmp_path, CASE_835)
    (inputs / missing).unlink()
    with pytest.raises(InventoryError, match="missing required inputs"):
        pipeline.run_bundle(inputs)
    assert cli.main(["run", "--inputs", str(inputs)]) == 2
    assert "stopped" in capsys.readouterr().err


def test_unknown_input_file_stops_the_run(tmp_path):
    inputs = bundle(tmp_path, CASE_835)
    (inputs / "notes.txt").write_text("stray file")
    with pytest.raises(InventoryError, match="unknown input file"):
        pipeline.run_bundle(inputs)


def test_truncated_pdf_is_unparseable_and_never_reaches_the_model(tmp_path):
    inputs = bundle(tmp_path, CASE_PDF)
    pdf = next((inputs / "remits").glob("*.pdf"))
    pdf.write_bytes(pdf.read_bytes()[:400])  # header intact, body cut

    def never(path):
        raise AssertionError("the model must not be called for an unparseable PDF")

    with pytest.raises(InventoryError, match="unparseable PDF"):
        pipeline.run_bundle(inputs, extract_paper=never)
    assert cli.main(["run", "--inputs", str(inputs)]) == 2


def test_pdf_without_a_text_layer_is_unparseable(tmp_path):
    from reportlab.pdfgen import canvas

    inputs = bundle(tmp_path, CASE_PDF)
    pdf = next((inputs / "remits").glob("*.pdf"))
    c = canvas.Canvas(str(pdf))
    c.rect(72, 72, 200, 100)  # a page with graphics only, like a scan with no OCR
    c.showPage()
    c.save()
    with pytest.raises(InventoryError, match="no text layer"):
        pipeline.run_bundle(inputs)


def test_non_pdf_bytes_with_pdf_extension_are_unparseable(tmp_path):
    inputs = bundle(tmp_path, CASE_PDF)
    next((inputs / "remits").glob("*.pdf")).write_bytes(b"<html>not a pdf</html>")
    with pytest.raises(InventoryError, match="unparseable PDF"):
        pipeline.run_bundle(inputs)


# ---------------------------------------------------------------- API failure, spend cap


class FailingCall:
    def __init__(self):
        self.calls = 0

    def __call__(self, system, user, schema):
        self.calls += 1
        raise ExtractionError("API error 529 (OverloadedError): overloaded")


def use_extractor(monkeypatch, tmp_path, call, cap=20.0):
    ex = PaperExtractor(call, "claude-haiku-5-5", SpendLedger(tmp_path / "ledger.jsonl", cap), 32000, "medium")
    monkeypatch.setattr(paper, "default_extractor", lambda: ex)
    return ex


def test_api_failure_is_a_recorded_case_error_never_a_pass(tmp_path, monkeypatch):
    call = FailingCall()
    use_extractor(monkeypatch, tmp_path, call)
    sc = evaluate(GOLDEN, "dev", "apifail", out_root=tmp_path / "runs", narrate=lambda out: ([], []))
    pdf_cases = sorted(cid for cid, c in CASES.items() if c["path"] == "pdf")
    g1 = gate(sc, "G1")
    assert g1["status"] == "FAIL"
    assert sorted(i.split(":")[0] for i in g1["items"]) == pdf_cases
    assert all("ExtractionError" in i for i in g1["items"])
    assert call.calls == len(pdf_cases)  # one attempt per document; no retry on another model
    assert sc["false_auto_clear"]["count"] == 0
    assert sc["fields"]["by_path"]["path:pdf"]["n"] == 0  # failed documents count as missed, not skipped
    assert sc["fields"]["by_path"]["path:835"]["n"] == sc["fields"]["by_path"]["path:835"]["d"]


def test_cli_run_reports_api_failure_with_exit_1(tmp_path, monkeypatch, capsys):
    use_extractor(monkeypatch, tmp_path, FailingCall())
    assert cli.main(["run", "--inputs", str(bundle(tmp_path, CASE_PDF))]) == 1
    assert "ExtractionError" in capsys.readouterr().err


def test_spend_cap_mid_run_refuses_calls_and_fails_cases(tmp_path, monkeypatch):
    class Never:
        calls = 0

        def __call__(self, *a):
            Never.calls += 1
            raise AssertionError("no call may be made past the cap")

    use_extractor(monkeypatch, tmp_path, Never(), cap=0.0)
    sc = evaluate(GOLDEN, "dev", "cap", out_root=tmp_path / "runs", narrate=lambda out: ([], []))
    assert Never.calls == 0
    g1 = gate(sc, "G1")
    assert g1["status"] == "FAIL" and all("SpendCapExceeded" in i for i in g1["items"])


# ---------------------------------------------------------------- skipped checks are never passes


def test_check_that_could_not_run_is_skipped_not_passed(tmp_path):
    preds = {cid: oracle_output(c) for cid, c in CASES.items() if c["path"] == "835"}  # no paper outputs at all
    sc = evaluate(GOLDEN, "dev", "skip", predictions=write_predictions(tmp_path / "p", preds), out_root=tmp_path / "r")
    assert gate(sc, "G6")["status"] == "SKIPPED"  # no model-extracted values: provenance not checked
    assert gate(sc, "G1")["status"] == "FAIL"
    assert sc["gate_summary"]["SKIPPED"] >= 1 and sc["narratives"]["status"] == "SKIPPED"
    md = (tmp_path / "r" / "skip" / "scorecard.md").read_text()
    assert "**SKIPPED**" in md and "Review narratives: SKIPPED" in md


# ---------------------------------------------------------------- adversarial model output


def test_value_not_on_the_page_is_blocked_never_auto_cleared(tmp_path):
    # e.g. a model persuaded by injected text to report a different payment: the cite cannot be verified
    data = copy.deepcopy(GOOD)
    data["payment_amount"] = {"value": "2226.31", "line": 15, "quote": "Total payment: $226.31"}

    class Call:
        def __call__(self, system, user, schema):
            return copy.deepcopy(data), {"input_tokens": 1, "output_tokens": 1, "stop_reason": "end_turn"}

    ex = PaperExtractor(Call(), "claude-haiku-5-5", SpendLedger(tmp_path / "l.jsonl", 20.0), 32000, "medium")
    out = pipeline.run_bundle(GOLDEN / "dev" / CASE_PDF / "inputs", extract_paper=ex).model_dump(mode="json")
    ex12 = [e for e in out["exceptions"] if e["type"] == "EX12"]
    assert [(e["entity"], e["disposition"]) for e in ex12] == [("dev-016-r1|payment_amount", "BLOCK")]
    assert set(out["dispositions"]["claim_payments"].values()) == {"BLOCK"}
    assert "AUTO_CLEAR" not in out["dispositions"]["deposits"].values()


# ---------------------------------------------------------------- raw responses, request ids


def test_raw_responses_are_saved_per_run_and_the_sink_is_cleared(tmp_path, monkeypatch):
    class Refuses:
        def __call__(self, system, user, schema):
            return {}, {
                "input_tokens": 10,
                "output_tokens": 0,
                "stop_reason": "refusal",
                "request_id": "req_x",
                "raw_text": None,
            }

    use_extractor(monkeypatch, tmp_path, Refuses())
    evaluate(GOLDEN, "dev", "raw", out_root=tmp_path / "runs", narrate=lambda out: ([], []))
    files = sorted((tmp_path / "runs" / "raw" / "raw").glob("extract-*.json"))
    # a refused document fails its bundle, so each paper case stops after its first document
    assert len(files) == sum(c["path"] == "pdf" for c in CASES.values())
    rec = json.loads(files[0].read_text())
    assert rec["stop_reason"] == "refusal" and rec["request_id"] == "req_x" and "L1:" in rec["input_text"]
    assert raw_dir() is None  # nothing is written outside a run


def test_streamed_call_records_request_and_message_ids():
    class Block:
        type = "text"
        text = json.dumps({"ok": True})

    class Usage:
        input_tokens, output_tokens = 5, 7
        cache_read_input_tokens = cache_creation_input_tokens = 0

    class Msg:
        id, model, stop_reason = "msg_123", "claude-haiku-5-5", "end_turn"
        content = [Block()]
        usage = Usage()

    class Stream:
        request_id = "req_456"

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def get_final_message(self):
            return Msg()

    class Client:
        class messages:  # noqa: N801
            @staticmethod
            def stream(**kw):
                return Stream()

    data, u = AnthropicCaller("claude-haiku-5-5", "medium", 100, client=Client())("s", "u", {})
    assert data == {"ok": True}
    assert u["request_id"] == "req_456" and u["message_id"] == "msg_123" and u["raw_text"] == Block.text
