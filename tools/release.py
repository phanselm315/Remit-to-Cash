"""Release gate (spec section 12). Runs the release checks in order and lists PASS, FAIL and SKIPPED separately.
Any FAIL, or any SKIPPED on a required check, blocks the release (exit 1).

    python tools/release.py                 # the release gate
    python tools/release.py --snapshot-spend  # write runs/release/spend.json from the spend ledger

The gate checks the current release candidate. Since OCR v2 that is release candidate 2 on golden v2: the dev
release run `runs/release/v2/dev` (dev run v2-006) and the single v2 holdout run `runs/release/v2/holdout`
(holdout-rc2). For each, the gate checks it was a complete pipeline run on code whose pipeline is identical to HEAD's,
that every evaluation gate passed, and that a regrade of its saved outputs reproduces it (D-027). v1 is released at
tag `v1.0`; its runs under `runs/release/dev` and `runs/release/holdout` belong to that tag's code and are history
here. No check here calls a model or runs the pipeline on the holdout.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from collections.abc import Callable
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PY = sys.executable
RELEASE = ROOT / "runs" / "release"
PIPELINE_PATHS = [
    "src/r2c/pipeline.py",
    "src/r2c/extract",
    "src/r2c/recon",
    "src/r2c/exceptions",
    "src/r2c/ingest",
    "src/r2c/schema",
    "src/r2c/config.py",
    "src/r2c/prompts",
]
# Scorecard fields that measure correctness; a regrade of the same outputs must reproduce them exactly.
CORRECTNESS = [
    "split",
    "n_cases",
    "dataset_sha256",
    "gates",
    "gate_summary",
    "false_auto_clear",
    "material",
    "matching",
    "exceptions",
    "dispositions",
    "fields",
]
DOCS = ["README.md", "CASE_STUDY.md"]
# The release candidate the gate checks (OCR v2, release candidate 2) and the golden version it is graded on.
CANDIDATE = RELEASE / "v2"
GOLDEN = "golden/v2"


def run(cmd: list[str], cwd: Path = ROOT, env: dict | None = None) -> tuple[int, str]:
    p = subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, env=env)
    return p.returncode, (p.stdout + p.stderr).strip()


def tail(text: str, n: int = 2) -> str:
    return " | ".join(text.splitlines()[-n:])


def git(*args: str) -> str:
    return run(["git", *args])[1]


def pipeline_diff(base: str) -> str:
    return git("diff", "--stat", base, "HEAD", "--", *PIPELINE_PATHS)


def sc(path: Path) -> dict:
    return json.loads((path / "scorecard.json").read_text(encoding="utf-8"))


def reports_match(run_dir: Path) -> list[str]:
    """queue.csv and cfo_report.md must be exactly what `r2c report --queue` generates from the saved outputs."""
    sys.path.insert(0, str(ROOT / "src"))
    from r2c.report.queue import cfo_report, load_run, queue_csv, queue_rows

    outputs, narr, missing = load_run(run_dir)
    rows = queue_rows(outputs, narr)
    run_id = json.loads((run_dir / "scorecard.json").read_text(encoding="utf-8"))["run_id"]
    want = {"queue.csv": queue_csv(rows), "cfo_report.md": cfo_report(run_id, outputs, rows, missing)}
    probs = []
    for name, text in want.items():
        f = run_dir / name
        if not f.exists():
            probs.append(f"{name} missing")
        elif f.read_text(encoding="utf-8") != text:
            probs.append(f"{name} differs from what the saved outputs generate")
    return probs


def same_correctness(a: dict, b: dict) -> list[str]:
    """Fields that differ between a recorded scorecard and its regrade. Narrative results are compared too: the
    regrade re-runs the number check on the saved narratives (status RECHECKED instead of RAN)."""
    diff = [k for k in CORRECTNESS if a.get(k) != b.get(k)]
    na, nb = a.get("narratives") or {}, b.get("narratives") or {}
    if na.get("status") == "RAN":
        keys = ("kept", "dropped_number_check", "dropped_other")
        if nb.get("status") != "RECHECKED" or any(na.get(k) != nb.get(k) for k in keys):
            diff.append("narratives")
    return diff


def no_key_env() -> dict:
    env = {k: v for k, v in os.environ.items() if k != "ANTHROPIC_API_KEY"}
    return env


# ------------------------------------------------------------------------------------------------- checks


def c_lint_types() -> tuple[str, str]:
    rc1, o1 = run([PY, "-m", "ruff", "check", "."])
    rc2, o2 = run([PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"])
    return ("PASS" if rc1 == rc2 == 0 else "FAIL"), f"ruff: {tail(o1, 1)}; mypy: {tail(o2, 1)}"


def c_tests() -> tuple[str, str]:
    rc, o = run([PY, "-m", "pytest", "-q"], env=no_key_env())
    return (
        "PASS" if rc == 0 else "FAIL"
    ), "unit, invariant, mutation, import-isolation and failure-mode tests: " + tail(o, 1)


def c_truth() -> tuple[str, str]:
    outs, ok = [], True
    for g in ("golden/v1", "golden/v2"):
        rc, o = run([PY, "-m", "data_gen.generate", "--verify", g])
        ok = ok and rc == 0
        outs.append(f"{g}: {tail(o, 2)}")
    return ("PASS" if ok else "FAIL"), " | ".join(outs)


def _regrade(cwd: Path, split: str, run_id: str, outputs: Path, env: dict) -> tuple[int, str, Path]:
    cmd = [PY, "-m", "r2c.cli", "eval", "--split", split, "--run-id", run_id, "--predictions", str(outputs)]
    cmd += ["--golden", str(cwd / GOLDEN)]
    rc, o = run(cmd, cwd=cwd, env=env)
    return rc, o, cwd / "runs" / run_id


def c_dev_eval() -> tuple[str, str]:
    d = CANDIDATE / "dev"
    if not (d / "scorecard.json").exists():
        return "FAIL", f"{d.relative_to(ROOT)} missing"
    s = sc(d)
    probs = []
    if s["split"] != "dev" or s.get("mode") != "run" or not s.get("pipeline_ran"):
        probs.append("not a full dev pipeline run")
    if s.get("code_dirty"):
        probs.append("run made on a dirty tree")
    if pipeline_diff(s["code_commit"]):
        probs.append(f"pipeline code changed since the run's commit {s['code_commit'][:12]}")
    bad_gates = [g["gate_id"] for g in s["gates"] if g["status"] != "PASS"]
    if bad_gates:
        probs.append(f"gates not PASS: {bad_gates}")
    rc, o, out = _regrade(ROOT, "dev", "_release_check/dev", d / "outputs", no_key_env())
    if rc != 0:
        probs.append(f"regrade failed: {tail(o)}")
    elif diff := same_correctness(s, sc(out)):
        probs.append(f"regrade differs on {diff}")
    shutil.rmtree(ROOT / "runs" / "_release_check", ignore_errors=True)
    probs += reports_match(d)
    gs = s["gate_summary"]
    info = f"{s['n_cases']} cases, code {s['code_commit'][:12]}, gates {gs['PASS']}/{gs['FAIL']}/{gs['SKIPPED']}"
    return ("FAIL" if probs else "PASS"), info + ("; " + "; ".join(probs) if probs else "; regrade reproduces it")


def c_holdout() -> tuple[str, str]:
    d = CANDIDATE / "holdout"
    if not (d / "scorecard.json").exists():
        return "FAIL", f"{d.relative_to(ROOT)} missing"
    s = sc(d)
    state = json.loads((ROOT / "BUILD_STATE.json").read_text())
    recorded = [r for r in state.get("holdout_runs", []) if isinstance(r, dict) and r.get("run_id") == s["run_id"]]
    probs = []
    if s["split"] != "holdout" or not recorded:
        probs.append("not the recorded holdout run")
    if pipeline_diff(s["code_commit"]):
        probs.append(f"pipeline code changed since {s['code_commit'][:12]}: the holdout result no longer applies")
    bad_gates = [g["gate_id"] for g in s["gates"] if g["status"] != "PASS"]
    if bad_gates:
        probs.append(f"gates not PASS: {bad_gates}")
    rc, o, out = _regrade(ROOT, "holdout", "_release_check/holdout", d / "outputs", no_key_env())
    if rc != 0:
        probs.append(f"regrade refused or failed: {tail(o)}")
    elif diff := same_correctness(s, sc(out)):
        probs.append(f"regrade differs on {diff}")
    shutil.rmtree(ROOT / "runs" / "_release_check", ignore_errors=True)
    probs += reports_match(d)
    gs = s["gate_summary"]
    info = (
        f"{s['run_id']} ({s['n_cases']} cases, code {s['code_commit'][:12]}), gates {gs['PASS']}/{gs['FAIL']}/"
        f"{gs['SKIPPED']}; pipeline unchanged since; regraded from saved outputs, no second run"
    )
    return ("FAIL" if probs else "PASS"), info + ("; " + "; ".join(probs) if probs else "")


def c_privacy() -> tuple[str, str]:
    rc, o = run([PY, "tools/privacy_scan.py"])
    # exit 2: the private deny-list (kept outside the repo, R2C_PRIVATE_DENYLIST) was not available; a required SKIP
    status = {0: "PASS", 2: "SKIPPED"}.get(rc, "FAIL")
    return status, tail(o, 3)


def c_clean_clone() -> tuple[str, str]:
    if git("status", "--porcelain"):
        return "FAIL", "working tree not clean: commit first, the clone reproduces HEAD"
    head = git("rev-parse", "HEAD")
    tmp = Path(tempfile.mkdtemp(prefix="r2c-release-"))
    clone = tmp / "clone"
    try:
        rc, o = run(["git", "clone", "-q", "-c", "core.autocrlf=false", str(ROOT), str(clone)], cwd=tmp)
        if rc != 0:
            return "FAIL", f"clone failed: {tail(o)}"
        run(["git", "checkout", "-q", head], cwd=clone)
        env = no_key_env()
        env["PYTHONPATH"] = os.pathsep.join([str(clone / "src"), str(clone)])  # the clone's code, not this tree's
        rc, o = run([PY, "-c", "import r2c, sys; print(r2c.__file__)"], cwd=clone, env=env)
        if str(clone) not in o:
            return "FAIL", f"clone did not import its own code: {o}"
        probs = []
        for split, sub in (("dev", "dev"), ("holdout", "holdout")):
            src = clone / CANDIDATE.relative_to(ROOT) / sub
            rc, o, out = _regrade(clone, split, f"_clone/{sub}", src / "outputs", env)
            if rc != 0:
                probs.append(f"{split}: {tail(o)}")
            elif diff := same_correctness(sc(src), sc(out)):
                probs.append(f"{split} differs on {diff}")
        return ("FAIL" if probs else "PASS"), (
            f"fresh clone at {head[:12]}, no key: dev and holdout scorecards reproduced from tracked outputs"
            if not probs
            else "; ".join(probs)
        )
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


def c_readme() -> tuple[str, str]:
    sys.path.insert(0, str(ROOT / "src"))
    from r2c.report.compare import blocks, prose_metrics, read_blocks

    gen = blocks()
    probs = []
    for f in DOCS:
        p = ROOT / f
        if not p.exists():
            probs.append(f"{f} missing")
            continue
        text = p.read_text(encoding="utf-8")
        have = read_blocks(text)
        for name, body in have.items():
            if gen.get(name) != body:
                probs.append(f"{f}: block '{name}' differs from runs/release scorecards")
        if f == "README.md":
            missing = sorted(set(gen) - set(have))
            if missing:
                probs.append(f"README.md lacks generated blocks {missing}")
        hits = prose_metrics(text)
        if hits:
            probs.append(f"{f}: measured-looking numbers outside generated blocks: {hits[:5]}")
    return ("FAIL" if probs else "PASS"), (
        "README and case-study numbers equal the generated blocks from runs/release scorecards"
        if not probs
        else "; ".join(probs)
    )


CHECKS: list[tuple[str, Callable[[], tuple[str, str]], bool]] = [
    ("lint and types", c_lint_types, True),
    ("unit, invariant, mutation, import-isolation tests", c_tests, True),
    ("truth invariants", c_truth, True),
    ("full dev eval (release run)", c_dev_eval, True),
    ("holdout eval (single run, regraded)", c_holdout, True),
    ("privacy scan", c_privacy, True),
    ("clean-clone reproduction of the release scorecards", c_clean_clone, True),
    ("README numbers equal runs/release scorecards", c_readme, True),
]


def snapshot_spend() -> int:
    sys.path.insert(0, str(ROOT / "src"))
    from r2c import config

    rows = [json.loads(ln) for ln in config.SPEND_LEDGER.read_text().splitlines() if ln.strip()]
    by_step: dict[str, float] = {}
    for r in rows:
        by_step[r.get("step", "unknown")] = by_step.get(r.get("step", "unknown"), 0.0) + r["cost_usd"]
    out = {
        "source": "spend ledger (runs/spend_ledger.jsonl, gitignored): every model call made by this build",
        "calls": len(rows),
        "total_usd": round(sum(r["cost_usd"] for r in rows), 4),
        "by_step": {k: round(v, 4) for k, v in sorted(by_step.items())},
        "cap_usd": config.SPEND_CAP_USD,
        "first_call_utc": rows[0]["at_utc"] if rows else None,
        "last_call_utc": rows[-1]["at_utc"] if rows else None,
    }
    RELEASE.mkdir(parents=True, exist_ok=True)
    (RELEASE / "spend.json").write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8", newline="\n")
    print(json.dumps(out, indent=2))
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot-spend", action="store_true")
    a = ap.parse_args()
    if a.snapshot_spend:
        return snapshot_spend()
    results = []
    for name, fn, required in CHECKS:
        try:
            status, detail = fn()
        except Exception as e:  # a check that cannot run is never a pass
            status, detail = "SKIPPED", f"could not run: {type(e).__name__}: {e}"
        results.append((name, status, detail, required))
        print(f"[{status}] {name}: {detail}", flush=True)
    print()
    for status in ("PASS", "FAIL", "SKIPPED"):
        items = [n for n, s, _, _ in results if s == status]
        print(f"{status} ({len(items)}): {', '.join(items) if items else 'none'}")
    blocked = [n for n, s, _, req in results if s == "FAIL" or (s == "SKIPPED" and req)]
    print()
    print(
        "Pattern scans are imperfect: a clean privacy scan means no pattern matched, not that nothing sensitive exists."
    )
    print("RELEASE BLOCKED: " + ", ".join(blocked) if blocked else "release gate: all required checks PASS")
    return 1 if blocked else 0


if __name__ == "__main__":
    sys.exit(main())
