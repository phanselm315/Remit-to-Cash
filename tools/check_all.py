"""Machine-checked phase exits (spec section 11). Runs each phase's exit commands and records exit codes and the
tail of their output in BUILD_STATE.json. A phase is `passed` only when every command exits 0; a narrative
"done" never counts (R-13).

Usage: python tools/check_all.py --phase 0|1|harness|2 [--no-record]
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
}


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
    a = ap.parse_args()
    if a.spec_hash:
        return spec_hash()
    if a.deps:
        return deps()
    return run_phase(a.phase, record=not a.no_record)


if __name__ == "__main__":
    sys.exit(main())
