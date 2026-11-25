"""OCR for scanned paper remits (D-032).

Used only when a PDF has no text layer. Pages are rendered at 300 dpi and read with Tesseract. The result has the
same shape as a text layer: one string per page, one line per printed line, words separated by single spaces.

Confidence floor: a word Tesseract reads with confidence below `OCR_CONF_FLOOR` is printed with every letter and
digit replaced by `?`. The extractor treats a value containing `?` as unreadable, so it stays blank and the item goes
to a person (EX12, REVIEW). The pipeline never guesses through an uncertain read.
"""

from __future__ import annotations

import hashlib
import os
import re
import shutil
from functools import lru_cache
from pathlib import Path

from r2c.config import OCR_CONF_FLOOR, OCR_DPI

_DEFAULT_PATHS = [
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    os.path.expandvars(r"%LOCALAPPDATA%\Programs\Tesseract-OCR\tesseract.exe"),
]


class OcrUnavailable(RuntimeError):
    pass


def tesseract_cmd() -> str | None:
    cmd = os.environ.get("TESSERACT_CMD") or shutil.which("tesseract")
    if cmd:
        return cmd
    return next((p for p in _DEFAULT_PATHS if Path(p).is_file()), None)


def engine_info() -> dict:
    cmd = tesseract_cmd()
    version = None
    if cmd:
        import pytesseract

        pytesseract.pytesseract.tesseract_cmd = cmd
        try:
            version = str(pytesseract.get_tesseract_version())
        except Exception:
            version = None
    return {"engine": "tesseract", "version": version, "dpi": OCR_DPI, "conf_floor": OCR_CONF_FLOOR}


def _mask(word: str) -> str:
    return re.sub(r"[A-Za-z0-9]", "?", word)


def _page_text(img) -> str:
    import pytesseract

    data = pytesseract.image_to_data(img, config="--psm 6", output_type=pytesseract.Output.DICT)
    lines: dict[tuple[int, int, int], list[str]] = {}
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        if not word:
            continue
        conf = float(data["conf"][i])
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        lines.setdefault(key, []).append(word if conf >= OCR_CONF_FLOOR else _mask(word))
    return "\n".join(" ".join(ws) for _, ws in sorted(lines.items()))


@lru_cache(maxsize=256)
def _ocr_cached(digest: str, data: bytes) -> tuple[str, ...]:
    import pypdfium2 as pdfium
    import pytesseract

    cmd = tesseract_cmd()
    if not cmd:
        raise OcrUnavailable("scanned PDF needs OCR, and Tesseract is not installed (set TESSERACT_CMD)")
    pytesseract.pytesseract.tesseract_cmd = cmd
    doc = pdfium.PdfDocument(data)
    try:
        return tuple(_page_text(doc[i].render(scale=OCR_DPI / 72).to_pil().convert("L")) for i in range(len(doc)))
    finally:
        doc.close()


def ocr_pdf(data: bytes) -> list[str]:
    return list(_ocr_cached(hashlib.sha256(data).hexdigest(), data))
