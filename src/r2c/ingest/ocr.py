"""OCR for scanned paper remits (D-032).

Used only when a PDF has no text layer. Pages are rendered at 300 dpi and read with Tesseract. The result has the
same shape as a text layer: one string per page, one line per printed line, words separated by single spaces.

Confidence floor: a word Tesseract reads with confidence below `OCR_CONF_FLOOR` is printed with every letter and
digit replaced by `?`. The extractor treats a value containing `?` as unreadable, so it stays blank and the item goes
to a person (EX12, REVIEW). The pipeline never guesses through an uncertain read.
"""

from __future__ import annotations

import hashlib
import json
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
    return {
        "engine": "tesseract",
        "version": version,
        "dpi": OCR_DPI,
        "conf_floor": OCR_CONF_FLOOR,
        "column_gaps": GAP,
        "reread": REREAD,
    }


def _mask(word: str) -> str:
    return re.sub(r"[A-Za-z0-9]", "?", word)


# Word = (text, left, width) in page pixels.
Word = tuple[str, int, int]
_AMOUNT_COLUMNS = ("BILLED", "ALLOWED", "PAID")
_ROW_DATE = re.compile(r"^\d\d/\d\d/\d{4}$")
GAP = "--"


def mark_column_gaps(lines: list[list[Word]]) -> list[list[str]]:
    """Print `--` where a table row leaves an amount column empty (D-037 fix 2). Column centers come from the BILLED,
    ALLOWED and PAID header words on the page; a column counts as printed if any word, readable or not, has its
    center within half the narrowest column spacing of the column center. Only a dated row with exactly one of the
    three columns empty is marked. Without a header nothing is marked."""
    out = [[w for w, _, _ in ws] for ws in lines]
    centers: dict[str, float] | None = None
    for n, ws in enumerate(lines):
        names = {w.upper().strip(".,:;"): x + wd / 2 for w, x, wd in ws}
        if all(c in names for c in _AMOUNT_COLUMNS):
            centers = {c: names[c] for c in _AMOUNT_COLUMNS}
            continue
        if centers is None or not any(_ROW_DATE.match(w) for w, _, _ in ws[:3]):
            continue
        xs = sorted(centers.values())
        half = min(b - a for a, b in zip(xs, xs[1:], strict=False)) / 2
        mids = [x + wd / 2 for _, x, wd in ws]
        empty = [c for c in _AMOUNT_COLUMNS if not any(abs(m - centers[c]) < half for m in mids)]
        if len(empty) != 1:  # a table row prints at least two of the three amounts; anything else is not a row
            continue
        row = list(out[n])
        row.insert(sum(1 for m in mids if m < centers[empty[0]]), GAP)
        out[n] = row
    return out


# Second read of a word read below the cutoff that is shaped like an amount (D-037 fix 3): crop its box with a margin,
# enlarge it, read it as one word with digits and separators only, and keep it only if it parses as an amount at or
# above the same cutoff.
_AMOUNT_SHAPED = re.compile(r"^\$?[\d.,:\-]{3,}$")
_AMOUNT = re.compile(r"^\d{1,7}\.\d{2}$")
_REREAD_MARGIN_PX = 6
_REREAD_SCALE = 3.0
_REREAD_CHARS = "0123456789.,"
REREAD = {"margin_px": _REREAD_MARGIN_PX, "scale": _REREAD_SCALE, "chars": _REREAD_CHARS}  # recorded in manifests


def _reread(img, box: tuple[int, int, int, int]) -> tuple[str, float]:
    import pytesseract

    left, top, w, h = box
    m = _REREAD_MARGIN_PX
    crop = img.crop((max(0, left - m), max(0, top - m), left + w + m, top + h + m))
    crop = crop.resize((int(crop.width * _REREAD_SCALE), int(crop.height * _REREAD_SCALE)))
    cfg = f"--psm 7 -c tessedit_char_whitelist={_REREAD_CHARS}"
    d = pytesseract.image_to_data(crop, config=cfg, output_type=pytesseract.Output.DICT)
    words = [(d["text"][i].strip(), float(d["conf"][i])) for i in range(len(d["text"])) if d["text"][i].strip()]
    if len(words) != 1:
        return "", -1.0
    text, conf = words[0]
    return re.sub(r"(?<=\d),(?=\d{2}$)", ".", text), conf


