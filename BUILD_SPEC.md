# Remit-to-Cash: Build Specification

**Status:** DRAFT for review. Becomes LOCKED when Peter approves the PR that adds it; after that, changes follow the approval policy in §11.
**Spec version:** 0.1.0 (draft) · **Date:** 2026-11-25
**Companion files:** [`DECISIONS.md`](./DECISIONS.md) (what was decided and why), [`RISK_REGISTER.md`](./RISK_REGISTER.md) (what could break the build or its claims).

All data in this project is synthetic. There is no PHI, no real payer, provider, clinic or patient, and no client data. Every artifact is written as if the repository were public.

---

## 1. Purpose and the claim this project is allowed to make

**What it is.** A governed remittance-to-cash reconciliation and exception workflow for a fictional PE-backed physical therapy (PT) rollup, with a versioned golden set, a deterministic evaluation harness, and a gated, Claude Code orchestrated build.

**Why it exists.** It is portfolio evidence for a Forward Deployed PM role in financial services: scoping a consequential workflow, deciding where the model acts and where a person decides, defining correctness before building, measuring the system honestly, and running the build through gates. It supplements Peter's current Office of the CFO work at a PE-focused consulting firm, where an AI skill suite he helped design is mostly in production with some skills still in process. It does not substitute for that work or describe it.

**The claim, once built, may only say:** on a frozen synthetic benchmark of N cases, the workflow produced these measured scores, these failures, and these gate results; here is how to reproduce them. It may not claim cash recovered, days-in-A/R reduced, production use, user adoption, or regulatory status.

## 2. The business problem and the decision supported

A PT rollup acquires clinics faster than it standardizes billing. Each acquired clinic brings its own payer mix, posting habits, and bank accounts. The CFO and the sponsor ask one question every month: **is the cash we were told we were paid actually in the bank, and where it isn't, why, and who is fixing it?**

The decision this product supports is the **daily cash-application decision**: for each remittance and each deposit, can it be proposed for posting as-is, does it need a person, or must it be blocked? Its secondary output is a **monthly CFO exception report** that ranks unresolved items by dollars and age.

| Stakeholder | Role | What they need from the system |
|---|---|---|
| Rollup CFO | Economic buyer, executive sponsor | Cash-to-remit tie-out by month, exceptions by dollars, payer and clinic concentration |
| Sponsor operating partner | Downstream reader | Whether acquired clinics are converging on one cash process; exposure that changes a forecast |
| Revenue cycle manager | Process owner, daily reviewer | A ranked queue with the evidence for each item and a clear next action |
| Cash posters / billing team | Daily users | Fewer manual tie-outs; never a silent auto-post |
| Controller | Control owner | Remit reconciliation and bank reconciliation kept separate; no plugs; an audit trail |

**Before state (assumed, stated as a design premise, not a finding):** posters match 835s and paper EOBs to bank lines by hand; recoupments are netted silently; unapplied cash sits in a suspense account; denials are worked from payer portals without a dollar ranking.

## 3. Scope

**In scope**
- Synthetic claims ledger (practice-management export), 835-style electronic remittances, paper remittance/EOB PDFs for a subset of payers, and bank deposit lines.
- Deterministic 835 parsing; LLM extraction from paper remittance PDFs with source provenance.
- **Reconciliation 1, remittance:** remit to claim and service line; the 835 balancing rules.
- **Reconciliation 2, cash:** remit payment to bank deposit. Kept separate from reconciliation 1 in code, data, and reporting.
- Exception detection, disposition (AUTO_CLEAR / REVIEW / BLOCK), a ranked review queue, and a CFO exception report.
- Golden set, eval harness, scorecard, gates, and a measured baseline-to-iteration loop.

**PT-specific edge cases (limited to three)**
1. **Recoupment across remits.** A payer takes back an overpayment on claim A by offsetting a later remittance (provider-level adjustment). The later remit's cash is lower than its claim payments; the system must link the offset to claim A and must not treat the short cash as an underpayment of the later claims.
2. **Therapy-threshold (KX) denials.** A Medicare-like payer denies therapy lines above a simulated annual threshold when the KX modifier is absent. The system flags "threshold denial, KX missing, rebill candidate" for review. It never adds a modifier or rebills.
3. **Split and aggregated deposits.** One paper remittance paid by two checks deposited on different days; several paper checks deposited as one lockbox line. The system must match many-to-one and one-to-many without forcing one-to-one.

