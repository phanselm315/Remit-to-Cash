"""Scorecard rendering. The markdown is generated from the JSON scorecard only, in a fixed section order:
gates -> false AUTO_CLEARs -> missed material exceptions -> matching and exception metrics -> field accuracy by
tag -> cost and latency -> what was not tested (spec section 9)."""

from __future__ import annotations


def _r(x: dict | None) -> str:
    if not x:
        return "n/a"
    return f"{x['n']}/{x['d']}" + ("" if x["d"] == 0 else f" ({x['n'] / x['d']:.1%})")


def _table(headers: list[str], rows: list[list[object]]) -> list[str]:
    out = ["| " + " | ".join(headers) + " |", "|" + "---|" * len(headers)]
    out += ["| " + " | ".join(str(c) for c in row) + " |" for row in rows]
    return out


def render_markdown(sc: dict) -> str:
    L: list[str] = []
    L.append(f"# Scorecard: run `{sc['run_id']}` ({sc['split']} split, {sc['n_cases']} cases)")
    L.append("")
    L.append(
        f"Generated from `scorecard.json`. Dataset `{sc['dataset_sha256'][:16]}...`, code "
        f"`{(sc.get('code_commit') or 'unknown')[:12]}`{' (dirty tree)' if sc.get('code_dirty') else ''}, "
        f"pipeline: {sc['pipeline']}."
    )
    L.append("")

    gs = sc["gate_summary"]
    L.append(f"## 1. Gate results: {gs['PASS']} PASS, {gs['FAIL']} FAIL, {gs['SKIPPED']} SKIPPED")
    L.append("")
    L += _table(
        ["Gate", "Status", "What it checks", "Items"],
        [
            [
                g["gate_id"],
                f"**{g['status']}**",
                g["description"],
                "; ".join(g["items"][:6]) + (f" (+{len(g['items']) - 6} more)" if len(g["items"]) > 6 else "")
                or "none",
            ]
            for g in sc["gates"]
        ],
    )
    L.append("")

    fa = sc["false_auto_clear"]
    L.append(f"## 2. False AUTO_CLEARs: {fa['count']} items, ${fa['dollars']}")
    L.append("")
    L.append("Items the run proposed for posting that the golden set says needed a person.")
    L.append("")
    if fa["items"]:
        L += _table(
            ["Case", "Item", "Expected", "Dollars"],
            [[i["case_id"], i["item"], i["expected"], i["dollars"]] for i in fa["items"]],
        )
    else:
        produced = sc.get("outputs_produced", sc["pipeline_ran"])  # older scorecards carry only pipeline_ran
        L.append("None." if produced else "Not measurable: no case produced output.")
    L.append("")

    mt = sc["material"]
    L.append(f"## 3. Missed material exceptions (dollars at risk >= ${mt['threshold']})")
    L.append("")
    L.append(
        f"Material-exception recall: {_r(mt['recall'])}. Missed material dollars: ${mt['missed_dollars']}. "
        f"Missed dollars, all exceptions: ${sc['exceptions']['missed_dollars_all']}."
    )
    L.append("")
    if mt["missed"]:
        L += _table(
            ["Case", "Type", "Entity", "Dollars"],
            [[m["case_id"], m["type"], m["entity"], m["dollars"]] for m in mt["missed"][:40]],
        )
        if len(mt["missed"]) > 40:
            L.append(f"... {len(mt['missed']) - 40} more in failures.jsonl")
    L.append("")

    L.append("## 4. Matching and exception metrics")
    L.append("")
    rows = [[name, _r(v["precision"]), _r(v["recall"])] for name, v in sc["matching"].items()]
    L += _table(["Links", "Precision", "Recall"], rows)
    L.append("")
    ex = sc["exceptions"]
    L.append(
        f"Exception detection overall: precision {_r(ex['overall']['precision'])}, recall "
        f"{_r(ex['overall']['recall'])}. On detected exceptions: dollars exact {_r(ex['dollars_exact'])}, "
        f"disposition agrees {_r(ex['disposition_agree'])}."
    )
    L.append("")
    L += _table(
        ["Type", "Expected", "Precision", "Recall"],
        [[t, v["tp"] + v["fn"], _r(v["precision"]), _r(v["recall"])] for t, v in ex["by_type"].items()],
    )
    L.append("")
    dp = sc["dispositions"]
    L.append(
        f"Item dispositions agree: {_r(dp['agree'])}. Review burden (share of items routed to REVIEW or BLOCK): "
        f"run {_r(dp['review_burden_run'])}, golden {_r(dp['review_burden_expected'])}."
    )
    nv = sc.get("narratives")
    if nv:
        L.append("")
        if nv.get("status") in ("RAN", "RECHECKED"):
            how = " (number check re-run on the saved narratives)" if nv["status"] == "RECHECKED" else ""
            L.append(
                f"Review narratives{how}: kept {_r(nv['kept'])} after the number check; dropped for an unsupported "
                f"number {nv['dropped_number_check']}, dropped for another reason {nv['dropped_other']}."
            )
            for d in nv["dropped"]:
                L.append(f"- dropped: {d['case_id']} {d['type']} {d['entity']}: {d['reason']}")
        else:
            L.append(f"Review narratives: SKIPPED ({nv.get('why', '')}).")
    L.append("")
    labels = ["AUTO_CLEAR", "REVIEW", "BLOCK", "(none)"]
    L += _table(
        ["Expected \\ Run"] + labels, [[e] + [dp["confusion"].get(e, {}).get(p, 0) for p in labels] for e in labels[:3]]
    )
    L.append("")

    fd = sc["fields"]
    L.append(f"## 5. Field accuracy: {_r(fd['overall'])}")
    L.append("")
    L.append(
        f"Values filled where the document has none: {fd['fills']}. Extra records not in the golden set: "
        f"{fd['extra_records']}."
    )
    L.append("")
    L += _table(["Path", "Accuracy"], [[k, _r(v)] for k, v in fd["by_path"].items()])
    L.append("")
    L += _table(
        ["Tag", "Field accuracy", "Exception recall"],
        [[k, _r(v), _r(sc["exceptions"]["recall_by_tag"].get(k))] for k, v in fd["by_tag"].items()],
    )
    L.append("")
    L += _table(["Field", "Accuracy"], [[k, _r(v)] for k, v in fd["by_field"].items()])
    L.append("")
    pv = fd["provenance"]
    L.append(f"Provenance on model-extracted values: valid {_r(pv['valid'])}, uncited {pv['uncited']}.")
    L.append("")

    cl = sc["cost_latency"]
    L.append("## 6. Cost and latency")
    L.append("")
    L.append(
        f"Model cost ${cl['cost_usd']:.4f} over {cl['documents']} documents "
        f"(${cl['cost_per_doc']:.4f} per document); tokens in {cl['input_tokens']}, out {cl['output_tokens']}. "
        f"Latency: total {cl['latency_s_total']:.2f}s, mean per case {cl['latency_s_mean']:.2f}s."
    )
    if cl.get("narrative_cost_usd"):
        L.append("")
        L.append(
            f"Narrative model cost ${cl['narrative_cost_usd']:.4f}; total model cost ${cl['total_cost_usd']:.4f}."
        )
    L.append("")

    L.append("## 7. What was not tested")
    L.append("")
    L += [f"- {x}" for x in sc["not_tested"]]
    L.append("")
    return "\n".join(L)
