"""Domain adapter for the eval harness: `r2c eval --split dev|holdout --run-id <id>`.

Loads golden cases, obtains one RunOutput per case (from the pipeline, or from a predictions directory), and
grades it against the golden expected outputs with evalkit. The harness reads golden case files; the pipeline
never does (it only sees each case's inputs/ folder).
"""

from __future__ import annotations

import json
import time
import traceback
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path

from pydantic import ValidationError

from evalkit.gates import Gate, summarize
from evalkit.manifest import build_manifest, git_commit
from evalkit.metrics import FieldResult, Ratio, accuracy_by, compare_records, exact, precision_recall
from evalkit.provenance import check_cite
from evalkit.scorecard import render_markdown
from r2c.schema import SCHEMA_VERSION, RunOutput

ROOT = Path(__file__).resolve().parents[2]
MATERIAL = Decimal("500.00")  # D-011: a reporting cut, not a target
# Normalized codes and how a paper remit may print them (used only by the provenance check).
CITE_SYNONYMS = {
    "CHK": ["CHECK", "CHK"],
    "EFT": ["EFT", "ACH"],
    "paid": ["PAID"],
    "denied": ["DENIED"],
    "reversal": ["REVERSAL", "REVERSED"],
}

NOT_TESTED_STATIC = [
    "Real X12 compliance: 835s are simplified and generated; no clearinghouse or payer variation beyond the scenarios.",
    "Real scans: paper remits are generated PDFs with a text layer; `ocr_degraded` varies layout, not pixels (R-11).",
    "Contracted-rate underpayment (EX11): on the cut line, not built.",
    "Human review: not built (no reviewer, resolution log or reason codes).",
    "Queue ranking is unit-tested, not scored here; the queue file and CFO report were not built.",
]


def _money_eq(a: object, b: object) -> bool:
    try:
        return Decimal(str(a)) == Decimal(str(b))
    except Exception:
        return False


def _canon_adjs(adjs: list[dict]) -> tuple:
    return tuple(sorted((a["group"], a["carc"], str(Decimal(a["amount"]))) for a in adjs))


def flatten(extraction: list[dict]) -> dict[str, dict]:
    """Flatten remittance extraction into keyed records: remit `doc`, claim `doc|ref`, line `doc|ref|seq`,
    provider adjustment `doc|PLB<i>`. Field names carry their level (remit./claim./line./plb.)."""
    recs: dict[str, dict] = {}
    for r in extraction:
        doc = r["doc_id"]
        recs[doc] = {
            f"remit.{k}": r.get(k)
            for k in ("payer_name", "payee_npi", "payment_method", "payment_amount", "trace_number", "payment_date")
        }
        recs[doc]["remit.claim_count"] = len(r.get("claims") or [])
        for c in r.get("claims") or []:
            ref = c.get("payer_claim_ref")
            if ref is None:
                continue
            ck = f"{doc}|{ref}"
            recs[ck] = {
                f"claim.{k}": c.get(k)
                for k in ("patient_ctrl_no", "patient_acct", "status", "charge", "paid", "patient_resp", "dos_from")
            }
            recs[ck]["claim.claim_adjustments"] = _canon_adjs(c.get("claim_adjustments") or [])
            recs[ck]["claim.line_count"] = len(c.get("lines") or [])
            for ln in c.get("lines") or []:
                lk = f"{ck}|{ln['seq']}"
                recs[lk] = {f"line.{k}": ln.get(k) for k in ("cpt", "units", "charge", "allowed", "paid")}
                mods = ln.get("modifiers")
                recs[lk]["line.modifiers"] = None if mods is None else tuple(sorted(mods))
                recs[lk]["line.adjustments"] = _canon_adjs(ln.get("adjustments") or [])
        for i, p in enumerate(r.get("provider_adjustments") or [], start=1):
            recs[f"{doc}|PLB{i}"] = {f"plb.{k}": p.get(k) for k in ("reason", "ref", "amount")}
    return recs


MONEY_FIELDS = {
    "remit.payment_amount",
    "claim.charge",
    "claim.paid",
    "claim.patient_resp",
    "line.charge",
    "line.allowed",
    "line.paid",
    "plb.amount",
}


def comparators(fields: set[str]) -> dict:
    return {f: (_money_eq if f in MONEY_FIELDS else exact) for f in sorted(fields)}


