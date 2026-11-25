"""Review narratives (spec step 7) with a fake model call: no network. Every number must come from the facts, a
failed check drops the narrative but never the queue item, only REVIEW items are narrated, and spend is capped."""

from __future__ import annotations

import json

import pytest
from helpers import GOLDEN, dev_cases, oracle_output, write_predictions

from r2c.evaluation import evaluate
from r2c.extract.paper import ExtractionError
from r2c.extract.spend import SpendCapExceeded, SpendLedger
from r2c.report.narratives import Narrator, facts_for, unsupported_numbers

USAGE = {"input_tokens": 800, "output_tokens": 120, "stop_reason": "end_turn", "request_id": "req_test"}


def review_output() -> dict:
    """A dev case with REVIEW exceptions, plus one BLOCK exception (which must not be narrated)."""
    for case in dev_cases():
        out = oracle_output(case)
        rev = [e for e in out["exceptions"] if e["disposition"] == "REVIEW"]
        if rev:
            out["exceptions"].append({**rev[0], "type": "EX05", "disposition": "BLOCK", "rule_id": "R3"})
            return out
    raise AssertionError("no dev case with REVIEW exceptions")


class Fake:
    def __init__(self, text_for, usage=None, error=None):
        self.text_for, self.usage, self.error, self.calls = text_for, usage or USAGE, error, []

    def __call__(self, system, user, schema):
        if self.error:
            raise self.error
        facts = json.loads(user.split("Facts:\n", 1)[1])
        self.calls.append(facts)
        return {"narrative": self.text_for(facts)}, dict(self.usage)


def faithful(f):
    e = f["exception"]
    return f"{e['type']} on {e['entity']}: {f['meaning']} At risk {e['dollars_at_risk']}. {f['allowed_next_step']}"


def narrator(tmp_path, fake, cap=20.0):
    return Narrator(fake, "claude-sonnet-5-5", SpendLedger(tmp_path / "ledger.jsonl", cap), 2000, "low")


def test_number_check():
    facts = {"amount": "1234.50", "id": "PCR00100712", "date": "2026-10-13", "age_days": 41}
    assert unsupported_numbers("Paid $1,234.50 on 2026-10-13 for PCR00100712, 41 days old.", facts) == []
    assert unsupported_numbers("Paid 1234.5 on claim PCR00100712.", facts) == []  # same money value
    assert unsupported_numbers("The payer owes 99.99 more.", facts) == ["99.99"]
    assert unsupported_numbers("Total 2469.00 across both lines.", facts) == ["2469.00"]  # computed, not given


def test_only_review_items_are_narrated_and_faithful_ones_are_kept(tmp_path):
    out = review_output()
    fake = Fake(faithful)
    rows, usage = narrator(tmp_path, fake).run(out)
    n_review = sum(e["disposition"] == "REVIEW" for e in out["exceptions"])
    assert len(rows) == len(fake.calls) == n_review and len(usage) == n_review
    assert all(r["status"] == "kept" and r["narrative"] for r in rows)
    assert all(f["exception"]["disposition"] == "REVIEW" for f in fake.calls)
    assert usage[0]["model"] == "claude-sonnet-5-5" and usage[0]["cost_usd"] > 0


def test_unsupported_number_drops_the_narrative_not_the_item(tmp_path):
    out = review_output()
    rows, _ = narrator(tmp_path, Fake(lambda f: faithful(f) + " Expect 777.77 next week.")).run(out)
    assert rows and all(r["status"] == "dropped" and r["unsupported"] == ["777.77"] for r in rows)
    # the queue (exceptions and dispositions) is untouched by narratives
    assert sum(e["disposition"] == "REVIEW" for e in out["exceptions"]) == len(rows)


def test_api_failure_drops_without_fallback_and_cap_refuses(tmp_path):
    out = review_output()
    rows, usage = narrator(tmp_path, Fake(faithful, error=ExtractionError("API error 529"))).run(out)
    assert rows and all(r["status"] == "dropped" and "model call failed" in r["reason"] for r in rows)
    assert usage == []
    fake = Fake(faithful)
    with pytest.raises(SpendCapExceeded):
        narrator(tmp_path / "cap", fake, cap=0.0).run(out)
    assert fake.calls == []


def test_facts_hold_only_the_exception_and_its_remittance():
    out = review_output()
    ex = next(e for e in out["exceptions"] if e["disposition"] == "REVIEW")
    f = facts_for(ex, out)
    assert set(f) <= {"bundle_id", "as_of", "exception", "detail", "meaning", "allowed_next_step", "remittance"}
    assert f["exception"]["entity"] == ex["entity"]


def test_scorecard_reports_narratives(tmp_path):
    preds = {c["case_id"]: oracle_output(c) for c in dev_cases()}
    d = write_predictions(tmp_path / "p", preds)
    nr = narrator(tmp_path, Fake(lambda f: faithful(f) if f["exception"]["type"] != "EX10" else "Off by 31337."))
    sc = evaluate(GOLDEN, "dev", "n", predictions=d, out_root=tmp_path / "runs", narrate=nr.run)
    nv = sc["narratives"]
    assert nv["status"] == "RAN" and nv["kept"]["d"] > nv["kept"]["n"] > 0
    assert nv["dropped_number_check"] == nv["kept"]["d"] - nv["kept"]["n"]
    assert sc["gate_summary"]["FAIL"] == 0  # narratives never change gates or dispositions
    md = (tmp_path / "runs" / "n" / "scorecard.md").read_text()
    assert "Review narratives: kept" in md
    rows = (tmp_path / "runs" / "n" / "narratives.jsonl").read_text().splitlines()
    assert len(rows) == nv["kept"]["d"]


def test_scorecard_marks_narratives_skipped_without_a_narrator(tmp_path):
    preds = {c["case_id"]: oracle_output(c) for c in dev_cases()}
    sc = evaluate(GOLDEN, "dev", "s", predictions=write_predictions(tmp_path / "p", preds), out_root=tmp_path / "r")
    assert sc["narratives"]["status"] == "SKIPPED"
