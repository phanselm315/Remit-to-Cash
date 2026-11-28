"""D-037 fix 3: amounts OCR read below the confidence cutoff.

Failure (holdout-rc2, now dev case hold-015-scan): OCR read two line paid amounts below the cutoff, so they were masked
and the extractor left them blank. A balancing check skips a blank input (D-033), so the claim's R2 violation was never
raised (G3).

Fix: a word below the cutoff that is shaped like an amount (digits and separators) gets one second read. The word's
box is cropped, enlarged, and read as a single word with digits and separators only. The second read is kept only if
it parses as an amount and its confidence clears the same cutoff; otherwise the word stays masked. Every second read
is logged with the run's raw model responses.

On the v3 dev scans this recovered 21 of 70 masked amount-shaped words. Each was checked against the source PDF's word
at the same position on the page, and none was wrong.
"""

from __future__ import annotations

from helpers import ROOT

from r2c.ingest import ocr
from r2c.ingest.pdf_text import page_texts

PDF = ROOT / "golden" / "v3" / "dev" / "hold-015-scan" / "inputs" / "remits" / "hold-015-r1.pdf"


def test_masked_paid_amounts_are_recovered_by_the_second_read():
    # each row prints allowed and paid; the paid amount was the masked one
    text = "\n".join(page_texts(PDF))
    assert "104.80 104.80" in text
    assert "64.49 64.49" in text


def test_every_accepted_second_read_is_logged_with_its_confidence():
    from r2c.config import OCR_CONF_FLOOR

    log = ocr.ocr_rereads(PDF.read_bytes())
    kept = {r["text"] for r in log if r["accepted"]}
    assert {"104.80", "64.49"} <= kept
    assert all(r["conf"] >= OCR_CONF_FLOOR for r in log if r["accepted"])
    assert all({"page", "first_read", "first_conf", "text", "conf", "accepted"} <= set(r) for r in log)