def load_cases(golden: Path, split: str) -> list[dict]:
    return [json.loads(p.read_text()) for p in sorted((golden / split).glob("*/case.json"))]


def page_texts(pdf_path: Path) -> list[str]:
    """The same page text the extractor saw (text layer, or OCR for a scanned PDF), so cites are checked against it."""
    from r2c.ingest.pdf_text import page_texts as pipeline_page_texts

    return pipeline_page_texts(pdf_path)


def get_output(case_dir: Path, case_id: str, predictions: Path | None) -> tuple[dict | None, str | None, float]:
    t0 = time.perf_counter()
    try:
        if predictions is not None:
            p = predictions / f"{case_id}.json"
            if not p.exists():
                return None, "no prediction file", 0.0
            raw = json.loads(p.read_text())
        else:
            from r2c.pipeline import run_bundle

            raw = run_bundle(case_dir / "inputs")
            if hasattr(raw, "model_dump"):
                raw = raw.model_dump(mode="json")
        out = RunOutput.model_validate(raw).model_dump(mode="json")
        return out, None, time.perf_counter() - t0
    except ValidationError as e:
        return None, f"schema invalid: {e.error_count()} error(s): {str(e).splitlines()[0]}", time.perf_counter() - t0
    except NotImplementedError as e:
        return None, f"pipeline not implemented: {e}", time.perf_counter() - t0
    except Exception as e:  # a crash is a result, recorded, never hidden
        return (
            None,
            f"error: {type(e).__name__}: {e} @ {traceback.format_exc().splitlines()[-3].strip()}",
            (time.perf_counter() - t0),
        )


