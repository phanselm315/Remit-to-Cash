"""Blank-value sweep (D-034): every cited field a paper extraction can leave blank, blanked in turn.

Failure (v2 dev run v2-002): 10 of 15 scanned cases produced output that failed the schema, because a claim whose
payer claim number OCR could not read was written into `claim_links` with a null reference. It was the second
missing-value failure after D-033 change 1, so instead of patching one path, this test walks all of them: for each
cited field in real extraction responses (four text-layer dev cases saved from v2-002: one claim, a denial, three
remits, a provider-level adjustment), the field is blanked everywhere it appears and the bundle is run.

Each run must finish with schema-valid output, raise an EX12 for the blank, and auto-clear no claim payment on the
remit that carries the blank. Unreadable values written with `?` (the OCR mask) are swept the same way.
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
from helpers import GOLDEN

from r2c import pipeline
from r2c.extract.paper import PaperExtractor
from r2c.extract.spend import SpendLedger

FIX = Path(__file__).parent / "fixtures" / "blank_sweep"
RESPONSES = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIX.glob("*.json"))}
CASES = sorted({doc.rsplit("-r", 1)[0] for doc in RESPONSES})


def cited_paths(d, pre=()):
    if isinstance(d, dict):
        if {"value", "line", "quote"} <= set(d):
            yield pre
            return
        for k, x in d.items():
            yield from cited_paths(x, pre + (k,))
    elif isinstance(d, list):
        for x in d:
            yield from cited_paths(x, pre + ("*",))


def blank(d, pat, mode):
    if not pat:
        d.update({"value": None, "line": None, "quote": None} if mode == "blank" else {"value": "1?.?3"})
        return
    head, rest = pat[0], pat[1:]
    for x in d if head == "*" else [d[head]]:
        blank(x, rest, mode)


def sweep_params():
    for case in CASES:
        docs = [v for k, v in RESPONSES.items() if k.startswith(case + "-")]
        for pat in sorted({p for v in docs for p in cited_paths(v)}):
            yield pytest.param(case, pat, "blank", id=f"{case}:{'.'.join(pat)}")
    for pat in sorted(set(cited_paths(RESPONSES["dev-029-r1"]))):
        yield pytest.param("dev-029", pat, "unreadable", id=f"dev-029:{'.'.join(pat)}:unreadable")


def run(tmp_path, case, docs):
    class Call:
        def __call__(self, system, user, schema):
            doc = user.split("Document ", 1)[1].split(".pdf", 1)[0]
            return copy.deepcopy(docs[doc]), {"input_tokens": 1, "output_tokens": 1, "stop_reason": "end_turn"}

    ex = PaperExtractor(Call(), "claude-haiku-5-5", SpendLedger(tmp_path / "l.jsonl", 20.0), 32000, "medium")
    return pipeline.run_bundle(GOLDEN / "dev" / case / "inputs", extract_paper=ex).model_dump(mode="json")


@pytest.mark.parametrize("case,pat,mode", list(sweep_params()))
def test_a_blank_value_never_crashes_and_never_auto_clears(tmp_path, case, pat, mode):
    docs = {k: copy.deepcopy(v) for k, v in RESPONSES.items() if k.startswith(case + "-")}
    for v in docs.values():
        blank(v, pat, mode)
    out = run(tmp_path, case, docs)

    leaf = pat[-1]
    ex12 = [e for e in out["exceptions"] if e["type"] == "EX12" and e["entity"].split("|")[0] in docs]
    assert any(leaf in e["entity"] for e in ex12), f"no EX12 for blank {'.'.join(pat)}"
    cleared = [
        k for k, d in out["dispositions"]["claim_payments"].items() if d == "AUTO_CLEAR" and k.split("|")[0] in docs
    ]
    assert cleared == [], f"auto-cleared with {'.'.join(pat)} blank: {cleared}"


def test_a_blank_claim_level_adjustment_amount_is_raised(tmp_path):
    # no saved paper response has a claim-level adjustment, so one is added with an unreadable amount
    docs = {"dev-016-r1": copy.deepcopy(RESPONSES["dev-016-r1"])}
    docs["dev-016-r1"]["claims"][0]["claim_adjustments"] = [
        {"group": "CO", "carc": "45", "amount": {"value": None, "line": None, "quote": None}}
    ]
    out = run(tmp_path, "dev-016", docs)
    ex12 = {e["entity"] for e in out["exceptions"] if e["type"] == "EX12"}
    assert "dev-016-r1|PCR00100712|adj1.amount" in ex12
    assert out["dispositions"]["claim_payments"]["dev-016-r1|PCR00100712"] == "REVIEW"
