"""Regression: a right value printed on the cited line loses its cite because the model's quote cleaned up OCR damage
in the label around the value (dev run v3-002, G6 uncited values).

The OCR lines below are copied from run v3-002's extraction inputs. In each, the value is printed intact as a whole
token on the line the model cited, but the quote does not occur verbatim ("Patient account:" against "??????? account:",
"Billed" against "Bilied", "Status:" against "Status;", "Pt Acct:" against "pt Acct:"). The quote is only a hint: the
cite must still be a span of the cited line that contains the value, so a value that is not printed on the line
(OCR "CKECK" for CHK, or a misread amount) still fails, and its item stays blocked.
"""

from __future__ import annotations

from r2c.extract.paper import Citer
from r2c.ingest.pdf_text import number_lines

CASES = [
    # (OCR line, value, kind, the model's quote)
    (
        "??????? account: PATIENT-0046 Patient control no: CLM-100046 Payer claim no: PCR00100866 ??",
        "PATIENT-0046",
        "str",
        "Patient account: PATIENT-0046",
    ),
    (
        "??????? account: PATIENT-0069 Patient control no: CLM-100069 Payer claim no: PCR00101220 _*",
        "PATIENT-0069",
        "str",
        "Patient account: PATIENT-0069",
    ),
    (
        "pt Acct: PATIENT-5034 Pt Ctrl: CLM-500034 CLAIM REF: PCR00500675 . .",
        "PATIENT-5034",
        "str",
        "Pt Acct: PATIENT-5034",
    ),
    ("????? totals Bilied 250.00 Paid 177.00 Patient resp 0.06", "250.00", "money", "Billed 250.00"),
    ("\" Status; PAID ' Service date: 10/05/2026 ~ ;", "paid", "status", "Status: PAID"),
]


def resolve(line: str, value: str, kind: str, quote: str):
    pages = [line]
    c = Citer("d", number_lines(pages), pages)
    val, src, why = c.resolve({"value": value, "line": 1, "quote": quote}, kind)
    return c, val, src, why


def test_value_printed_on_the_cited_line_is_cited_when_the_quote_drifted():
    for line, value, kind, quote in CASES:
        c, val, src, why = resolve(line, value, kind, quote)
        assert why is None and src.span is not None, (value, why)
        s, e = src.span
        seg = c.pages[0][s:e]
        assert str(val).lower() in seg.lower() or seg == f"{val:.2f}", (value, seg)


def test_value_not_printed_on_the_cited_line_still_fails():
    for line, value, kind, quote in (
        ("Payment ??????: CKECK", "CHK", "str", "CKECK"),
        ("Payment method: CHECE", "CHK", "str", "Payment method: CHECE"),
        ("????? totals Bilied 250.00 Paid 177.00 Patient resp 0.06", "257.00", "money", "Billed 257.00"),
        ("09/25/2026 97112. GP 1 48 .00 37.20 37.20 CO-45 10.80", "48.00", "money", "48 .00"),
        ("??????? account: PATIENT-0046 Patient control no: CLM-100046", "PATIENT-0048", "str", "PATIENT-0048"),
    ):
        _, _, src, why = resolve(line, value, kind, quote)
        assert why is not None and src.span is None, (value, src)


def test_value_inside_a_longer_token_is_not_a_cite():
    # "50.00" is inside "250.00": not a whole token, so it is not the printed value
    _, _, src, why = resolve("????? totals Bilied 250.00 Paid 177.00", "50.00", "money", "Billed 50.00")
    assert why is not None and src.span is None
