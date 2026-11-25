"""v2 targeted change 1 (D-033): a paper remit with blank or unreadable amounts must not crash the deterministic core.

Failure (v2 dev baseline, run v2-001): 14 of 15 scanned cases stopped with a TypeError in the balancing checks or a
dollars-at-risk calculation, because OCR left amounts blank. Fix: a balancing check whose inputs include a missing
value is skipped (present values are still checked at $0.00), and every required value missing on a paper remit is
EX12 (REVIEW), so the item can never auto-clear.
"""

from __future__ import annotations

import copy

from helpers import GOLDEN
from test_paper_extract import GOOD

from r2c import pipeline
from r2c.extract.paper import PaperExtractor
from r2c.extract.spend import SpendLedger

CASE = GOLDEN / "dev" / "dev-016" / "inputs"
BLANK = {"value": None, "line": None, "quote": None}


def run(tmp_path, data):
    class Call:
        def __call__(self, system, user, schema):
            return copy.deepcopy(data), {"input_tokens": 1, "output_tokens": 1, "stop_reason": "end_turn"}

    ex = PaperExtractor(Call(), "claude-haiku-5-5", SpendLedger(tmp_path / "l.jsonl", 20.0), 32000, "medium")
    return pipeline.run_bundle(CASE, extract_paper=ex).model_dump(mode="json")


def test_blank_line_paid_raises_ex12_and_never_auto_clears(tmp_path):
    data = copy.deepcopy(GOOD)
    data["claims"][0]["lines"][0]["paid"] = BLANK
    out = run(tmp_path, data)
    ex12 = {e["entity"]: e for e in out["exceptions"] if e["type"] == "EX12"}
    assert "dev-016-r1|PCR00100712|1|paid" in ex12
    assert ex12["dev-016-r1|PCR00100712|1|paid"]["disposition"] == "REVIEW"
    assert out["dispositions"]["claim_payments"]["dev-016-r1|PCR00100712"] == "REVIEW"


def test_blank_claim_and_payment_totals_do_not_crash(tmp_path):
    data = copy.deepcopy(GOOD)
    data["claims"][0]["paid"] = BLANK
    data["payment_amount"] = BLANK
    data["claims"][0]["lines"][1]["adjustments"][0]["amount"] = BLANK
    out = run(tmp_path, data)
    entities = {e["entity"] for e in out["exceptions"] if e["type"] == "EX12"}
    assert {
        "dev-016-r1|payment_amount",
        "dev-016-r1|PCR00100712|paid",
        "dev-016-r1|PCR00100712|2|adj1.amount",
    } <= entities
    assert "AUTO_CLEAR" not in out["dispositions"]["claim_payments"].values()
    assert "AUTO_CLEAR" not in out["dispositions"]["deposits"].values()


def test_present_values_are_still_balanced_at_zero_tolerance(tmp_path):
    # one line blank, the other wrong by a cent: the wrong line must still raise R1
    data = copy.deepcopy(GOOD)
    data["claims"][0]["lines"][0]["paid"] = BLANK
    data["claims"][0]["lines"][1]["paid"] = {"value": "121.33", "line": 13, "quote": "121.32"}
    out = run(tmp_path, data)
    assert any(e["type"] == "EX05" and e["entity"].endswith("|2|R1") for e in out["exceptions"])
