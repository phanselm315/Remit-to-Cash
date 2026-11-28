"""Version-over-version tables for the README (spec section 14), generated from scorecard.json files only.

`runs/release/versions.json` lists the rows in order (baseline, each targeted change, the release dev run, the
holdout run), each pointing at a tracked scorecard. Every cell is read from that scorecard; every rate shows its
numerator and denominator; dev and holdout rows are labeled and never averaged. The README carries the output
between `<!-- r2c:begin NAME -->` and `<!-- r2c:end NAME -->` markers, and tools/release.py fails if a block differs
from what this module generates.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
VERSIONS = ROOT / "runs" / "release" / "versions.json"
SPEND = ROOT / "runs" / "release" / "spend.json"


def _nd(x: dict | None) -> str:
    return "n/a" if not x else f"{x['n']}/{x['d']}"


def _pr(m: dict) -> tuple[str, str]:
    return _nd(m["precision"]), _nd(m["recall"])


def load_versions(path: Path = VERSIONS) -> list[dict]:
    rows = json.loads(path.read_text(encoding="utf-8"))
    for r in rows:
        r["sc"] = json.loads((ROOT / r["scorecard"]).read_text(encoding="utf-8"))
    return rows


def versions_table(rows: list[dict]) -> str:
    head = [
        "Version",
        "Split",
        "Change (failure it targeted)",
        "False AUTO_CLEARs",
        "Material recall",
        "Missed $",
        "Remit-claim P",
        "Remit-claim R",
        "Remit-deposit P",
        "Remit-deposit R",
        "Exception P",
        "Exception R",
        "Field accuracy",
        "Model cost / doc (all docs, incl. narratives)",
        "Latency / case",
    ]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for r in rows:
        sc = r["sc"]
        fac = sc["false_auto_clear"]
        cl = sc["cost_latency"]
        docs = cl["documents"] or 1
        total = cl.get("total_cost_usd", cl["cost_usd"])
        rc_p, rc_r = _pr(sc["matching"]["remit_to_claim"])
        rd_p, rd_r = _pr(sc["matching"]["remit_to_deposit"])
        ex_p, ex_r = _pr(sc["exceptions"]["overall"])
        change = r["change"] + (f" ([regression]({r['regression']}))" if r.get("regression") else "")
        out.append(
            "| "
            + " | ".join(
                [
                    f"{r['label']} (`{sc['run_id']}`)",
                    sc["split"],
                    change,
                    f"{fac['count']} (${fac['dollars']})",
                    _nd(sc["material"]["recall"]),
                    f"${sc['material']['missed_dollars']}",
                    rc_p,
                    rc_r,
                    rd_p,
                    rd_r,
                    ex_p,
                    ex_r,
                    _nd(sc["fields"]["overall"]),
                    f"${total / docs:.4f}",
                    f"{cl['latency_s_mean']:.1f}s",
                ]
            )
            + " |"
        )
    return "\n".join(out)


def tags_table(rows: list[dict]) -> str:
    tags = sorted({t for r in rows for t in r["sc"]["fields"]["by_tag"]})
    head = ["Tag"] + [f"{r['label']} ({r['sc']['split']})" for r in rows]
    out = ["| " + " | ".join(head) + " |", "|" + "---|" * len(head)]
    for t in tags:
        cells = []
        for r in rows:
            f = r["sc"]["fields"]["by_tag"].get(t)
            e = r["sc"]["exceptions"]["recall_by_tag"].get(t)
            cells.append("not in split" if f is None else f"fields {_nd(f)}; exc. recall {_nd(e)}")
        out.append("| " + " | ".join([t] + cells) + " |")
    return "\n".join(out)


def headline(rows: list[dict], spend: dict) -> str:
    by = {r["key"]: r["sc"] for r in rows}
    dev, ho = by["release_dev"], by["holdout"]

    def line(name: str, sc: dict) -> str:
        gs = sc["gate_summary"]
        nv = sc.get("narratives") or {}
        narr = f"narratives kept {_nd(nv['kept'])}" if nv.get("kept") else "narratives not run"
        dp = sc.get("dispositions") or {}
        burden = (
            f"items routed to a person {_nd(dp['review_burden_run'])} (expected {_nd(dp['review_burden_expected'])}); "
            if dp.get("review_burden_run")
            else ""
        )
        return (
            f"- **{name}** (`{sc['run_id']}`, {sc['n_cases']} cases): {burden}"
            f"gates {gs['PASS']} PASS / {gs['FAIL']} FAIL / "
            f"{gs['SKIPPED']} SKIPPED; false AUTO_CLEARs {sc['false_auto_clear']['count']}; material-exception "
            f"recall {_nd(sc['material']['recall'])} (missed ${sc['material']['missed_dollars']}); exception "
            f"precision {_nd(sc['exceptions']['overall']['precision'])}, recall "
            f"{_nd(sc['exceptions']['overall']['recall'])}; paper-remit field accuracy "
            f"{_nd(sc['fields']['by_path'].get('path:pdf'))}; cited values valid "
            f"{_nd(sc['fields']['provenance']['valid'])}; {narr}."
        )

    def ocr_line(name: str, sc: dict) -> str:
        # scanned remits are reported apart from text-layer paper and 835s, never blended into one rate
        by_tag = sc["fields"]["by_tag"]
        prov = sc["fields"]["provenance"]
        return (
            line(name, sc).rstrip(".")
            + f"; scanned-remit field accuracy {_nd(by_tag.get('scanned'))}, exception recall on scanned cases "
            f"{_nd(sc['exceptions']['recall_by_tag'].get('scanned'))}; uncited values {prov.get('uncited', 0)}, "
            f"filled values {sc['fields'].get('fills', 0)}."
        )

    out = [line("Holdout, single run", ho), line("Dev, release run", dev)]
    if "ocr_holdout" in by and "ocr_dev" in by:
        out = [
            *([ocr_line("v3 dev, release candidate 3 (no holdout run)", by["v3_dev"])] if "v3_dev" in by else []),
            ocr_line("OCR v2 holdout, single run", by["ocr_holdout"]),
            ocr_line("OCR v2 dev, release candidate 2", by["ocr_dev"]),
            *[ln.replace("- **", "- **v1 ", 1) for ln in out],
        ]
    return "\n".join(out)


def build_block(spend: dict) -> str:
    return (
        f"- **Model spend for the whole build**: ${spend['total_usd']:.2f} over {spend['calls']} calls "
        f"(extraction ${spend['by_step'].get('extract', 0):.2f}, narratives "
        f"${spend['by_step'].get('narrative', 0):.2f}) against a ${spend['cap_usd']:.0f} cap."
    )


QUEUE_SAMPLE = ROOT / "runs" / "release" / "dev" / "queue.csv"


def sample_block(queue_csv: Path = QUEUE_SAMPLE) -> str:
    """The top BLOCK item and the top REVIEW item that carries a narrative, as a reviewer sees them in queue.csv."""
    import csv

    with queue_csv.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    picks = [
        next((r for r in rows if r["disposition"] == "BLOCK"), None),
        next((r for r in rows if r["disposition"] == "REVIEW" and r["narrative"]), None),
    ]
    out = []
    for r in picks:
        if r is None:
            continue
        out.append(
            f"- **Rank {r['rank']}, {r['disposition']}, {r['type']}**, ${r['dollars_at_risk']} at risk, "
            f"{r['age_days']} days old, payer {r['payer'] or 'none'}. Detail: {r['detail']}. "
            f"Next step: {r['next_step']}"
        )
        if r["narrative"]:
            out.append(f"  > {r['narrative']}")
    return "\n".join(out)


def blocks(versions: Path = VERSIONS, spend_path: Path = SPEND) -> dict[str, str]:
    rows = load_versions(versions)
    spend = json.loads(spend_path.read_text(encoding="utf-8"))
    return {
        "build": build_block(spend),
        "sample": sample_block() if QUEUE_SAMPLE.exists() else "",
        "headline": headline(rows, spend),
        "versions": versions_table(rows),
        "tags": tags_table(rows),
    }


# The body may be empty (a block not yet filled): "begin -->\n<!-- r2c:end".
_BLOCK = re.compile(r"<!-- r2c:begin (\w+) -->\n(.*?)\n?<!-- r2c:end \1 -->", re.S)


def read_blocks(text: str) -> dict[str, str]:
    return {m.group(1): m.group(2) for m in _BLOCK.finditer(text)}


def fill(text: str, generated: dict[str, str]) -> str:
    def sub(m: re.Match[str]) -> str:
        name = m.group(1)
        return (
            f"<!-- r2c:begin {name} -->\n{generated[name]}\n<!-- r2c:end {name} -->"
            if name in generated
            else m.group(0)
        )

    return _BLOCK.sub(sub, text)


def prose_metrics(text: str) -> list[str]:
    """Metric-looking numbers written outside generated blocks (ratios, percentages, cents amounts other than the
    $0.00 tolerance). The README states measured numbers only inside generated blocks."""
    outside = _BLOCK.sub("", text)
    hits = re.findall(r"\b\d+\s*/\s*\d+\b|\d+(?:\.\d+)?\s*%|\$\d[\d,]*\.\d{2}", outside)
    return [h for h in hits if h != "$0.00"]
