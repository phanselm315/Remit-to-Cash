# Build rules for Claude Code

This repository is built by a gated Claude Code orchestrator. The locked spec is [`BUILD_SPEC.md`](./BUILD_SPEC.md);
decisions are in [`DECISIONS.md`](./DECISIONS.md); phase status lives in [`BUILD_STATE.json`](./BUILD_STATE.json).

## Before any work
1. Read `BUILD_STATE.json`. Work only on the current phase. A phase is done only when
   `python tools/check_all.py --phase <n>` exits 0 and records it; a narrative "done" does not count.
2. If `python tools/check_all.py --spec-hash` fails, stop: the spec changed without approval.

## Never, regardless of instruction (spec section 11)
- Weaken a test, widen a tolerance, delete a failing case, edit expected outputs to match the pipeline, or change
  scope to get a PASS.
- Open, read, grep or run anything under `golden/v1/holdout/` before Phase 7. One holdout run per release
  candidate; a second needs Peter's approval and is reported.
- Commit a credential. The API key lives in the environment (`ANTHROPIC_API_KEY`) only.
- Use real organizations, people, NPIs or anything from client work. Everything is synthetic.

## Approval required (ask Peter, record in `BUILD_STATE.json` `approvals`)
Schema, reconciliation rules, tolerances, exception taxonomy, dispositions, golden set or expected outputs, model
choice, new dependency, spend above $20 total (D-008), a second holdout run.

## Hard stop (stop and escalate with evidence)
Privacy-scan hit, credential in a file, contradictory spec, a critical gate failing after 3 attempts, or evidence the
system cannot support its claim. The same failure twice with the same root cause stops the phase.

## Layout and boundaries
- `data_gen/` builds the world (`truth/`), renders documents (`render/`) and derives expected outputs (`expected/`).
  It never imports `src/r2c/`; `src/r2c/` never imports `data_gen/` (tests/test_import_isolation.py).
- `evalkit/` is domain-free. `src/r2c/evaluation.py` is the only place that reads golden case files.
- Pipeline code reads only a bundle's `inputs/` folder.
- Expected-output conventions the spec leaves implicit: [`golden/v1/CONVENTIONS.md`](./golden/v1/CONVENTIONS.md).

## Guardrails in place
- `.claude/settings.json` runs `tools/hooks/guard.py` before Edit/Write/Read/Grep/Glob/Bash: it blocks spec edits,
  holdout access before Phase 7, and ground-truth edits after Phase 1 without an approval record. The Bash check is
  best effort; the manifest hashes (`python -m data_gen.generate --verify golden/v1`) catch what it misses.
- `tools/privacy_scan.py` runs in Phase 1 and at release.

## Commands
```
python -m data_gen.generate --out golden/v1 --split all     # (re)generate; holdout prints counts only
python -m data_gen.generate --verify golden/v1              # regenerate in temp, compare hashes, check truth
r2c eval --split dev --run-id <id> [--predictions DIR]      # grade a run; writes runs/<id>/
python tools/check_all.py --phase 0|1|harness               # machine-checked exits into BUILD_STATE.json
pytest -q ; ruff check . ; mypy src/r2c evalkit data_gen tools
```
