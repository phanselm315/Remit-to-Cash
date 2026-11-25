"""Phase 2 exit (spec section 11): the deterministic core reproduces the golden set on every 835 dev case, and
each mutation of a rule, tolerance or disposition is killed (the graded run against the golden set catches it)."""

from __future__ import annotations

import json
from decimal import Decimal

import pytest
from helpers import GOLDEN, dev_cases, write_predictions

import r2c.exceptions.rules as rules
import r2c.pipeline as pipeline
import r2c.recon.cash as cash
import r2c.recon.common as common
import r2c.recon.invariants as inv
import r2c.recon.remit as remit
from r2c.evaluation import evaluate

CASES_835 = [c["case_id"] for c in dev_cases() if c["path"] == "835"]


def graded_failures(tmp_path, name="run") -> list[dict]:
    """Run the pipeline on the 835 dev cases only and return the grader's failures for those cases."""
    preds = {cid: pipeline.run_bundle(GOLDEN / "dev" / cid / "inputs").model_dump(mode="json") for cid in CASES_835}
    d = write_predictions(tmp_path / name, preds)
    evaluate(GOLDEN, "dev", name, predictions=d, out_root=tmp_path / "runs")
    rows = [json.loads(x) for x in (tmp_path / "runs" / name / "failures.jsonl").read_text().splitlines()]
    return [
        r
        for r in rows
        if r.get("case_id") in CASES_835 or r.get("kind") == "false_auto_clear" and r.get("case_id") in CASES_835
    ]


def test_there_are_835_cases():
    assert len(CASES_835) == 15


def test_core_reproduces_golden_on_every_835_case(tmp_path):
    assert graded_failures(tmp_path) == []


def unit_suite_failures(tmp_path) -> list[str]:
    """Run every unit test in test_core_units in-process (so active patches apply); return the names that fail."""
    import inspect

    import test_core_units as units

    failed = []
    for name, fn in sorted(vars(units).items()):
        if not (name.startswith("test_") and callable(fn)):
            continue
        kwargs = {"tmp_path": tmp_path / name} if "tmp_path" in inspect.signature(fn).parameters else {}
        if kwargs:
            kwargs["tmp_path"].mkdir()
        try:
            fn(**kwargs)
        except AssertionError:
            failed.append(name)
    return failed


def _swap(mp, module, name, new):
    """Patch a function where it is defined and where the pipeline imported it."""
    orig = getattr(module, name)
    mp.setattr(module, name, new)
    if getattr(pipeline, name, None) is orig:
        mp.setattr(pipeline, name, new)
    return orig


def _tolerance_one_cent(mp):
    orig = inv.check_remit
    _swap(mp, inv, "check_remit", lambda r: [x for x in orig(r) if x.dollars > Decimal("0.01")])


MUTATIONS = {
    "invariant tolerance widened to $0.01": _tolerance_one_cent,
    "invariants skipped": lambda mp: _swap(mp, inv, "check_remit", lambda r: []),
    "EX10 threshold precedence lost": lambda mp: mp.setattr(rules, "THRESHOLD_CARCS", set()),
    "deposit window widened to +10 bd": lambda mp: mp.setattr(common, "WINDOW_BD", (-1, 10)),
    "deposit window narrowed to 0..+1 bd": lambda mp: mp.setattr(common, "WINDOW_BD", (0, 1)),
    "duplicate detection removed": lambda mp: mp.setattr(remit, "split_duplicates", lambda rs: (list(rs), [], [])),
    "EX09 downgraded to REVIEW": lambda mp: mp.setattr(rules, "DISPOSITION", {**rules.DISPOSITION, "EX09": "REVIEW"}),
    "EX05 downgraded to REVIEW": lambda mp: mp.setattr(rules, "DISPOSITION", {**rules.DISPOSITION, "EX05": "REVIEW"}),
    "check shapes capped at 1 item": lambda mp: mp.setattr(cash, "MAX_SHAPE_ITEMS", 1),
    "missing-field rule removed": lambda mp: _swap(mp, rules, "missing_field_rules", lambda live: []),
    "denial rules removed": lambda mp: _swap(mp, rules, "denial_rules", lambda live, payer_of: []),
}


@pytest.mark.parametrize("name", sorted(MUTATIONS))
def test_mutation_is_killed(tmp_path, monkeypatch, name):
    MUTATIONS[name](monkeypatch)
    graded = graded_failures(tmp_path)
    units = unit_suite_failures(tmp_path)
    print(f"{name}: graded failures {len(graded)}, unit failures {units}")
    assert graded or units, f"mutation survived: {name}"
