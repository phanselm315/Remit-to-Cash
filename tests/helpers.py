"""Test helpers: build oracle RunOutputs from golden expected outputs, with real citations for PDF values."""

from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "golden" / "v1"


def dev_cases() -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((GOLDEN / "dev").glob("*/case.json"))]


SYN = {"CHK": ["CHECK"], "paid": ["PAID"], "denied": ["DENIED"], "reversal": ["REVERSAL"]}


def _candidates(v: str) -> list[str]:
    out = [v] + SYN.get(v, [])
    try:
        d = Decimal(v)
        if str(d.quantize(Decimal("0.01"))) == v.lstrip("-") or v.count(".") == 1:
            a = abs(d)
            out += [f"{a:,.2f}", f"{a:.2f}"]
    except Exception:
        pass
    try:
        day = dt.date.fromisoformat(v)
        out += [day.strftime("%m/%d/%Y"), day.strftime("%b %d, %Y")]
    except ValueError:
        pass
    return out


def oracle_output(case: dict, with_cites: bool = True) -> dict:
    from r2c.evaluation import flatten, page_texts

    e = case["expected"]
    out = {
        "bundle_id": case["case_id"],
        "as_of": e["as_of"],
        "extraction": e["extraction"],
        "claim_links": e["claim_links"],
        "offset_links": e["offset_links"],
        "deposit_links": e["deposit_links"],
        "in_transit": e["in_transit"],
        "exceptions": e["exceptions"],
        "dispositions": e["dispositions"],
        "provenance": {},
    }
    if not with_cites:
        return out
    for r in e["extraction"]:
        if r["format"] != "pdf":
            continue
        texts = page_texts(GOLDEN / case["split"] / case["case_id"] / "inputs" / "remits" / f"{r['doc_id']}.pdf")
        cites = {}
        for key, rec in flatten([r]).items():
            for f, v in rec.items():
                if v is None or f.endswith(("_count", "adjustments")) or f == "line.modifiers":
                    continue
                for cand in _candidates(str(v)):
                    hit = next(((i, t.find(cand)) for i, t in enumerate(texts) if cand in t), None)
                    if hit:
                        cites[f"{key}::{f}"] = {"page": hit[0] + 1, "span": [hit[1], hit[1] + len(cand)]}
                        break
        out["provenance"][r["doc_id"]] = cites
    return out


def write_predictions(tmp: Path, outputs: dict[str, dict]) -> Path:
    d = tmp / "preds"
    d.mkdir(parents=True, exist_ok=True)
    for cid, o in outputs.items():
        (d / f"{cid}.json").write_text(json.dumps(o))
    return d
