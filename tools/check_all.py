"""Machine-checked phase exits (spec section 11). Runs each phase's exit commands and records exit codes and the
tail of their output in BUILD_STATE.json. A phase is `passed` only when every command exits 0; a narrative
"done" never counts (R-13).

Usage: python tools/check_all.py --phase 0|1|harness|2|3|4|6 [--no-record]
       python tools/check_all.py --run-complete <run_id>   # a recorded full dev run, scorecard rendered from JSON
       python tools/check_all.py --fails-before <fix_commit> <test_file>   # regression test fails at fix_commit^
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATE = ROOT / "BUILD_STATE.json"
PY = sys.executable

# Phase 4 targeted changes (spec section 9: at most two), each with its regression test.
PHASE4_FIXES = [
    (
        "fix 1: modifier cites verified on the printed value, whole tokens (D-026)",
        "2e5cff9d05b1f911d6e4f3890f4cf02af09230e3",
        "tests/test_regression_modifier_cites.py",
    ),
]

# OCR v2 targeted changes (D-033 to D-035), each with its regression test.
V2_FIXES = [
    (
        "D-033 change 1: blank amounts do not crash the core",
        "318debdb2c421a8be7d42bfe1c79871eb9fc5cfb",
        "tests/test_regression_missing_values.py",
    ),
    (
        "D-033 change 2: numeric-token repair before extraction and the cite check",
        "4b0f8bdb35d73846932d6c2c3d4608c7bf4f84f1",
        "tests/test_regression_token_repair.py",
    ),
    (
        "D-034: blank-value sweep",
        "5fd586bc6a54bee009ca175ca3c796980aea9f9f",
        "tests/test_blank_value_sweep.py",
    ),
    (
        "D-035: OCR-misread adjustment group codes",
        "7cdb30d840d94d7cfda32d3b152a7e77c863cbaa",
        "tests/test_regression_code_repair.py",
    ),
    (
        "D-036: decimal points misread inside amounts",
        "6833afe41a49fe0da6eaa8447a962f3c413a6fc9",
        "tests/test_regression_decimal_repair.py",
    ),
]

# v3 changes (D-037), each with its regression test.
V3_FIXES = [
    (
        "fix 1: OCR-misread identifiers, one ledger claim or BLOCK",
        "e34f13a5e7964daf34d9ba251779d0b60ce69260",
        "tests/test_regression_id_repair.py",
    ),
    (
        "fix 4: positional key for unreadable payer claim numbers",
        "b9e4867d8ff65b1ba1000d1f4eddd61c36f0ec4c",
        "tests/test_regression_unreadable_ref_key.py",
    ),
    (
        "fix 2: blank amount column marked from word positions",
        "a45a86bab049c51d4daa2fb2a27917d39eae898f",
        "tests/test_regression_column_gap.py",
    ),
    (
        "fix 3: second read of masked amounts",
        "bfe6b9e202a12031dca6783664f270cd1f67aded",
        "tests/test_regression_reread.py",
    ),
    (
        "D-038 option A: identifiers read below the cutoff",
        "dcb8bc747b913747653b88471955a3d66f9a2622",
        "tests/test_regression_masked_id.py",
    ),
]

PHASES: dict[str, list[tuple[str, list[str]]]] = {
    "0": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        ("pinned dependencies installed", [PY, "tools/check_all.py", "--deps"]),
        ("packages import", [PY, "-c", "import r2c, r2c.schema, evalkit, data_gen; print('imports ok')"]),
    ],
    "1": [
        (
            "truth invariants + regeneration matches manifest (dev and holdout)",
            [PY, "-m", "data_gen.generate", "--verify", "golden/v1"],
        ),
        ("truth invariant unit tests", [PY, "-m", "pytest", "-q", "tests/test_truth.py"]),
        (
            "golden set schema valid + coverage",
            [PY, "-m", "pytest", "-q", "tests/test_golden_set.py", "tests/test_schema.py"],
        ),
        ("import isolation", [PY, "-m", "pytest", "-q", "tests/test_import_isolation.py"]),
        ("privacy scan clean", [PY, "tools/privacy_scan.py"]),
    ],
    "harness": [
        (
            "eval harness self-tests and gate mutation tests",
            [PY, "-m", "pytest", "-q", "tests/test_harness.py", "tests/test_provenance.py"],
        ),
        ("guard hook tests", [PY, "-m", "pytest", "-q", "tests/test_hooks.py", "tests/test_privacy_scan.py"]),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
    ],
    "2": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        (
            "golden set unchanged (regeneration matches manifest)",
            [PY, "-m", "data_gen.generate", "--verify", "golden/v1"],
        ),
        ("unit + invariant tests on the deterministic core", [PY, "-m", "pytest", "-q", "tests/test_core_units.py"]),
        (
            "core reproduces golden on all 835 dev cases; every mutation killed",
            [PY, "-m", "pytest", "-q", "-rA", "tests/test_pipeline_835.py"],
        ),
        ("import isolation", [PY, "-m", "pytest", "-q", "tests/test_import_isolation.py"]),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
    ],
    "3": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        (
            "golden set unchanged (regeneration matches manifest)",
            [PY, "-m", "data_gen.generate", "--verify", "golden/v1"],
        ),
        (
            "paper extraction: cites, EX12, spend cap, API failures (fake model, no network)",
            [PY, "-m", "pytest", "-q", "tests/test_paper_extract.py"],
        ),
        ("full test suite", [PY, "-m", "pytest", "-q"]),
        (
            "baseline run 001: full dev run completed on committed code; scorecard.md generated from scorecard.json",
            [PY, "tools/check_all.py", "--run-complete", "001"],
        ),
        (
            "review narratives: number check drops unsupported numbers, REVIEW only, spend cap (fake model)",
            [PY, "-m", "pytest", "-q", "tests/test_narratives.py"],
        ),
        (
            "run 002 with narratives: full dev run on committed code; narratives ran and were graded",
            [PY, "tools/check_all.py", "--run-complete", "002", "--require-narratives"],
        ),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
    ],
    "4": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        (
            "golden set unchanged (regeneration matches manifest)",
            [PY, "-m", "data_gen.generate", "--verify", "golden/v1"],
        ),
        *[
            (f"{name}: regression test fails before the fix", [PY, "tools/check_all.py", "--fails-before", c, t])
            for name, c, t in PHASE4_FIXES
        ],
        *[(f"{name}: regression test passes after", [PY, "-m", "pytest", "-q", t]) for name, _, t in PHASE4_FIXES],
        ("full test suite", [PY, "-m", "pytest", "-q"]),
        (
            "dev re-run 003 after the fixes: complete on committed code, narratives graded",
            [PY, "tools/check_all.py", "--run-complete", "003", "--require-narratives"],
        ),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
    ],
    "6": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        (
            "golden set unchanged (regeneration matches manifest)",
            [PY, "-m", "data_gen.generate", "--verify", "golden/v1"],
        ),
        (
            "failure modes: missing input, malformed PDF, API failure, spend cap, skipped check, adversarial value",
            [PY, "-m", "pytest", "-q", "-rA", "tests/test_hardening.py"],
        ),
        (
            "earlier controls still hold (extraction, narratives, regression, harness gates)",
            [
                PY,
                "-m",
                "pytest",
                "-q",
                "tests/test_paper_extract.py",
                "tests/test_narratives.py",
                "tests/test_regression_modifier_cites.py",
                "tests/test_harness.py",
            ],
        ),
        ("full test suite", [PY, "-m", "pytest", "-q"]),
        ("import isolation", [PY, "-m", "pytest", "-q", "tests/test_import_isolation.py"]),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
    ],
    # OCR v2 (D-032): the Phase 6 exit again, for the scanned path, before the single v2 holdout run (phase v2-7).
    "v2-6": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        ("golden v1 unchanged", [PY, "-m", "data_gen.generate", "--verify", "golden/v1"]),
        ("golden v2 unchanged", [PY, "-m", "data_gen.generate", "--verify", "golden/v2"]),
        *[
            (f"{name}: regression test fails before the fix", [PY, "tools/check_all.py", "--fails-before", c, t])
            for name, c, t in V2_FIXES
        ],
        (
            "OCR failure modes: no Tesseract, blank scan, masking, scanned bundle inventory",
            [PY, "-m", "pytest", "-q", "-rA", "tests/test_ocr.py"],
        ),
        (
            "earlier failure modes still hold",
            [PY, "-m", "pytest", "-q", "tests/test_hardening.py", "tests/test_paper_extract.py"],
        ),
        ("full test suite", [PY, "-m", "pytest", "-q"]),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
        (
            "dev run v2-006 on golden v2: complete on committed code, narratives graded",
            [PY, "tools/check_all.py", "--run-complete", "v2-006", "--require-narratives"],
        ),
    ],
    # v3 (D-037): the scanned-path exit again before the single v3 holdout (phase v3-7); all six gates must pass on dev.
    "v3-6": [
        ("spec unchanged since approval", [PY, "tools/check_all.py", "--spec-hash"]),
        ("golden v1 unchanged", [PY, "-m", "data_gen.generate", "--verify", "golden/v1"]),
        ("golden v2 unchanged", [PY, "-m", "data_gen.generate", "--verify", "golden/v2"]),
        ("golden v3 unchanged", [PY, "-m", "data_gen.generate", "--verify", "golden/v3"]),
        *[
            (f"{name}: regression test fails before the fix", [PY, "tools/check_all.py", "--fails-before", c, t])
            for name, c, t in V2_FIXES + V3_FIXES
        ],
        (
            "OCR failure modes and earlier failure modes",
            [PY, "-m", "pytest", "-q", "tests/test_ocr.py", "tests/test_hardening.py", "tests/test_paper_extract.py"],
        ),
        ("full test suite", [PY, "-m", "pytest", "-q"]),
        ("lint", [PY, "-m", "ruff", "check", "."]),
        ("types", [PY, "-m", "mypy", "src/r2c", "evalkit", "data_gen", "tools"]),
        (
            "dev run v3-002 on golden v3: complete on committed code, narratives graded",
            [PY, "tools/check_all.py", "--run-complete", "v3-002", "--require-narratives"],
        ),
        ("dev run v3-002: every evaluation gate PASS", [PY, "tools/check_all.py", "--gates-pass", "v3-002"]),
    ],
    "8": [
        ("release gate (spec section 12) exits 0", [PY, "tools/release.py"]),
    ],
}


def fails_before(fix_commit: str, test_file: str) -> int:
    """The regression test, taken from the working tree, must fail on the code just before the fix (fix_commit^).
    Runs in a temporary git worktree, which is removed afterwards."""
    import shutil
    import tempfile

    tmp = Path(tempfile.mkdtemp(prefix="r2c-before-")) / "wt"
    add = subprocess.run(
        ["git", "worktree", "add", "--detach", str(tmp), f"{fix_commit}^"], cwd=ROOT, capture_output=True, text=True
    )
    if add.returncode != 0:
        print(f"could not check out {fix_commit[:12]}^: {add.stderr.strip()}")
        return 1
    try:
        (tmp / test_file).parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(ROOT / test_file, tmp / test_file)
        r = subprocess.run([PY, "-m", "pytest", "-q", test_file], cwd=tmp, capture_output=True, text=True)
        tail = (r.stdout + r.stderr).strip().splitlines()[-1:] or [""]
        print(f"at {fix_commit[:12]}^: pytest exit {r.returncode}: {tail[0]}")
        if r.returncode == 1:
            print("regression test fails before the fix: OK")
            return 0
        print("regression test did not fail (exit 1 expected) before the fix")
        return 1
    finally:
        subprocess.run(["git", "worktree", "remove", "--force", str(tmp)], cwd=ROOT, capture_output=True)


def gates_pass(run_id: str) -> int:
    """Every evaluation gate in the run's scorecard is PASS (none FAIL, none SKIPPED)."""
    sc = json.loads((ROOT / "runs" / run_id / "scorecard.json").read_text())
    bad = [f"{g['gate_id']}={g['status']}" for g in sc["gates"] if g["status"] != "PASS"]
    print(f"run {run_id}: gates {sc['gate_summary']}" + (f"; not PASS: {bad}" if bad else ""))
    return 1 if bad else 0


