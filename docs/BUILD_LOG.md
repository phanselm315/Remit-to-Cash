# Build log

These are the pull-request descriptions from the build, one per phase, as written when each was merged. They
moved here when the repository was recreated without its pull-request history (D-028). I removed attribution
lines and session links and updated commit IDs to the rewritten history. Nothing else changed, including the
numbers, which were current when each PR merged; the README's generated tables carry the final results. Where a
later finding corrected a PR's text, a bracketed note says so in place.

## PR #1: Draft build spec, decisions, and risk register (v0.1)
Merged 2026-11-25.

### What this adds
- `BUILD_SPEC.md`: the build spec (about 10 pages), which locks when this PR merges. It covers scope, workflow, schema v1, reconciliation rules, the exception taxonomy, the golden set, the eval harness, phase gates, the approval policy, the 3-day plan and cut line, and the deliverables.
- `DECISIONS.md`: 20 decisions, each with its rationale. Peter answered the three open questions on 2026-11-24 (generic firm naming, the model reads paper remits only, $20 API cap).
- `RISK_REGISTER.md`: 14 risks, each with a mitigation and an owner.
- The README must include a version-over-version comparison table (§14, D-020). It runs baseline, then each targeted change, then holdout, with cells generated from each run's scorecard, numerators and denominators shown, and a by-tag breakdown.

No application code or data yet. All content is synthetic and names no client.

### Review focus
1. The reconciliation rules (§6) and exception dispositions (§7). These are the domain calls the build will treat as ground truth.
2. Scope boundaries (§3), including the three PT edge cases.
3. The approval policy (§11) and the cut line (§13).

Merging this PR approves the spec. After that, changes follow §11.

## PR #2: Day one: golden set v1, frozen holdout, and the eval harness (Phases 0 and 1)
Merged 2026-11-25.

### What this adds
- **Phase 0:** pinned environment (`pyproject.toml`), `CLAUDE.md` build rules, `BUILD_STATE.json` with the locked spec hash, and a Claude Code guard hook (`.claude/settings.json` → `tools/hooks/guard.py`). The hook blocks spec edits, any access to the holdout before Phase 7, and ground-truth edits after Phase 1 unless an approval is recorded. Hook syntax was checked against the current Claude Code docs; what was used is recorded in `BUILD_STATE.json`.
- **Phase 1:** golden set v1. `data_gen/truth` builds a synthetic world, `data_gen/render` writes 835 text and paper PDFs, and `data_gen/expected` derives expected outputs with separate code that never imports `src/r2c` (enforced by a test). Truth invariants run first, then a cross-check that the rules recover what the world says happened. There are 30 dev cases (15 × 835, 15 × PDF) and 18 holdout cases (9 + 9). The holdout uses a separate seed and is hashed in `golden/v1/manifest.json`; its contents were never opened. Every exception type except EX11 (on the cut line) and all three PT edge cases appear in both splits.
- **Schema v1** (`src/r2c/schema`): entities with `Sourced[T]` provenance, plus the `RunOutput` contract between the pipeline and the harness.
- **Eval harness:** domain-free `evalkit/` plus `r2c eval --split dev --run-id <id>`. Each run writes `scorecard.md` / `.json`, `failures.jsonl`, `costs.json` and `manifest.json`. Scorecard sections follow the order fixed in §9, and every rate shows n/d. Six gates: output valid, no false AUTO_CLEAR, invariants surfaced, no filled values, cash kept separate, provenance.
- **Privacy scan** (`tools/privacy_scan.py`): secrets, PHI-like patterns, NPIs that pass the check digit, deny-listed names, local paths. The private deny-list is stored as hashes only.

### Phase exits (from `BUILD_STATE.json`, recorded by `tools/check_all.py`)
- Phase 0 passed: the spec is unchanged since approval, the pins are installed, and the packages import.
- Phase 1 passed: `--verify` regenerated both splits and the hashes matched, with 0 truth problems. Schema and coverage tests, import isolation and the privacy scan all passed.
- Harness checks passed: tests, lint and mypy. 35 tests pass. They include an oracle that scores 100%, a missing pipeline that is reported as FAIL/SKIPPED and never as a pass, and one mutation test per gate.

