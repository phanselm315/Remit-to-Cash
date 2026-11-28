"""Human review screen and resolution log (D-039)."""

from __future__ import annotations

import json
import shutil

import pytest
from helpers import ROOT

from r2c.cli import main
from r2c.report.queue import load_run, queue_rows
from r2c.report.review import REASON_CODES, ReviewImportError, build_review, import_decisions

RUN = ROOT / "runs" / "release" / "dev"  # v1 release dev run: text-layer paper and 835s
INPUTS = ROOT / "golden" / "v1" / "dev"


@pytest.fixture(scope="module")
def page() -> str:
    return build_review(RUN, INPUTS)


@pytest.fixture()
def run_copy(tmp_path):
    dst = tmp_path / "run"
    shutil.copytree(RUN, dst, ignore=shutil.ignore_patterns("raw", "review.html", "resolutions.jsonl"))
    return dst


def _queue():
    outputs, narr, _ = load_run(RUN)
    return queue_rows(outputs, narr)


def test_every_queue_item_is_on_the_page_in_rank_order(page):
    ids = [r["ex_id"] for r in _queue()]
    positions = [page.index(f'data-id="{i}"') for i in ids]
    assert positions == sorted(positions) and len(ids) > 0


def test_a_cited_value_is_shown_with_its_source_text_highlighted(page):
    # dev-018 is a paper remit with a denial in the queue: its check number is cited from the printed line
    import re

    marks = re.findall(r"<mark>([^<]*)</mark>", page)
    assert marks, "no cited text highlighted"
    assert any("Check number:" in m for m in marks)


def test_the_page_is_self_contained():
    html = build_review(RUN, INPUTS)
    assert "<script src" not in html and "http://" not in html and "https://" not in html
    assert "localStorage" in html  # decisions are kept in the browser until exported


def test_document_text_is_escaped(run_copy):
    out = run_copy / "outputs" / "dev-016.json"
    d = json.loads(out.read_text(encoding="utf-8"))
    d["exceptions"].append(
        {
            "type": "EX12",
            "entity": "dev-016-r1|payer_name",
            "dollars_at_risk": "1.00",
            "disposition": "REVIEW",
            "rule_id": "EX12-missing",
            "detail": '<script>alert("x")</script>',
            "age_days": 1,
        }
    )
    out.write_text(json.dumps(d), encoding="utf-8")
    html = build_review(run_copy, INPUTS)
    assert '<script>alert("x")</script>' not in html
    assert "&lt;script&gt;alert(&quot;x&quot;)&lt;/script&gt;" in html


def _decision(item, **kw):
    kw.setdefault("ex_id", item)
    d = {
        "run_id": json.loads((RUN / "manifest.json").read_text())["run_id"],
        "action": "approve",
        "reason_code": "CONFIRMED",
        "corrected_value": None,
        "note": "",
        "reviewer": "Reviewer A",
        "decided_at": "2026-11-28T16:00:00+00:00",
    }
    d.update(kw)
    return json.dumps(d)


def test_valid_decisions_are_appended_and_never_rewritten(run_copy, tmp_path):
    first = _queue()[0]["ex_id"]
    f = tmp_path / "d.jsonl"
    f.write_text(_decision(first) + "\n", encoding="utf-8")
    s = import_decisions(f, run_copy)
    assert s["imported"] == 1 and s["by_action"]["approve"] == 1
    f.write_text(_decision(first, action="reject", reason_code="NOT_AN_EXCEPTION") + "\n", encoding="utf-8")
    s = import_decisions(f, run_copy)
    log = (run_copy / "resolutions.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(log) == 2  # both kept on record
    assert s["decided_items"] == 1 and s["by_action"]["reject"] == 1  # the later one counts
    rec = json.loads(log[0])
    assert rec["proposed_disposition"] and rec["reviewer"] == "Reviewer A" and rec["imported_at"]


@pytest.mark.parametrize(
    "kw, why",
    [
        ({"ex_id": "dev-999|EX01|nope"}, "not in this run's queue"),
        ({"action": "post"}, "action"),
        ({"reason_code": "BECAUSE"}, "reason_code"),
        ({"reviewer": " "}, "reviewer"),
        ({"action": "correct", "corrected_value": ""}, "corrected_value"),
        ({"reason_code": "OTHER", "note": ""}, "needs a note"),
        ({"decided_at": "yesterday"}, "ISO timestamp"),
        ({"run_id": "someone-else"}, "run_id"),
    ],
)
def test_an_invalid_decision_is_refused_and_nothing_is_written(run_copy, tmp_path, kw, why):
    f = tmp_path / "d.jsonl"
    good = _decision(_queue()[0]["ex_id"])
    f.write_text(good + "\n" + _decision(_queue()[1]["ex_id"], **kw) + "\n", encoding="utf-8")
    with pytest.raises(ReviewImportError, match=why):
        import_decisions(f, run_copy)
    assert not (run_copy / "resolutions.jsonl").exists()


def test_cli_import_refuses_with_exit_2(run_copy, tmp_path):
    f = tmp_path / "d.jsonl"
    f.write_text(_decision("nope") + "\n", encoding="utf-8")
    assert main(["review", "import", str(f), "--run", str(run_copy)]) == 2


def test_every_reason_code_is_explained_on_the_page(page):
    for code, meaning in REASON_CODES.items():
        assert code in page and meaning.split(";")[0] in page
