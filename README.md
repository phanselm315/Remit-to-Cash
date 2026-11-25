# Remit-to-Cash

I built a remittance-to-cash reconciliation and exception workflow for a fictional PE-backed physical therapy rollup.
It ships with a versioned golden set, a deterministic evaluation harness and a gated build. All data is synthetic.
There is no PHI, and no real payer, provider, patient or client anywhere in it.

The results below are scores on a frozen synthetic benchmark, and the commands at the end reproduce them. They say
nothing about cash recovered, days in A/R, production use or regulatory status ([`BUILD_SPEC.md`](./BUILD_SPEC.md)
section 1).

I ran the build as a gated Claude Code orchestration. I set the problem and what the model may and may not do, chose
the gates, and made every call the gates escalated to me. Claude Code wrote the code, the tests and most of the
documents. [`DECISIONS.md`](./DECISIONS.md) records each decision and who made it.

- **Build time**: I started after work on 2026-11-24, set the build up to run with minimal approvals, and had it done and documented by 2:30 pm the next day.
<!-- r2c:begin build -->
- **Model spend for the whole build**: $0.77 over 250 calls (extraction $0.26, narratives $0.51) against a $20 cap.
<!-- r2c:end build -->

## What this shows for forward-deployed FS work
I built it as a worked example of forward-deployed product work in financial services, the kind where a
reconciliation, close or reporting workflow has to be made safe for an AI agent. It takes one reconciliation workflow from problem statement to a gated release. The model reads paper
remits; parsing, matching, balancing and dispositions run in code. The exception taxonomy sets where a person must
review. Every model value carries provenance that code checks. Model risk is handled with a frozen holdout, an
independent verifier, a spend cap and an audit trail of recorded phase exits and approvals. The evaluation harness
(`evalkit/`) knows nothing about healthcare, so the same gates and release process carry over to a close checklist or
a bank reconciliation. [`CASE_STUDY.md`](./CASE_STUDY.md) walks the product decisions in order.

## The problem
A rollup buys clinics faster than it standardizes billing. Every month the CFO asks the same question: is the cash we
were told we were paid actually in the bank? Where it isn't, why, and who owns the fix?

I scoped the system to one decision, the daily cash-application call. For each claim payment and each bank deposit it
proposes one of three outcomes:
- AUTO_CLEAR: proposed for posting. A person still posts.
- REVIEW: a person looks first.
- BLOCK: do not post.

Every exception carries its dollars at risk and age, and a unit-tested ranking orders them BLOCK first, then
dollars, then age. The queue file and the monthly CFO report in the spec were not built.

## How it works
| Step | Who does it | Control |
|---|---|---|
| Parse 835 remittances | Deterministic parser | Balancing rules R1 to R4 at $0.00 tolerance |
| Read paper remittance PDFs | `claude-haiku-5-5`, structured output | Each value cites a line and a quote on the page. Code turns the quote into character offsets and checks the value sits inside the span. A missing value stays empty. A failed cite blocks the item |
| Match remits to claims | Deterministic rules | Control number first, then exact patient, date and charge. A fallback match always goes to REVIEW |
| Match remits to bank deposits | Deterministic rules, kept apart from the claim match | EFT by trace number inside a business-day window. Checks match one-to-one, split or lockbox only when the amounts add up exactly one way. An 835 payment never counts as proof of a deposit |
| Exceptions and dispositions | Rule table, EX01 to EX12 (EX02 deferred, EX11 not built) | Rules set every disposition. A rule miss defaults to REVIEW |
| Review narratives | `claude-sonnet-5-5` | Written from the exception's facts only. A narrative with any number missing from the facts is dropped, and the item stays in the queue |

The system never posts cash, writes off a balance, adds a modifier, rebills or contacts a payer.

## Decisions that shaped it
- One decision, cash application. I left general document extraction out of scope (D-001). Remittance reconciliation
  and cash reconciliation stay separate in code, data and reporting (D-004).
- Three PT edge cases, each of which changes a cash decision: recoupment taken from a later remit, therapy-threshold
  denials (CARC 119 with no KX modifier), and split or lockbox check deposits (D-005).
- The model reads paper remits only. 835s go through a parser (D-019). Provenance comes from text-layer offsets that
  code verifies (D-012, D-025, D-026).
- No accuracy targets anywhere (D-006). A $20 spend cap for the whole build (D-008).
- I cut the LLM judge first, per the cut line. Narratives are graded only by the deterministic number check (D-009).