def evaluate(
    golden: Path,
    split: str,
    run_id: str,
    predictions: Path | None = None,
    out_root: Path | None = None,
    narrate=None,
) -> dict:
    """narrate: step 7 callable (RunOutput dict -> (narrative rows, usage rows)). When the pipeline runs and none is
    given, the configured narrator is used if ANTHROPIC_API_KEY is set; graded saved predictions get none."""
    code_at_start = git_commit(ROOT)  # the code that runs; a tree changed mid-run marks the run dirty
    out_root = out_root or ROOT / "runs"
    run_dir = out_root / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    manifest_g = json.loads((golden / "manifest.json").read_text())
    cases = load_cases(golden, split)
    failures: list[dict] = []
    field_results: list[FieldResult] = []
    sets: dict[str, tuple[set, set]] = defaultdict(lambda: (set(), set()))
    ex_exp: dict[tuple, dict] = {}
    ex_pred: dict[tuple, dict] = {}
    items_exp: dict[tuple, str] = {}
    items_pred: dict[tuple, str] = {}
    item_dollars: dict[tuple, Decimal] = {}
    case_tags: dict[str, list[str]] = {}
    errors: list[str] = []
    fills = extra = 0
    cite_ok = cite_n = uncited = 0
    cite_fail: list[str] = []
    phantom_deposits: list[str] = []
    usage_rows: list[dict] = []
    latencies: list[float] = []
    n_docs = 0
    # A regrade is labeled without its folder path, so no local path or user name lands in a run file.
    pipeline_label = "regrade of saved outputs" if predictions else "r2c.pipeline.run_bundle"
    if narrate is None and predictions is None:
        from r2c.report.narratives import default_narrator

        nr = default_narrator()
        narrate = nr.run if nr is not None else None
    narr_rows: list[dict] = []
    narr_usage: list[dict] = []
    outputs_by_case: dict[str, dict] = {}
    (run_dir / "outputs").mkdir(exist_ok=True)
    from r2c.extract.raw import set_raw_dir

    # Raw model responses for this run (cleared again after the case loop; every evaluate() sets it afresh).
    set_raw_dir(run_dir / "raw" if predictions is None else None)

    for case in cases:
        cid = case["case_id"]
        exp = case["expected"]
        tags = case["tags"] + [f"path:{case['path']}"]
        case_tags[cid] = tags
        case_dir = golden / split / cid
        n_docs += len(exp["extraction"])
        out, err, lat = get_output(case_dir, cid, predictions)
        latencies.append(lat)
        # expected sides are always registered, so a failed case counts as missed, never as skipped
        e_recs = {f"{cid}::{k}": v for k, v in flatten(exp["extraction"]).items()}
        p_recs = {f"{cid}::{k}": v for k, v in flatten(out["extraction"]).items()} if out else {}
        groups = {k: tuple(tags) for k in e_recs}
        allf = {f for rec in e_recs.values() for f in rec}
        fr = compare_records(e_recs, p_recs, comparators(allf), groups)
        field_results += fr
        for r in fr:
            if not r.correct:
                failures.append(
                    {
                        "case_id": cid,
                        "kind": "field_mismatch",
                        "record": r.key,
                        "field": r.field,
                        "expected": _j(r.expected),
                        "predicted": _j(r.predicted),
                        "tags": tags,
                    }
                )
            if r.expected is None and r.predicted is not None:
                fills += 1
        extra += len(set(p_recs) - set(e_recs))

        def reg(name: str, e_items, p_items, cid: str = cid) -> None:
            sets[name][0].update((cid, *x) for x in e_items)
            sets[name][1].update((cid, *x) for x in p_items)

        reg(
            "remit_to_claim",
            [(x["remit_id"], x["payer_claim_ref"], x["claim_id"]) for x in exp["claim_links"]],
            [(x["remit_id"], x["payer_claim_ref"], x["claim_id"]) for x in (out or {}).get("claim_links", [])],
        )
        reg(
            "offset_to_claim",
            [(x["remit_id"], x["index"], x["claim_id"]) for x in exp["offset_links"]],
            [(x["remit_id"], x["index"], x["claim_id"]) for x in (out or {}).get("offset_links", [])],
        )
        reg(
            "remit_to_deposit",
            [(x["remit_id"], x["deposit_id"]) for x in exp["deposit_links"]],
            [(x["remit_id"], x["deposit_id"]) for x in (out or {}).get("deposit_links", [])],
        )
        for e in exp["exceptions"]:
            ex_exp[(cid, e["type"], e["entity"])] = e
        for e in (out or {}).get("exceptions", []):
            ex_pred[(cid, e["type"], e["entity"])] = e

        # dispositions per item; dollars for false AUTO_CLEAR reporting
        paid_by_cp = {
            f"{r['doc_id']}|{c['payer_claim_ref']}": c["paid"] for r in exp["extraction"] for c in r["claims"]
        }
        bank = _bank_amounts(case_dir / "inputs" / "bank_deposits.csv")
        for kind in ("claim_payments", "deposits"):
            for item, d in exp["dispositions"][kind].items():
                items_exp[(cid, kind, item)] = d
                amt = paid_by_cp.get(item) if kind == "claim_payments" else bank.get(item)
                item_dollars[(cid, kind, item)] = abs(Decimal(amt)) if amt is not None else Decimal("0")
            for item, d in ((out or {}).get("dispositions", {}).get(kind, {})).items():
                items_pred[(cid, kind, item)] = d

        if out is None:
            errors.append(f"{cid}: {err}")
            failures.append({"case_id": cid, "kind": "case_error", "detail": err, "tags": tags})
            continue

        # in-transit remits (spec 6.3): a disagreement is a failure row, never only a ratio
        exp_it, pred_it = sorted(exp.get("in_transit", [])), sorted(out.get("in_transit", []))
        if exp_it != pred_it:
            failures.append(
                {"case_id": cid, "kind": "in_transit_mismatch", "expected": exp_it, "predicted": pred_it, "tags": tags}
            )

        # cash kept separate: every predicted deposit link must name a real deposit record
        for x in out["deposit_links"]:
            if x["deposit_id"] not in bank:
                phantom_deposits.append(f"{cid}:{x['remit_id']}->{x['deposit_id']}")

        # provenance on model-extracted (pdf) values
        for r in out["extraction"]:
            if r["format"] != "pdf":
                continue
            pdf = case_dir / "inputs" / "remits" / f"{r['doc_id']}.pdf"
            if not pdf.exists():
                continue
            texts = page_texts(pdf)
            cites = out["provenance"].get(r["doc_id"], {})
            for key, rec in flatten([r]).items():
                for f, v in rec.items():
                    if v is None or f.endswith(("_count", "adjustments")) or f == "line.modifiers":
                        continue
                    c = cites.get(f"{key}::{f}")
                    if c is None:
                        uncited += 1
                        continue
                    cite_n += 1
                    ok, seg = check_cite(texts, c["page"], tuple(c["span"]), v, CITE_SYNONYMS)
                    cite_ok += int(ok)
                    if not ok:
                        cite_fail.append(f"{cid}:{key}::{f}")
                        failures.append(
                            {
                                "case_id": cid,
                                "kind": "cite_failed",
                                "record": key,
                                "field": f,
                                "value": v,
                                "span_text": seg,
                                "tags": tags,
                            }
                        )
        outputs_by_case[cid] = out
        for u in out["usage"]:
            usage_rows.append({"case_id": cid, "step": "extract", **u})
        (run_dir / "outputs" / f"{cid}.json").write_text(newline="\n", data=json.dumps(out, indent=2) + "\n")
        if narrate is not None:
            n_rows, n_use = narrate(out)
            narr_rows += [{"case_id": cid, **r} for r in n_rows]
            narr_usage += [{"case_id": cid, "step": "narrative", **u} for u in n_use]

    set_raw_dir(None)

    # ---------------------------------------------------------------- metrics
    matching = {name: precision_recall(e, p) for name, (e, p) in sets.items()}
    for name, prr in matching.items():
        failures += [{"case_id": x[0], "kind": f"{name}_missed", "link": list(x[1:])} for x in prr.missed]
        failures += [{"case_id": x[0], "kind": f"{name}_spurious", "link": list(x[1:])} for x in prr.spurious]
    ex_all = precision_recall(ex_exp.keys(), ex_pred.keys())
    by_type = {}
    for t in sorted({k[1] for k in ex_exp} | {k[1] for k in ex_pred}):
        by_type[t] = precision_recall([k for k in ex_exp if k[1] == t], [k for k in ex_pred if k[1] == t])
    found = [k for k in ex_exp if k in ex_pred]
    dollars_exact = Ratio(
        sum(_money_eq(ex_exp[k]["dollars_at_risk"], ex_pred[k]["dollars_at_risk"]) for k in found), len(found)
    )
    disp_agree = Ratio(sum(ex_exp[k]["disposition"] == ex_pred[k]["disposition"] for k in found), len(found))
    for k in found:
        if not _money_eq(ex_exp[k]["dollars_at_risk"], ex_pred[k]["dollars_at_risk"]):
            failures.append(
                {
                    "case_id": k[0],
                    "kind": "exception_dollars_mismatch",
                    "type": k[1],
                    "entity": k[2],
                    "expected": ex_exp[k]["dollars_at_risk"],
                    "predicted": ex_pred[k]["dollars_at_risk"],
                    "tags": case_tags[k[0]],
                }
            )
        if ex_exp[k]["disposition"] != ex_pred[k]["disposition"]:
            failures.append(
                {
                    "case_id": k[0],
                    "kind": "exception_disposition_mismatch",
                    "type": k[1],
                    "entity": k[2],
                    "expected": ex_exp[k]["disposition"],
                    "predicted": ex_pred[k]["disposition"],
                    "tags": case_tags[k[0]],
                }
            )
    missed = [k for k in ex_exp if k not in ex_pred]
    for k in missed:
        failures.append(
            {
                "case_id": k[0],
                "kind": "exception_missed",
                "type": k[1],
                "entity": k[2],
                "dollars": ex_exp[k]["dollars_at_risk"],
                "tags": case_tags[k[0]],
            }
        )
    for k in ex_pred:
        if k not in ex_exp:
            failures.append(
                {
                    "case_id": k[0],
                    "kind": "exception_spurious",
                    "type": k[1],
                    "entity": k[2],
                    "dollars": ex_pred[k]["dollars_at_risk"],
                    "tags": case_tags.get(k[0], []),
                }
            )
    missed_all = sum((Decimal(ex_exp[k]["dollars_at_risk"]) for k in missed), Decimal("0"))
    material_keys = [k for k in ex_exp if Decimal(ex_exp[k]["dollars_at_risk"]) >= MATERIAL]
    material_missed = [k for k in material_keys if k not in ex_pred]
    rec_by_tag: dict[str, Ratio] = {}
    for tag in sorted({t for ts in case_tags.values() for t in ts}):
        ks = [k for k in ex_exp if tag in case_tags[k[0]]]
        rec_by_tag[tag] = Ratio(sum(k in ex_pred for k in ks), len(ks))

    false_ac = [k for k, d in items_pred.items() if d == "AUTO_CLEAR" and items_exp.get(k) != "AUTO_CLEAR"]
    fa_items = [
        {
            "case_id": k[0],
            "item": f"{k[1]}:{k[2]}",
            "expected": items_exp.get(k, "(not an item)"),
            "dollars": f"{item_dollars.get(k, Decimal('0')):.2f}",
        }
        for k in sorted(false_ac)
    ]
    failures += [{"kind": "false_auto_clear", **i} for i in fa_items]
    # every other item-disposition disagreement (including a missing or extra item) is also a failure row
    for k in sorted(set(items_exp) | set(items_pred)):
        e, p = items_exp.get(k, "(not an item)"), items_pred.get(k, "(none)")
        if e != p and k not in false_ac:
            failures.append(
                {
                    "case_id": k[0],
                    "kind": "item_disposition_mismatch",
                    "item": f"{k[1]}:{k[2]}",
                    "expected": e,
                    "predicted": p,
                }
            )
    labels = ("AUTO_CLEAR", "REVIEW", "BLOCK")
    confusion: dict[str, Counter] = defaultdict(Counter)
    for k, e in items_exp.items():
        confusion[e][items_pred.get(k, "(none)")] += 1
    agree = Ratio(sum(items_pred.get(k) == e for k, e in items_exp.items()), len(items_exp))
    burden_run = Ratio(sum(items_pred.get(k) in ("REVIEW", "BLOCK") for k in items_exp), len(items_exp))
    burden_exp = Ratio(sum(e in ("REVIEW", "BLOCK") for e in items_exp.values()), len(items_exp))

    fields_overall = Ratio(sum(r.correct for r in field_results), len(field_results))
    by_path = accuracy_by(field_results, lambda r: [t for t in r.groups if t.startswith("path:")])
    by_tag = accuracy_by(field_results, lambda r: [t for t in r.groups if not t.startswith("path:")])
    by_field = accuracy_by(field_results, lambda r: [r.field])

    outputs_produced = len(errors) < len(cases)
    ex05 = [k for k in ex_exp if k[1] == "EX05"]
    gates = [
        Gate("G1-output", "Every case produced a schema-valid RunOutput", "PASS" if not errors else "FAIL", errors),
        Gate(
            "G2-no-false-auto-clear",
            "No item proposed for posting that needed a person",
            "SKIPPED" if not outputs_produced else ("PASS" if not false_ac else "FAIL"),
            [f"{i['case_id']} {i['item']} (${i['dollars']})" for i in fa_items]
            or ([] if outputs_produced else ["no case produced output"]),
        ),
        Gate(
            "G3-invariants-surfaced",
            "Every balancing violation in truth is raised as EX05",
            "SKIPPED" if not outputs_produced else ("PASS" if all(k in ex_pred for k in ex05) else "FAIL"),
            [f"{k[0]} {k[2]}" for k in ex05 if k not in ex_pred] if outputs_produced else ["no case produced output"],
        ),
        Gate(
            "G4-no-fill",
            "No value reported where the document has none",
            "SKIPPED" if not outputs_produced else ("PASS" if fills == 0 else "FAIL"),
            [f"{fills} filled value(s)"] if fills else ([] if outputs_produced else ["no case produced output"]),
        ),
        Gate(
            "G5-cash-separate",
            "Every deposit link names a real deposit record (a remit is never proof of cash)",
            "SKIPPED" if not outputs_produced else ("PASS" if not phantom_deposits else "FAIL"),
            phantom_deposits if outputs_produced else ["no case produced output"],
        ),
        Gate(
            "G6-provenance",
            "Every model-extracted value cites a span that contains it",
            "SKIPPED" if cite_n + uncited == 0 else ("PASS" if not cite_fail and uncited == 0 else "FAIL"),
            cite_fail + ([f"{uncited} uncited value(s)"] if uncited else [])
            if cite_n + uncited
            else ["no model-extracted values in this run"],
        ),
    ]

    cost = sum(u.get("cost_usd", 0.0) for u in usage_rows)
    narr_cost = sum(u.get("cost_usd", 0.0) for u in narr_usage)
    narratives: dict
    saved_narr = predictions.parent / "narratives.jsonl" if predictions is not None else None
    recheck = saved_narr is not None and saved_narr.exists() and narrate is None
    if recheck:
        assert saved_narr is not None
        narr_rows = recheck_narratives(saved_narr, outputs_by_case)
    if narrate is None and not recheck:
        narratives = {"status": "SKIPPED", "why": "no narrator configured for this run"}
    else:
        kept = [r for r in narr_rows if r["status"] == "kept"]
        num_fail = [r for r in narr_rows if r["status"] == "dropped" and r.get("unsupported")]
        narratives = {
            # RECHECKED: a regrade re-ran the number check on the saved narratives (no model call)
            "status": "RECHECKED" if recheck else "RAN",
            "check": "every number in a narrative must appear in its exception's facts; failures are dropped",
            "kept": Ratio(len(kept), len(narr_rows)).to_json(),
            "dropped_number_check": len(num_fail),
            "dropped_other": len(narr_rows) - len(kept) - len(num_fail),
            "dropped": [
                {"case_id": r["case_id"], "type": r["type"], "entity": r["entity"], "reason": r["reason"]}
                for r in narr_rows
                if r["status"] != "kept"
            ],
            "cost_usd": narr_cost,
        }
        failures += [{"kind": "narrative_dropped", **d} for d in narratives["dropped"]]
    not_tested = list(NOT_TESTED_STATIC)
    if not outputs_produced:
        not_tested.insert(0, "Everything downstream of the harness: no case produced pipeline output in this run.")
    if split != "holdout":
        not_tested.append("Holdout split: frozen until Phase 7; this run is dev only.")
    if narrate is None and not recheck:
        not_tested.append("Review narratives (step 7) and the LLM judge: not scored in this run.")
    else:
        not_tested.append(
            "Review narratives (step 7): graded only by the deterministic number check; cause, evidence and next "
            "step are not scored (the LLM judge, Phase 5, is on the cut line)."
        )

    sc = {
        "run_id": run_id,
        "split": split,
        "n_cases": len(cases),
        "dataset_sha256": manifest_g["splits"][split]["aggregate_sha256"],
        "pipeline": pipeline_label,
        # "regrade": saved outputs graded again; no pipeline, no model call (D-027)
        "mode": "regrade" if predictions is not None else "run",
        # pipeline_ran: the pipeline produced these outputs in this run (never on a regrade);
        # outputs_produced: at least one case has an output to grade (drives SKIPPED gates)
        "pipeline_ran": outputs_produced and predictions is None,
        "outputs_produced": outputs_produced,
        "gates": [g.to_json() for g in gates],
        "gate_summary": summarize(gates),
        "false_auto_clear": {
            "count": len(fa_items),
            "dollars": f"{sum((Decimal(i['dollars']) for i in fa_items), Decimal('0')):.2f}",
            "items": fa_items,
        },
        "material": {
            "threshold": f"{MATERIAL:.2f}",
            "recall": Ratio(len(material_keys) - len(material_missed), len(material_keys)).to_json(),
            "missed_dollars": f"{_dsum(ex_exp[k]['dollars_at_risk'] for k in material_missed):.2f}",
            "missed": [
                {"case_id": k[0], "type": k[1], "entity": k[2], "dollars": ex_exp[k]["dollars_at_risk"]}
                for k in sorted(material_missed)
            ],
        },
        "matching": {n: p.to_json() for n, p in matching.items()},
        "exceptions": {
            "overall": ex_all.to_json(),
            "by_type": {t: p.to_json() for t, p in by_type.items()},
            "dollars_exact": dollars_exact.to_json(),
            "disposition_agree": disp_agree.to_json(),
            "missed_dollars_all": f"{missed_all:.2f}",
            "recall_by_tag": {k: v.to_json() for k, v in rec_by_tag.items()},
        },
        "dispositions": {
            "agree": agree.to_json(),
            "review_burden_run": burden_run.to_json(),
            "review_burden_expected": burden_exp.to_json(),
            "confusion": {e: dict(confusion[e]) for e in labels},
        },
        "fields": {
            "overall": fields_overall.to_json(),
            "fills": fills,
            "extra_records": extra,
            "by_path": {k: v.to_json() for k, v in by_path.items()},
            "by_tag": {k: v.to_json() for k, v in by_tag.items()},
            "by_field": {k: v.to_json() for k, v in by_field.items()},
            "provenance": {"valid": Ratio(cite_ok, cite_n).to_json(), "uncited": uncited},
        },
        "narratives": narratives,
        "cost_latency": {
            "narrative_cost_usd": narr_cost,
            "total_cost_usd": cost + narr_cost,
            "cost_usd": cost,
            "documents": n_docs,
            "cost_per_doc": cost / n_docs if n_docs else 0.0,
            "input_tokens": sum(u.get("input_tokens", 0) for u in usage_rows),
            "output_tokens": sum(u.get("output_tokens", 0) for u in usage_rows),
            "latency_s_total": sum(latencies),
            "latency_s_mean": sum(latencies) / len(latencies) if latencies else 0.0,
        },
        "not_tested": not_tested,
    }
    manifest = build_manifest(
        run_id,
        ROOT,
        {
            "golden": str(golden.relative_to(ROOT)) if golden.is_relative_to(ROOT) else str(golden),
            "split": split,
            "aggregate_sha256": sc["dataset_sha256"],
        },
        SCHEMA_VERSION,
        models=_models(),
        prompt_hashes=_prompts(),
        extra={"pipeline": pipeline_label, "mode": sc["mode"], "ocr": _ocr_info()},
        code_at_start=code_at_start,
    )
    sc["code_commit"] = manifest["code"]["commit"]
    sc["code_dirty"] = manifest["code"]["dirty"]
    (run_dir / "scorecard.json").write_text(newline="\n", data=json.dumps(sc, indent=2) + "\n")
    (run_dir / "scorecard.md").write_text(
        newline="\n", data=render_markdown(json.loads((run_dir / "scorecard.json").read_text()))
    )
    (run_dir / "failures.jsonl").write_text(
        newline="\n", data="".join(json.dumps(f, default=str) + "\n" for f in failures)
    )
    (run_dir / "costs.json").write_text(
        newline="\n", data=json.dumps({"total_usd": cost + narr_cost, "rows": usage_rows + narr_usage}, indent=2) + "\n"
    )
    (run_dir / "narratives.jsonl").write_text(newline="\n", data="".join(json.dumps(r) + "\n" for r in narr_rows))
    (run_dir / "manifest.json").write_text(newline="\n", data=json.dumps(manifest, indent=2) + "\n")
    return sc


