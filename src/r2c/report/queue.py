"""Review queue and CFO exception report (spec section 4, step 8), built from a run's saved outputs only.

    r2c report --queue runs/<id>        # writes runs/<id>/queue.csv and runs/<id>/cfo_report.md

Inputs: `outputs/<case>.json` (one RunOutput per bundle) and, when present, `narratives.jsonl`. No model call and no
pipeline run. Ranking is the rule table's deterministic order (BLOCK first, then dollars at risk, then age, then id).
Cases with no saved output are listed as SKIPPED at the top of the report, never dropped silently.
"""

from __future__ import annotations

import csv
import io
import json
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

from r2c.exceptions.rules import rank_queue
from r2c.report.narratives import MEANING, NEXT_STEP

COLUMNS = [
    "rank",
    "ex_id",
    "disposition",
    "type",
    "dollars_at_risk",
    "age_days",
    "payer",
    "entity",
    "rule_id",
    "detail",
    "next_step",
    "narrative",
]


def _d(x: str | None) -> Decimal:
    return Decimal(x) if x not in (None, "") else Decimal("0")


def _money(x: Decimal) -> str:
    return f"${x:,.2f}"


def load_run(run_dir: Path) -> tuple[dict[str, dict], dict[tuple, dict], list[str]]:
    outputs = {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((run_dir / "outputs").glob("*.json"))}
    narr: dict[tuple, dict] = {}
    nfile = run_dir / "narratives.jsonl"
    if nfile.exists():
        for ln in nfile.read_text(encoding="utf-8").splitlines():
            if ln.strip():
                r = json.loads(ln)
                narr[(r["case_id"], r["type"], r["entity"])] = r
    expected_cases: list[str] = []
    sc = run_dir / "scorecard.json"
    if sc.exists():
        s = json.loads(sc.read_text(encoding="utf-8"))
        g1 = next((g for g in s.get("gates", []) if g["gate_id"].startswith("G1")), None)
        expected_cases = [i.split(":")[0] for i in (g1 or {}).get("items", [])]
    missing = sorted(c for c in expected_cases if c not in outputs)
    return outputs, narr, missing


def queue_rows(outputs: dict[str, dict], narr: dict[tuple, dict]) -> list[dict]:
    items = []
    for cid, out in outputs.items():
        payer = {r["doc_id"]: r.get("payer_name") or "" for r in out.get("extraction", [])}
        for e in out.get("exceptions", []):
            doc = e["entity"].split("|")[0]
            n = narr.get((cid, e["type"], e["entity"]))
            items.append(
                {
                    "ex_id": f"{cid}|{e['type']}|{e['entity']}",
                    "disposition": e["disposition"],
                    "type": e["type"],
                    "dollars_at_risk": e["dollars_at_risk"],
                    "age_days": e.get("age_days") or 0,
                    "payer": payer.get(doc, ""),
                    "entity": e["entity"],
                    "rule_id": e["rule_id"],
                    "detail": e.get("detail") or "",
                    "next_step": NEXT_STEP.get(e["type"], "Review the evidence and decide."),
                    "narrative": (n or {}).get("narrative") if (n or {}).get("status") == "kept" else "",
                }
            )
    ranked = rank_queue(items)
    for i, r in enumerate(ranked, start=1):
        r["rank"] = i
    return ranked


def queue_csv(rows: list[dict]) -> str:
    buf = io.StringIO()
    w = csv.DictWriter(buf, fieldnames=COLUMNS, lineterminator="\n")
    w.writeheader()
    for r in rows:
        w.writerow({k: r.get(k, "") for k in COLUMNS})
    return buf.getvalue()