def run_complete(run_id: str, require_narratives: bool = False) -> int:
    """A dev run counts as complete when every dev case was graded, the run's code was a clean commit in this
    branch's history, and scorecard.md is exactly what evalkit renders from scorecard.json."""
    sys.path.insert(0, str(ROOT))
    from evalkit.scorecard import render_markdown

    d = ROOT / "runs" / run_id
    problems: list[str] = []
    need = ("scorecard.json", "scorecard.md", "failures.jsonl", "costs.json", "manifest.json")
    missing = [f for f in need if not (d / f).exists()]
    if missing:
        print(f"run {run_id}: missing {missing}")
        return 1
    sc = json.loads((d / "scorecard.json").read_text())
    golden = Path(json.loads((d / "manifest.json").read_text()).get("dataset", {}).get("golden") or "golden/v1")
    golden = golden if golden.is_absolute() else ROOT / golden  # the golden version the run was graded on
    n_dev = len(list((golden / "dev").glob("*/case.json")))
    if sc["split"] != "dev" or sc["n_cases"] != n_dev:
        problems.append(f"split {sc['split']} with {sc['n_cases']} cases; expected dev with {n_dev}")
    if not sc.get("pipeline_ran") or sc["pipeline"] != "r2c.pipeline.run_bundle":
        problems.append("scorecard is not from a pipeline run")
    commit = sc.get("code_commit")
    if not commit or sc.get("code_dirty"):
        problems.append(f"code commit {commit} dirty={sc.get('code_dirty')}")
    elif subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=ROOT).returncode != 0:
        problems.append(f"code commit {commit[:12]} is not in this branch's history")
    if (d / "scorecard.md").read_text() != render_markdown(sc):
        problems.append("scorecard.md differs from render_markdown(scorecard.json)")
    nv = sc.get("narratives") or {}
    if require_narratives:
        if nv.get("status") != "RAN" or not (d / "narratives.jsonl").exists():
            problems.append(f"narratives did not run (status {nv.get('status')})")
        elif len((d / "narratives.jsonl").read_text().splitlines()) != nv["kept"]["d"]:
            problems.append("narratives.jsonl row count differs from the scorecard")
    gs = sc["gate_summary"]
    print(
        f"run {run_id}: {sc['n_cases']} dev cases, code {str(commit)[:12]}, gates PASS {gs['PASS']} FAIL {gs['FAIL']} "
        f"SKIPPED {gs['SKIPPED']}, cost ${sc['cost_latency'].get('total_cost_usd', sc['cost_latency']['cost_usd']):.4f}"
        + (f", narratives kept {nv['kept']['n']}/{nv['kept']['d']}" if nv.get("status") == "RAN" else "")
    )
    for pr in problems:
        print(f"  PROBLEM: {pr}")
    return 1 if problems else 0


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def spec_hash() -> int:
    state = json.loads(STATE.read_text())
    want = state["spec"]["sha256_locked"]
    got = sha(ROOT / "BUILD_SPEC.md")
    print(f"BUILD_SPEC.md sha256 {got[:16]}... locked {want[:16]}... {'OK' if got == want else 'CHANGED'}")
    return 0 if got == want else 1


