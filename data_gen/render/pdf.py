"""Render a world remittance as a paper remittance advice PDF with a real text layer.

Degradation (`ocr_degraded`) changes presentation only: label wording, date and money formats, spacing noise,
a watermark, and a slight page skew. Values are unchanged so the expected extraction stays the world's values.
"""

from __future__ import annotations

import datetime as dt
import io
import random
from decimal import Decimal

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

from data_gen.truth.world import Remit

LEFT, TOP, BOTTOM, LINE = 40, 750, 60, 13


def _money(x: Decimal | None, degraded: bool, rng: random.Random, dollar: bool = False) -> str:
    if x is None:
        return ""
    s = f"{abs(x):,.2f}"
    if degraded and rng.random() < 0.5:
        s = s.replace(",", "")
    if dollar:
        s = "$" + s
    if x < 0:
        s = "-" + s
    return s


def _date(d: dt.date, degraded: bool, rng: random.Random) -> str:
    if degraded:
        return rng.choice([d.strftime("%b %d, %Y"), d.strftime("%m/%d/%Y"), d.strftime("%Y-%m-%d")])
    return d.strftime("%m/%d/%Y")


class _Writer:
    def __init__(self, c: canvas.Canvas, r: Remit, degraded: bool, rng: random.Random, multi_page: bool):
        self.c, self.r, self.deg, self.rng = c, r, degraded, rng
        self.y = TOP
        self.page = 1
        self.bottom = 300 if multi_page else BOTTOM  # force continuation for multi-page tables
        self._start_page()

    def _start_page(self) -> None:
        if self.deg:
            self.c.saveState()
            self.c.setFont("Helvetica-Bold", 40)
            self.c.setFillGray(0.85)
            self.c.translate(300, 400)
            self.c.rotate(35)
            self.c.drawCentredString(0, 0, "COPY")
            self.c.restoreState()
            self.c.rotate(0.4)
        self.c.setFont("Courier", 8.5)
        self.y = TOP

    def text(self, s: str, bold: bool = False, size: float = 8.5) -> None:
        if self.y < self.bottom:
            self.new_page()
        if self.deg and self.rng.random() < 0.3:
            s = s.replace(": ", ":   ")
        self.c.setFont("Courier-Bold" if bold else "Courier", size)
        self.c.drawString(LEFT, self.y, s)
        self.y -= LINE

    def new_page(self) -> None:
        self.c.setFont("Courier", 7)
        self.c.drawString(LEFT, 40, f"Page {self.page} - continued on next page")
        self.c.showPage()
        self.page += 1
        self._start_page()
        self.text(f"{self.r.payer_name} - Remittance advice (continued)", bold=True)
        self.y -= 4


def render_pdf(r: Remit, seed: int) -> bytes:
    rng = random.Random(seed)
    deg = bool(r.render.get("degraded"))
    multi = bool(r.render.get("multi_page"))
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter, invariant=1)
    c.setTitle("Remittance advice (synthetic)")
    w = _Writer(c, r, deg, rng, multi)

    L = {  # label variants
        "title": rng.choice(["Explanati0n of Benefits / Provider Remittance", "PROVIDER  REMITTANCE  ADVICE"])
        if deg
        else "Provider Remittance Advice / Explanation of Benefits",
        "check": rng.choice(["Chk #", "CHECK NUMBER", "Check No."]) if deg else "Check number",
        "date": rng.choice(["Chk Dt", "Issue date", "PAYMENT DATE"]) if deg else "Check date",
        "total": rng.choice(["TOTAL PAID THIS CHECK", "Amt of payment", "Net payment"]) if deg else "Total payment",
        "acct": rng.choice(["Pt Acct", "PATIENT ACCOUNT"]) if deg else "Patient account",
        "ctrl": rng.choice(["Pt Ctrl", "Your claim #", "PATIENT CONTROL NO"]) if deg else "Patient control no",
        "ref": rng.choice(["ICN", "Payer claim #", "CLAIM REF"]) if deg else "Payer claim no",
    }
    w.text(r.payer_name, bold=True, size=11)
    w.text(L["title"], bold=True)
    w.text("SYNTHETIC DOCUMENT - FICTIONAL PAYER AND PROVIDER - NOT A REAL REMITTANCE")
    w.y -= 4
    w.text(f"Payee: {r.payee_name}")
    w.text(f"Payee NPI: {r.payee_npi}")
    w.text(f"{L['check']}: {r.trace_number or ''}")
    w.text(f"{L['date']}: {_date(r.payment_date, deg, rng)}")
    w.text(f"Payment method: {'CHECK' if r.method == 'CHK' else 'EFT'}")
    if r.render.get("second_check"):
        w.text(f"Payment issued in two checks: {r.trace_number or ''} and {r.render['second_check']}")
    w.y -= 6
    header = "DOS         CPT    MOD        UNITS    BILLED   ALLOWED      PAID  ADJUSTMENTS (GRP-CARC AMT)"
    status_word = {"paid": "PAID", "denied": "DENIED", "reversal": "REVERSAL"}
    for cp in r.claims:
        if w.y < w.bottom + 6 * LINE:
            w.new_page()
        w.text(
            f"{L['acct']}: {cp.patient_acct}   {L['ctrl']}: {cp.patient_ctrl_no or ''}   "
            f"{L['ref']}: {cp.payer_claim_ref}",
            bold=True,
        )
        w.text(f"Status: {status_word[cp.status]}   Service date: {_date(cp.dos_from, deg, rng)}")
        w.text(header)
        for lp in cp.lines:
            mods = " ".join(lp.modifiers)
            adj = "  ".join(f"{a.group}-{a.carc} {_money(a.amount, deg, rng)}" for a in lp.adjs)
            gap = "   " if not deg else " " * rng.randint(1, 5)
            w.text(
                f"{_date(lp.dos, False, rng)}  {lp.cpt}  {mods:<9}{gap}{lp.units:>3}  "
                f"{_money(lp.charge, deg, rng):>9} {_money(lp.allowed, deg, rng):>9} "
                f"{_money(lp.paid, deg, rng):>9}  {adj}"
            )
        w.text(
            f"Claim totals   Billed {_money(cp.charge, deg, rng)}   Paid {_money(cp.paid, deg, rng)}   "
            f"Patient resp {_money(cp.patient_resp, deg, rng)}"
        )
        w.y -= 6
    if r.plbs:
        w.text("Provider-level adjustments (reduce this payment)", bold=True)
        for p in r.plbs:
            w.text(f"Reason {p.reason}   Ref {p.ref or ''}   Amount {_money(p.amount, deg, rng)}")
        w.y -= 6
    w.text(f"{L['total']}: {_money(r.payment_amount, deg, rng, dollar=True)}", bold=True)
    c.setFont("Courier", 7)
    c.drawString(LEFT, 40, f"Page {w.page} - end of remittance")
    c.showPage()
    c.save()
    return buf.getvalue()
