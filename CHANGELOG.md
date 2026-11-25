# Changelog

## Unreleased
- Phase 0: pinned environment (`pyproject.toml`), `CLAUDE.md`, `BUILD_STATE.json` with the locked spec hash,
  Claude Code guard hook (`.claude/settings.json`, `tools/hooks/guard.py`), `tools/check_all.py`.
- Phase 1: synthetic world generator (`data_gen/truth`), 835 and paper PDF renderers (`data_gen/render`),
  independent expected-output derivation (`data_gen/expected`), truth invariants, golden set v1 (30 dev, 18 frozen
  holdout) with manifest hashes, conventions (`golden/v1/CONVENTIONS.md`).
- Schema v1 (`src/r2c/schema`): domain entities with provenance, and the RunOutput contract.
- Deterministic eval harness: domain-free `evalkit/` plus `r2c eval`; scorecard, failures, costs, manifest per run.
- Privacy scan (`tools/privacy_scan.py`) with a hashed private deny-list.
