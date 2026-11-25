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
- Phase 2: deterministic core. 835 parser with segment provenance (`src/r2c/ingest`), remit-to-claim matching,
  reversals, duplicates and invariants R1 to R4 (`src/r2c/recon`), cash reconciliation kept separate (EFT trace,
  unique exact check shapes, in-transit), exception rules and dispositions (`src/r2c/exceptions`),
  `r2c.pipeline.run_bundle`. Paper remits raise "extraction not configured" until Phase 3.
- 835 parser reads the patient account by its `MI` qualifier in NM1*QC rather than by fixed position, because the
  renderer writes one extra empty element there. Golden data is unchanged.
- Grader is stricter: exception dollars or disposition mismatches, item-disposition mismatches and in-transit
  mismatches are now failure rows in `failures.jsonl`, not only ratios on the scorecard. Mutation testing found
  that a downgraded EX05/EX09 disposition otherwise left no failure row.
- Tests: unit tests for the core (`tests/test_core_units.py`), golden reproduction on all 15 dev 835 cases and 11
  mutations, each killed by the graded run or the unit suite (`tests/test_pipeline_835.py`). Phase 2 exit added to
  `tools/check_all.py`.
- Phase 3: paper remit extraction (`src/r2c/extract/paper.py`) on `claude-haiku-5-5` (D-007) with structured
  output. The model cites each value as a line id plus a verbatim quote of the numbered text layer; code resolves
  the quote to page character offsets and checks the span contains the value (D-012). Missing values stay null
  (EX12 REVIEW); a failed cite keeps the read value with no span, review pending, and raises EX12-cite BLOCK. API
  errors, refusals and truncated responses fail the case (no fallback model). Prompt and JSON schema in
  `src/r2c/prompts/`, hashed into run manifests.
- Spend cap (D-008): every call is priced and appended to `runs/spend_ledger.jsonl`; a call whose worst case would
  cross $20 is refused before it is sent (`src/r2c/extract/spend.py`).
- Baseline run 001 (dev, 30 cases): 6/6 gates PASS, 0 false AUTO_CLEARs, material-exception recall 3/3, field
  accuracy 2625/2625 (pdf 1502/1502), provenance 1117/1117, cost $0.0434. Phase 3 exit added to
  `tools/check_all.py` (`--run-complete` checks a full dev run on committed code and that `scorecard.md` is rendered
  from `scorecard.json`).
- Pre-release trim (D-031): process scaffolding removed from DECISIONS and the risk register; the spec's status line
  updated and its employer sentence removed under a recorded approval, then the spec hash re-locked.
- Finishing pass (D-030). `r2c report --queue` builds `queue.csv` and `cfo_report.md` from a run's saved outputs; generated
  for the dev release run and the holdout run and checked by the release gate. Sonnet 5.5 extraction compared on dev
  (`runs/release/compare-sonnet-dev`): same scores, much higher cost, not adopted. README: Peter's account of why he
  built it and which calls were his, a "Read this before the numbers" section, a sample of what a reviewer sees, a
  "What changes with a client" section and the release-candidate-2 proposal. Case study updated to match. D-018's
  employer quote redacted. The spec edit followed in D-031.
- Docs review corrections (D-029). The README, case study and the harness's "not tested" text claimed a simulated
  reviewer and a unit-tested CFO report; neither exists. Queue file, CFO report, reviewer and EX11 are now listed as
  not built, and the Sonnet comparison and judge as not run. Recorded scorecards from earlier runs keep their original
  wording. Coverage, EX code and holdout-guard wording corrected; risk register dispositions updated; F3 added to the
  failure taxonomy; the README says what the author decided versus what Claude Code wrote.
- Correction to the holdout miss (hold-013). Earlier entries, the README and `docs/PHASE7_HOLDOUT.md` named the dev-tuned
  blank-column prompt rule (D-025) as the likely cause. Reading the saved raw response showed the real cause: a
  watermark letter inside the printed allowed amount in the PDF text layer (`3Y7.53` for 37.53). The model left the
  value blank as specified and the claim went to REVIEW. No recorded result changed.
- `docs/BUILD_LOG.md`: the seven phase pull-request descriptions, kept when the repository was recreated without
  its PR history. Attribution lines and session links removed; commit IDs updated to the rewritten history.
- Pre-release privacy pass (D-028): README and case study rewritten in Peter's voice, and the README's reference to
  the author's employer removed. The private deny-list moved outside the repository (`R2C_PRIVATE_DENYLIST`);
  without it, the privacy scan reports SKIPPED and the release gate blocks. History rewritten with git filter-repo:
  commit emails changed to the GitHub noreply address, and the deny-list file removed from every commit. Recorded
  commit SHAs in tracked files were remapped to the rewritten commits. The repository stays private.