def deps() -> int:
    import re
    import tomllib
    from importlib.metadata import PackageNotFoundError, version

    py = tomllib.loads((ROOT / "pyproject.toml").read_text())
    pins = py["project"]["dependencies"] + py["project"]["optional-dependencies"]["dev"]
    rc = 0
    for pin in pins:
        name, want = re.split(r"==", pin)
        try:
            got = version(name)
        except PackageNotFoundError:
            got = None
        ok = got == want
        rc |= 0 if ok else 1
        print(f"{name}=={want}: {'OK' if ok else f'installed {got}'}")
    return rc


def run_phase(phase: str, record: bool) -> int:
    results = []
    for name, cmd in PHASES[phase]:
        p = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
        tail = (p.stdout + p.stderr).strip().splitlines()[-4:]
        results.append(
            {
                "check": name,
                "cmd": " ".join(c if c != PY else "python" for c in cmd),
                "exit_code": p.returncode,
                "output_tail": tail,
            }
        )
        print(f"[{'PASS' if p.returncode == 0 else 'FAIL'}] {name} (exit {p.returncode})")
        for ln in tail:
            print(f"      {ln}")
    status = "passed" if all(r["exit_code"] == 0 for r in results) else "failed"
    if record:
        state = json.loads(STATE.read_text())
        commit = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
        state.setdefault("phases", {})[phase] = {
            "status": status,
            "checked_utc": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            "base_commit": commit,
            "checks": results,
        }
        if phase == "1":
            state["artifacts"] = {"golden/v1/manifest.json": sha(ROOT / "golden/v1/manifest.json")}
        STATE.write_text(json.dumps(state, indent=2) + "\n")
    print(f"phase {phase}: {status}")
    return 0 if status == "passed" else 1


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=sorted(PHASES))
    ap.add_argument("--no-record", action="store_true")
    ap.add_argument("--spec-hash", action="store_true")
    ap.add_argument("--deps", action="store_true")
    ap.add_argument("--run-complete", metavar="RUN_ID")
    ap.add_argument("--require-narratives", action="store_true")
    ap.add_argument("--fails-before", nargs=2, metavar=("FIX_COMMIT", "TEST_FILE"))
    ap.add_argument("--gates-pass", metavar="RUN_ID")
    a = ap.parse_args()
    if a.gates_pass:
        return gates_pass(a.gates_pass)
    if a.run_complete:
        return run_complete(a.run_complete, a.require_narratives)
    if a.fails_before:
        return fails_before(*a.fails_before)
    if a.spec_hash:
        return spec_hash()
    if a.deps:
        return deps()
    return run_phase(a.phase, record=not a.no_record)


if __name__ == "__main__":
    sys.exit(main())