### Please review: D-022 rule interpretations
The spec leaves some details implicit, and ground truth needs one reading of each. They are written down in `golden/v1/CONVENTIONS.md`. No rule, tolerance or disposition was changed. These are the ones most likely to matter:
1. A recoupment remit's claim payments go to **REVIEW**, not AUTO_CLEAR. This follows §7's "no exception on any linked entity", applied to the remit's offset.
2. A line that fails R1 also makes its claim fail R2, so both raise **EX05**.
3. When check shapes are ambiguous, the items are left open and become EX06/EX07 once the window closes.
4. Lockbox and duplicate cases carry companion remit files in the same bundle.

If any of these should go the other way, say so before Phase 2 builds on them.

### Not in this PR
- The pipeline (Phase 2 deterministic core, Phase 3 paper extraction). `r2c.pipeline.run_bundle` is a stub, so no baseline numbers exist yet.
- The period bundle for the CFO-report test, which will be built with the report.

---

## PR #3: Phase 2: deterministic core (835 parser, remit and cash recon, rules)
Merged 2026-11-25.

### Summary
This PR adds the Phase 2 deterministic core (spec section 11, Phase 2). `python tools/check_all.py --phase 2` exits 0, and the result is recorded in `BUILD_STATE.json`.

- **Ingest** (`src/r2c/ingest`): an 835 parser that records segment provenance on every value, ledger and bank CSV loaders (the payer hint is parsed from the deposit description), and an input inventory that stops on unknown or missing files.
- **Remit to claim** (`src/r2c/recon/remit.py`): matching rules 6.2.1 to 6.2.5, covering control number, the exact secondary key, the fallback with EX01, reversals and PLB offsets (EX04), and duplicates (EX09).
- **Invariants** (`src/r2c/recon/invariants.py`): R1 to R4 at a $0.00 tolerance. Each violation is raised as EX05 with its residual.
- **Cash** (`src/r2c/recon/cash.py`), kept separate from remit-to-claim:
  - EFT matching by trace inside the −1/+5 business-day window, with EX08 when the amount differs.
  - Check matching only when there is a unique exact 1:1, n:1 or 1:n shape (at most 8 items).
  - In-transit remits are not exceptions, and EX06/EX07 are raised otherwise.
  - A remit alone is never proof of cash.
- **Rules and dispositions** (`src/r2c/exceptions/rules.py`):
  - EX10 takes precedence for threshold payers (CARC 119 with no KX). Other denials are EX03, and EX12 covers missing fields.
  - AUTO_CLEAR requires a clean claim match, a cash link and no exceptions. Anything else falls back to REVIEW or BLOCK.
  - The queue is ranked by disposition, then dollars, then age.
- `r2c.pipeline.run_bundle` reads only `inputs/`. Paper remits raise "extraction not configured" until Phase 3.

### Results
- The core reproduces the golden set on **all 15 dev 835 cases** with zero failure rows, covering fields, claim, offset and deposit links, exceptions, dollars, dispositions and in-transit.
- **11 of 11 mutations are killed.**
  - 7 are caught by the graded 835 run: invariants skipped, EX05→REVIEW, EX09→REVIEW, EX10 precedence lost, window narrowed, duplicate detection removed, denial rules removed.
  - 4 are caught only by the unit suite: tolerance widened to $0.01, window widened to +10 business days, check shapes capped at 1, missing-field rule removed. No dev 835 case exercises these (all 15 are EFT, with no one-cent imbalance and no missing fields). This is a coverage note on the dev golden set, not a gap in the tests.
- Full dev run `p2c`: 3 PASS, 2 FAIL, 1 SKIPPED. Both FAILs come from the 15 paper cases, which have no extractor yet:
  - G1 fails because those cases produce no output.
  - G3 fails on dev-026, an R2 violation in a paper remit.

  G2 (no false AUTO_CLEAR) passes.

### Disclosures
- **835 renderer quirk.** `data_gen/render/x835.py` writes one extra empty element in NM1*QC, so a fixed-position read returned "MI" as the patient account. The parser now reads the ID that follows the `MI` qualifier, which is also correct X12 practice. Golden data and the generator are unchanged.
- **Stricter grader.** Mutation testing showed that a downgraded EX05/EX09 disposition changed the scorecard ratios but left no failure row. `failures.jsonl` now also records `exception_dollars_mismatch`, `exception_disposition_mismatch`, `item_disposition_mismatch` and `in_transit_mismatch`. This makes the grader stricter and loosens nothing.
- `test_missing_pipeline_is_never_a_pass` now installs its own stub, because the real pipeline exists.
- One unit-test fixture was corrected: its "uncorrected reversal" case was in fact corrected through the secondary key. The rule was not changed.
- **`.env` handling.** `.env` stays gitignored, and `.env.example` is tracked (empty `ANTHROPIC_API_KEY=`). The guard hook blocks `git add -f .env`, and the privacy scan exempts `.env.example`.
- Lint fixes: mypy typing fixes, and CAS group codes are now validated against CO/PR/OA/PI.

