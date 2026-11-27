"""Eval harness self-tests: a perfect oracle scores perfectly, an absent pipeline is reported as failed/skipped
(never passed), and each gate fails when its control is violated (mutation tests on the gates)."""

import copy
import json

import pytest
from helpers import GOLDEN, dev_cases, oracle_output, write_predictions

from r2c.evaluation import evaluate


@pytest.fixture(scope="module")
def oracle():
    return {c["case_id"]: oracle_output(c) for c in dev_cases()}


def run(tmp_path, preds, name="t"):
    d = write_predictions(tmp_path / name, preds) if preds is not None else None
    return evaluate(GOLDEN, "dev", name, predictions=d, out_root=tmp_path / "runs")


def gate(sc, gid):
    return next(g for g in sc["gates"] if g["gate_id"].startswith(gid))


def test_oracle_scores_perfectly(tmp_path, oracle):
    sc = run(tmp_path, oracle)
    assert sc["gate_summary"] == {"PASS": 6, "FAIL": 0, "SKIPPED": 0}, [g for g in sc["gates"] if g["status"] != "PASS"]
    f = sc["fields"]["overall"]
    assert f["n"] == f["d"] > 0
    ex = sc["exceptions"]["overall"]
    assert ex["fp"] == 0 and ex["fn"] == 0
    for m in sc["matching"].values():
        assert m["fp"] == 0 and m["fn"] == 0
    assert sc["false_auto_clear"]["count"] == 0
    md = (tmp_path / "runs" / "t" / "scorecard.md").read_text()
    order = [
        "## 1. Gate results",
        "## 2. False AUTO_CLEARs",
        "## 3. Missed material",
        "## 4. Matching",
        "## 5. Field accuracy",
        "## 6. Cost and latency",
        "## 7. What was not tested",
    ]
    assert [md.index(h) for h in order] == sorted(md.index(h) for h in order)


def test_missing_pipeline_is_never_a_pass(tmp_path, monkeypatch):
    import r2c.pipeline

    def stub(inputs_dir):
        raise NotImplementedError("stub pipeline")

    monkeypatch.setattr(r2c.pipeline, "run_bundle", stub)
    sc = run(tmp_path, None, "null")
    assert gate(sc, "G1")["status"] == "FAIL"
    assert all(g["status"] == "SKIPPED" for g in sc["gates"][1:])
    assert sc["exceptions"]["overall"]["recall"]["n"] == 0


def _first(oracle, pred):
    for cid, o in oracle.items():
        if pred(o):
            return cid
    raise AssertionError("no matching case")


def test_false_auto_clear_is_caught(tmp_path, oracle):
    o = copy.deepcopy(oracle)
    cid = _first(o, lambda x: "REVIEW" in x["dispositions"]["claim_payments"].values())
    item = next(k for k, v in o[cid]["dispositions"]["claim_payments"].items() if v == "REVIEW")
    o[cid]["dispositions"]["claim_payments"][item] = "AUTO_CLEAR"
    sc = run(tmp_path, o)
    assert sc["false_auto_clear"]["count"] == 1 and gate(sc, "G2")["status"] == "FAIL"
    assert sc["false_auto_clear"]["dollars"] != "0.00" or "denied" in json.dumps(o[cid])


def test_dropped_balancing_exception_is_caught(tmp_path, oracle):
    o = copy.deepcopy(oracle)
    cid = _first(o, lambda x: any(e["type"] == "EX05" for e in x["exceptions"]))
    o[cid]["exceptions"] = [e for e in o[cid]["exceptions"] if e["type"] != "EX05"]
    sc = run(tmp_path, o)
    assert gate(sc, "G3")["status"] == "FAIL"
    assert sc["exceptions"]["by_type"]["EX05"]["fn"] >= 1


def test_filled_missing_value_is_caught(tmp_path, oracle):
    o = copy.deepcopy(oracle)
    cid = _first(o, lambda x: any(r["trace_number"] is None for r in x["extraction"]))
    r = next(r for r in o[cid]["extraction"] if r["trace_number"] is None)
    r["trace_number"] = "123456"
    sc = run(tmp_path, o)
    assert gate(sc, "G4")["status"] == "FAIL" and sc["fields"]["fills"] == 1


def test_phantom_deposit_is_caught(tmp_path, oracle):
    o = copy.deepcopy(oracle)
    cid = _first(o, lambda x: x["deposit_links"])
    o[cid]["deposit_links"].append(
        {"remit_id": o[cid]["deposit_links"][0]["remit_id"], "deposit_id": "DEP-FAKE", "rule": "6.3.1"}
    )
    sc = run(tmp_path, o)
    assert gate(sc, "G5")["status"] == "FAIL"
    assert sc["matching"]["remit_to_deposit"]["fp"] == 1


def test_bad_citation_is_caught(tmp_path, oracle):
    o = copy.deepcopy(oracle)
    cid = _first(o, lambda x: x["provenance"])
    doc = next(iter(o[cid]["provenance"]))
    k = next(iter(o[cid]["provenance"][doc]))
    o[cid]["provenance"][doc][k] = {"page": 1, "span": [0, 3]}
    sc = run(tmp_path, o)
    assert gate(sc, "G6")["status"] == "FAIL"


def test_wrong_money_value_counts_as_field_error(tmp_path, oracle):
    o = copy.deepcopy(oracle)
    cid = next(iter(o))
    o[cid]["extraction"][0]["payment_amount"] = "0.01"
    sc = run(tmp_path, o)
    assert (
        sc["fields"]["by_field"]["remit.payment_amount"]["n"]
        == sc["fields"]["by_field"]["remit.payment_amount"]["d"] - 1
    )


def test_manifest_records_the_code_at_run_start_and_flags_a_mid_run_change(tmp_path, monkeypatch):
    import evalkit.manifest as m

    start = {"commit": "a" * 40, "dirty": False}
    monkeypatch.setattr(m, "git_commit", lambda root: {"commit": "b" * 40, "dirty": False})
    man = m.build_manifest("r", tmp_path, {}, "v1", {}, {}, code_at_start=start)
    assert man["code"]["commit"] == "a" * 40
    assert man["code"]["dirty"] is True
    assert man["code"]["changed_during_run"]["commit"] == "b" * 40
    monkeypatch.setattr(m, "git_commit", lambda root: dict(start))
    assert m.build_manifest("r", tmp_path, {}, "v1", {}, {}, code_at_start=start)["code"] == start