**Explicitly deferred**
- Live EHR, clearinghouse, bank, or payer integrations; real X12 compliance validation.
- Autonomous posting, write-offs, appeals, rebills, or payer contact.
- Clinical coding, medical-necessity, the 8-minute rule, plan-of-care authorization logic.
- Patient statements and patient collections.
- Contracted-rate underpayment analysis (on the cut line, §13; if built, rates are labeled `assumed`).

## 4. Workflow

| # | Step | Input | Processing | Output | Control | Failure behavior | Owner |
|---|---|---|---|---|---|---|---|
| 1 | Inventory | Input folder | Script: hash, type, count, parse check | `inventory.json` | Every file accounted for | Unknown or unparseable file stops the run (exit 2) | System |
| 2 | Parse 835 | 835 text | Deterministic parser | Remit records with segment provenance | 835 balancing per claim and per payment | Imbalance becomes EX05 and BLOCK; record kept | System |
| 3 | Extract paper remits | PDF | LLM extraction to schema, text-layer spans | Remit records with page and span | Cite check: each `doc` value appears in its cited span | Missing stays null (EX12); failed cite is BLOCK | Model, then system |
| 4 | Remit recon | Remits, claims ledger | Deterministic matching (§6.2) | Claim matches, line balances | Tolerance $0.00 on arithmetic | Unmatched or imbalanced raised as exceptions | System |
| 5 | Cash recon | Remit payments, bank lines | Deterministic matching (§6.3) | Payment-to-deposit links | Every remit and every deposit ends matched or excepted | Nothing forced; residuals visible | System |
| 6 | Classify and dispose | Steps 2 to 5 | Rule table (§7) | Exceptions with disposition | Dispositions come from rules, not the model | Rule miss defaults to REVIEW, never AUTO_CLEAR | System |
| 7 | Explain | Exception facts | LLM writes a short narrative from structured facts only | Narrative per REVIEW item | Every number in the narrative must exist in the facts | Failed check drops the narrative; item still queued | Model, then system |
| 8 | Queue and report | Exceptions | Deterministic ranking | `queue.csv`, `cfo_report.md` | Report generated from JSON, failures first | Missing input shown as SKIPPED, not passed | System |
| 9 | Review | Queue | Person resolves; resolution logged | `resolutions.jsonl` | Resolution needs reason code and reviewer | Simulated in this build (§10) | Revenue cycle manager |

**What the system never does:** post cash, write off, adjust a claim, add a modifier, contact a payer, or mark its own output correct. AUTO_CLEAR means "proposed for posting," and a person posts.

**Extraction confidence is not business correctness.** A perfectly extracted remit can still be misapplied. The scorecard reports extraction, matching, and exception detection separately (§9).

## 5. Data model (schema v1)

Pydantic v2 models in `src/r2c/schema/`. Money is `Decimal` with two places, never float. Every entity has a stable synthetic ID.

**Provenance on every material value**
```
Sourced[T] = {
  v: T | None,                 # None when missing; never filled
  src: { doc_id, page, span: [start, end] | None, segment: str | None },
  conf: "doc" | "derived" | "assumed" | "missing",
  method: "x12_parse" | "llm_extract" | "computed" | "config",
  derivation: str | None,      # formula or rule id when conf = derived
  review: { status: "none"|"pending"|"accepted"|"overridden", by, at, reason } | None
}
```
Rules: `missing` requires `v = None` and creates an open item. `assumed` is allowed only for config values (for example a contracted rate) and is labeled in every output that uses it. `derived` must name its rule.

**Entities and keys**

| Entity | Key fields | Links |
|---|---|---|
| Claim | claim_id, patient_acct (synthetic), clinic_id, payer_id, dos_from, dos_to, total_billed | 1..n ServiceLine |
| ServiceLine | line_id, cpt (97xxx set), modifiers (GP, KX, 59), units, billed | Claim |
| Remittance | remit_id, payer_id, payment_method (EFT/CHK), payment_amount, trace_number, payment_date, source_doc | 1..n ClaimPayment, 0..n ProviderAdjustment |
| ClaimPayment | payer_claim_ref, patient_ctrl_no, status (paid/denied/reversal), charge, paid, patient_resp | 1..n LinePayment, matched Claim |
| LinePayment | cpt, modifiers, units, charge, allowed, paid | 0..n Adjustment (group CO/PR/OA/PI, CARC, amount) |
| ProviderAdjustment | reason (WO offset, FB forward balance, other), ref_claim, amount | Remittance; links to original Claim when known |
| Deposit | deposit_id, bank_account_id, date, amount, description, trace_ref (nullable), payer_hint (nullable, parsed from description only) | 0..n Remittance |
| Exception | ex_id, type, entity refs, dollars_at_risk, age_days, disposition, evidence[], rule_id | Any of the above |

