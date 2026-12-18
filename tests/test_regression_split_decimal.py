"""Regression: an amount OCR split around its decimal point (dev run v3-002, G6 uncited value).

Failure: hold-016-scan line 58 printed `48 .00` (seen line: `09/25/2026 97112. GP 1 48 .00 37.20 37.20 CO-45 10.80`).
The model read 48.00, which is right, but the value is not printed as one token, so the cite failed and the item was
blocked.

Fix (same family as D-036): in OCR text only, a whole word of 1 to 7 digits, one space, then `.` and exactly two
digits, or the digits, `.`, one space and exactly two digits, is printed as one amount. A sentence end before a
number (`Paid. 12`), units next to an amount, dates and codes do not match.
"""

from __future__ import annotations

from r2c.extract.paper import Citer
from r2c.ingest.pdf_text import number_lines, repair_tokens

SEEN = "09/25/2026 97112. GP 1 48 .00 37.20 37.20 CO-45 10.80"


def test_split_decimal_is_joined():
    assert repair_tokens(SEEN, ocr=True) == "09/25/2026 97112. GP 1 48.00 37.20 37.20 CO-45 10.80"
    assert repair_tokens("Paid 177. 00 Patient resp 0.00", ocr=True) == "Paid 177.00 Patient resp 0.00"


def test_other_text_is_untouched():
    for line in (
        "09/25/2026 97112 GP 1 48.00 37.20 37.20 CO-45 10.80",
        "Paid. 12 claims on 10/05/2026",
        "units 3 .5 hours",
        "Check number: 107501 .",
        "Total 1,234.56 CO-45 PATIENT-0035",
    ):
        assert repair_tokens(line, ocr=True) == line, line


def test_text_layer_is_not_changed():
    assert repair_tokens("Paid 48 .00", ocr=False) == "Paid 48 .00"


def test_amount_cite_passes_on_the_repaired_line():
    pages = [repair_tokens(SEEN, ocr=True)]
    _, src, why = Citer("d", number_lines(pages), pages).resolve(
        {"value": "48.00", "line": 1, "quote": "48.00"}, "money"
    )
    assert why is None and src.span is not None
