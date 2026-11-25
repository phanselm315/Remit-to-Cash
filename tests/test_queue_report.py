"""Review queue and CFO report (spec step 8) from saved outputs: deterministic ranking, failures first, no model."""

from __future__ import annotations

import csv
import io
import json
from decimal import Decimal

from helpers import dev_cases, oracle_output

from r2c.report.queue import load_run, queue_csv, queue_rows, write_reports


def saved_run(tmp_path, drop: str | None = None):
    run = tmp_path / "run"
    (run / "outputs").mkdir(parents=True)
    cases = {c["case_id"]: oracle_output(c) for c in dev_cases()}
    for cid, out in cases.items():
        if cid != drop:
            (run / "outputs" / f"{cid}.json").write_text(json.dumps(out))
    gates = [{"gate_id": "G1-output", "items": [f"{drop}: error: test"] if drop else []}]
    (run / "scorecard.json").write_text(json.dumps({"run_id": "t", "gates": gates}))
    return run, cases


def test_queue_is_ranked_block_first_then_dollars_then_age(tmp_path):
    run, _ = saved_run(tmp_path)
    outputs, narr, missing = load_run(run)
    rows = queue_rows(outputs, narr)
    assert rows and missing == []
    keys = [(r["disposition"] != "BLOCK", -Decimal(r["dollars_at_risk"]), -r["age_days"], r["ex_id"]) for r in rows]
    assert keys == sorted(keys)
    assert [r["rank"] for r in rows] == list(range(1, len(rows) + 1))
    parsed = list(csv.DictReader(io.StringIO(queue_csv(rows))))
    assert len(parsed) == len(rows) and parsed[0]["rank"] == "1"


def test_missing_bundle_is_reported_first_as_skipped(tmp_path):
    run, cases = saved_run(tmp_path, drop="dev-013")
    q, r = write_reports(run)
    report = r.read_text()
    assert report.index("## 1. Bundles with no output") < report.index("## 2.")
    assert "dev-013 (SKIPPED)" in report
    assert "dev-013" not in q.read_text()


def test_only_kept_narratives_reach_the_queue(tmp_path):
    run, cases = saved_run(tmp_path)
    outputs, _, _ = load_run(run)
    cid, out = next((c, o) for c, o in outputs.items() if any(e["disposition"] == "REVIEW" for e in o["exceptions"]))
    e = next(e for e in out["exceptions"] if e["disposition"] == "REVIEW")
    rows = [
        {"case_id": cid, "type": e["type"], "entity": e["entity"], "status": "dropped", "narrative": "bad 999.99"},
    ]
    (run / "narratives.jsonl").write_text("".join(json.dumps(x) + "\n" for x in rows))
    o2, narr, _ = load_run(run)
    q = queue_rows(o2, narr)
    assert all(r["narrative"] == "" for r in q)
