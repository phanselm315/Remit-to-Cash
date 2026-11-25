"""Phase 4 fix 1 regression: multi-token modifier cites (dev-029, runs 001/002).

Failure: for a row printing `97140 GP 59`, the model returned the right value `GP 59` but quoted only `GP`. The span
check needs every modifier in the span, so a correct value was raised as EX12-cite (BLOCK). Separately, the substring
check let a span `GP 59` "contain" a wrong modifier `5`.

Fix: for modifiers the verified span is located by code as the value's printed form (codes separated by spaces, as
whole tokens) on the line the model cited; the model's quote is only a hint. Every modifier must still be in the
span as a whole token, and a value that is not printed on the cited line still fails (recorded response below).
"""

from __future__ import annotations

from helpers import GOLDEN

from r2c.extract.paper import Citer
from r2c.ingest.pdf_text import number_lines, page_texts

PDF = GOLDEN / "dev" / "dev-029" / "inputs" / "remits" / "dev-029-r1.pdf"


def citer() -> Citer:
    pages = page_texts(PDF)
    return Citer("dev-029-r1", number_lines(pages), pages)


def span_text(c: Citer, src) -> str:
    s, e = src.span
    return c.pages[src.page - 1][s:e]


def test_fixture_lines_are_what_the_failure_saw():
    c = citer()
    assert " 97140 GP 59 1 42.00 " in c.by_id[13].text
    assert " 97140 GP 3 126.00 " in c.by_id[30].text


def test_partial_quote_of_a_printed_multi_token_modifier_is_verified_on_the_full_span():
    # the run-002 failure shape: right value, right line, quote covers only the first modifier
    c = citer()
    val, src, why = c.resolve({"value": "GP 59", "line": 13, "quote": "GP"}, "modifiers")
    assert why is None, why
    assert val == ["GP", "59"] and span_text(c, src) == "GP 59"


def test_value_not_printed_on_the_cited_line_still_fails():
    # recorded from a dev-029 call (2026-11-25): value carried onto a row that prints only GP
    c = citer()
    val, src, why = c.resolve({"value": "GP 59", "line": 30, "quote": "GP"}, "modifiers")
    assert why is not None and src.span is None and val == ["GP", "59"]


def test_a_modifier_must_be_a_whole_token_in_the_span():
    # `5` is inside `59` but is not a printed modifier: never verified
    c = citer()
    _, src, why = c.resolve({"value": "GP 5", "line": 13, "quote": "GP 59"}, "modifiers")
    assert why is not None and src.span is None


def test_single_modifier_and_quote_hint_still_work():
    c = citer()
    _, src, why = c.resolve({"value": "GP", "line": 30, "quote": "GP"}, "modifiers")
    assert why is None and span_text(c, src) == "GP"
