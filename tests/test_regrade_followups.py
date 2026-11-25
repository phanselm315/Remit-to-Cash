"""Phase 8: the three Phase 7 verifier follow-ups, on a dev regrade (no model, no holdout data).

1. A regrade's pipeline label carries no local path or user name (the release privacy scan checks local paths).
2. pipeline_ran is False on a regrade (outputs_produced still drives the SKIPPED logic).
3. A regrade re-runs the narrative number check on the saved narratives.jsonl and flags tampered or missing rows.
"""

from __future__ import annotations

import json

from helpers import GOLDEN, dev_cases, oracle_output, write_predictions

from r2c.evaluation import evaluate
from r2c.extract.spend import SpendLedger
from r2c.report.narratives import Narrator

USAGE = {"input_tokens": 10, "output_tokens": 10, "stop_reason": "end_turn"}


def faithful(f):
    e = f["exception"]
    return f"{e['type']} on {e['entity']}: {f['meaning']} At risk {e['dollars_at_risk']}. {f['allowed_next_step']}"


class Fake:
    def __call__(self, system, user, schema):
        return {"narrative": faithful(json.loads(user.split("Facts:\n", 1)[1]))}, dict(USAGE)


def saved_run(tmp_path):
    """A saved run folder like runs/<id>/: outputs/<case>.json plus narratives.jsonl from a (fake) narrator."""
    run = tmp_path / "saved"
    run.mkdir()
    outs = {c["case_id"]: oracle_output(c) for c in dev_cases()}
    outdir = write_predictions(run, outs)  # run/preds/<case>.json; narratives.jsonl sits beside it
    nr = Narrator(Fake(), "claude-sonnet-5-5", SpendLedger(tmp_path / "l.jsonl", 20.0), 2000, "low")
    rows = []
    for cid, out in sorted(outs.items()):
        rows += [{"case_id": cid, **r} for r in nr.run(out)[0]]
    (outdir.parent / "narratives.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return outdir, rows


def test_regrade_label_has_no_local_path_or_user(tmp_path):
    run, _ = saved_run(tmp_path)
    sc = evaluate(GOLDEN, "dev", "rg", predictions=run, out_root=tmp_path / "runs")
    assert sc["pipeline"] == "regrade of saved outputs"
    for name in ("scorecard.json", "scorecard.md", "manifest.json", "failures.jsonl"):
        text = (tmp_path / "runs" / "rg" / name).read_text()
        assert str(tmp_path) not in text and str(tmp_path).replace("\\", "\\\\") not in text, name
        assert tmp_path.as_posix() not in text, name


def test_pipeline_ran_is_false_on_a_regrade_and_gates_still_grade(tmp_path):
    run, _ = saved_run(tmp_path)
    sc = evaluate(GOLDEN, "dev", "rg", predictions=run, out_root=tmp_path / "runs")
    assert sc["pipeline_ran"] is False and sc["outputs_produced"] is True and sc["mode"] == "regrade"
    assert sc["gate_summary"] == {"PASS": 6, "FAIL": 0, "SKIPPED": 0}


def test_regrade_rechecks_saved_narratives(tmp_path):
    run, rows = saved_run(tmp_path)
    sc = evaluate(GOLDEN, "dev", "ok", predictions=run, out_root=tmp_path / "runs")
    nv = sc["narratives"]
    assert nv["status"] == "RECHECKED" and nv["kept"]["n"] == nv["kept"]["d"] == len(rows) > 2
    assert "number check re-run on the saved narratives" in (tmp_path / "runs" / "ok" / "scorecard.md").read_text()

    # tamper: an unsupported number in one narrative, altered facts in another, one row removed
    bad = [dict(r) for r in rows]
    bad[0]["narrative"] += " Expect 4242.42 more."
    bad[1]["facts"] = {**bad[1]["facts"], "detail": "edited"}
    del bad[2]
    (run.parent / "narratives.jsonl").write_text("".join(json.dumps(r) + "\n" for r in bad))
    sc = evaluate(GOLDEN, "dev", "bad", predictions=run, out_root=tmp_path / "runs")
    nv = sc["narratives"]
    assert nv["kept"]["d"] == len(rows) and nv["kept"]["n"] == len(rows) - 3
    assert nv["dropped_number_check"] == 1 and nv["dropped_other"] == 2
    reasons = {d["reason"] for d in nv["dropped"]}
    assert "no saved narrative" in reasons and "saved facts differ from the saved output" in reasons
    assert sc["gate_summary"]["FAIL"] == 0  # narratives never change gates
