"""D-037 fix 2: an amount column left blank on a scanned table row.

Failure (holdout-rc2, now dev case hold-014-scan): one line prints a charge and a paid amount but no allowed amount.
The OCR text carries no column position, so the line read `... 3 156.00 116.11 CO-45 39.89`, and the model put the
paid amount under allowed and left paid blank. That is a filled value (G4). The text-layer copy of the same page was
read correctly.

Fix: OCR returns a box for every word. The BILLED, ALLOWED and PAID header words give each amount column's center.
On a table row where nothing at all is printed inside an amount column, OCR text prints `--` in its place. The prompt
says `--` marks a blank column, and a value can never be cited to it. Any word in the column, even an unreadable one,
counts as printed, so a masked value is never turned into a gap.
"""

from __future__ import annotations

from helpers import ROOT

from r2c.extract.paper import Citer
from r2c.ingest import ocr
from r2c.ingest.pdf_text import number_lines, page_texts

HEADER = [
    ("DOS", 120, 60),
    ("CPT", 390, 60),
    ("MOD", 530, 60),
    ("UNITS", 780, 80),
    ("BILLED", 980, 90),
    ("ALLOWED", 1170, 110),
    ("PAID", 1440, 60),
    ("ADJUSTMENTS", 1580, 170),
]


def test_an_empty_amount_column_gets_a_gap_marker():
    row = [
        ("09/28/2026", 190, 90),
        ("97530", 410, 60),
        ("GP", 540, 30),
        ("3", 800, 10),
        ("156.00", 990, 70),
        ("116.11", 1430, 70),
        ("CO-45", 1560, 60),
        ("39.89", 1690, 60),
    ]
    out = ocr.mark_column_gaps([HEADER, row])
    assert " ".join(out[1]) == "09/28/2026 97530 GP 3 156.00 -- 116.11 CO-45 39.89"
    assert out[0] == [w for w, _, _ in HEADER]


def test_an_unreadable_word_in_the_column_is_not_a_gap():
    row = [
        ("09/28/2026", 190, 90),
        ("97530", 410, 60),
        ("GP", 540, 30),
        ("3", 800, 10),
        ("156.00", 990, 70),
        ("???.??", 1190, 70),
        ("116.11", 1430, 70),
        ("CO-45", 1560, 60),
        ("39.89", 1690, 60),
    ]
    assert "--" not in ocr.mark_column_gaps([HEADER, row])[1]


def test_without_a_header_nothing_is_marked():
    row = [("09/28/2026", 190, 90), ("156.00", 990, 70), ("116.11", 1430, 70)]
    assert ocr.mark_column_gaps([row]) == [["09/28/2026", "156.00", "116.11"]]


def test_the_scanned_page_shows_the_blank_allowed_column():
    pdf = ROOT / "golden" / "v3" / "dev" / "hold-014-scan" / "inputs" / "remits" / "hold-014-r1.pdf"
    assert "156.00 -- 116.11" in "\n".join(page_texts(pdf))


def test_a_value_cannot_be_cited_to_the_gap_marker():
    pages = ["09/28/2026 97530 GP 3 156.00 -- 116.11 CO-45 39.89"]
    lines = number_lines(pages)
    _, _, why = Citer("d", lines, pages).resolve({"value": "116.11", "line": 1, "quote": "--"}, "money")
    assert why is not None


def test_the_prompt_explains_the_gap_marker():
    prompt = (ROOT / "src" / "r2c" / "prompts" / "paper_extract_v1.md").read_text(encoding="utf-8")
    assert "`--`" in prompt


def test_a_dated_line_without_amounts_is_not_a_row():
    line = [("Check", 100, 80), ("date:", 200, 60), ("10/15/2026", 300, 120), ("Check", 700, 80), ("number:", 800, 90)]
    assert ocr.mark_column_gaps([HEADER, line])[1] == [w for w, _, _ in line]