**Source precedence when documents disagree.** Precedence applies only within one reconciliation, never across the two:
- *What was billed:* claims ledger.
- *What the payer says it paid (remittance recon):* 835 > paper remit > claims ledger.
- *What cash arrived (cash recon):* bank deposit only.

A disagreement between a remittance amount and a deposit amount is never settled by precedence. It is EX08, and neither value overwrites the other. Within a reconciliation, both conflicting values are kept, the higher-precedence value drives matching, and the conflict becomes an exception.

## 6. Reconciliation rules (locked before any results)

### 6.1 Arithmetic invariants (tolerance $0.00 after 2-place rounding of each stated amount)
- **R1 Line balance:** line charge − line paid = Σ line adjustments.
- **R2 Claim balance:** claim charge − claim paid = Σ claim-level and line-level adjustments; claim paid = Σ line paid.
- **R3 Payment balance:** remit payment_amount = Σ claim paid − Σ provider adjustments (a recoupment is a positive provider adjustment that reduces cash).
- **R4 Patient responsibility:** claim patient_resp = Σ adjustments with group PR.
- Any violation is an exception with the residual shown. No plug, no rounding absorb.

### 6.2 Remit to claim matching
1. Exact on patient_ctrl_no = claim_id.
2. Else exact on (patient_acct, dos_from, total charge, payer_id).
3. Else candidate set by (patient_acct, payer_id, dos within ±3 days); one candidate with equal charge is a match tagged `derived` and raises EX01 (fallback match, needs confirmation); zero or more than one candidate is EX01 (unmatched or ambiguous).
4. Reversal (status reversal) pairs with its original payment by payer_claim_ref; a reversal without a matching corrected payment in the bundle is EX04.
5. A duplicate remit (same trace number and payment amount already seen) is EX09 and is not counted twice.

### 6.3 Remit payment to bank deposit matching
1. EFT: trace_number equals the deposit trace_ref and the deposit date is within payment_date −1 to +5 business days. Equal amounts make a match; unequal amounts are EX08 (rule 5).
2. Checks (paper): candidates are unmatched check remits and unmatched deposits without a trace_ref, within the same window, narrowed by payer_hint only when the deposit has one. Allowed shapes: one-to-one; many remits to one deposit (lockbox aggregate) when a subset of open remits sums exactly to the deposit; one remit to many deposits (split) when deposits sum exactly to the remit. A shape is a match only if it is the unique exact solution; two or more exact solutions, or a search past the bound (max 8 items), leave the items unmatched and in REVIEW, not guessed.
3. A remit with no deposit inside the window is EX06 (cash not received). Each bundle carries an `as_of` date; if the window is still open on `as_of`, the remit is reported as in-transit, not as an exception.
4. A deposit with no remit is EX07 (unapplied cash).
5. Amount mismatch on a trace match is EX08 with the residual.
6. **An 835 payment amount is never treated as proof of a deposit.** Cash reconciliation results come only from deposit records.
7. Matching metrics count links: each (remit_id, claim_id) or (remit_id, deposit_id) pair is one link, so split and aggregate shapes are scored link by link.

## 7. Exception taxonomy and dispositions

| Code | Exception | Default disposition | Dollars at risk |
|---|---|---|---|
| EX01 | Remit claim unmatched, ambiguous, or matched only by fallback rule 6.2.3 | REVIEW | claim paid |
| EX03 | Line or claim denied (non-threshold CARC) | REVIEW | denied line charge |
| EX04 | Recoupment, offset (provider adjustment), or uncorrected reversal | REVIEW | offset or reversed amount |
| EX05 | Balancing failure R1 to R4 | BLOCK | absolute residual |
| EX06 | Remit with no deposit after the window | REVIEW | payment amount |
| EX07 | Deposit with no remit (unapplied cash) | REVIEW | deposit amount |
| EX08 | Trace-matched remit and deposit amounts differ | BLOCK | absolute residual |
| EX09 | Duplicate remittance | BLOCK | payment amount |
| EX10 | Threshold denial, KX missing | REVIEW | denied charge |
| EX11 | Underpayment against assumed rate (cut line) | REVIEW | expected − paid |
| EX12 | Required field missing or extraction cite failed | REVIEW if missing, BLOCK if cite failed | affected amount |