_ID_PREFIX = re.compile(r"^(pcr|clm-|patient-)(.+)$", re.IGNORECASE)


def unmask_id(word: str) -> str | None:
    """An identifier read below the cutoff (D-038): recovered only when its sole problem is look-alike letters, which
    the identifier repair turns into exactly the identifier's shape. A word that already has the full shape stays
    masked, because then the uncertain characters are digits. The caller marks the result as repaired, so the
    one-ledger-claim rule applies (D-037)."""
    from r2c.ingest.pdf_text import repair_ids

    m = _ID_PREFIX.match(word.rstrip(".,;:_"))
    if not m:
        return None
    candidate = m.group(1).upper() + m.group(2)
    repaired, fixed = repair_ids(candidate)
    if len(fixed) != 1 or repaired not in fixed:
        return None
    return repaired


def _page_text(img, page: int = 1, log: list[dict] | None = None) -> str:
    import pytesseract

    data = pytesseract.image_to_data(img, config="--psm 6", output_type=pytesseract.Output.DICT)
    lines: dict[tuple[int, int, int], list[Word]] = {}
    for i, word in enumerate(data["text"]):
        word = (word or "").strip()
        if not word:
            continue
        conf = float(data["conf"][i])
        key = (data["block_num"][i], data["par_num"][i], data["line_num"][i])
        text = word if conf >= OCR_CONF_FLOOR else _mask(word)
        if conf < OCR_CONF_FLOOR and _AMOUNT_SHAPED.match(word) and sum(ch.isdigit() for ch in word) >= 2:
            box = (int(data["left"][i]), int(data["top"][i]), int(data["width"][i]), int(data["height"][i]))
            second, conf2 = _reread(img, box)
            accepted = bool(_AMOUNT.match(second)) and conf2 >= OCR_CONF_FLOOR
            if log is not None:
                log.append(
                    {
                        "page": page,
                        "first_read": word,
                        "first_conf": conf,
                        "text": second,
                        "conf": conf2,
                        "accepted": accepted,
                    }
                )
            if accepted:
                text = second
        elif conf < OCR_CONF_FLOOR and (recovered := unmask_id(word)) is not None:
            if log is not None:
                log.append(
                    {
                        "page": page,
                        "kind": "id",
                        "first_read": word,
                        "first_conf": conf,
                        "text": recovered,
                        "conf": conf,
                        "accepted": True,
                    }
                )
            text = recovered
        lines.setdefault(key, []).append((text, int(data["left"][i]), int(data["width"][i])))
    rows = mark_column_gaps([ws for _, ws in sorted(lines.items())])
    return "\n".join(" ".join(ws) for ws in rows)


@lru_cache(maxsize=256)
def _ocr_cached(digest: str, data: bytes) -> tuple[tuple[str, ...], str]:
    import pypdfium2 as pdfium
    import pytesseract

    cmd = tesseract_cmd()
    if not cmd:
        raise OcrUnavailable("scanned PDF needs OCR, and Tesseract is not installed (set TESSERACT_CMD)")
    pytesseract.pytesseract.tesseract_cmd = cmd
    doc = pdfium.PdfDocument(data)
    log: list[dict] = []
    try:
        texts = tuple(
            _page_text(doc[i].render(scale=OCR_DPI / 72).to_pil().convert("L"), i + 1, log) for i in range(len(doc))
        )
    finally:
        doc.close()
    return texts, json.dumps(log)  # the log is cached as text so callers cannot mutate it


def ocr_pdf(data: bytes) -> list[str]:
    return list(_ocr_cached(hashlib.sha256(data).hexdigest(), data)[0])


def ocr_rereads(data: bytes) -> list[dict]:
    """Every second read made while reading this PDF, accepted or not (D-037 fix 3)."""
    return json.loads(_ocr_cached(hashlib.sha256(data).hexdigest(), data)[1])
