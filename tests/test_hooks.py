import json
import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARD = ROOT / "tools" / "hooks" / "guard.py"


def call(tool, **ti):
    p = subprocess.run(
        [sys.executable, str(GUARD)],
        input=json.dumps({"tool_name": tool, "tool_input": ti}),
        capture_output=True,
        text=True,
        env={**os.environ, "CLAUDE_PROJECT_DIR": str(ROOT)},
    )
    return p.returncode


def test_spec_is_locked():
    assert call("Edit", file_path=str(ROOT / "BUILD_SPEC.md")) == 2
    assert call("Bash", command="sed -i s/a/b/ BUILD_SPEC.md") == 2


def test_holdout_is_unreadable_before_phase_7():
    assert call("Read", file_path=str(ROOT / "golden/v1/holdout/hold-001/case.json")) == 2
    assert call("Grep", pattern="EX0", path=str(ROOT / "golden/v1/holdout")) == 2
    assert call("Bash", command="cat golden/v1/holdout/hold-001/case.json") == 2


def test_ground_truth_locked_after_phase_1():
    state = json.loads((ROOT / "BUILD_STATE.json").read_text())
    expected = 2 if state["phases"].get("1", {}).get("status") == "passed" else 0
    assert call("Write", file_path=str(ROOT / "golden/v1/dev/dev-001/case.json")) == expected
    assert call("Edit", file_path=str(ROOT / "data_gen/expected/derive.py")) == expected


def test_ordinary_files_are_allowed():
    assert call("Edit", file_path=str(ROOT / "README.md")) == 0
    assert call("Read", file_path=str(ROOT / "golden/v1/dev/dev-001/case.json")) == 0


def test_force_adding_env_is_blocked():
    assert call("Bash", command="git add -f .env") == 2
    assert call("Bash", command="git add .env --force") == 2
    assert call("Bash", command="git add src/") == 0


def test_v2_holdout_is_unreadable_before_its_phase():
    # closed until phase v2-7 is opened in BUILD_STATE.json (the single rc2 holdout run opened it on 2026-11-27)
    state = json.loads((ROOT / "BUILD_STATE.json").read_text())
    is_open = state["phases"].get("v2-7", {}).get("status") in ("in_progress", "passed")
    expected = 0 if is_open else 2
    assert call("Read", file_path=str(ROOT / "golden/v2/holdout/hold-001/case.json")) == expected
    assert call("Bash", command="cat golden/v2/holdout/hold-001-scan/case.json") == expected
    assert call("Read", file_path=str(ROOT / "golden/v2/dev/dev-016-scan/case.json")) == 0


def test_v3_holdout_is_unreadable_before_its_phase():
    state = json.loads((ROOT / "BUILD_STATE.json").read_text())
    is_open = state["phases"].get("v3-7", {}).get("status") in ("in_progress", "passed")
    expected = 0 if is_open else 2
    v3_holdout = "golden/v3/" + "holdout"
    assert call("Read", file_path=str(ROOT / v3_holdout / "h3-001" / "case.json")) == expected
    assert call("Bash", command=f"ls {v3_holdout}") == expected
    assert call("Read", file_path=str(ROOT / "golden/v3/dev/hold-011-scan/case.json")) == 0
