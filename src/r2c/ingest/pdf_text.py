"""PDF text layer (spec section 4, step 3). Character offsets cited by the extractor index into these strings, so the
text is read exactly as the provenance check reads it: pdfplumber's default `extract_text()` per page. A scanned PDF
with no text layer is read through OCR instead (`r2c.ingest.ocr`, D-032), and the same strings are what the
extractor sees and what the cite check verifies against."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path


def page_texts(pdf_path: Path) -> list[str]:
    import pdfplumber

    data = pdf_path.read_bytes()
    with pdfplumber.open(io.BytesIO(data)) as doc:
        texts = [p.extract_text() or "" for p in doc.pages]
    if texts and not any(t.strip() for t in texts):
        from r2c.ingest.ocr import ocr_pdf

        return ocr_pdf(data)
    return texts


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
