"""D-035: adjustment group codes misread by OCR.

Failure (dev runs v2-tune-floor40 to v2-004, tuned scans): Tesseract reads the printed adjustment code `CO-45` as
`co-45`, `CcO-45`, `Cco-45`, `CoO-45` and similar, even on light scans. The extractor's cite check requires the code
on the cited line exactly as `CO-45`, so the adjustment's cite fails, the line is short an adjustment, it does not
balance, and the item goes to review. Of 140 codes printed on the dev scans, 73 were read exactly.

Fix: after the confidence floor, a word shaped like letters-hyphen-1 to 3 digits whose letters collapse to a legal
group code (CO, PR, OA, PI) is printed as that code. A word read below the floor is still masked and is not
repaired: the digits in it are as uncertain as the letters. After the fix 91 of 140 are read exactly, none wrong.
"""

from __future__ import annotations

from r2c.extract.paper import Citer
from r2c.ingest.pdf_text import number_lines, repair_tokens


def test_ocr_group_code_variants_are_normalized():
    for seen in ("co-45", "CcO-45", "Cco-45", "CoO-45", "cCcOo-45", "cO-96", "Co-197"):
        out = repair_tokens(f"09/28/2026 97161 GP 1 135.00 104.99 104.99 {seen} 30.01", ocr=True)
        assert out.split()[-2] in ("CO-45", "CO-96", "CO-197"), (seen, out)
    assert repair_tokens("pR-2 12.00", ocr=True) == "PR-2 12.00"


def test_other_tokens_and_masked_words_are_untouched():
    line = "Patient account: PATIENT-0035 Patient control no: CLM-100035 GP-1 ab-45 ??-?? ???-??"
    assert repair_tokens(line, ocr=True) == line


def test_text_layer_is_not_changed():
    assert repair_tokens("co-45 30.01", ocr=False) == "co-45 30.01"


def test_adjustment_cite_passes_on_a_repaired_ocr_line():
    pages = [repair_tokens("09/28/2026 97161 GP 1 135.00 104.99 104.99 CcO-45 30.01", ocr=True)]
    lines = number_lines(pages)
    val, src, why = Citer("d", lines, pages).resolve({"value": "30.01", "line": 1, "quote": "30.01"}, "money", "CO-45")
    assert why is None and src.span is not None