def recheck_narratives(path: Path, outputs: dict[str, dict]) -> list[dict]:
    """Re-run the deterministic narrative check on saved narratives (no model call): the facts must still be the
    ones the saved output yields, and every number in a narrative must appear in them. Every REVIEW exception in
    the saved outputs must have a row; a missing one counts as dropped."""
    from r2c.report.narratives import facts_for, unsupported_numbers

    saved = [json.loads(ln) for ln in path.read_text(encoding="utf-8").splitlines() if ln.strip()]
    by_key = {(r["case_id"], r["type"], r["entity"]): r for r in saved}
    rows: list[dict] = []
    for cid, out in sorted(outputs.items()):
        for ex in out.get("exceptions", []):
            if ex["disposition"] != "REVIEW":
                continue
            base = {"case_id": cid, "bundle_id": out["bundle_id"], "type": ex["type"], "entity": ex["entity"]}
            r = by_key.get((cid, ex["type"], ex["entity"]))
            facts = facts_for(ex, out)
            if r is None:
                rows.append({**base, "status": "dropped", "reason": "no saved narrative", "narrative": None})
            elif r.get("facts") != facts:
                rows.append(
                    {
                        **base,
                        "status": "dropped",
                        "reason": "saved facts differ from the saved output",
                        "narrative": r.get("narrative"),
                    }
                )
            elif not r.get("narrative"):
                rows.append({**base, "status": "dropped", "reason": r.get("reason"), "narrative": None})
            else:
                bad = unsupported_numbers(r["narrative"], facts)
                if bad:
                    rows.append(
                        {
                            **base,
                            "status": "dropped",
                            "reason": f"number check failed: {bad}",
                            "narrative": r["narrative"],
                            "unsupported": bad,
                        }
                    )
                else:
                    rows.append({**base, "status": "kept", "reason": None, "narrative": r["narrative"]})
    return rows


def _dsum(xs) -> Decimal:
    return sum((Decimal(x) for x in xs), Decimal("0"))


def _j(v: object) -> object:
    return list(v) if isinstance(v, tuple) else v


def _bank_amounts(p: Path) -> dict[str, str]:
    import csv

    with p.open(newline="", encoding="utf-8") as fh:
        return {row["deposit_id"]: row["amount"] for row in csv.DictReader(fh)}


def _ocr_info() -> dict:
    try:
        from r2c.ingest.ocr import engine_info

        return engine_info()
    except Exception:
        return {}


def _models() -> dict:
    try:
        from r2c.config import MODELS

        return dict(MODELS)
    except Exception:
        return {}


def _prompts() -> dict:
    try:
        from r2c.config import prompt_hashes

        return prompt_hashes()
    except Exception:
        return {}
