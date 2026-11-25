"""v2 targeted change 2 (D-033): repair numeric tokens before the extractor reads them and the cite check verifies them.

Failures:
- v1 holdout, hold-013: a vertical "COPY" watermark put a letter inside a printed amount in the PDF text layer
  (`3Y7.53` for 37.53). The model left the allowed amount blank; the claim went to REVIEW instead of AUTO_CLEAR.
- v2 dev baseline: OCR read a payer claim number `PCR00100712` as `PCRO0100712` with full confidence, and amounts
  such as `1O4.99` show the same letter-for-digit confusion.

Fix: watermark letters (C, O, P, Y) sitting between digits of a number are removed from a text layer; in OCR text,
O/o and I/l inside digit runs are read as 0 and 1, and an O between a letter prefix and a run of digits is read as 0.
"""

from __future__ import annotations

from reportlab.pdfgen import canvas

from r2c.ingest.pdf_text import page_texts


def test_watermark_letter_inside_an_amount_is_removed_from_the_text_layer(tmp_path):
    pdf = tmp_path / "wm.pdf"
    c = canvas.Canvas(str(pdf))
    c.drawString(40, 700, "10/14/2026 97110 GP 1 45.00 3Y7.53 37.53 CO-45 7.47")
    c.drawString(40, 680, "Claim totals Billed 45.00 Paid 37.53 Patient resp 0.00")
    c.save()
    text = page_texts(pdf)[0]
    assert "45.00 37.53 37.53 CO-45 7.47" in text
    assert "CO-45" in text and "97110 GP" in text  # ordinary letters next to numbers are untouched


def test_ocr_letter_for_digit_confusions_are_corrected():
    from r2c.ingest.pdf_text import repair_tokens  # added by the fix

    assert repair_tokens("Payer claim no: PCRO0100712", ocr=True) == "Payer claim no: PCR00100712"
    assert repair_tokens("09/28/2026 97161 GP 1 135.00 1O4.99 104.99", ocr=True).endswith("104.99 104.99")
    assert repair_tokens("Check number: 1O7l65", ocr=True) == "Check number: 107165"
    assert repair_tokens("Status: PAID CO-45 PATIENT-0035 CLM-100035", ocr=True) == (
        "Status: PAID CO-45 PATIENT-0035 CLM-100035"
    )
