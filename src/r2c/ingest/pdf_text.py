"""PDF text layer (spec section 4, step 3). Character offsets cited by the extractor index into these strings, so the
text is read exactly as the provenance check reads it: pdfplumber's default `extract_text()` per page."""

from __future__ import annotations

import io
from dataclasses import dataclass
from pathlib import Path


def page_texts(pdf_path: Path) -> list[str]:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf_path.read_bytes())) as doc:
        return [p.extract_text() or "" for p in doc.pages]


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