No schema, rule, tolerance, taxonomy, disposition or golden-set changes, so no §11 approvals are needed.

### Test plan
- [x] `pytest -q`: 72 passed
- [x] `ruff check .` and `mypy src/r2c evalkit data_gen tools`: clean
- [x] `python tools/check_all.py --phase harness` and `--phase 2`: passed
- [x] `python -m data_gen.generate --verify golden/v1`: manifest matches
- [x] `python tools/privacy_scan.py`: 0 hits

---

## PR #4: Phase 3: paper extraction, review narratives, baseline runs 001 and 002
Merged 2026-11-25.

### Summary
This PR completes Phase 3 (spec section 11): paper remit extraction, review narratives, and the dev baseline. The work was built and run on Peter's machine, where the API key lives in a gitignored `.env`. `python tools/check_all.py --phase 3` passes and is recorded in `BUILD_STATE.json`.

**Paper extraction (claude-haiku-5-5, per D-007)**
- The model reads a line-numbered copy of the PDF text layer and returns schema-fixed JSON. Each value comes with a line id and a verbatim quote.
- Code turns each quote into character offsets and checks that the span contains the value (D-025).
- A value the document doesn't have stays empty and raises EX12 (REVIEW). A failed cite raises EX12 (BLOCK) and is never counted as verified.
- API errors, refusals and truncated responses fail the case. There is no fallback model.
- Every call is priced and logged in `runs/spend_ledger.jsonl`. A call that could push total spend past $20 is refused before it is sent.

**Review narratives (Sonnet 5.5, per D-007; Peter approved building them)**
- Each REVIEW item gets a narrative written only from that exception's structured evidence.
- A narrative containing any number that isn't in the evidence is dropped. Dispositions never depend on a narrative.

**Other changes**
- Tests use a fake model and make no network calls.
- `.gitattributes` keeps hashed golden files byte-identical on Windows.
- `.gitignore` adds `**/.env` and `*.key`.

### Results (dev, 30 cases)
| Run | Gates | False AUTO_CLEAR | Material recall | Paper fields | Exceptions (P / R) | Cost |
|---|---|---|---|---|---|---|
| 001 | 6 PASS | 0 | 3/3 | 1502/1502 | 35/35, 35/35 | $0.0434 |
| 002 (+narratives) | 6 PASS | 0 | 3/3 | (see below) | 35/37, 35/35 | $0.1525 |

- **Narratives:** 30 of 30 kept after the number check. Their content (cause, evidence, next step) is not graded, because the LLM judge (Phase 5) is on the cut line.
- **Regression in run 002:** in dev-029 the model cited "GP" for modifiers "GP 59". The cite check caught it and raised 2 extra EX12-cite BLOCKs. That outcome is stricter, not a false clear, and it shows extraction varies from run to run. This is the first Phase 4 fix.
- **Total logged spend:** $0.1971 of the $20 cap.

