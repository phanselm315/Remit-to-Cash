"""Turn a rendered paper remit PDF into a scanned copy: page images only, no text layer (golden set v2).

The scan prints exactly what the source printed, so a scanned twin reuses its source case's expected outputs.
Damage is seeded per document and fixed before any baseline run (docs/OCR_V2_PLAN.md): a small skew, blur,
speckle noise, a few stray marks, a light diagonal "COPY" watermark that crosses printed values, and either JPEG
artifacts or a fax-style black-and-white threshold. Output is deterministic for a given input and seed.
"""

from __future__ import annotations

import io
import random
import time

DPI = 200
LEVELS = ("light", "medium", "heavy")


def _damage(img, rng: random.Random, level: str):
    from PIL import Image, ImageDraw, ImageFilter, ImageFont

    w, h = img.size
    # watermark: light grey diagonal text over the page body
    mark = Image.new("L", img.size, 255)
    d = ImageDraw.Draw(mark)
    font = ImageFont.load_default(size=int(h / 9))  # Pillow's bundled font: same pixels on every machine
    d.text((w * 0.18, h * 0.38), "COPY", fill=200, font=font)
    mark = mark.rotate(rng.uniform(25, 40), fillcolor=255)
    img = Image.composite(img, mark, Image.eval(img, lambda p: 255 if p < 200 else 0))
    # stray marks
    d = ImageDraw.Draw(img)
    for _ in range({"light": 1, "medium": 3, "heavy": 6}[level]):
        x, y = rng.randrange(w), rng.randrange(h)
        d.line((x, y, x + rng.randint(-60, 60), y + rng.randint(-8, 8)), fill=rng.randint(60, 140), width=2)
    # skew
    img = img.rotate(
        rng.uniform(-1.0, 1.0) * {"light": 0.6, "medium": 1.0, "heavy": 1.6}[level],
        fillcolor=255,
        resample=Image.Resampling.BICUBIC,
    )
    # blur
    img = img.filter(ImageFilter.GaussianBlur({"light": 0.4, "medium": 0.7, "heavy": 0.9}[level]))
    # speckle noise. Calibrated on dev only (D-034): at the first settings (0.0005 / 0.0015 / 0.003 of pixels) speckle
    # alone decided the result (removing it raised medium scans from 74% to 97% of printed values read). Now light
    # reads about as well as an undamaged scan and each level down reads measurably worse (docs/OCR_V2_TUNING.md).
    px = img.load()
    for _ in range(int(w * h * {"light": 0.0001, "medium": 0.0005, "heavy": 0.001}[level])):
        px[rng.randrange(w), rng.randrange(h)] = rng.choice((0, 255))
    # finish: fax-style threshold for heavy, JPEG artifacts otherwise
    if level == "heavy":
        cut = rng.randint(150, 175)
        img = img.point(lambda p: 255 if p > cut else 0).convert("L")
    else:
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality={"light": 70, "medium": 45}[level])
        img = Image.open(io.BytesIO(buf.getvalue())).convert("L")
    return img


def scan_pdf(pdf: bytes, seed: int) -> tuple[bytes, str]:
    """Return (image-only PDF bytes, damage level)."""
    import pypdfium2 as pdfium

    rng = random.Random(seed)
    level = LEVELS[seed % len(LEVELS)]
    doc = pdfium.PdfDocument(pdf)
    pages = []
    for i in range(len(doc)):
        img = doc[i].render(scale=DPI / 72, grayscale=True).to_pil().convert("L")
        pages.append(_damage(img, rng, level))
    doc.close()
    out = io.BytesIO()
    fixed = time.strptime("2026-01-01", "%Y-%m-%d")  # no wall-clock dates: output must be reproducible
    pages[0].save(
        out,
        format="PDF",
        resolution=DPI,
        save_all=True,
        append_images=pages[1:],
        creationDate=fixed,
        modDate=fixed,
    )
    return out.getvalue(), level
