"""D-036: a decimal point misread by OCR inside an amount.

Failure (dev run v2-004): 8 of the 12 uncited values were amounts OCR printed with the decimal point read as a comma,
hyphen or colon (`71,94`, `Paid 181-55`, `Patient resp 0:00`, `84, 00`). The model read the amount correctly, but
the cite check requires the value as printed, so the cite failed and the item was blocked.

Fix: in OCR text only, a whole word of 1 to 7 digits, then `,` `-` or `:` (optionally followed by one space), then
exactly two digits, is printed with a decimal point. A thousands separator (`1,234.56`), a date (`10/13/2026`,
`2026-11-03`), an adjustment code (`CO-45`) and an identifier (`PATIENT-0035`) do not match.
"""

from __future__ import annotations

from r2c.extract.paper import Citer
from r2c.ingest.pdf_text import number_lines, repair_tokens


def test_misread_decimal_points_are_repaired():
    cases = {
        "09/15/2026 97112 GP 2 96.00 71,94 71.94 CO-45 24.06": "09/15/2026 97112 GP 2 96.00 71.94 71.94 CO-45 24.06",
        "Claim totals Billed 239.00 Paid 181-55 Patient resp 0.00": "Claim totals Billed 239.00 Paid 181.55 Patient resp 0.00",
        "Patient resp 0:00": "Patient resp 0.00",
        "97240 ?? ? 84, 00 67.54": "97240 ?? ? 84.00 67.54",
        "Paid 344,95.": "Paid 344.95.",
    }
    for seen, want in cases.items():
        assert repair_tokens(seen, ocr=True) == want, seen


def test_other_numbers_are_untouched():
    line = "Total 1,234.56 date 10/13/2026 2026-11-03 CO-45 PR-2 PATIENT-0035 CLM-100035 units 3 12 page 1-2"
    assert repair_tokens(line, ocr=True) == line


def test_text_layer_is_not_changed():
    assert repair_tokens("Paid 181-55", ocr=False) == "Paid 181-55"


def test_amount_cite_passes_on_a_repaired_ocr_line():
    pages = [repair_tokens("Claim totals Billed 239.00 . Paid 181-55 Patient resp 0-00", ocr=True)]
    lines = number_lines(pages)
    citer = Citer("d", lines, pages)
    for value, quote in (("181.55", "Paid 181.55"), ("0.00", "Patient resp 0.00")):
        _, src, why = citer.resolve({"value": value, "line": 1, "quote": quote}, "money")
        assert why is None and src.span is not None, (value, why)
