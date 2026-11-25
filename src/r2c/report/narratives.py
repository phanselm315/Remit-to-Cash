"""Review narratives (spec section 4, step 7).

For each REVIEW exception the model writes a short explanation from that exception's structured facts only. The
system then checks every number in the narrative against the numbers in the facts; a narrative with any number the
facts do not contain is dropped, and the item stays in the queue with its structured evidence. Dispositions never
depend on a narrative. The LLM judge (Phase 5) is separate and on the cut line.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
from collections.abc import Callable
from decimal import Decimal, InvalidOperation

from r2c import config
from r2c.extract.paper import AnthropicCaller, ExtractionError, ModelCall
from r2c.extract.raw import save_raw
from r2c.extract.spend import SpendLedger, call_cost, price

PROMPT_FILE = config.PROMPT_DIR / "narrative_v1.md"
SCHEMA_FILE = config.PROMPT_DIR / "narrative_schema_v1.json"

# Spec section 7, in words the reviewer reads.
MEANING = {
    "EX01": "Remittance claim unmatched, ambiguous, or matched only by the fallback rule (needs confirmation).",
    "EX03": "Service line denied by the payer (non-threshold denial reason).",
    "EX04": "Recoupment or offset taken by the payer (provider-level adjustment), or a reversal with no correction.",
    "EX05": "Balancing failure: the remittance's own amounts do not add up.",
    "EX06": "Remittance payment with no bank deposit after the matching window closed.",
    "EX07": "Bank deposit with no remittance (unapplied cash).",
    "EX08": "Trace-matched remittance and deposit amounts differ.",
    "EX09": "Duplicate remittance.",
    "EX10": "Therapy-threshold denial with the KX modifier missing; a rebill candidate.",
    "EX11": "Payment below the assumed contracted rate.",
    "EX12": "Required field missing on the document, or its extraction citation failed.",
}
# What a person may do next. The system itself never posts, writes off, rebills, adds a modifier or contacts a payer.
NEXT_STEP = {
    "EX01": "Confirm or correct the claim match against the claims ledger before the payment is posted.",
    "EX03": "Review the denial reason code and decide whether to correct and resubmit the line or write it off.",
    "EX04": "Confirm the offset or reversal against the original claim and record it before posting.",
    "EX05": "Check the remittance amounts against the source document before anything is posted.",
    "EX06": "Look for the deposit in the bank records; if it has not arrived, follow up with the payer.",
    "EX07": "Identify the remittance this deposit pays; until then the cash stays unapplied.",
    "EX08": "Reconcile the remittance amount to the deposited amount before either is posted.",
    "EX09": "Confirm the duplicate and make sure the payment is posted only once.",
    "EX10": "Review the documentation and decide whether to rebill with the KX modifier.",
    "EX11": "Compare the payment with the contract terms.",
    "EX12": "Find the missing value on the source document or obtain it from the payer before posting.",
}

_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def numbers(text: str) -> list[str]:
    return _NUM.findall(text)


def _norm(tok: str) -> set[str]:
    out = {tok, tok.replace(",", "")}
    try:
        d = Decimal(tok.replace(",", ""))
        out.add(str(d.normalize()) if d == d.to_integral() else f"{d:.2f}")
        out.add(f"{d:.2f}")
    except InvalidOperation:
        pass
    return out


def unsupported_numbers(narrative: str, facts: dict) -> list[str]:
    """Numbers in the narrative that the facts do not contain (money compared as values: 135 == 135.00)."""
    allowed: set[str] = set()
    for tok in numbers(json.dumps(facts, sort_keys=True)):
        allowed |= _norm(tok)
    return [tok for tok in numbers(narrative) if not (_norm(tok) & allowed)]


def facts_for(ex: dict, out: dict) -> dict:
    doc = ex["entity"].split("|")[0]
    remit = next((r for r in out.get("extraction", []) if r["doc_id"] == doc), None)
    f: dict = {
        "bundle_id": out["bundle_id"],
        "as_of": out["as_of"],
        "exception": {
            k: ex.get(k) for k in ("type", "entity", "rule_id", "disposition", "dollars_at_risk", "age_days")
        },
        "detail": ex.get("detail"),
        "meaning": MEANING.get(ex["type"], "Exception without a rule-table description."),
        "allowed_next_step": NEXT_STEP.get(ex["type"], "Review the evidence and decide."),
    }
    if remit is not None:
        f["remittance"] = {
            k: remit.get(k)
            for k in ("doc_id", "payer_name", "payment_method", "payment_amount", "trace_number", "payment_date")
        }
    return f


def prompt_sha256() -> str:
    h = hashlib.sha256()
    h.update(PROMPT_FILE.read_bytes())
    h.update(SCHEMA_FILE.read_bytes())
    return h.hexdigest()


class Narrator:
    def __init__(self, call: ModelCall, model: str, ledger: SpendLedger, max_tokens: int, effort: str):
        self.call, self.model, self.ledger = call, model, ledger
        self.max_tokens, self.effort = max_tokens, effort
        self.system = PROMPT_FILE.read_text(encoding="utf-8")
        self.schema = json.loads(SCHEMA_FILE.read_text(encoding="utf-8"))
        self.prompt_sha = prompt_sha256()

    def one(self, ex: dict, out: dict) -> tuple[dict, dict | None]:
        """(narrative row, usage row or None). SpendCapExceeded propagates; other failures drop the narrative."""
        facts = facts_for(ex, out)
        user = "Facts:\n" + json.dumps(facts, indent=2, sort_keys=True)
        est_in = (len(self.system) + len(user) + len(json.dumps(self.schema))) // 3 + 300
        p_in, p_out = price(self.model, est_in)
        what = f"narrative for {ex['type']} {ex['entity']}"
        self.ledger.check((est_in * p_in + self.max_tokens * p_out) / 1e6, what)
        row = {"bundle_id": out["bundle_id"], "type": ex["type"], "entity": ex["entity"], "facts": facts}
        t0 = time.perf_counter()
        try:
            data, u = self.call(self.system, user, self.schema)
        except ExtractionError as e:  # API failure: no narrative, item still queued; never a fallback model
            return {**row, "status": "dropped", "reason": f"model call failed: {e}", "narrative": None}, None
        cost = call_cost(
            self.model,
            u.get("input_tokens", 0),
            u.get("output_tokens", 0),
            u.get("cache_read_input_tokens", 0),
            u.get("cache_creation_input_tokens", 0),
        )
        self.ledger.record(
            {
                "step": "narrative",
                "bundle_id": out["bundle_id"],
                "entity": ex["entity"],
                "model": self.model,
                "effort": self.effort,
                "prompt_sha256": self.prompt_sha,
                "input_tokens": u.get("input_tokens", 0),
                "output_tokens": u.get("output_tokens", 0),
                "cost_usd": cost,
                "latency_s": round(time.perf_counter() - t0, 3),
                "stop_reason": u.get("stop_reason"),
                "request_id": u.get("request_id"),
                "message_id": u.get("message_id"),
            }
        )
        save_raw(
            f"narrative-{out['bundle_id']}-{ex['type']}-{ex['entity']}",
            {"model": self.model, "facts": facts, "response_text": u.get("raw_text"), "parsed": data, **u},
        )
        usage = {
            "model": self.model,
            "input_tokens": u.get("input_tokens", 0),
            "output_tokens": u.get("output_tokens", 0),
            "cost_usd": cost,
        }
        text = data.get("narrative") if isinstance(data, dict) else None
        if u.get("stop_reason") != "end_turn" or not isinstance(text, str) or not text.strip():
            reason = f"no usable narrative (stop_reason {u.get('stop_reason')!r})"
            return {**row, "status": "dropped", "reason": reason, "narrative": None}, usage
        bad = unsupported_numbers(text, facts)
        if bad:
            reason = f"number check failed: {bad}"
            return {**row, "status": "dropped", "reason": reason, "narrative": text, "unsupported": bad}, usage
        return {**row, "status": "kept", "reason": None, "narrative": text}, usage

    def run(self, out: dict) -> tuple[list[dict], list[dict]]:
        rows: list[dict] = []
        usage: list[dict] = []
        for ex in out.get("exceptions", []):
            if ex["disposition"] != "REVIEW":  # spec step 7: one narrative per REVIEW item
                continue
            r, u = self.one(ex, out)
            rows.append(r)
            if u:
                usage.append(u)
        return rows, usage


def default_narrator() -> Narrator | None:
    config.load_dotenv()
    if not os.environ.get("ANTHROPIC_API_KEY"):
        return None
    model = config.MODELS["narratives"]
    return Narrator(
        AnthropicCaller(model, config.NARRATIVE_EFFORT, config.NARRATIVE_MAX_TOKENS),
        model,
        SpendLedger(config.SPEND_LEDGER, config.SPEND_CAP_USD),
        config.NARRATIVE_MAX_TOKENS,
        config.NARRATIVE_EFFORT,
    )


NarrateFn = Callable[[dict], tuple[list[dict], list[dict]]]