AUTO_CLEAR requires: matched by rule 6.2.1 or 6.2.2, all invariants pass, deposit matched by 6.3.1 or a unique exact 6.3.2 shape, and no exception on any linked entity. Anything else cannot auto-clear.

One line raises at most one denial exception: EX10 takes precedence over EX03.

EX02 (claim unpaid past an aging threshold) is deferred; codes are not renumbered so later additions keep stable IDs.

**Queue ranking (deterministic):** BLOCK before REVIEW; then dollars at risk descending; then age descending (`as_of` minus the earliest payment or deposit date on the linked entities); ties by ex_id.

## 8. Golden set

**Unit:** a case is one remittance artifact (an 835 file or a paper remit PDF) plus its linked claims-ledger rows and bank lines, with expected extraction, matches, exceptions, and dispositions. A period bundle combines all cases for the CFO-report test.

**Size:** 48 cases. 24 are 835 (deterministic path) and 24 are paper PDFs (model path). Split: 30 dev, 18 holdout. The holdout is generated with a separate seed, hashed into the manifest, and never opened by the build loop until Phase 7. Regression cases are added as fixes land and are tracked separately from the 48.

**Coverage tags (each case has one or more):** `clean`, `partial_pay`, `full_denial`, `patient_resp`, `multi_claim_remit`, `reversal_correction`, `duplicate_remit`, `recoupment_cross_remit`, `kx_threshold_denial`, `split_deposit`, `lockbox_aggregate`, `unapplied_cash`, `cash_not_received`, `ocr_degraded`, `missing_field`, `conflicting_totals`, `multi_page_table`. Each PT edge case and each exception type appears in both dev and holdout.

**Generation (independent ground truth)**
1. `truth/` builds a world first: clinics, payers, claims, adjudication outcomes, payments, deposits, from a seed.
2. `render/` turns the world into documents: 835 text and PDFs (with controlled degradation for `ocr_degraded`).
3. `expected/` derives expected outputs from the world objects with its own code. It must not import from `src/r2c/` (enforced by a test that scans imports).
4. Each case file records tags, expected output, a one-line rationale, and the expected gate behavior.
5. Independent invariants check the truth before any pipeline runs: every world payment balances, every deposit traces to a world payment or is an intended unapplied item.

**Synthetic identity rules:** NPIs are 10 digits that deliberately fail the NPI check digit; TINs use an unassigned prefix; patients are `PATIENT-0001` style with no names; organizations are obviously fictional and checked against a deny-list.

## 9. Evaluation harness

Command: `r2c eval --split dev|holdout --run-id <id>`. Writes `runs/<id>/` with `scorecard.md`, `scorecard.json`, `failures.jsonl`, `costs.json`, and a manifest of model, prompt hash, schema version, dataset hash, and code commit.

**Deterministic graders (all ground-truth comparisons)**
- Schema validity and required-field presence.
- Field accuracy per field: money exact to $0.01, codes and dates exact, provenance valid (cited span contains the value).
- Matching precision and recall, separately for remit-to-claim and remit-to-deposit.
- Exception detection precision and recall per type; **material-exception recall** (dollars at risk ≥ $500, a fixed reporting cut, not a target) reported on its own line; missed dollars summed.
- False AUTO_CLEAR count and dollars: items auto-cleared that had an expected exception. Listed first.
- Invariant integrity: every invariant violation present in truth is surfaced.
- Review burden: share of items routed to REVIEW or BLOCK.
- Latency and cost per document and per run.

**LLM judge (on the cut line from day one).** Scores only the qualitative REVIEW narratives (step 7) against a 4-item rubric: states the right cause, cites the right evidence, gives an actionable next step, adds no unsupported claim. Kept honest by: a different model from the extractor; a 15-item set Peter adjudicates by hand; judge-human agreement reported; the judge never overrides a deterministic result. If cut, narratives are graded only by the deterministic number check.

**Scorecard order (fixed):** gate results (PASS / FAIL / SKIPPED counts and items) → false AUTO_CLEARs → missed material exceptions with dollars → matching and exception metrics → field accuracy by tag → cost and latency → what was not tested.

**No target accuracy numbers are set.** The README reports what the harness produced, including negative results.