### Disclosures
- **D-025:** cites are a line id plus a quote, and code computes the offsets. The model does not emit raw offsets. This is logged pending Peter's objection.
- **Dev-tuned prompt rule:** one prompt rule was tuned after looking at a dev PDF. It decides which column a printed amount belongs to when a row has a blank, and it never fills a blank. Dev at 100% therefore overstates quality, and the frozen holdout (Phase 7) is the real test. The holdout was not opened.
- **Merge of main:** the merge of `main` (squash of #3) conflicted only on squash artifacts. The merged tree equals the pre-merge Phase 3 tree.

No schema, rule, tolerance, taxonomy, disposition, golden-set or dependency changes.

### Test plan
- [x] `pytest -q`: 89 passed
- [x] `ruff check .` and `mypy`: clean
- [x] `python tools/check_all.py --spec-hash`: OK
- [x] `python -m data_gen.generate --verify golden/v1`: hashes match
- [x] `python tools/check_all.py --phase 3`: passed
- [x] No `.env` tracked; scanned the commits for keys

---

## PR #5: Phases 4 and 6: modifier cite fix, failure taxonomy, hardening
Merged 2026-11-25.

### Summary
This PR covers Phase 4 (diagnose and improve) and Phase 6 (hardening), both built and run on Peter's machine. Both phase exits pass and are recorded in `BUILD_STATE.json`. Phase 5 (the LLM judge) stays cut; it is first on the cut line.

#### Phase 4: one fix, with a test that fails before it and passes after (D-026)
- **Root cause.** In dev-029, run 002, the model returned the correct value `GP 59` but quoted only `GP`. List values relied on the model's quote covering every token, so a correct value failed its cite and became an EX12-cite BLOCK.
- **Fix.** For modifiers, code finds the value as printed (whole tokens) on the line the model cited, and uses that as the span. The model's quote is only a hint. Every modifier must appear as a whole token, which is stricter than the old substring check: the old check would have accepted a wrong `5` inside `GP 59`. A value that is not printed on the cited line still fails. In a diagnostic call, the model carried `GP 59` onto a row that prints only `GP`, and the check still caught it.
- **Regression test.** `tests/test_regression_modifier_cites.py`. `check_all --phase 4` runs it on the pre-fix commit in a temporary worktree, where it must fail.
- **Failure taxonomy.** `docs/FAILURE_TAXONOMY.md`:
  - F1: partial quote of a multi-token modifier. Fixed.
  - F2: a modifier carried onto a row that doesn't print it. Caught by the cite check and did not recur.
- **Runs.** Run 003 moved exception precision from 35/37 to 35/35 and disposition agreement from 109/111 to 111/111. Run 004, a variance check on the same commit, scored identically on every metric. Extraction was identical on 15/15 paper cases. All 30 narratives were worded differently, and each passed the number check.

#### Phase 6: failure modes behave as specified (`tests/test_hardening.py`, 14 tests, fake model)
- **Missing or unknown input** stops the run with exit 2. This is tested through the pipeline and the new `r2c run --inputs DIR [--out FILE]`.
- **Malformed PDF** (truncated, not a PDF, or no text layer) stops the run at inventory, before any model call.
- **API failure** becomes a case error and G1 fails. There is no retry on another model, and there are 0 false AUTO_CLEARs.
- **Spend cap reached** mid-run: the call is refused before it is sent.
- **Skipped check** shows as SKIPPED, never PASS.
- **Value that is not on the page** (for example, injected) becomes EX12-cite BLOCK, and its deposit is never AUTO_CLEAR.
- **Raw model responses** are saved per run in `runs/<id>/raw/` (gitignored), and request ids from streamed calls are now recorded.

### Checks
- [x] `pytest`: 108 passed
- [x] ruff and mypy: clean
- [x] `check_all --phase 4` and `--phase 6`: passed (spec hash, golden verify, regression fails-before, import isolation)
- [x] No `.env` tracked

**Spend:** $0.5123 logged in total, against the $20 cap. No rule, schema, tolerance, golden or dependency changes. The holdout has not been opened. Per Peter's choice, the one Phase 7 holdout run happens after this PR merges, on exactly what is in main.

---

## PR #6: Phase 7: holdout run, independent verification, regrade gate
Merged 2026-11-25.

### Summary
This PR covers Phase 7 (verify). As Peter chose, the single holdout run used release candidate **c404c4b**, exactly what was in main after PR #5. An independent verifier then reproduced the scorecard from a clean clone. Full write-up: `docs/PHASE7_HOLDOUT.md`.

#### Holdout run `holdout-rc1` (18 cases, run once, with narratives on)
| Metric | Holdout | Dev run 003 |
|---|---|---|
| Gates G1–G6 | 6 PASS / 0 FAIL / 0 SKIPPED | 6 / 0 / 0 |
| False AUTO_CLEARs | 0 ($0.00) | 0 |
| Material recall | 2/2, $0.00 missed | 3/3 |
| Exceptions P / R | 22/23 / 22/22 | 35/35 / 35/35 |
| Dispositions agree | 75/76 | 111/111 |
| Matching (claim / offset / deposit) | 54/54, 2/2, 19/19 | 100% |
| Fields | 1869/1870 | 2625/2625 |
| Provenance | 817/817 valid, 0 uncited | 1117/1117 |

**The only failure seen on the holdout was conservative.** In hold-013, a degraded PDF, the allowed amount on one line ($37.53) was read as absent. That raised a spurious EX12 and sent the claim to REVIEW instead of AUTO_CLEAR. Nothing was filled in and nothing was falsely cleared. The likely cause is the prompt rule tuned on dev (D-025), but this is unconfirmed: confirming it would mean reading the holdout raw response, which wasn't done. *[Later correction: the raw response showed the cause was a watermark letter inside the printed amount (`3Y7.53` for 37.53), not the prompt rule. See `docs/PHASE7_HOLDOUT.md`.]* Fixing it would need a new release candidate and a second holdout run, which needs approval. It is disclosed instead.

**Cost:** $0.0974. **Total logged spend:** $0.6096 of the $20 cap.

#### Independent verification
- **Regrade gate (D-027, approved by Peter in the project thread).** `r2c eval --split holdout --predictions DIR` is allowed only after a holdout run has been recorded, and only with a `holdout_regrade` approval. A regrade is labeled `mode: regrade`, is never counted as a holdout run, and never runs the pipeline or a model. Pipeline holdout runs keep every guard. Tests: `tests/test_holdout_regrade.py` (6).
- **Verifier.** A fresh subagent received only the spec, a clean clone with no key, the saved outputs and the CLI command. It reproduced the scorecard on every correctness measure: gates, false AUTO_CLEAR, material, matching, exceptions, dispositions and fields, with `failures.jsonl` at 0 differences. The only differences were expected regrade fields: run id, mode, commit, latency, and narratives, which a regrade skips.
- **Pipeline unchanged since the holdout run.** `git diff c404c4b -- src/r2c/{pipeline.py,extract,recon,exceptions,ingest}` is empty.
- **Disclosure:** an earlier builder reproduction ran the CLI at c404c4b before the holdout run was recorded. That is the only reason the guard allowed it. It made no model calls.

#### Also
- `.gitignore` now lists `.claude/settings.local.json` itself, instead of relying on a global ignore.

#### Phase 8 follow-ups (raised by the verifier)
- A regrade's `pipeline` label includes an absolute local path. It must be stripped before release.
- `pipeline_ran` reads True on a regrade.
- A regrade doesn't re-run the narrative number check.

### Checks
- [x] pytest 114 passed; ruff and mypy clean
- [x] Spec hash OK; golden verify passed; holdout hashes match
- [x] No `.env`, `.key` or `settings.local.json` tracked

---

## PR #7: Phase 8: release package (release gate, README, case study)
Merged 2026-11-25.

### Summary
This PR adds Phase 8, the release package (spec sections 11, 12 and 14). `tools/release.py` exits 0 with **8 PASS, 0 FAIL, 0 SKIPPED**, and Phase 8 is recorded in `BUILD_STATE.json`. Repo visibility is unchanged: making it public needs Peter's release approval after this merges.

#### Release gate (`tools/release.py`, spec §12 order)
1. Lint and types are clean.
2. Unit, invariant, mutation, import-isolation and failure-mode tests: 121 passed.
3. Truth invariants: dev and holdout regenerate to the manifest hashes.
4. Full dev eval: the release run `runs/release/dev` (30 cases) passes gates 6/0/0, and regrading it reproduces the result.
5. Holdout: holdout-rc1 (18 cases, run on c404c4b) passes gates 6/0/0. It was regraded from saved outputs under D-027, with no second run. This check **fails** if pipeline code has changed since c404c4b.
6. Privacy scan: 0 hits. It now also catches escaped and forward-slash Windows paths, and it scans `runs/release/`.
7. Clean-clone reproduction: a fresh clone with no key reproduces the dev and holdout scorecards.
8. README numbers: every measured number comes from blocks that `r2c report --compare` generates from the scorecards. There are no hand-typed metrics.

The report states that pattern scans are imperfect.

#### README and case study
- **Headline (single holdout run):** gates 6/6, 0 false AUTO_CLEARs, material recall 2/2 with $0 missed, exceptions 22/23 precision and 22/22 recall, paper fields 1104/1105, cites 817/817.
- **Disclosed:**
  - the prompt rule tuned on dev (D-025)
  - the conservative hold-013 miss
  - the LLM judge was cut
  - narratives are graded only by the number check
  - the history of the verifier caveat
  - dev doesn't discriminate between versions
- [Line removed in the pre-release privacy pass, D-028.]
- CASE_STUDY.md is one page of product decisions with no measured numbers.

#### Verifier follow-ups (each with tests)
- The regrade label no longer contains a local path or username.
- `pipeline_ran` is False on a regrade.
- A regrade re-runs the narrative number check.
- Manifests no longer count `runs/` output as a dirty tree.

The pipeline-code diff against c404c4b is still empty.

#### Spend
The release run cost $0.15. Total build spend is **$0.77** over 250 calls, against the $20 cap (`runs/release/spend.json`).

### Checks
- [x] `python tools/release.py`: 8 PASS / 0 FAIL / 0 SKIPPED
- [x] No `.env`, `.key` or `settings.local.json` tracked

## OCR v2: release candidate 2 (scanned paper), 2026-11-25 to 2026-11-27

Not yet a PR. Plan: [`docs/OCR_V2_PLAN.md`](./OCR_V2_PLAN.md). Results: [`docs/OCR_V2_RESULTS.md`](./OCR_V2_RESULTS.md).
Tuning record: [`docs/OCR_V2_TUNING.md`](./OCR_V2_TUNING.md).

- **D-032:** Tesseract OCR for PDFs with no text layer, golden set v2 with scanned twins, and a new holdout seed.
- **D-033:** blank amounts no longer crash the core, and numeric tokens are repaired before the cite check. This
  covers the v1 holdout watermark miss.
- **D-034:**
  - The second blank-value failure stopped the phase. Peter approved one sweep of every blank-value path, with a test.
  - Scan damage and the OCR cutoff were tuned on dev only. This is disclosed in the README, the case study and the
    results doc.
- **D-035, D-036:** code repairs for OCR-misread adjustment codes and decimal points, each with a regression test that
  fails before the fix.
- **Phase v2-6:** `check_all.py --phase v2-6` passed 14/14 checks, on dev run v2-006.
- **Phase v2-7:**
  - One holdout run, `holdout-rc2`.
  - An independent verifier regraded it from saved outputs in a clean clone and reproduced it.
  - The holdout gates are 3 PASS / 3 FAIL (G3, G4, G6), with no false AUTO_CLEARs. Release candidate 2 does not meet
    the release gate.
- **Provenance fix:** run manifests now record the code at run start, and a tree changed mid-run marks the run dirty.

## v3: release candidate 3, 2026-11-28

Not yet a PR; branch `v3`. Plan: [`docs/V3_PLAN.md`](./V3_PLAN.md). Results: [`docs/V3_RESULTS.md`](./V3_RESULTS.md).

- **D-037:**
  - Golden set v3: the spent v2 holdout moves into dev with identical inputs and expected outputs. A fresh holdout is
    generated, with its own seed and id range.
  - Four fixes, each with a test that fails before it: identifier repair, gap markers for blank columns, a second
    read for masked amounts, and a positional key for unreadable claim numbers.
  - Peter's rule: a repaired identifier must match exactly one ledger claim, or the item is BLOCKed.
- **D-038:**
  - Option A: identifiers read below the cutoff are recovered when only look-alike letters are wrong.
  - Option B, blanking values whose cite fails, is declined.
  - No v3 holdout run.
- **Dev runs:** v3-000 is the baseline on the rc2 code, v3-001 adds the four fixes, v3-002 adds option A. v3-002
  passes G1 to G5. G6 fails by design, and there are no false AUTO_CLEARs.
- **Phase v3-6:** recorded in `BUILD_STATE.json` with its check results. It cannot pass while G6 fails, which is the
  decision written up here.
- **G6 follow-up (2026-12-18 and 2026-12-19, D-039):**
  - Triage of v3-002's 14 uncited values: 8 right values whose cite failed, 6 misreads.
  - Kept: the quote-drift cite fix (a value printed intact on the cited line is cited when OCR damaged its label),
    with `tests/test_regression_quote_label_drift.py`.
  - Reverted: joining amounts OCR split around the point (`48 .00`). It hid one misread (`42. 56`).
  - Dev run v3-003 ($1.12, both fixes, local only): 6 uncited. Offline replay with the revert: 8 uncited, G1 to G5
    pass, false AUTO_CLEARs 0. v3 stays blocked by G6; no holdout run.