## How I tested it
- Golden set v1 has 48 cases: half 835s, half paper PDFs. 30 are dev and 18 are holdout, and the holdout uses its
  own seed. Expected outputs come from the synthetic world through separate code that cannot import the pipeline, and
  a test enforces that. Every PT edge case and every implemented exception type appears in both splits. Reversals,
  in-transit remits and KX precedence are dev only.
- Six gates:
  - G1: every case produced valid output.
  - G2: no false AUTO_CLEAR.
  - G3: every balancing violation in the truth data surfaced.
  - G4: no value filled where the document has none.
  - G5: every deposit link points at a real deposit.
  - G6: every value the model extracted cites a span that contains it.
- The holdout stayed frozen until Phase 7 and ran once, on release candidate `c404c4b`. A separate verifier agent
  got only the spec, a clean clone and the saved outputs. It reproduced the scorecard with no model calls
  ([`docs/PHASE7_HOLDOUT.md`](./docs/PHASE7_HOLDOUT.md)).

## Results
`r2c report --compare` generates these blocks from the [`runs/release/`](./runs/release/) scorecards, and
`tools/release.py` fails if they drift.

<!-- r2c:begin headline -->
- **Holdout, single run** (`holdout-rc1`, 18 cases): items routed to a person 27/76 (expected 26/76); gates 6 PASS / 0 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 2/2 (missed $0.00); exception precision 22/23, recall 22/22; paper-remit field accuracy 1104/1105; cited values valid 817/817; narratives kept 18/18.
- **Dev, release run** (`release/dev`, 30 cases): items routed to a person 38/111 (expected 38/111); gates 6 PASS / 0 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 3/3 (missed $0.00); exception precision 35/35, recall 35/35; paper-remit field accuracy 1502/1502; cited values valid 1117/1117; narratives kept 30/30.
<!-- r2c:end headline -->

### Version over version
Dev and holdout rows come from separate runs on separate splits. I never average them.

<!-- r2c:begin versions -->
| Version | Split | Change (failure it targeted) | False AUTO_CLEARs | Material recall | Missed $ | Remit-claim P | Remit-claim R | Remit-deposit P | Remit-deposit R | Exception P | Exception R | Field accuracy | Model cost / doc (incl. narratives) | Latency / case |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 baseline (`001`) | dev | Haiku reads paper remits with code-verified cites; deterministic 835 path, recon and rules | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0012 | 8.1s |
| v1 + narratives (`002`) | dev | review narratives added (not a targeted fix); this run surfaced the modifier-cite false alarms | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/37 | 35/35 | 2625/2625 | $0.0044 | 7.7s |
| v2 (fix 1) (`003`) | dev | modifier cites verified on the printed value, whole tokens (D-026), targeting the false alarms ([regression](tests/test_regression_modifier_cites.py)) | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0044 | 7.7s |
| v2 release run (`release/dev`) | dev | release candidate pipeline (unchanged since c404c4b); harness and tooling changes only | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0044 | 7.6s |
| v2 holdout, single run (`holdout-rc1`) | holdout | none: the frozen holdout, run once on release candidate c404c4b | 0 ($0.00) | 2/2 | $0.00 | 54/54 | 54/54 | 19/19 | 19/19 | 22/23 | 22/22 | 1869/1870 | $0.0046 | 8.9s |
<!-- r2c:end versions -->

### By difficulty tag
<!-- r2c:begin tags -->
| Tag | v1 baseline (dev) | v1 + narratives (dev) | v2 (fix 1) (dev) | v2 release run (dev) | v2 holdout, single run (holdout) |
|---|---|---|---|---|---|
| cash_not_received | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 67/67; exc. recall 2/2 |
| clean | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 180/180; exc. recall 0/0 |
| conflicting_totals | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 238/238; exc. recall 6/6 |
| duplicate_remit | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 134/134; exc. recall 1/1 |
| full_denial | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 187/187; exc. recall 9/9 |
| kx_threshold_denial | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 120/120; exc. recall 6/6 |
| lockbox_aggregate | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 111/111; exc. recall 0/0 |
| missing_field | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 |
| multi_claim_remit | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 1668/1669; exc. recall 16/16 |
| multi_page_table | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 427/427; exc. recall 0/0 |
| ocr_degraded | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 80/81; exc. recall 0/0 |
| partial_pay | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 53/53; exc. recall 0/0 |
| patient_resp | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 53/53; exc. recall 0/0 |
| recoupment_cross_remit | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 228/228; exc. recall 2/2 |
| reversal_correction | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | not in split |
| split_deposit | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 |
| unapplied_cash | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 67/67; exc. recall 2/2 |
<!-- r2c:end tags -->