**Iteration loop:** baseline on dev → failure taxonomy → at most two targeted changes, each tied to a named failure and shipped with a regression case that fails without it → re-run dev → single holdout run at Phase 7. Each run is kept under `runs/` so the README comparison table (§14) can be regenerated from scorecards. Holdout is run once per release candidate; a second holdout run requires approval and is reported.

## 10. Architecture and repository

```
remit-to-cash/
  BUILD_SPEC.md  DECISIONS.md  RISK_REGISTER.md  CHANGELOG.md  README.md
  BUILD_STATE.json            # phase status, artifact hashes, spec hash
  CLAUDE.md                   # build rules for Claude Code (points here)
  pyproject.toml              # pinned deps
  src/r2c/
    schema/                   # Pydantic models, Sourced[T]
    ingest/                   # inventory, 835 parser, PDF text layer
    extract/                  # LLM extraction (only model call besides narratives)
    recon/                    # remit recon, cash recon, invariants
    exceptions/               # rule table, dispositions, ranking
    report/                   # queue.csv, cfo_report.md from JSON
    cli.py                    # r2c inventory|run|eval|gate|release
  evalkit/                    # generic: graders, scorecard, judge, manifest (domain-free)
  data_gen/ truth/ render/ expected/   # generator; expected/ is independent of src/
  golden/ v1/ dev/ holdout/ manifest.json
  tests/                      # unit, invariant, mutation, privacy, import-isolation
  tools/ check_all.py  privacy_scan.py  release.py
  runs/                       # gitignored except tagged release runs
```

**Generic versus domain-specific.** `evalkit/` and the gate tooling know nothing about healthcare; the PT layer is the schema, rules, prompts, generator, and golden set. A second domain would replace those and keep `evalkit/`.

**Model use.** Two bounded model calls: paper remit extraction (step 3) and review narratives (step 7). Everything else is deterministic Python. Model IDs, effort, and prompts are config and recorded in every run manifest. Choices are in DECISIONS.md (D-007). Provenance comes from the PDF text layer: the model returns values plus character offsets, and the system verifies the substring, so structured output and provenance do not depend on each other.

**Dependencies (small surface):** Python 3.12, pydantic, anthropic, pypdf or pdfplumber, reportlab (rendering PDFs), pytest, ruff, mypy. No database; JSON and CSV files.

**Human review simulation.** A scripted reviewer resolves a sample of queue items from the truth world, so the resolution log, reason codes, and audit trail are exercised. Reported as simulation.

```mermaid
flowchart LR
  A[Claims ledger] --> D
  B[835 files] --> P[Deterministic parse] --> D[Remit recon]
  C[Paper remit PDFs] --> X[LLM extract + cite check] --> D
  D --> E[Cash recon]
  F[Bank deposits] --> E
  E --> G[Rules: exceptions + dispositions]
  G --> H[Queue + CFO report]
  G --> N[LLM narrative + number check] --> H
  H --> R[Reviewer: resolve, log]
```

## 11. Orchestration and approvals

