"""D-038 (option A): identifiers OCR read below the confidence cutoff.

Failure (dev run v3-001, case dev-026-scan): OCR read the payer claim number `PCR00101072` as `PCROO101072` below the
cutoff, so it was masked. The claim was keyed by position (`?2`), and its R2 violation could not be paired with the
expected one (G3).

Fix: a masked word that starts with a known identifier prefix is unmasked only when its sole problem is look-alike
letters in the digit part, which the identifier repair (D-037 fix 1) turns into exactly the identifier's shape. A
word that already has the full shape but was read with low confidence stays masked: its digits are uncertain (on dev,
`CLM-200077` for `CLM-100077`). A recovered identifier counts as repaired, so the one-ledger-claim rule applies.

A digits-only second read was tried first. It returned the right characters with zero confidence, so it could not
clear the cutoff.

On the v3 dev scans, 13 masked identifiers are recovered this way. Each matches the source PDF's word at the same
position, and none is wrong.
"""

from __future__ import annotations

from helpers import ROOT

from r2c.ingest import ocr
from r2c.ingest.pdf_text import read_pdf


def test_a_masked_identifier_with_look_alike_letters_is_recovered():
    assert ocr.unmask_id("PCROO101072") == "PCR00101072"
    assert ocr.unmask_id("pcro0101113") == "PCR00101113"
    assert ocr.unmask_id("PCROQ101220.") == "PCR00101220"


def test_a_low_confidence_identifier_with_uncertain_digits_stays_masked():
    assert ocr.unmask_id("CLM-200077") is None  # full shape already: nothing to repair, digits uncertain
    assert ocr.unmask_id("PATIENT~-0067") is None
    assert ocr.unmask_id("Patient") is None


def test_the_scanned_claim_number_is_read_and_marked_repaired():
    pdf = read_pdf(ROOT / "golden" / "v3" / "dev" / "dev-026-scan" / "inputs" / "remits" / "dev-026-r1.pdf")
    assert "Payer claim no: PCR00101072" in "\n".join(pdf.texts)
    assert "PCR00101072" in pdf.repaired_ids
