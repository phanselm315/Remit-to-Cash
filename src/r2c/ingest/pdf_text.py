"""PDF text layer (spec section 4, step 3). Character offsets cited by the extractor index into these strings, so the
text is read exactly as the provenance check reads it: pdfplumber's default `extract_text()` per page. A scanned PDF
with no text layer is read through OCR instead (`r2c.ingest.ocr`, D-032), and the same strings are what the
extractor sees and what the cite check verifies against."""

from __future__ import annotations

import io
import re
from dataclasses import dataclass
from pathlib import Path

_WATERMARK_IN_NUMBER = re.compile(r"(?<=\d)[CPYO](?=[\d.,])")  # a "COPY" watermark letter between digits
_OCR_FIXES = [
    (re.compile(r"(?<=\d)[CPY](?=[\d.,])"), ""),  # watermark letter read into a number
    (re.compile(r"(?<=\d)[Oo](?=[\d.,])"), "0"),  # O for zero inside a digit run
    (re.compile(r"(?<=\d)[Il](?=[\d.,])"), "1"),  # I or l for one inside a digit run
    (re.compile(r"(?<=[A-Z]{2})O(?=\d{4,})"), "0"),  # PCRO0100712: O between a letter prefix and a digit run
]


# An adjustment code read by OCR with stray case or doubled letters (co-45, CcO-45, CoO-45): letters, hyphen, 1 to 3
# digits as a whole word. Masked words (`??-??`) contain no letters and never match. (D-035)
_OCR_CODE = re.compile(r"(?<!\S)([^\W\d_]{1,6})-(\d{1,3})(?=[^\w-]|$)")
_GROUP_CODES = {"co": "CO", "pr": "PR", "oa": "OA", "pi": "PI"}
# A decimal point read as a comma, hyphen or colon inside an amount: 181-55, 71,94, 0:00, "84, 00". The whole word is
# 1 to 7 digits, the separator, exactly two digits; trailing punctuation is allowed. 1,234.56, dates, CO-45 and
# PATIENT-0035 do not match. (D-036)
_OCR_DECIMAL = re.compile(r"(?<!\S)(\$?\d{1,7})(?:[,:-]|, )(\d{2})(?=[.,;:]?(?:\s|$))")


def _group_code(m: re.Match[str]) -> str:
    letters = re.sub(r"(.)\1+", r"\1", m.group(1).lower())  # CcO -> cco -> co
    code = _GROUP_CODES.get(letters)
    return f"{code}-{m.group(2)}" if code else m.group(0)


def repair_tokens(text: str, ocr: bool) -> str:
    """Repair numeric tokens before the extractor reads them and the cite check verifies them (D-033, change 2).
    A text layer only loses watermark letters that sit between digits. OCR text also gets letter-for-digit confusions
    inside digit runs corrected, adjustment group codes normalized (D-035), and misread decimal points in amounts
    restored (D-036). Ordinary words next to numbers (`GP 59`, `PATIENT-0035`) are untouched."""
    rules = _OCR_FIXES if ocr else [(_WATERMARK_IN_NUMBER, "")]
    prev = None
    while prev != text:  # repeat so runs like "1OO4" are fully repaired
        prev = text
        for rx, sub in rules:
            text = rx.sub(sub, text)
    if not ocr:
        return text
    return _OCR_DECIMAL.sub(r"\1.\2", _OCR_CODE.sub(_group_code, text))


def page_texts(pdf_path: Path) -> list[str]:
    import pdfplumber

    data = pdf_path.read_bytes()
    with pdfplumber.open(io.BytesIO(data)) as doc:
        texts = [p.extract_text() or "" for p in doc.pages]
    if texts and not any(t.strip() for t in texts):
        from r2c.ingest.ocr import ocr_pdf

        return [repair_tokens(t, ocr=True) for t in ocr_pdf(data)]
    return [repair_tokens(t, ocr=False) for t in texts]


@dataclass(frozen=True)
class TextLine:
    line_id: int  # global across pages, 1-based
    page: int  # 1-based
    start: int  # character offset of the line's first character in its page text
    text: str


def number_lines(pages: list[str]) -> list[TextLine]:
    out: list[TextLine] = []
    n = 0
    for pno, text in enumerate(pages, start=1):
        pos = 0
        for raw in text.split("\n"):
            n += 1
            out.append(TextLine(n, pno, pos, raw))
            pos += len(raw) + 1
    return out


def render_numbered(lines: list[TextLine]) -> str:
    parts: list[str] = []
    page = 0
    for ln in lines:
        if ln.page != page:
            page = ln.page
            parts.append(f"=== page {page} ===")
        parts.append(f"L{ln.line_id}: {ln.text}")
    return "\n".join(parts)
