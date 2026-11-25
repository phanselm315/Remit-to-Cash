"""Provenance check: the cited span of a document's text layer must contain the value."""

from __future__ import annotations

import datetime as dt
import re

_MONTHS = {
    m: i
    for i, m in enumerate(["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], start=1)
}


def _norm_money(s: str) -> str | None:
    t = s.replace("$", "").replace(",", "").replace(" ", "").strip()
    neg = t.startswith("-") or (t.startswith("(") and t.endswith(")"))
    t = t.strip("-()")
    if re.fullmatch(r"\d+\.\d{2}", t):
        return ("-" if neg else "") + t
    return None


def _dates_in(s: str) -> set[str]:
    found: set[str] = set()
    for y, m, d in re.findall(r"(\d{4})-(\d{2})-(\d{2})", s):
        found.add(f"{y}-{m}-{d}")
    for m, d, y in re.findall(r"(\d{2})/(\d{2})/(\d{4})", s):
        found.add(f"{y}-{m}-{d}")
    for y, m, d in re.findall(r"(?<!\d)(\d{4})(\d{2})(\d{2})(?!\d)", s):
        found.add(f"{y}-{m}-{d}")
    for mon, d, y in re.findall(r"([A-Za-z]{3})[a-z]* (\d{1,2}),? (\d{4})", s):
        if mon.lower() in _MONTHS:
            try:
                found.add(dt.date(int(y), _MONTHS[mon.lower()], int(d)).isoformat())
            except ValueError:
                pass
    return found


def value_in_span(value: object, span_text: str, synonyms: dict[str, list[str]] | None = None) -> bool:
    """True when the span text supports the value: substring (case-insensitive), a domain synonym for a
    normalized code, or the same money amount or date."""
    v = str(value)
    if v and v.lower() in span_text.lower():
        return True
    if synonyms and any(s.lower() in span_text.lower() for s in synonyms.get(v, [])):
        return True
    if re.fullmatch(r"-?\d+\.\d{2}", v):
        for tok in re.findall(r"[-($]*[\d,]+\.\d{2}\)?", span_text):
            n = _norm_money(tok)
            if n is not None and (n == v or n.lstrip("-") == v.lstrip("-")):
                return True
        return False
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
        return v in _dates_in(span_text)
    return False


def check_cite(
    page_texts: list[str], page: int, span: tuple[int, int], value: object, synonyms: dict[str, list[str]] | None = None
) -> tuple[bool, str]:
    if page < 1 or page > len(page_texts):
        return False, f"page {page} out of range"
    text = page_texts[page - 1]
    s, e = span
    if not (0 <= s < e <= len(text)):
        return False, f"span {span} out of range"
    seg = text[s:e]
    return (value_in_span(value, seg, synonyms), seg)
