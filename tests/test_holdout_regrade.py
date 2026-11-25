"""D-027: a predictions-only holdout regrade is allowed after a recorded holdout run, never counts as a run, and
never touches the pipeline or the model. Pipeline holdout runs keep every guard. The CLI's grading call is stubbed
here, so no holdout data is read by these tests; the no-model test grades dev predictions."""

from __future__ import annotations

import json

import pytest
from helpers import GOLDEN, dev_cases, oracle_output, write_predictions

from r2c import cli
from r2c.evaluation import evaluate

APPROVAL = {"item": "holdout_regrade", "by": "Peter", "date": "2026-11-25"}


def state(tmp_path, monkeypatch, runs, approvals):
    s = {"phases": {"6": {"status": "passed"}}, "holdout_runs": runs, "approvals": approvals}
    p = tmp_path / "BUILD_STATE.json"
    p.write_text(json.dumps(s))
    monkeypatch.setattr(cli, "STATE", p)
    return p


@pytest.fixture
def graded(monkeypatch):
    calls = []

    def fake_evaluate(golden, split, run_id, predictions=None):
        calls.append({"split": split, "run_id": run_id, "predictions": predictions})
        mode = "regrade" if predictions is not None else "run"
        return {"n_cases": 0, "gate_summary": {"PASS": 6, "FAIL": 0, "SKIPPED": 0}, "false_auto_clear": {"count": 0},
                "mode": mode}

    import r2c.evaluation

    monkeypatch.setattr(r2c.evaluation, "evaluate", fake_evaluate)
    return calls


def test_regrade_after_a_recorded_run_is_allowed_and_not_counted(tmp_path, monkeypatch, graded):
    p = state(tmp_path, monkeypatch, [{"run_id": "holdout-rc1"}], [APPROVAL])
    preds = tmp_path / "preds"
    preds.mkdir()
    rc = cli.main(["eval", "--split", "holdout", "--run-id", "verify", "--predictions", str(preds)])
    assert rc == 0 and graded and graded[0]["predictions"] is not None
    assert json.loads(p.read_text())["holdout_runs"] == [{"run_id": "holdout-rc1"}]  # not appended


def test_pipeline_holdout_run_is_still_refused_after_a_recorded_run(tmp_path, monkeypatch, graded, capsys):
    state(tmp_path, monkeypatch, [{"run_id": "holdout-rc1"}], [APPROVAL])
    rc = cli.main(["eval", "--split", "holdout", "--run-id", "rc2", "--confirm-holdout"])
    assert rc == 2 and graded == []
    assert "second holdout run requires a recorded approval" in capsys.readouterr().err


def test_pipeline_holdout_run_still_needs_confirm(tmp_path, monkeypatch, graded):
    state(tmp_path, monkeypatch, [], [])
    assert cli.main(["eval", "--split", "holdout", "--run-id", "x"]) == 2 and graded == []


@pytest.mark.parametrize(
    ("runs", "approvals", "why"),
    [
        ([], [APPROVAL], "recorded holdout run"),  # cannot be used to look at the holdout before the real run
        ([{"run_id": "holdout-rc1"}], [], "holdout_regrade approval"),
    ],
)
def test_regrade_is_refused_without_a_recorded_run_or_approval(tmp_path, monkeypatch, graded, capsys, runs, approvals,
                                                               why):
    state(tmp_path, monkeypatch, runs, approvals)
    preds = tmp_path / "preds"
    preds.mkdir()
    assert cli.main(["eval", "--split", "holdout", "--run-id", "v", "--predictions", str(preds)]) == 2
    assert graded == [] and why in capsys.readouterr().err


def test_regrade_never_runs_the_pipeline_or_calls_the_model(tmp_path, monkeypatch):
    import anthropic

    import r2c.pipeline
    from r2c.extract import paper
    from r2c.report import narratives

    def boom(*a, **k):
        raise AssertionError("a regrade must not reach the pipeline or the model")

    monkeypatch.setattr(anthropic, "Anthropic", boom)
    monkeypatch.setattr(paper, "default_extractor", boom)
    monkeypatch.setattr(narratives, "default_narrator", boom)
    monkeypatch.setattr(r2c.pipeline, "run_bundle", boom)
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-not-a-key")  # even with a key present
    preds = write_predictions(tmp_path / "p", {c["case_id"]: oracle_output(c) for c in dev_cases()})
    sc = evaluate(GOLDEN, "dev", "rg", predictions=preds, out_root=tmp_path / "runs")
    assert sc["mode"] == "regrade" and sc["gate_summary"]["FAIL"] == 0
    assert json.loads((tmp_path / "runs" / "rg" / "manifest.json").read_text())["mode"] == "regrade"