**Mechanism.** One Claude Code orchestrator session driven by `CLAUDE.md` and `BUILD_STATE.json`, deterministic scripts for every check, and one independent verifier pass (a fresh subagent that receives only the spec, the repo, and the release command, not the builder's notes). No other agents unless a phase fails twice for coordination reasons. Hooks block edits to `golden/v1/holdout/`, `expected/`, and `BUILD_SPEC.md` without an approval record. Before Phase 1 the orchestrator checks current Claude Code docs for hook and subagent syntax and records what it used.

**Phase completion comes only from artifacts:** each phase's exit criteria are commands whose exit codes and outputs are written to `BUILD_STATE.json`. A narrative "done" does not count.

| Phase | Produces | Exit criteria (machine-checked) | Approval |
|---|---|---|---|
| 0 Inspect and lock | Spec hash in BUILD_STATE | Spec unchanged since approval; env builds | Spec approval (this PR) |
| 1 Generate | golden/v1, manifest | Truth invariants pass; schema valid; import-isolation test passes; privacy scan clean | None |
| 2 Deterministic core | parser, recon, rules | Unit + invariant tests pass on 835 cases; mutation tests killed | None |
| 3 Baseline | extraction, narratives, run 001 | Full dev run completes; scorecard generated from JSON | None |
| 4 Diagnose and improve | ≤2 changes, regression cases | Each change has a failing-before / passing-after test | Approval if a change touches rules, schema, or tolerances |
| 5 Judge (cut line) | judge, adjudicated set | Agreement reported | Peter adjudicates 15 items |
| 6 Hardening | adversarial and failure-mode tests | Missing input, API failure, malformed PDF, skipped check all behave as specified | None |
| 7 Verify | holdout run, verifier report | Independent verifier reproduces scorecard from clean clone | None |
| 8 Release package | README, case study, release run | `tools/release.py` exits 0 | **Release approval, and visibility change to public** |

**Retries:** up to 3 attempts per failing check for ordinary code errors; the same failure twice in a row with the same root cause stops the phase and escalates with evidence. An invariant violation is never retried by changing the invariant.

**Approval policy (balanced)**
- **Autonomous:** code, tests, docs, refactors, re-runs inside the locked spec.
- **Approval required:** any change to the schema, reconciliation rules, tolerances, exception taxonomy, dispositions, golden set or its expected outputs, model choice, new dependency, spend above the cap in D-008, a second holdout run.
- **Hard stop:** privacy-scan hit, credential in a file, contradictory spec, a critical gate failing after the retry budget, or evidence the system cannot support its claim.
- **Never, regardless of instruction:** weaken a test, widen a tolerance, delete a failing case, edit expected outputs to match the pipeline, or change scope to get a PASS.

Each approval request states the decision, why it matters, options, a recommendation, the effect on scope and time, and what happens if deferred.

## 12. Release gates and privacy

`tools/release.py` runs, in order, and lists PASS, FAIL, and SKIPPED separately: lint and types; unit, invariant, mutation, import-isolation tests; truth invariants; full dev and holdout eval; privacy scan (secrets, PHI-like patterns, real NPIs that pass the check digit, deny-listed names, local paths, `.env`); clean-clone reproduction of the release scorecard; README numbers equal `runs/release/scorecard.json`. Any FAIL or any SKIPPED on a required check blocks release. Pattern scans are imperfect, and the release report says so.

## 13. Three-day plan and cut line

**Day 1, Specify and ground truth:** Phase 0 to Phase 2. Exit: golden set generated and verified, deterministic core passing on 835 cases, mutation tests killed.
**Day 2, Model path and baseline:** Phase 3 and Phase 4. Exit: baseline scorecard, failure taxonomy, up to two fixes with regression cases.
**Day 3, Prove and write:** Phase 6 to Phase 8 (Phase 5 if time). Exit: holdout result, verifier reproduction, README from actual outputs, release approval request.

**Cut line, dropped in this order:**
1. LLM judge (Phase 5); narratives graded only deterministically.
2. EX11 underpayment against assumed rates (not built unless all else passes).
3. Review narratives (step 7); queue ships with structured evidence only.
4. Paper PDFs reduced from 24 to 12 cases, with dev and holdout reduced proportionally and the change logged.

**Never cut:** independent ground truth, the invariants, cash recon kept separate, the holdout, release gates, honest reporting.

## 14. Portfolio deliverables

- **README:** Problem; users and workflow; approach and architecture; key decisions; evaluation method; measured results; a version-over-version comparison table (below); failure analysis and iteration; controls and review boundaries; limitations and what was not tested; lessons, including negative results; reproduce in five commands.
- **Version comparison table (README, required):** one row per run in order: v1 baseline, then one row per targeted change (v2, v3), then the holdout run. Each row names the change and the failure it targeted, and links its regression case. Columns: false AUTO_CLEARs (count, dollars); material-exception recall (found / expected); missed dollars; remit-to-claim and remit-to-deposit match precision and recall (n / d); exception precision and recall (n / d); field accuracy (n / d); cost and latency per document. A second table breaks field accuracy and exception recall out by difficulty tag for each version, as n / d. Rules: every cell is generated from that run's `scorecard.json` (`r2c report --compare <run-ids>`), never typed; every rate shows its numerator and denominator; dev and holdout rows are labeled and never averaged together; a metric that got worse stays in the table and is discussed. If a version made no difference, the table says so.
- **CASE_STUDY.md:** one page on the product decisions: why remit-to-cash, why these three edge cases, what the model is not allowed to do, what the numbers do and do not show.
- **Interview lines (use only after the build supports each):** "I scoped a rollup's cash-application problem to one decision, locked the reconciliation rules and ground truth before building, and measured the model only where it does real work: reading paper remits and explaining exceptions. The gates, not the model, decide what can be posted, and the results include what failed."
- A row in Finance-Engineering's `projects/` linking to this repo, added at release.
