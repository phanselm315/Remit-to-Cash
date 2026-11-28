"""OCR path for scanned paper remits (D-032). Needs the Tesseract binary; skipped where it is not installed (the
release machine has it, and release.py runs the full suite)."""

from __future__ import annotations

import io
import shutil
from pathlib import Path

import pytest
from helpers import ROOT

from r2c import pipeline
from r2c.ingest.inventory import InventoryError
from r2c.ingest.ocr import _mask, ocr_pdf, tesseract_cmd
from r2c.ingest.pdf_text import page_texts

V2 = ROOT / "golden" / "v2" / "dev"
needs_tesseract = pytest.mark.skipif(tesseract_cmd() is None, reason="Tesseract not installed")


def test_low_confidence_words_are_masked_letter_by_letter():
    assert _mask("124.45") == "???.??"
    assert _mask("PCR00100712") == "???????????"
    assert _mask("CO-45") == "??-??"


@needs_tesseract
def test_scanned_pdf_is_read_through_ocr_with_the_printed_values():
    pdf = V2 / "dev-016-scan" / "inputs" / "remits" / "dev-016-r1.pdf"
    texts = page_texts(pdf)
    text = "\n".join(texts)
    assert texts and all(isinstance(t, str) for t in texts)
    for printed in ("107465", "226.31", "CLM-100035"):
        assert printed in text, printed
    # the grader and the extractor read the same text: OCR output after identifier repair (D-037) and numeric-token
    # repair (D-033)
    from r2c.ingest.pdf_text import repair_ids, repair_tokens

    assert texts == [repair_tokens(repair_ids(t)[0], ocr=True) for t in ocr_pdf(pdf.read_bytes())]
    assert "PCR00100712" in text  # an O-for-zero misread in this scan is repaired


@needs_tesseract
def test_scanned_bundle_passes_inventory(tmp_path):
    dst = tmp_path / "inputs"
    shutil.copytree(V2 / "dev-016-scan" / "inputs", dst)
    from r2c.ingest.inventory import take_inventory

    inv = take_inventory(dst)
    assert [p.suffix for p in inv.remits] == [".pdf"]


@needs_tesseract
def test_blank_scan_is_refused(tmp_path):
    from PIL import Image

    dst = tmp_path / "inputs"
    shutil.copytree(V2 / "dev-016-scan" / "inputs", dst)
    buf = io.BytesIO()
    Image.new("L", (1700, 2200), 255).save(buf, format="PDF", resolution=200)
    next((dst / "remits").glob("*.pdf")).write_bytes(buf.getvalue())
    with pytest.raises(InventoryError, match="OCR found no text"):
        pipeline.run_bundle(dst)


def test_without_tesseract_a_scan_is_refused_not_guessed(tmp_path, monkeypatch):
    import r2c.ingest.ocr as ocr

    monkeypatch.setattr(ocr, "tesseract_cmd", lambda: None)
    ocr._ocr_cached.cache_clear()
    dst = tmp_path / "inputs"
    shutil.copytree(V2 / "dev-016-scan" / "inputs", dst)
    with pytest.raises(InventoryError, match="Tesseract is not installed"):
        pipeline.run_bundle(dst)
    ocr._ocr_cached.cache_clear()


def test_v2_scanned_twins_reuse_their_source_expected_outputs():
    import json

    for twin in sorted(V2.glob("*-scan")):
        src = V2 / twin.name.removesuffix("-scan")
        a = json.loads((twin / "case.json").read_text())["expected"]
        b = json.loads((src / "case.json").read_text())["expected"]
        assert a == b, twin.name
    assert Path(V2).exists()