- Phase 8 release package. `tools/release.py` (spec section 12) checks, in order: lint and types; tests; truth
  invariants; the full dev release run `runs/release/dev` (regraded); the holdout (the single run holdout-rc1,
  regraded from saved outputs under D-027, valid only while pipeline code is unchanged since c404c4b); the privacy
  scan; a clean-clone reproduction; and README numbers. It lists PASS, FAIL and SKIPPED separately, and any FAIL or
  required SKIPPED blocks. The release run is tracked in `runs/release/`, with the dev release run, the holdout
  run's saved outputs, the scorecards of runs 001 to 003, `versions.json` and `spend.json`. README and CASE_STUDY
  are rewritten from these; `r2c report --compare` generates the results blocks. Verifier follow-ups: regrade
  labels carry no local path; `pipeline_ran` is False on a regrade; regrades re-run the narrative number check.
  The privacy scan now catches escaped and forward-slash Windows paths and scans `runs/release/`. Run manifests no
  longer count `runs/` output as a dirty tree. The repository's visibility is unchanged and needs Peter's release
  approval.
- Phase 7: single holdout run `holdout-rc1` on release candidate `c404c4b` (18 cases, narratives on): gates 6/6
  PASS, 0 false AUTO_CLEARs, material recall 2/2, exception precision 22/23 and recall 22/22, paper fields
  1104/1105, narratives 18/18, cost $0.0974. One holdout-only failure (hold-013, `ocr_degraded`): a printed allowed
  amount reported as missing, so EX12 REVIEW instead of AUTO_CLEAR; conservative. A clean-clone regrade from the saved
  outputs, with no API calls, reproduced the scorecard. Details in `docs/PHASE7_HOLDOUT.md`; recorded in
  `BUILD_STATE.json` `holdout_runs`.
- Phase 6 hardening. Inventory now parse-checks every PDF (opens with pdfplumber and requires a text layer), so a
  truncated, non-PDF or scanned-without-OCR file stops the run (exit 2) and never reaches the model. New
  `r2c run --inputs DIR [--out FILE]`: exit 2 for missing, unknown or unparseable input; exit 1 when the model path
  fails (API error, spend cap, extraction not configured). Raw model responses are saved per run under
  `runs/<id>/raw/` (gitignored with `runs/`). Streamed calls now record the request id and message id in the spend
  ledger (previously empty). Failure-mode tests in `tests/test_hardening.py` (fake model, no network): missing and
  unknown input, malformed PDFs, API failure as a recorded case error with no fallback, spend cap mid-run, a check
  that could not run reported as SKIPPED, and a model value not on the page BLOCKed rather than auto-cleared. Phase
  6 exit added to `tools/check_all.py`. Phase 5 (LLM judge) stays cut (cut line item 1).
- Phase 4 runs 003 and 004 (dev, fix 1, same commit): gates 6/6 PASS, exception precision back to 35/35,
  dispositions 111/111, paper fields 1502/1502, narratives 30/30; the two runs score identically (variance in
  `docs/FAILURE_TAXONOMY.md`). Phase 4 exit added to `tools/check_all.py`: each fix's regression test must fail at
  the commit before the fix (temporary worktree) and pass after.
- Phase 4 fix 1 (D-026): modifier cites. Code locates a modifier value's printed form on the cited line as the span
  and requires every modifier as a whole token; a partial quote of a printed value no longer raises a spurious
  EX12-cite, and a value not printed on the cited line still does. Regression test
  `tests/test_regression_modifier_cites.py`; failure taxonomy in `docs/FAILURE_TAXONOMY.md`.
- Phase 3 review narratives (step 7): one per REVIEW exception from its structured facts only, on the narratives
  model (D-007); every number must appear in the facts or the narrative is dropped (item stays queued). Run 002 (dev,
  narratives on): gates 6/6 PASS, 0 false AUTO_CLEARs, narratives kept 30/30, total cost $0.1525 ($0.1085
  narratives). Extraction varied between runs: in 002 the model cited only "GP" for two "GP 59" modifier fields in
  dev-029, so the cite check raised EX12-cite (BLOCK) on correct values; two claim payments went to BLOCK instead of
  REVIEW and exception precision fell to 35/37. A Phase 4 candidate.
- Dev tuning disclosed (D-025): the extraction prompt's blank-column rule (row arithmetic decides which column a
  printed amount belongs to; never fills the blank) was written after reading a dev PDF. Read holdout results with
  that in mind. `.gitignore` also covers `**/.env` and `*.key`.
- `.gitattributes`: hashed artifacts stay byte-identical on Windows checkouts.
- `.env` stays gitignored; `.env.example` is tracked; the guard hook blocks force-adding `.env`.
