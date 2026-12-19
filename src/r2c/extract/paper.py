"""Paper remittance extraction (spec section 4, step 3; D-012, D-019).

The model reads the PDF text layer and returns each value with a citation: the line id it is printed on and a verbatim
quote from that line. Code resolves the quote to character offsets in the page text and checks that the cited span
contains the value. Structured output and provenance therefore do not depend on each other.

- A value the document lacks stays null (conf `missing`); the rule table raises EX12 REVIEW for required fields.
- A value whose cite fails keeps what the model read, carries no span, is marked review `pending`, and raises EX12
  BLOCK (rule `EX12-cite`). It is never reported as `doc`-verified.
- API errors, refusals, truncated or unparseable responses raise ExtractionError: no retry on another model, no
  partial result.
- Every call is priced and appended to the spend ledger; a call that could cross the cap is refused before it is sent.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import time
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

from evalkit.provenance import value_in_span
from r2c import config
from r2c.extract.raw import save_raw
from r2c.extract.spend import SpendLedger, call_cost, price
from r2c.ingest.ocr import ocr_rereads
from r2c.ingest.pdf_text import TextLine, number_lines, read_pdf, render_numbered
from r2c.recon.common import Raised
from r2c.schema.entities import (
    Adjustment,
    ClaimPayment,
    LinePayment,
    ProviderAdjustment,
    Remittance,
    Review,
    Source,
    Sourced,
)

PROMPT_FILE = config.PROMPT_DIR / "paper_extract_v1.md"
SCHEMA_FILE = config.PROMPT_DIR / "paper_extract_schema_v1.json"

# How a paper remit may print a normalized code (the provenance check accepts these).
CITE_SYNONYMS = {
    "CHK": ["CHECK", "CHK"],
    "EFT": ["EFT", "ACH"],
    "paid": ["PAID"],
    "denied": ["DENIED"],
    "reversal": ["REVERSAL", "REVERSED"],
}

# A model call: (system, user, json schema) -> (parsed JSON, usage dict). Tests pass a fake; production uses
# AnthropicCaller.
ModelCall = Callable[[str, str, dict], tuple[dict, dict]]


class ExtractionError(RuntimeError):
    pass


def prompt_sha256() -> str:
    h = hashlib.sha256()
    h.update(PROMPT_FILE.read_bytes())
    h.update(SCHEMA_FILE.read_bytes())
    return h.hexdigest()


# --------------------------------------------------------------------------------------------- model call


class AnthropicCaller:
    """Structured-output Messages API call (streamed, so a long multi-page response cannot time out)."""

    def __init__(self, model: str, effort: str, max_tokens: int, client: Any = None):
        self.model, self.effort, self.max_tokens = model, effort, max_tokens
        self._client = client

    def _get_client(self) -> Any:
        if self._client is None:
            import anthropic

            self._client = anthropic.Anthropic()
        return self._client

    def __call__(self, system: str, user: str, schema: dict) -> tuple[dict, dict]:
        import anthropic

        try:
            with self._get_client().messages.stream(
                model=self.model,
                max_tokens=self.max_tokens,
                system=system,
                messages=[{"role": "user", "content": user}],
                output_config={"effort": self.effort, "format": {"type": "json_schema", "schema": schema}},
            ) as stream:
                msg = stream.get_final_message()
                request_id = getattr(stream, "request_id", None)  # streamed messages carry it on the stream
        except anthropic.APIStatusError as e:
            raise ExtractionError(f"API error {e.status_code} ({type(e).__name__}): {e.message}") from e
        except anthropic.APIConnectionError as e:
            raise ExtractionError(f"API connection error ({type(e).__name__})") from e
        except anthropic.APIError as e:
            raise ExtractionError(f"API error ({type(e).__name__})") from e
        u = msg.usage
        text = next((b.text for b in msg.content if b.type == "text"), None)
        usage = {
            "input_tokens": u.input_tokens or 0,
            "output_tokens": u.output_tokens or 0,
            "cache_read_input_tokens": u.cache_read_input_tokens or 0,
            "cache_creation_input_tokens": u.cache_creation_input_tokens or 0,
            "stop_reason": msg.stop_reason,
            "request_id": request_id or getattr(msg, "_request_id", None),
            "message_id": msg.id,
            "served_model": msg.model,
            "raw_text": text,
        }
        data: dict = {}
        if msg.stop_reason == "end_turn" and text is not None:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                usage["parse_error"] = True
        return data, usage


# --------------------------------------------------------------------------------------------- cite checking

_MONEY = re.compile(r"-?\d+\.\d{2}")


def _parse(kind: str, raw: str) -> Any:
    """Normalized value of a model string, or raise ValueError when it is not in the agreed format."""
    s = raw.strip()
    if kind == "money":
        if not _MONEY.fullmatch(s):
            raise ValueError(f"money {raw!r} not in 0.00 form")
        return Decimal(s)
    if kind == "date":
        return dt.date.fromisoformat(s)
    if kind == "int":
        if not s.isdigit():
            raise ValueError(f"integer {raw!r}")
        return int(s)
    if kind == "method":
        if s not in ("CHK", "EFT"):
            raise ValueError(f"payment method {raw!r}")
        return s
    if kind == "status":
        if s not in ("paid", "denied", "reversal"):
            raise ValueError(f"status {raw!r}")
        return s
    if kind == "modifiers":
        return s.split()
    if not s:
        raise ValueError("empty string")
    return s


def _check_text(kind: str, value: Any) -> list[str]:
    """The strings the cited span must support."""
    if kind == "money":
        return [f"{value:.2f}"]
    if kind == "date":
        return [value.isoformat()]
    if kind == "modifiers":
        return list(value)
    return [str(value)]


def _occurrences(line: str, quote: str) -> list[int]:
    """Start positions of quote in line: whole-token matches first, then any substring match."""
    tok = [m.start() for m in re.finditer(r"(?<!\S)" + re.escape(quote) + r"(?!\S)", line)]
    sub = [m.start() for m in re.finditer(re.escape(quote), line)]
    return tok + [i for i in sub if i not in tok]


_TOKEN_EDGE = ".,;:'\"`~_*?"


def _printed_token(line: str, kind: str, need: list[str]) -> tuple[int, int] | None:
    """Offsets in line of the first whole token that is the value's printed form (G6 fix, quote drift).

    A money token must be the same amount (sign, $ and thousands commas aside), not merely contain it (250.00 is not
    50.00). A date token must be the same date in one of the printed forms. Codes and identifiers must equal the
    value, or one of its printed synonyms, ignoring case and OCR punctuation at the token's edges: a token that only
    contains the value (PATIENT-0046 for PATIENT-004) is not its printed form."""
    if len(need) != 1:
        return None
    v = need[0]
    for m in re.finditer(r"\S+", line):
        tok = m.group()
        core = tok.strip(_TOKEN_EDGE)
        if not core:
            continue
        s = m.start() + tok.index(core)
        if kind == "money":
            amt = core.replace("$", "").replace(",", "").strip("()").lstrip("-")
            if _MONEY.fullmatch(amt) and amt == v.lstrip("-"):
                return s, s + len(core)
        elif kind == "date":
            # every printed date form is at most 10 characters, so a longer token holds more than the date
            if len(core) <= 10 and value_in_span(v, core):
                return s, s + len(core)
        elif core.lower() in {x.lower() for x in [v, *CITE_SYNONYMS.get(v, [])]}:
            return s, s + len(core)
    return None


def _unique(line: str, printed: str) -> bool:
    """True when printed occurs exactly once in line, as a token or inside one."""
    return len(re.findall(re.escape(printed), line)) == 1


def _whole(line: str, text: str) -> re.Match[str] | None:
    """First whole-token occurrence of text in line."""
    return re.search(r"(?<!\S)" + re.escape(text) + r"(?!\S)", line)


class Citer:
    def __init__(self, doc_id: str, lines: list[TextLine], pages: list[str]):
        self.doc_id = doc_id
        self.by_id = {ln.line_id: ln for ln in lines}
        self.pages = pages
        self.failures: list[tuple[str, str, str]] = []  # (record_key, field, reason)

    def resolve(self, c: dict, kind: str, extra_in_line: str | None = None) -> tuple[Any, Source, str | None]:
        """Returns (value, source, failure reason or None). Raises nothing."""
        raw = c.get("value")
        if raw is None:
            return None, Source(doc_id=self.doc_id), None
        try:
            val = _parse(kind, raw)
        except ValueError as err:
            return None, Source(doc_id=self.doc_id), f"value not in the agreed format: {err}"
        lid, quote = c.get("line"), c.get("quote")
        ln = self.by_id.get(lid) if isinstance(lid, int) else None
        if ln is None:
            return val, Source(doc_id=self.doc_id), f"cited line {lid!r} does not exist"
        src_nospan = Source(doc_id=self.doc_id, page=ln.page)
        if not quote:
            return val, src_nospan, "no quote"
        if extra_in_line and extra_in_line not in ln.text:
            return val, src_nospan, f"{extra_in_line!r} not on cited line"
        need = _check_text(kind, val)
        if not need:  # a row with no modifiers: nothing printed to cite
            return val, src_nospan, None
        if kind == "modifiers":
            # Phase 4 fix 1: the span is the value's printed form on the cited line, located by code (the quote is
            # only a hint), and every modifier must be a whole token in it. A partial quote of a printed value is
            # verified on the full span; a value not printed on the cited line still fails.
            printed = " ".join(need)
            m = _whole(ln.text, printed)
            if m is not None:
                s, e = ln.start + m.start(), ln.start + m.end()
                seg = self.pages[ln.page - 1][s:e]
                if all(t in seg.split() for t in need):
                    return val, Source(doc_id=self.doc_id, page=ln.page, span=(s, e)), None
            return val, src_nospan, f"modifiers {printed!r} not printed as whole tokens on cited line"
        for i in _occurrences(ln.text, quote):
            s, e = ln.start + i, ln.start + i + len(quote)
            seg = self.pages[ln.page - 1][s:e]
            if all(value_in_span(x, seg, CITE_SYNONYMS) for x in need):
                return val, Source(doc_id=self.doc_id, page=ln.page, span=(s, e)), None
        # G6 fix (quote drift): when OCR damaged the label next to the value and the model's quote cleaned it up, the
        # value can still be printed intact on the cited line. Only the label may drift: the quote must itself hold the
        # value's printed form, and that form must occur exactly once on the line, so the cite cannot move to another
        # column (a quote of "--" never borrows the next amount). The span must still contain the value.
        tok = _printed_token(ln.text, kind, need)
        if (
            tok is not None
            and _printed_token(quote, kind, need) is not None
            and _unique(ln.text, ln.text[tok[0] : tok[1]])
        ):
            s, e = ln.start + tok[0], ln.start + tok[1]
            seg = self.pages[ln.page - 1][s:e]
            if all(value_in_span(x, seg, CITE_SYNONYMS) for x in need):
                return val, Source(doc_id=self.doc_id, page=ln.page, span=(s, e)), None
        return val, src_nospan, "quote not found on cited line, or cited span does not contain the value"


# --------------------------------------------------------------------------------------------- build


class _Builder:
    def __init__(self, citer: Citer, remit_id: str, repaired: frozenset[str] = frozenset()):
        self.citer = citer
        self.rid = remit_id
        self.repaired = repaired  # identifiers OCR misread and code repaired (D-037)
        self.raised: list[Raised] = []

    def field(self, c: dict | None, kind: str, *args: Any, **kw: Any) -> Sourced:
        s = self._field(c, kind, *args, **kw)
        if kind == "str" and s.v is not None and s.v in self.repaired:
            return s.model_copy(update={"derivation": "ocr_id_repair"})
        return s

    def _field(
        self,
        c: dict | None,
        kind: str,
        key: str,
        name: str,
        scope: tuple[str, str],
        at_risk: Callable[[], Decimal],
        extra_in_line: str | None = None,
    ) -> Sourced:
        val, src, why = self.citer.resolve(c or {}, kind, extra_in_line)
        if why is None:
            if val is None:
                return Sourced(v=None, src=src, conf="missing", method="llm_extract")
            return Sourced(v=val, src=src, conf="doc", method="llm_extract")
        self.raised.append(
            Raised(
                "EX12",
                f"{key}|{name}",
                abs(at_risk()),
                "EX12-cite",
                scope,
                [self.rid],
                detail=f"extraction cite failed: {why}",
            )
        )
        review = Review(status="pending", reason=f"cite failed: {why}")
        if val is None:
            return Sourced(v=None, src=src, conf="missing", method="llm_extract", review=review)
        return Sourced(v=val, src=src, conf="doc", method="llm_extract", review=review)


def _num(s: Sourced) -> Decimal:
    return s.v if isinstance(s.v, Decimal) else Decimal("0")


def build_remittance(
    path: Path, data: dict, pages: list[str], lines: list[TextLine], repaired: frozenset[str] = frozenset()
) -> tuple[Remittance, list[Raised]]:
    rid = path.stem
    b = _Builder(Citer(rid, lines, pages), rid, repaired)
    remit_scope = ("remit", rid)
    amount_c = data.get("payment_amount")
    pay_amt = b.field(amount_c, "money", rid, "payment_amount", remit_scope, lambda: Decimal("0"))

    def remit_risk() -> Decimal:
        return _num(pay_amt)

    head = {
        name: b.field(data.get(name), kind, rid, name, remit_scope, remit_risk)
        for name, kind in (
            ("payer_name", "str"),
            ("payee_npi", "str"),
            ("payment_method", "method"),
            ("trace_number", "str"),
            ("payment_date", "date"),
        )
    }

    def adjustments(items: list[dict], key: str, scope: tuple[str, str], risk: Callable[[], Decimal]) -> list:
        out = []
        for j, a in enumerate(items or [], start=1):
            g, carc = a.get("group"), str(a.get("carc") or "").strip()
            amt = b.field(a.get("amount"), "money", key, f"adj{j}.amount", scope, risk, extra_in_line=f"{g}-{carc}")
            out.append(Adjustment(group=g, carc=carc, amount=amt))  # type: ignore[arg-type]  # schema enum
        return out

    claims: list[ClaimPayment] = []
    for pos, c in enumerate(data.get("claims") or [], start=1):
        ref_c = c.get("payer_claim_ref") or {}
        ref_s = b.field(ref_c, "str", rid, "payer_claim_ref", remit_scope, remit_risk)
        ck = f"{rid}|{ref_s.v if ref_s.v is not None else f'?{pos}'}"  # same key as recon.common.cp_key (D-037)
        cscope = ("cp", ck)
        paid = b.field(c.get("paid"), "money", ck, "paid", cscope, lambda: Decimal("0"))

        def claim_risk(paid: Sourced = paid) -> Decimal:
            return _num(paid)

        cf = {
            name: b.field(c.get(name), kind, ck, name, cscope, claim_risk)
            for name, kind in (
                ("patient_ctrl_no", "str"),
                ("patient_acct", "str"),
                ("status", "status"),
                ("charge", "money"),
                ("patient_resp", "money"),
                ("dos_from", "date"),
            )
        }
        lines_out: list[LinePayment] = []
        for seq, ln in enumerate(c.get("lines") or [], start=1):
            lk = f"{ck}|{seq}"
            charge = b.field(ln.get("charge"), "money", lk, "charge", cscope, lambda: Decimal("0"))

            def line_risk(charge: Sourced = charge) -> Decimal:
                return _num(charge)

            lf = {
                name: b.field(ln.get(name), kind, lk, name, cscope, line_risk)
                for name, kind in (
                    ("cpt", "str"),
                    ("modifiers", "modifiers"),
                    ("units", "int"),
                    ("allowed", "money"),
                    ("paid", "money"),
                )
            }
            lines_out.append(
                LinePayment(
                    seq=seq,
                    adjustments=adjustments(ln.get("adjustments"), lk, cscope, line_risk),
                    charge=charge,
                    **lf,
                )
            )
        claims.append(
            ClaimPayment(
                payer_claim_ref=ref_s,
                paid=paid,
                claim_adjustments=adjustments(c.get("claim_adjustments"), ck, cscope, claim_risk),
                lines=lines_out,
                **cf,  # type: ignore[arg-type]
            )
        )

    plbs: list[ProviderAdjustment] = []
    for i, p in enumerate(data.get("provider_adjustments") or [], start=1):
        pk = f"{rid}|PLB{i}"
        amt = b.field(p.get("amount"), "money", pk, "amount", remit_scope, remit_risk)

        def plb_risk(amt: Sourced = amt) -> Decimal:
            return _num(amt)

        plbs.append(
            ProviderAdjustment(
                reason=b.field(p.get("reason"), "str", pk, "reason", remit_scope, plb_risk),
                ref_claim=b.field(p.get("ref"), "str", pk, "ref", remit_scope, plb_risk),
                amount=amt,
            )
        )

    remit = Remittance(
        remit_id=rid,
        source_doc=path.name,
        format="pdf",
        payment_amount=pay_amt,
        claims=claims,
        provider_adjustments=plbs,
        **head,  # type: ignore[arg-type]
    )
    return remit, b.raised


# --------------------------------------------------------------------------------------------- extractor


class PaperExtractor:
    """pipeline.PaperExtractor: Path -> (Remittance, cite-failure exceptions, usage rows)."""

    def __init__(self, call: ModelCall, model: str, ledger: SpendLedger, max_tokens: int, effort: str):
        self.call, self.model, self.ledger = call, model, ledger
        self.max_tokens, self.effort = max_tokens, effort
        self.system = PROMPT_FILE.read_text(encoding="utf-8")
        self.schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        self.prompt_sha = prompt_sha256()

    def __call__(self, path: Path) -> tuple[Remittance, list[Raised], list[dict]]:
        pdf = read_pdf(path)
        pages = pdf.texts
        lines = number_lines(pages)
        user = f"Document {path.name}, {len(pages)} page(s). Text layer:\n\n{render_numbered(lines)}"
        est_in = (len(self.system) + len(user) + len(json.dumps(self.schema))) // 3 + 500
        p_in, p_out = price(self.model, est_in)
        self.ledger.check((est_in * p_in + self.max_tokens * p_out) / 1e6, f"extraction of {path.name}")

        t0 = time.perf_counter()
        data, u = self.call(self.system, user, self.schema)
        latency = time.perf_counter() - t0
        cost = call_cost(
            self.model,
            u.get("input_tokens", 0),
            u.get("output_tokens", 0),
            u.get("cache_read_input_tokens", 0),
            u.get("cache_creation_input_tokens", 0),
        )
        row = {
            "step": "extract",
            "doc_id": path.stem,
            "model": self.model,
            "effort": self.effort,
            "prompt_sha256": self.prompt_sha,
            "input_tokens": u.get("input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0),
            "cache_read_input_tokens": u.get("cache_read_input_tokens", 0),
            "cache_creation_input_tokens": u.get("cache_creation_input_tokens", 0),
            "cost_usd": cost,
            "latency_s": round(latency, 3),
            "stop_reason": u.get("stop_reason"),
            "request_id": u.get("request_id"),
            "message_id": u.get("message_id"),
            "served_model": u.get("served_model"),
        }
        self.ledger.record(row)  # spent money is recorded even when the response is unusable
        save_raw(
            f"extract-{path.stem}",
            {
                **row,
                "input_text": user,
                "response_text": u.get("raw_text"),
                "parsed": data,
                **({"ocr_rereads": ocr_rereads(path.read_bytes())} if pdf.scanned else {}),
            },
        )
        if u.get("stop_reason") != "end_turn":
            raise ExtractionError(f"{path.name}: model stopped with {u.get('stop_reason')!r}; no partial result used")
        if u.get("parse_error") or not isinstance(data, dict) or not data:
            raise ExtractionError(f"{path.name}: response was not valid JSON for the schema")
        remit, raised = build_remittance(path, data, pages, lines, pdf.repaired_ids)
        # RunOutput.usage carries the fields the harness sums; the full row (prompt hash, effort, latency,
        # request id) is in the ledger, and prompt hashes are in every run manifest.
        out = {k: row[k] for k in ("model", "input_tokens", "output_tokens", "cost_usd")}
        return remit, raised, [out]


def default_extractor() -> PaperExtractor | None:
    """The configured extractor when ANTHROPIC_API_KEY is set (read from the environment or the gitignored .env);
    None otherwise, so the pipeline keeps its 'extraction not configured' error."""
    config.load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    model = config.MODELS["extraction"]
    return PaperExtractor(
        AnthropicCaller(model, config.EXTRACTION_EFFORT, config.EXTRACTION_MAX_TOKENS),
        model,
        SpendLedger(config.SPEND_LEDGER, config.SPEND_CAP_USD),
        config.EXTRACTION_MAX_TOKENS,
        config.EXTRACTION_EFFORT,
    )
