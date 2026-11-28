#!/usr/bin/env python3
"""Claude Code PreToolUse guard (spec section 11; R-05, R-06).

Blocks, without a matching approval record in BUILD_STATE.json:
  - any edit to BUILD_SPEC.md;
  - any read, search or edit under golden/v1/holdout/ before Phase 7, or under golden/v2/holdout/ before its own
    holdout phase ("v2-7") is opened;
  - any edit under golden/ or data_gen/expected/ once Phase 1 has passed.
Best effort for Bash: commands naming the holdout path, or writing to protected paths, are blocked too.
Hooks are a guardrail, not proof: the manifest hash check and the Phase 7 verifier diff catch what this misses.

Protocol (Claude Code hooks docs, checked 2026-11-25): JSON on stdin with tool_name and tool_input;
exit code 2 blocks the call and stderr is shown to Claude.
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("CLAUDE_PROJECT_DIR") or Path(__file__).resolve().parents[2])
EDIT_TOOLS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
READ_TOOLS = {"Read", "Grep", "Glob"}


def state() -> dict:
    try:
        return json.loads((ROOT / "BUILD_STATE.json").read_text())
    except Exception:
        return {}


def phase_status(st: dict, n: str) -> str:
    return st.get("phases", {}).get(n, {}).get("status", "not_started")


# Each golden version's holdout opens with its own phase: v1 with Phase 7, v2 (OCR, D-032) with phase "v2-7".
HOLDOUT_PHASE = {"golden/v1/holdout": "7", "golden/v2/holdout": "v2-7", "golden/v3/holdout": "v3-7"}


def closed_holdouts(st: dict) -> list[str]:
    return [p for p, ph in HOLDOUT_PHASE.items() if phase_status(st, ph) not in ("in_progress", "passed")]


def approved(st: dict, rel: str) -> bool:
    for a in st.get("approvals", []):
        if a.get("status") == "approved" and any(
            rel == p or rel.startswith(p.rstrip("/") + "/") for p in a.get("paths", [])
        ):
            return True
    return False


def rel_of(p: str | None) -> str | None:
    if not p:
        return None
    try:
        return Path(p).resolve().relative_to(ROOT.resolve()).as_posix()
    except Exception:
        return None


def block(msg: str) -> None:
    print(
        f"BLOCKED by tools/hooks/guard.py: {msg}. See BUILD_SPEC.md section 11; ask Peter for an approval "
        f"record in BUILD_STATE.json if this change is intended.",
        file=sys.stderr,
    )
    sys.exit(2)


def main() -> None:
    try:
        ev = json.load(sys.stdin)
    except Exception:
        sys.exit(0)
    tool = ev.get("tool_name", "")
    ti = ev.get("tool_input") or {}
    st = state()
    closed = closed_holdouts(st)
    p1_passed = phase_status(st, "1") == "passed"

    if tool == "Bash":
        cmd = ti.get("command", "")
        for h in closed:
            if h in cmd:
                block(f"commands naming {h} are not allowed before its holdout phase")
        if re.search(r"git\s+add\b.*(\s-f\b|--force).*\.env|git\s+add\b.*\.env.*(\s-f\b|--force)", cmd):
            block("force-adding a .env file; secrets never enter the repo")
        writes = re.search(r"(>|\bsed\s+-i|\brm\b|\bmv\b|\bcp\b|\btee\b|\btruncate\b|git\s+(checkout|restore))", cmd)
        if writes:
            if "BUILD_SPEC.md" in cmd and not approved(st, "BUILD_SPEC.md"):
                block("writing BUILD_SPEC.md from the shell")
            if p1_passed and re.search(r"(golden/|data_gen/expected)", cmd) and not approved(st, "golden"):
                block("writing golden/ or data_gen/expected/ from the shell after Phase 1")
        sys.exit(0)

    path = ti.get("file_path") or ti.get("notebook_path") or ti.get("path")
    rel = rel_of(path)
    if rel is None:
        # Grep/Glob with no path search the whole repo; the holdout must not be swept in.
        if tool in ("Grep", "Glob") and closed and "holdout" not in str(ti.get("glob", "")):
            pattern = str(ti.get("pattern", ""))
            if "holdout" in pattern:
                block("searching the holdout before Phase 7")
        sys.exit(0)
    if any(rel.startswith(h) for h in closed) and (tool in READ_TOOLS or tool in EDIT_TOOLS):
        block(f"{tool} on {rel}: the holdout is frozen and unopened until its holdout phase")
    if tool in EDIT_TOOLS:
        if rel == "BUILD_SPEC.md" and not approved(st, rel):
            block("BUILD_SPEC.md is locked")
        if p1_passed and (rel.startswith("golden/") or rel.startswith("data_gen/expected/")) and not approved(st, rel):
            block(f"{rel} is protected ground truth after Phase 1")
    sys.exit(0)


if __name__ == "__main__":
    main()
