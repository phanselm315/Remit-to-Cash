"""r2c command line. Implemented so far: run, eval, report. Others arrive with their phases."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
STATE = ROOT / "BUILD_STATE.json"


def _holdout_allowed(confirm: bool) -> tuple[bool, str]:
    if not confirm:
        return False, "holdout is frozen until Phase 7; pass --confirm-holdout in Phase 7 only"
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    phases = state.get("phases", {})
    if phases.get("6", {}).get("status") != "passed":
        return False, "holdout run requires Phase 6 passed in BUILD_STATE.json"
    runs = state.get("holdout_runs", [])
    approvals = [a for a in state.get("approvals", []) if a.get("item") == "second_holdout_run"]
    if runs and not approvals:
        return False, "a second holdout run requires a recorded approval (spec section 11)"
    return True, ""


def _holdout_regrade_allowed() -> tuple[bool, str]:
    """A predictions-only regrade of the holdout (D-027): no pipeline, no model, never counted as a holdout run.
    Allowed only after a recorded holdout run (so it cannot be used to look at the holdout early) and with the
    recorded approval."""
    state = json.loads(STATE.read_text()) if STATE.exists() else {}
    if state.get("phases", {}).get("6", {}).get("status") != "passed":
        return False, "holdout regrade requires Phase 6 passed in BUILD_STATE.json"
    if not state.get("holdout_runs"):
        return False, "holdout regrade requires a recorded holdout run to regrade"
    if not [a for a in state.get("approvals", []) if a.get("item") == "holdout_regrade"]:
        return False, "holdout regrade requires the recorded holdout_regrade approval (D-027)"
    return True, ""


def cmd_eval(a: argparse.Namespace) -> int:
    from r2c.evaluation import evaluate

    regrade = a.split == "holdout" and bool(a.predictions)
    if a.split == "holdout":
        ok, why = _holdout_regrade_allowed() if regrade else _holdout_allowed(a.confirm_holdout)
        if not ok:
            print(f"refused: {why}", file=sys.stderr)
            return 2
    sc = evaluate(
        Path(a.golden).resolve(),
        a.split,
        a.run_id,
        predictions=Path(a.predictions).resolve() if a.predictions else None,
    )
    gs = sc["gate_summary"]
    print(
        f"{'regrade' if sc.get('mode') == 'regrade' else 'run'} {a.run_id}: {sc['n_cases']} cases; "
        f"gates PASS {gs['PASS']} FAIL {gs['FAIL']} "
        f"SKIPPED {gs['SKIPPED']}; false AUTO_CLEAR {sc['false_auto_clear']['count']}; "
        f"wrote runs/{a.run_id}/"
    )
    if a.split == "holdout" and not regrade:  # a regrade is never a holdout run
        state = json.loads(STATE.read_text())
        state.setdefault("holdout_runs", []).append(a.run_id)
        STATE.write_text(json.dumps(state, indent=2) + "\n")
    return 0


def cmd_run(a: argparse.Namespace) -> int:
    """Run the pipeline on one bundle. Exit 2: unknown, unparseable or missing input (spec section 4, step 1).
    Exit 1: the model path failed or was refused (API failure, spend cap, extraction not configured)."""
    from r2c.extract.paper import ExtractionError
    from r2c.extract.spend import SpendCapExceeded
    from r2c.ingest.inventory import InventoryError
    from r2c.pipeline import PaperExtractionUnavailable, run_bundle

    try:
        out = run_bundle(Path(a.inputs))
    except InventoryError as e:
        print(f"stopped: {e}", file=sys.stderr)
        return InventoryError.exit_code
    except (ExtractionError, SpendCapExceeded, PaperExtractionUnavailable) as e:
        print(f"failed: {type(e).__name__}: {e}", file=sys.stderr)
        return 1
    text = out.model_dump_json(indent=2) + "\n"
    if a.out:
        Path(a.out).write_text(text)
    else:
        sys.stdout.write(text)
    return 0


def cmd_report(a: argparse.Namespace) -> int:
    """Version comparison tables from tracked scorecards (spec section 14). --write fills the generated blocks of the
    given markdown files in place; without it, the blocks are printed."""
    if a.review:
        if not a.inputs_root:
            print("--review needs --inputs-root DIR (the folder holding <case>/inputs for the run)", file=sys.stderr)
            return 2
        from r2c.report.review import write_review

        for d in a.review:
            print(f"wrote {write_review(Path(d), Path(a.inputs_root))}")
        return 0
    if a.queue:
        from r2c.report.queue import write_reports

        for d in a.queue:
            q, r = write_reports(Path(d))
            print(f"wrote {q} and {r}")
        return 0
    if not a.compare:
        print("give --compare, --queue RUN_DIR or --review RUN_DIR", file=sys.stderr)
        return 2
    from r2c.report.compare import blocks, fill

    gen = blocks()
    if not a.write:
        for name, body in gen.items():
            print(f"<!-- r2c:begin {name} -->\n{body}\n<!-- r2c:end {name} -->\n")
        return 0
    for f in a.write:
        p = Path(f)
        p.write_text(fill(p.read_text(encoding="utf-8"), gen), encoding="utf-8", newline="\n")
        print(f"filled generated blocks in {f}")
    return 0


def cmd_review_import(a: argparse.Namespace) -> int:
    """Exit 2 on any invalid decision; nothing is written then."""
    from r2c.report.review import ReviewImportError, import_decisions

    try:
        s = import_decisions(Path(a.decisions), Path(a.run))
    except ReviewImportError as err:
        print(f"refused: {err}", file=sys.stderr)
        return 2
    print(
        f"imported {s['imported']} decision(s) into {Path(a.run) / 'resolutions.jsonl'}; "
        f"items decided {s['decided_items']}, open {s['open_items']}; by action {s['by_action']}"
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="r2c")
    sub = ap.add_subparsers(dest="cmd", required=True)
    rp = sub.add_parser("report", help="README comparison tables, or a run's review queue and CFO report")
    rp.add_argument("--compare", action="store_true", help="versions listed in runs/release/versions.json")
    rp.add_argument("--queue", nargs="+", metavar="RUN_DIR", help="write queue.csv and cfo_report.md for saved runs")
    rp.add_argument("--write", nargs="*", metavar="FILE")
    rp.add_argument("--review", nargs="+", metavar="RUN_DIR", help="write review.html, the human review screen (D-039)")
    rp.add_argument("--inputs-root", metavar="DIR", help="for --review: the folder holding <case>/inputs for the run")
    rp.set_defaults(fn=cmd_report)
    rv = sub.add_parser("review", help="human review: import exported decisions into a run's resolution log")
    rv_sub = rv.add_subparsers(dest="review_cmd", required=True)
    ri = rv_sub.add_parser("import", help="validate decisions and append them to RUN_DIR/resolutions.jsonl")
    ri.add_argument("decisions")
    ri.add_argument("--run", required=True, metavar="RUN_DIR")
    ri.set_defaults(fn=cmd_review_import)
    r = sub.add_parser("run", help="run the pipeline on one bundle's inputs/ folder")
    r.add_argument("--inputs", required=True)
    r.add_argument("--out", help="write the RunOutput JSON here (default stdout)")
    r.set_defaults(fn=cmd_run)
    e = sub.add_parser("eval", help="grade a run against the golden set")
    e.add_argument("--split", choices=["dev", "holdout"], required=True)
    e.add_argument("--run-id", required=True)
    e.add_argument("--golden", default=str(ROOT / "golden" / "v1"))
    e.add_argument("--predictions", help="grade saved RunOutput JSON files (<case_id>.json) instead of running")
    e.add_argument("--confirm-holdout", action="store_true")
    e.set_defaults(fn=cmd_eval)
    a = ap.parse_args(argv)
    return a.fn(a)


if __name__ == "__main__":
    sys.exit(main())
