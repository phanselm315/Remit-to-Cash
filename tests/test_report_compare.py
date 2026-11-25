"""README generated blocks (spec section 14): tables come only from scorecards; prose may not carry measured numbers."""

from __future__ import annotations

import json

from r2c.report import compare


def fake_sc(run_id: str, split: str) -> dict:
    r = {"n": 3, "d": 4, "rate": 0.75}
    pr = {"precision": r, "recall": r}
    return {
        "run_id": run_id,
        "split": split,
        "n_cases": 4,
        "gate_summary": {"PASS": 6, "FAIL": 0, "SKIPPED": 0},
        "false_auto_clear": {"count": 0, "dollars": "0.00"},
        "material": {"recall": r, "missed_dollars": "12.00"},
        "matching": {"remit_to_claim": pr, "remit_to_deposit": pr},
        "exceptions": {"overall": pr, "recall_by_tag": {"clean": r}},
        "fields": {"overall": r, "by_tag": {"clean": r}, "by_path": {"path:pdf": r}, "provenance": {"valid": r}},
        "cost_latency": {"cost_usd": 0.02, "total_cost_usd": 0.04, "documents": 4, "latency_s_mean": 2.0},
        "narratives": {"status": "RAN", "kept": r},
    }


def test_blocks_come_from_scorecards_and_fill_round_trips(tmp_path, monkeypatch):
    monkeypatch.setattr(compare, "ROOT", tmp_path)
    rows = []
    for key, rid, split in (("baseline", "001", "dev"), ("release_dev", "rel", "dev"), ("holdout", "ho", "holdout")):
        p = tmp_path / f"{rid}.json"
        p.write_text(json.dumps(fake_sc(rid, split)))
        rows.append({"key": key, "label": key, "change": "x", "scorecard": p.name})
    (tmp_path / "v.json").write_text(json.dumps(rows))
    (tmp_path / "s.json").write_text(
        json.dumps({"total_usd": 0.5, "calls": 9, "by_step": {"extract": 0.2}, "cap_usd": 20})
    )
    facts = {"start": "2026-11-25T02:33:31Z", "end": "2026-11-25T14:12:32+00:00"}
    gen = compare.blocks(tmp_path / "v.json", tmp_path / "s.json", facts)
    assert "3/4" in gen["versions"] and "$0.0100" in gen["versions"]  # total cost / documents
    assert "Holdout, single run" in gen["headline"]
    assert "11.7 hours elapsed" in gen["build"] and "$0.50 over 9 calls" in gen["build"]
    doc = "intro\n<!-- r2c:begin versions -->\nold\n<!-- r2c:end versions -->\nend\n"
    filled = compare.fill(doc, gen)
    assert compare.read_blocks(filled)["versions"] == gen["versions"]


def test_prose_metrics_flags_measured_numbers_outside_blocks():
    text = "We hit 95% and 22/23.\n<!-- r2c:begin x -->\n22/23 $0.0974\n<!-- r2c:end x -->\nTolerance $0.00; cap $20.\n"
    assert compare.prose_metrics(text) == ["95%", "22/23"]