def cfo_report(run_id: str, outputs: dict[str, dict], rows: list[dict], missing: list[str]) -> str:
    L: list[str] = [f"# CFO exception report: run `{run_id}`", ""]
    L.append(
        "Generated from the run's saved outputs by `r2c report --queue`. Synthetic data. Every amount below is a "
        "remit, deposit or exception amount from those outputs; nothing is estimated."
    )
    L.append("")
    # failures first
    L.append("## 1. Bundles with no output")
    L.append("")
    L.append(", ".join(f"{c} (SKIPPED)" for c in missing) if missing else "None: every bundle produced an output.")
    L.append("")

    # remit-to-cash tie-out by payment month
    by_month: dict[str, dict[str, Decimal]] = defaultdict(lambda: defaultdict(Decimal))
    for out in outputs.values():
        linked = {lk["remit_id"] for lk in out.get("deposit_links", [])}
        in_transit = set(out.get("in_transit", []))
        not_received = {e["entity"] for e in out.get("exceptions", []) if e["type"] == "EX06"}
        dup = {e["entity"] for e in out.get("exceptions", []) if e["type"] == "EX09"}
        for r in out.get("extraction", []):
            if r["doc_id"] in dup:
                continue
            month = (r.get("payment_date") or "unknown")[:7]
            amt = _d(r.get("payment_amount"))
            m = by_month[month]
            m["remitted"] += amt
            if r["doc_id"] in linked:
                m["matched"] += amt
            elif r["doc_id"] in in_transit:
                m["in_transit"] += amt
            elif r["doc_id"] in not_received:
                m["not_received"] += amt
            else:
                m["open"] += amt
        for e in out.get("exceptions", []):
            if e["type"] == "EX07":
                month = "unapplied"
                by_month[month]["unapplied"] += _d(e["dollars_at_risk"])
    L.append("## 2. Remit-to-cash tie-out by payment month")
    L.append("")
    L.append(
        "Remitted is what payers' remittances say they paid; matched is the part tied to a bank deposit. An 835 "
        "payment never counts as cash until a deposit matches it. Duplicate remits are excluded."
    )
    L.append("")
    L.append("| Month | Remitted | Matched to deposits | In transit | Not received | Other open |")
    L.append("|---|---|---|---|---|---|")
    for month in sorted(k for k in by_month if k != "unapplied"):
        m = by_month[month]
        L.append(
            f"| {month} | {_money(m['remitted'])} | {_money(m['matched'])} | {_money(m['in_transit'])} | "
            f"{_money(m['not_received'])} | {_money(m['open'])} |"
        )
    L.append("")
    L.append(f"Unapplied cash (deposits with no remittance): {_money(by_month['unapplied']['unapplied'])}.")
    L.append("")

    # exceptions by type
    by_type: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_type[r["type"]].append(r)
    L.append("## 3. Exceptions by type")
    L.append("")
    L.append("| Type | Meaning | Count | BLOCK | REVIEW | Dollars at risk |")
    L.append("|---|---|---|---|---|---|")
    for t in sorted(by_type):
        rs = by_type[t]
        total = sum((_d(r["dollars_at_risk"]) for r in rs), Decimal(0))
        n_block = sum(r["disposition"] == "BLOCK" for r in rs)
        n_review = sum(r["disposition"] == "REVIEW" for r in rs)
        L.append(f"| {t} | {MEANING.get(t, '')} | {len(rs)} | {n_block} | {n_review} | {_money(total)} |")
    L.append("")

    # payer concentration
    by_payer: dict[str, list[dict]] = defaultdict(list)
    for r in rows:
        by_payer[r["payer"] or "(no remittance)"].append(r)
    L.append("## 4. Payer concentration")
    L.append("")
    L.append("| Payer | Exceptions | Dollars at risk |")
    L.append("|---|---|---|")
    for p, rs in sorted(by_payer.items(), key=lambda kv: -sum((_d(r["dollars_at_risk"]) for r in kv[1]), Decimal(0))):
        L.append(f"| {p} | {len(rs)} | {_money(sum((_d(r['dollars_at_risk']) for r in rs), Decimal(0)))} |")
    L.append("")

    # top of the queue
    L.append("## 5. Top of the review queue")
    L.append("")
    L.append("Ranked BLOCK first, then dollars at risk, then age. The full queue is in `queue.csv`.")
    L.append("")
    L.append("| Rank | Disposition | Type | Dollars | Age (days) | Entity | Next step |")
    L.append("|---|---|---|---|---|---|---|")
    for r in rows[:10]:
        L.append(
            f"| {r['rank']} | {r['disposition']} | {r['type']} | {_money(_d(r['dollars_at_risk']))} | "
            f"{r['age_days']} | {r['entity'].replace('|', ' / ')} | {r['next_step']} |"
        )
    L.append("")
    return "\n".join(L)


def write_reports(run_dir: Path) -> tuple[Path, Path]:
    outputs, narr, missing = load_run(run_dir)
    rows = queue_rows(outputs, narr)
    q = run_dir / "queue.csv"
    r = run_dir / "cfo_report.md"
    q.write_text(queue_csv(rows), encoding="utf-8", newline="\n")
    sc = run_dir / "scorecard.json"
    run_id = json.loads(sc.read_text(encoding="utf-8"))["run_id"] if sc.exists() else run_dir.name
    r.write_text(cfo_report(run_id, outputs, rows, missing), encoding="utf-8", newline="\n")
    return q, r
