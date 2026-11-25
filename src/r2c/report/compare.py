"""Version-over-version tables for the README (spec section 14), generated from scorecard.json files only.

`runs/release/versions.json` lists the rows in order (baseline, each targeted change, the release dev run, the
holdout run), each pointing at a tracked scorecard. Every cell is read from that scorecard; every rate shows its
numerator and denominator; dev and holdout rows are labeled and never averaged. The README carries the output
between `<!-- r2c:begin NAME -->` and `<!-- r2c:end NAME -->` markers, and tools/release.py fails if a block differs
from what this module generates.
"""

from __future__ import annotations

import datetime as dt
import json
import re
import subprocess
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
        "Model cost / doc (incl. narratives)",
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
        return (
            f"- **{name}** (`{sc['run_id']}`, {sc['n_cases']} cases): gates {gs['PASS']} PASS / {gs['FAIL']} FAIL / "
            f"{gs['SKIPPED']} SKIPPED; false AUTO_CLEARs {sc['false_auto_clear']['count']}; material-exception "
            f"recall {_nd(sc['material']['recall'])} (missed ${sc['material']['missed_dollars']}); exception "
            f"precision {_nd(sc['exceptions']['overall']['precision'])}, recall "
            f"{_nd(sc['exceptions']['overall']['recall'])}; paper-remit field accuracy "
            f"{_nd(sc['fields']['by_path'].get('path:pdf'))}; cited values valid "
            f"{_nd(sc['fields']['provenance']['valid'])}; {narr}."
        )

    return "\n".join([line("Holdout, single run", ho), line("Dev, release run", dev)])


def _utc(ts: str) -> dt.datetime:
    return dt.datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone(dt.UTC)


def build_facts(root: Path = ROOT) -> dict[str, str]:
    """Start of the build (author date of the first commit in history) and its end (the recorded Phase 8 exit,
    the passed release gate), both from tracked records."""
    first = subprocess.run(
        ["git", "log", "--reverse", "--format=%aI"], cwd=root, capture_output=True, text=True, check=True
    ).stdout.split()[0]
    state = json.loads((root / "BUILD_STATE.json").read_text(encoding="utf-8"))
    return {"start": first, "end": state["phases"]["8"]["checked_utc"]}


def build_block(spend: dict, facts: dict[str, str]) -> str:
    start, end = _utc(facts["start"]), _utc(facts["end"])
    hours = (end - start).total_seconds() / 3600
    fmt = "%Y-%m-%d %H:%M UTC"
    return "\n".join(
        [
            f"- **Build time**: {hours:.1f} hours elapsed, from the first commit ({start.strftime(fmt)}) to the passed "
            f"release gate ({end.strftime(fmt)}). Elapsed time includes waits for approvals.",
            f"- **Model spend for the whole build**: ${spend['total_usd']:.2f} over {spend['calls']} calls "
            f"(extraction ${spend['by_step'].get('extract', 0):.2f}, narratives "
            f"${spend['by_step'].get('narrative', 0):.2f}) against a ${spend['cap_usd']:.0f} cap.",
        ]
    )


def blocks(versions: Path = VERSIONS, spend_path: Path = SPEND, facts: dict[str, str] | None = None) -> dict[str, str]:
    rows = load_versions(versions)
    spend = json.loads(spend_path.read_text(encoding="utf-8"))
    return {
        "build": build_block(spend, facts or build_facts()),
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