## What failed and what I changed
- **Modifier cites, fixed.** In one dev run the model quoted only `GP` on a row that prints `GP 59`. The values were
  right, and the cite check still raised two BLOCKs. Fix 1 has code find the printed value on the cited line and
  require every modifier as a whole token, which is stricter than the old substring check (D-026). Its regression
  test fails on the commit before the fix.
- **A modifier carried onto the wrong row, caught.** It showed up in one diagnostic call and in no scored run. The
  cite check blocked it. I left it alone.
- **One holdout miss, open.** On a degraded holdout PDF, a vertical "COPY" watermark put a letter inside a printed
  amount in the text layer: an allowed amount of 37.53 reached the model as `3Y7.53`. The model left it blank rather
  than guess, the missing-field rule raised EX12, and the claim went to REVIEW where the answer was AUTO_CLEAR. Nothing
  was filled and nothing was wrongly cleared. A guessed 37.53 would have failed the cite check anyway, because the
  text layer does not contain it. Dev never showed this: its watermark letters only landed on otherwise empty lines.
  I first guessed the blank-column prompt rule (D-025); the saved raw response ruled that out. A fix means cleaning
  watermark characters out of numbers before the cite check, plus a new release candidate and a second holdout run,
  and that needs approval.
- Dev never separated one version from another: field accuracy on dev was perfect in every run. The holdout is the
  real measure. Failure write-ups: [`docs/FAILURE_TAXONOMY.md`](./docs/FAILURE_TAXONOMY.md) and
  [`docs/PHASE7_HOLDOUT.md`](./docs/PHASE7_HOLDOUT.md).

## Controls
- A phase counts as done only when `tools/check_all.py` records its exit commands in `BUILD_STATE.json`.
- Hooks block edits to the spec, the ground truth and the holdout unless an approval is recorded.
- The holdout CLI allows one pipeline run; any further run needs a recorded approval. A regrade of saved outputs needs a recorded run and
  a recorded approval, and never counts as a run (D-027).
- Every model call is priced into a ledger. A call whose worst case would cross the cap is refused before it goes
  out.
- Raw model responses are kept per run for diagnosis.
- Phase 7 has no `check_all.py` exit. Its evidence is the recorded holdout run in `BUILD_STATE.json`
  (`holdout_runs`) and the verifier write-up; Phase 8 is recorded through `tools/release.py`.

## Limits
- Synthetic data throughout. The 835s are simplified and generated, with no real X12 compliance or clearinghouse
  variation.
- Paper remits are generated PDFs with a text layer. `ocr_degraded` varies the layout only; the pixels are clean. A
  scan with no text layer is refused, because there is no OCR.
- Narratives are checked for unsupported numbers and nothing else. Nobody scored whether each one names the right
  cause and next step, because the judge was cut.
- Not built: underpayment against contracted rates (EX11), the queue file, the monthly CFO report, and human
  review (no reviewer, resolution log or reason codes). Earlier scorecards say review was simulated and the CFO
  report unit-tested; both statements were wrong, and the harness text is corrected.
- Not run: the planned Sonnet extraction comparison (D-007) and the LLM judge, both cut (D-029).
- One holdout run on a small split. I measured run-to-run variance on dev only.
- Before the independent verifier ran, the build agent reproduced the holdout scorecard in a clean clone. Both are on
  record.

## What I took from it
- Checking citations in code cost little and caught real errors. It also raised false alarms, and those became the
  one targeted fix.
- A perfect dev score said more about the dev set than about the extractor. The one holdout miss came from a layout
  dev never exercised.
- The gates and approval records slowed me down more than once: pushes, deletions and holdout access all stopped
  until a decision was written down. They also kept a second holdout run from happening by accident.

## Reproduce
```
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
python tools/check_all.py --spec-hash
pytest -q
r2c eval --split dev --run-id my-regrade --predictions runs/release/dev/outputs
python tools/release.py
```
None of these needs an API key. A fresh pipeline run (`r2c eval --split dev --run-id <id>`) needs
`ANTHROPIC_API_KEY` and costs cents. The private deny-list check in the privacy scan reads its hashes from the file
named in `R2C_PRIVATE_DENYLIST`, which is kept out of the repo. Without it, `tools/release.py` reports that one
check as SKIPPED and blocks; every other check reproduces. Spec:
[`BUILD_SPEC.md`](./BUILD_SPEC.md). Decisions: [`DECISIONS.md`](./DECISIONS.md). Case study:
[`CASE_STUDY.md`](./CASE_STUDY.md). Build log, one section per phase:
[`docs/BUILD_LOG.md`](./docs/BUILD_LOG.md).
