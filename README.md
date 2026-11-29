# Remit-to-Cash

I built a remittance-to-cash reconciliation and exception workflow for a healthcare services rollup. Physical
therapy is the worked example: a fictional PE-backed PT group, its payers, its clinics and its bank accounts. It ships
with a versioned golden set, a deterministic evaluation harness and a gated build. All data is synthetic: no PHI, and
no real payer, provider, patient or client anywhere in it. The results are scores on a frozen synthetic
benchmark, and the commands at the end reproduce them. They say nothing about cash recovered, days in A/R, production
use or regulatory status ([`BUILD_SPEC.md`](./BUILD_SPEC.md) section 1).

> **Status**
>
> | Piece | Where | State |
> |---|---|---|
> | v1: 835s and paper remits with a text layer | tag [`v1.0`](../../tree/v1.0) | **Released.** Every release check passed. The holdout ran once, and an independent verifier reproduced it. |
> | OCR v2: scanned paper | `main`, also branch [`ocr-v2`](../../tree/ocr-v2) | **Blocked by its own gates** (G3, G4, G6). The holdout ran once and was reproduced. No false AUTO_CLEARs. [Results](./docs/OCR_V2_RESULTS.md) |
> | v3: fixes for what the v2 holdout found | branch [`v3`](../../tree/v3) | **Blocked by G6 by design.** G1 to G5 pass on dev. No holdout run, so dev numbers only. [Results](../../blob/v3/docs/V3_RESULTS.md) |
> | Review screen and pilot plan | branch [`review-screen`](../../tree/review-screen) | **Built.** A review page with an append-only resolution log, and a 60-day shadow-mode pilot plan. Not used by real reviewers yet. [Pilot plan](../../blob/review-screen/docs/PILOT_PLAN.md) |
>
> G6 is the gate that every value the model extracted cites text that contains it. In v3 the cite check still
> rejects a few values. Each one stays visible to the reviewer and blocks its item. Blanking them would pass the gate
> and hide what the model read, so I left the gate failing.

## Why I built it
My background is private capital. I picked a healthcare cash problem on purpose. Healthcare services rollups
(physical therapy, and other outpatient groups built by acquisition) hit it constantly. Every practice they buy
brings a different billing system, different payment terms and bills, and a different mix of insurers. The result is
a mess that lands on the CFO every month. A system like this would be useful there, the pattern carries to other
finance workflows, and building it showed I can work outside my home domain. I also thought it was a great problem.
Physical therapy is the worked example because its edge cases are specific and change cash decisions; they stay PT
throughout. I scoped and architected the design with Claude and ChatGPT, using the software design principles I've built
up across my builds since February 2026. Then I ran the build as a gated Claude Code orchestration: I set what the
model may and may not do, chose the gates, and made every call they escalated to me. Claude Code wrote the code, the
tests and most of the documents.

The calls that were mine, each recorded in [`DECISIONS.md`](./DECISIONS.md):
- No accuracy targets anywhere; report what the harness measures, including the misses (D-006).
- The model reads paper remits only; 835s go through a parser (D-019).
- A $20 cap on model spend for the whole build (D-008), and keeping the planned models after a cost estimate (D-024).
- The two rule readings that change outcomes: claims on a recoupment remit go to REVIEW, and a line that fails its
  balance also fails its claim (D-022).
- A version-over-version table generated from scorecards, never typed (D-020).
- Allowing regrades of saved holdout results so an independent verifier could check them (D-027).
- The pre-release privacy pass: history rewritten, private deny-list moved out of the repo (D-028).
- Extending to scanned paper with Tesseract (D-032); one sweep of every blank-value path instead of another patch,
  and tuning the scan damage and OCR cutoff on dev only, disclosed (D-034); the code repairs for adjustment codes and
  decimal points (D-035, D-036).

- **Build time**: I started after work on 2026-11-24 (US Central), set the build up to run with minimal approvals, and
  had v1 done and documented by 2:30 pm the next day. OCR v2 (scanned paper) ran from 2026-11-25 to 2026-11-27, and
  v3, the review screen and the pilot plan followed on 2026-11-28. The spend line below is generated from this
  branch's ledger snapshot, which ends with OCR v2; the `v3` branch's own README carries the later total.
<!-- r2c:begin build -->
- **Model spend for the whole build**: $7.35 over 1986 calls (extraction $1.98, narratives $5.37) against a $20 cap.
<!-- r2c:end build -->

## Read this before the numbers
- The paper-extraction path is the real measurement. The same build wrote the world generator, the expected outputs
  and the deterministic 835 path, so a perfect 835 score shows those parts agree with each other. It is a consistency
  check.
- The samples are small: 30 dev cases and 18 holdout cases in v1, plus 15 and 9 scanned copies in v2, and each
  holdout ran once. One error moves a rate by several points. Read the failure behaviour first: no false AUTO_CLEARs
  in any run, and every miss went to a person.
- Dev was too easy for v1. Every version scored the same on it, including a run with a larger extraction model.
  Scanned paper (OCR v2) is the first input that separates versions.
- **I tuned the scans after seeing results.** The v2 scans are synthetic: clean PDFs rendered to images and damaged
  in code. After the first dev runs I lowered the speckle noise, which alone was deciding the result, and changed
  the OCR confidence cutoff. Both were tuned on dev only, before the v2 holdout was opened, and the holdout was
  regenerated with the same settings, unseen. How damaged a "light", "medium" or "heavy" scan is remains my choice,
  not a measurement of real payer scans. The before and after numbers are in
  [`docs/OCR_V2_TUNING.md`](./docs/OCR_V2_TUNING.md).
- Scanned results are reported apart from text-layer paper and 835s and never blended into one rate.
- No real users. The personas and the "before" workflow are premises from my own operating background. I did not
  interview posters or controllers for this build.
- Human review is built on the [`review-screen`](../../tree/review-screen) branch: a static review page and an
  append-only resolution log. It has no login, roles or server, and no real reviewer has used it. EX11 (underpayment
  against contracted rates) is not built.

## What it could be worth (illustrative, not measured)
Nothing in this section was measured by this build. It is arithmetic on assumptions, to show where the value sits
for a rollup and what a pilot would have to prove.

- **Faster cash application lowers days sales outstanding.** DSO is accounts receivable divided by net patient
  revenue, times 365. Cash that sits unapplied, unmatched or in suspense keeps receivables high and DSO long.
- **The one-time cash release.** A rollup with $40M of annual net revenue collects about $110K a day. Cutting DSO by
  5 days releases about $550K of cash, once.
- **The yearly carrying value.** At a 10 percent cost of capital (a revolver, or the sponsor's hurdle), that
  $550K is worth about $55K a year.
- **Fewer write-offs.** Denials and recoupments found on day 3 can still be appealed or rebilled. Found on day 60,
  many cannot, and they age into write-offs.
- **Staff off hand-matching.** Posters spend their time on the exceptions that need judgment instead of tying routine
  payments to deposits by hand.

What it would take to make these real numbers: the client's own DSO, unapplied cash and write-off history, measured
before and after a shadow-mode pilot ([pilot plan](../../blob/review-screen/docs/PILOT_PLAN.md)).

## What this shows for forward-deployed FS work
I built it as a worked example of forward-deployed product work in financial services, the kind where a
reconciliation, close or reporting workflow has to be made safe for an AI agent. It takes one reconciliation workflow from problem statement to a gated release. The model reads paper
remits; parsing, matching, balancing and dispositions run in code. The exception taxonomy sets where a person must
review. Every model value carries provenance that code checks. Model risk is handled with a frozen holdout, an
independent verifier, a spend cap and an audit trail of recorded phase exits and approvals. The evaluation harness
(`evalkit/`) knows nothing about healthcare, so the same gates and release process carry over to a close checklist or
a bank reconciliation. [`CASE_STUDY.md`](./CASE_STUDY.md) walks the product decisions in order.

## The problem
A healthcare services rollup buys practices faster than it standardizes billing. Every month the CFO asks the same question: is the cash we
were told we were paid actually in the bank? Where it isn't, why, and who owns the fix?

I scoped the system to one decision, the daily cash-application call. For each claim payment and each bank deposit it
proposes one of three outcomes:
- AUTO_CLEAR: proposed for posting. A person still posts.
- REVIEW: a person looks first.
- BLOCK: do not post.

Every exception carries its dollars at risk and age. `r2c report --queue` turns a run's saved outputs into a ranked
review queue (`queue.csv`: BLOCK first, then dollars, then age, with the next step and the narrative for each item)
and a CFO exception report (`cfo_report.md`: remit-to-cash tie-out by payment month, exceptions by type, payer
concentration, top of the queue). Both come from saved outputs only, and the release gate checks they still match.
Holdout examples: v1 [`queue.csv`](./runs/release/holdout/queue.csv) and
[`cfo_report.md`](./runs/release/holdout/cfo_report.md); OCR v2 [`queue.csv`](./runs/release/v2/holdout/queue.csv)
and [`cfo_report.md`](./runs/release/v2/holdout/cfo_report.md).

## How it works
| Step | Who does it | Control |
|---|---|---|
| Parse 835 remittances | Deterministic parser | Balancing rules R1 to R4 at $0.00 tolerance |
| Read paper remittance PDFs | `claude-haiku-5-5`, structured output | Each value cites a line and a quote on the page. Code turns the quote into character offsets and checks the value sits inside the span. A missing value stays empty. A failed cite blocks the item |
| Read scanned remits (v2) | Tesseract OCR, then the same extractor | A word read below the confidence cutoff is printed as `?` and the extractor leaves it blank. Code repairs a few known misreads (watermark letters, O for 0, adjustment codes, decimal points) before the extractor and the cite check see the text. The cite check runs against the OCR text |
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
- Golden set v2 (OCR, D-032) keeps every v1 case and adds a scanned twin of each paper case: same expected outputs, no
  text layer, deterministic scan damage at three levels. The v2 holdout has its own seed, stayed frozen until phase
  v2-7, and ran once on release candidate 2
  ([`docs/OCR_V2_RESULTS.md`](./docs/OCR_V2_RESULTS.md)).

## Results
`r2c report --compare` generates these blocks from the [`runs/release/`](./runs/release/) scorecards, and
`tools/release.py` fails if they drift.

<!-- r2c:begin headline -->
- **OCR v2 holdout, single run** (`holdout-rc2`, 27 cases): items routed to a person 51/113 (expected 35/113); gates 3 PASS / 3 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 1/1 (missed $0.00); exception precision 24/149, recall 24/28; paper-remit field accuracy 1613/1946; cited values valid 1267/1267; narratives kept 99/99; scanned-remit field accuracy 640/973, exception recall on scanned cases 3/7; uncited values 4, filled values 1.
- **OCR v2 dev, release candidate 2** (`v2-006`, 45 cases): items routed to a person 82/173 (expected 56/173); gates 4 PASS / 2 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 5/5 (missed $0.00); exception precision 45/273, recall 45/51; paper-remit field accuracy 2570/3004; cited values valid 1966/1966; narratives kept 195/195; scanned-remit field accuracy 1069/1502, exception recall on scanned cases 10/16; uncited values 4, filled values 0.
- **v1 Holdout, single run** (`holdout-rc1`, 18 cases): items routed to a person 27/76 (expected 26/76); gates 6 PASS / 0 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 2/2 (missed $0.00); exception precision 22/23, recall 22/22; paper-remit field accuracy 1104/1105; cited values valid 817/817; narratives kept 18/18.
- **v1 Dev, release run** (`release/dev`, 30 cases): items routed to a person 38/111 (expected 38/111); gates 6 PASS / 0 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 3/3 (missed $0.00); exception precision 35/35, recall 35/35; paper-remit field accuracy 1502/1502; cited values valid 1117/1117; narratives kept 30/30.
<!-- r2c:end headline -->

### What a reviewer sees
The top BLOCK item and the top REVIEW item with a narrative from the dev release run's `queue.csv`:

<!-- r2c:begin sample -->
- **Rank 1, BLOCK, EX09**, $222.64 at risk, 24 days old, payer Lakeshore Mutual Health Plan (fictional). Detail: duplicate remittance, not counted again. Next step: Confirm the duplicate and make sure the payment is posted only once.
- **Rank 6, REVIEW, EX06**, $645.84 at risk, 45 days old, payer Pinecrest Auto Casualty Mutual (fictional). Detail: no deposit inside the window. Next step: Look for the deposit in the bank records; if it has not arrived, follow up with the payer.
  > Remittance dev-030-r1 from Pinecrest Auto Casualty Mutual (fictional) shows a check payment of 645.84 dated 2026-10-06 (trace number 107756), but no bank deposit appeared inside the matching window. As of 2026-11-20 the item is 45 days old, with 645.84 at risk, and it was flagged under rule 6.3.3 as exception EX06 for review. Next step: look for the deposit in the bank records; if it has not arrived, follow up with the payer.
<!-- r2c:end sample -->

### Version over version
Dev and holdout rows come from separate runs on separate splits. I never average them. The OCR v2 rows are graded
on golden v2, which adds the scanned twins, so they do not compare cell for cell with the v1 rows. The first OCR row
also used the scans from before tuning.

<!-- r2c:begin versions -->
| Version | Split | Change (failure it targeted) | False AUTO_CLEARs | Material recall | Missed $ | Remit-claim P | Remit-claim R | Remit-deposit P | Remit-deposit R | Exception P | Exception R | Field accuracy | Model cost / doc (all docs, incl. narratives) | Latency / case |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 baseline (`001`) | dev | Haiku reads paper remits with code-verified cites; deterministic 835 path, recon and rules | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0012 | 8.1s |
| v1 + narratives (`002`) | dev | review narratives added (not a targeted fix); this run surfaced the modifier-cite false alarms | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/37 | 35/35 | 2625/2625 | $0.0044 | 7.7s |
| v2 (fix 1) (`003`) | dev | modifier cites verified on the printed value, whole tokens (D-026), targeting the false alarms ([regression](tests/test_regression_modifier_cites.py)) | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0044 | 7.7s |
| v2 release run (`release/dev`) | dev | release candidate pipeline (unchanged since c404c4b); harness and tooling changes only | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0044 | 7.6s |
| v2 on Sonnet (comparison, not adopted) (`release/compare-sonnet-dev`) | dev | extraction on claude-sonnet-5-5 instead of Haiku, narratives off; D-007's bigger-model question, dev only | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0183 | 8.0s |
| v2 holdout, single run (`holdout-rc1`) | holdout | none: the frozen holdout, run once on release candidate c404c4b | 0 ($0.00) | 2/2 | $0.00 | 54/54 | 54/54 | 19/19 | 19/19 | 22/23 | 22/22 | 1869/1870 | $0.0046 | 8.9s |
| OCR v2, first dev run (`v2-002`) | dev | golden v2 adds 15 scanned twins (no text layer, read by Tesseract); blank amounts no longer crash and numeric tokens are repaired (D-033); original scan damage, OCR cutoff 60 ([regression](tests/test_regression_missing_values.py)) | 0 ($0.00) | 3/5 | $1191.99 | 84/84 | 84/124 | 28/28 | 28/44 | 35/174 | 35/51 | 2778/4127 | $0.0119 | 17.0s |
| OCR v2, sweep and tuning (`v2-004`) | dev | blank-value sweep (D-034); scan damage and OCR cutoff tuned on dev only (D-034, docs/OCR_V2_TUNING.md); dataset changed, so not comparable to the row above ([regression](tests/test_blank_value_sweep.py)) | 0 ($0.00) | 5/5 | $0.00 | 114/114 | 114/124 | 39/39 | 39/44 | 45/301 | 45/51 | 3663/4127 | $0.0154 | 14.5s |
| OCR v2 release candidate 2, dev (`v2-006`) | dev | OCR-misread adjustment codes and decimal points repaired (D-035, D-036), targeting blank adjustments and uncited amounts ([regression](tests/test_regression_decimal_repair.py)) | 0 ($0.00) | 5/5 | $0.00 | 115/115 | 115/124 | 38/38 | 38/44 | 45/273 | 45/51 | 3693/4127 | $0.0153 | 14.2s |
| OCR v2 holdout, single run (`holdout-rc2`) | holdout | none: the v2 holdout (new seed, 9 scanned twins), run once on release candidate 2 | 0 ($0.00) | 1/1 | $0.00 | 72/75 | 72/81 | 26/26 | 26/31 | 24/149 | 24/28 | 2371/2704 | $0.0135 | 15.0s |
<!-- r2c:end versions -->

### By difficulty tag
<!-- r2c:begin tags -->
| Tag | v1 baseline (dev) | v1 + narratives (dev) | v2 (fix 1) (dev) | v2 release run (dev) | v2 on Sonnet (comparison, not adopted) (dev) | v2 holdout, single run (holdout) | OCR v2, first dev run (dev) | OCR v2, sweep and tuning (dev) | OCR v2 release candidate 2, dev (dev) | OCR v2 holdout, single run (holdout) |
|---|---|---|---|---|---|---|---|---|---|---|
| cash_not_received | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 67/67; exc. recall 2/2 | fields 164/238; exc. recall 4/6 | fields 230/238; exc. recall 6/6 | fields 230/238; exc. recall 6/6 | fields 60/60; exc. recall 2/2 |
| clean | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 180/180; exc. recall 0/0 | fields 318/436; exc. recall 0/0 | fields 424/436; exc. recall 0/0 | fields 425/436; exc. recall 0/0 | fields 251/254; exc. recall 0/0 |
| conflicting_totals | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 238/238; exc. recall 6/6 | fields 221/254; exc. recall 4/5 | fields 219/254; exc. recall 4/5 | fields 219/254; exc. recall 4/5 | fields 242/277; exc. recall 6/7 |
| duplicate_remit | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 134/134; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 134/134; exc. recall 1/1 |
| full_denial | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 187/187; exc. recall 9/9 | fields 282/423; exc. recall 12/17 | fields 404/423; exc. recall 14/17 | fields 403/423; exc. recall 14/17 | fields 261/268; exc. recall 9/11 |
| kx_threshold_denial | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 120/120; exc. recall 6/6 | fields 215/289; exc. recall 8/11 | fields 274/289; exc. recall 8/11 | fields 273/289; exc. recall 8/11 | fields 201/208; exc. recall 7/9 |
| lockbox_aggregate | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 111/111; exc. recall 0/0 | fields 258/402; exc. recall 4/8 | fields 348/402; exc. recall 8/8 | fields 347/402; exc. recall 8/8 | fields 122/208; exc. recall 0/0 |
| missing_field | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/134; exc. recall 2/4 | fields 103/134; exc. recall 3/4 | fields 103/134; exc. recall 3/4 | fields 92/134; exc. recall 3/4 |
| multi_claim_remit | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 1668/1669; exc. recall 16/16 | fields 2448/3718; exc. recall 27/40 | fields 3269/3718; exc. recall 37/40 | fields 3300/3718; exc. recall 37/40 | fields 2039/2362; exc. recall 17/19 |
| multi_page_table | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 427/427; exc. recall 0/0 | fields 404/808; exc. recall 0/0 | fields 610/808; exc. recall 0/0 | fields 640/808; exc. recall 0/0 | fields 618/674; exc. recall 0/0 |
| ocr_degraded | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 80/81; exc. recall 0/0 | fields 130/254; exc. recall 1/2 | fields 237/254; exc. recall 1/2 | fields 238/254; exc. recall 1/2 | fields 87/120; exc. recall 0/0 |
| partial_pay | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 53/53; exc. recall 0/0 | fields 292/423; exc. recall 3/4 | fields 402/423; exc. recall 3/4 | fields 403/423; exc. recall 3/4 | fields 67/67; exc. recall 0/0 |
| patient_resp | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 53/53; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 67/67; exc. recall 0/0 |
| recoupment_cross_remit | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 228/228; exc. recall 2/2 | fields 221/335; exc. recall 2/3 | fields 322/335; exc. recall 3/3 | fields 322/335; exc. recall 3/3 | fields 305/314; exc. recall 3/3 |
| reversal_correction | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | not in split | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | not in split |
| scan_heavy | not in split | not in split | not in split | not in split | not in split | not in split | fields 91/875; exc. recall 0/4 | fields 538/875; exc. recall 4/4 | fields 568/875; exc. recall 4/4 | fields 43/171; exc. recall 1/2 |
| scan_light | not in split | not in split | not in split | not in split | not in split | not in split | fields 82/553; exc. recall 0/9 | fields 438/553; exc. recall 8/9 | fields 438/553; exc. recall 8/9 | fields 521/682; exc. recall 2/4 |
| scan_medium | not in split | not in split | not in split | not in split | not in split | not in split | fields 94/379; exc. recall 0/7 | fields 282/379; exc. recall 2/7 | fields 282/379; exc. recall 2/7 | fields 112/328; exc. recall 0/1 |
| scanned | not in split | not in split | not in split | not in split | not in split | not in split | fields 153/1502; exc. recall 0/16 | fields 1038/1502; exc. recall 10/16 | fields 1069/1502; exc. recall 10/16 | fields 640/973; exc. recall 3/7 |
| split_deposit | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 131/194; exc. recall 0/0 | fields 126/194; exc. recall 0/0 | fields 126/194; exc. recall 0/0 | fields 132/194; exc. recall 0/0 |
| unapplied_cash | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 67/67; exc. recall 2/2 | fields 134/208; exc. recall 4/6 | fields 200/208; exc. recall 6/6 | fields 200/208; exc. recall 6/6 | fields 60/60; exc. recall 2/2 |
<!-- r2c:end tags -->

## What failed and what I changed
- **Modifier cites, fixed.** In one dev run the model quoted only `GP` on a row that prints `GP 59`. The values were
  right, and the cite check still raised two BLOCKs. Fix 1 has code find the printed value on the cited line and
  require every modifier as a whole token, which is stricter than the old substring check (D-026). Its regression
  test fails on the commit before the fix.
- **A modifier carried onto the wrong row, caught.** It showed up in one diagnostic call and in no scored run. The
  cite check blocked it. I left it alone.
- **The v1 holdout miss, fixed in v2.** On a degraded holdout PDF, a vertical "COPY" watermark put a letter inside a
  printed amount in the text layer: an allowed amount of 37.53 reached the model as `3Y7.53`. The model left it blank
  rather than guess, the missing-field rule raised EX12, and the claim went to REVIEW where the answer was AUTO_CLEAR.
  Nothing was filled and nothing was wrongly cleared. I first guessed the blank-column prompt rule (D-025); the saved
  raw response ruled that out. Release candidate 2 strips watermark letters out of numbers in code before the
  extractor and the cite check read them (D-033), with a regression test that fails before the fix. The v1 holdout
  result belongs to the v1 code and is kept as history.
- **Scanned paper crashed the core, twice, then a sweep.** The first OCR dev run stopped on most scanned cases: a
  blank amount reached arithmetic that assumed a number (D-033). The next run failed the schema on a blank claim
  number. The second failure with the same root cause stopped the phase under the build rules, and Peter approved one
  sweep instead of another patch: a test that blanks every field the extractor can return, one at a time, and requires
  valid output, an EX12 and no auto-clear (D-034). It found the crash plus four always-printed fields whose blanks
  could still auto-clear.
- **OCR misreads, repaired in code.** Tesseract reads the adjustment code `CO-45` as `co-45` or `CcO-45` with low
  confidence even on clean scans, and reads decimal points as commas, hyphens or colons. Each cost a blank or an
  uncited value and kept items from auto-clearing. Both are repaired before the cite check (D-035, D-036), each with a
  regression test. A low-confidence adjustment code stays masked: repairing those too would have read some CARCs
  wrong.
- **What the v2 holdout found that dev did not** ([`docs/OCR_V2_RESULTS.md`](./docs/OCR_V2_RESULTS.md)):
  - Payer claim numbers misread with letters for digits (`PCRO0SO0675`). The claim matched on its control number but
    under a wrong key, so the item went to BLOCK. My repair handles a single O for 0 in that position, not S for 5 or
    several misread letters in one number. I did not fix it after seeing the holdout.
  - One filled value, a G4 failure. On a line that prints only one of allowed and paid, the model put the paid
    amount under allowed. The text-layer copy of the same page was read correctly, and the item went to BLOCK.
  - One balancing violation not raised (G3), the same kind as dev's open G3 miss, and a few uncited values (G6), each
    a wrong or unverifiable value the cite check blocked.
- **Scanned items rarely auto-clear.** Most scanned errors are blanks, and a blank sends its item to a person. That is
  the safe direction, but on scans the review load is far above expected (see the headline).
- **Did a bigger model help? Not on dev.** Extraction on `claude-sonnet-5-5` matched Haiku on every dev measure at
  many times the cost (see the version table). Dev cannot separate the two, so the question stays open for inputs
  like the watermark case. Trying Sonnet on that holdout document would count as a holdout run and needs approval.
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
- OCR v2 repeats the Phase 6 exit for the scanned path (`check_all.py --phase v2-6`) before the v2 holdout: every v2
  regression test must fail on the commit before its fix, both golden versions must regenerate to their hashes, and
  the dev run must be complete on committed code.
- A run manifest records the code as it was when the run started; a tree changed mid-run marks the run dirty.

## Limits
- Synthetic data throughout. The 835s are simplified and generated, with no real X12 compliance or clearinghouse
  variation.
- Scanned remits are synthetic: generated PDFs rendered to images and damaged in code, with damage I tuned on dev
  (see above). No real payer scan, fax or phone photo was used. Cites point into the OCR text, not into word boxes on
  the image, so a reviewer cannot yet click from a value to the pixels it came from. A scan where OCR finds no text,
  or a machine without Tesseract, is refused.
- The v2 gates do not all pass. Scanned cases fail G3 and G6 on dev, and G3, G4 and G6 on the holdout, so release
  candidate 2 does not meet the release gate (spec section 12). Every failure sent its item to a person; none was a
  false AUTO_CLEAR.
- Narratives are checked for unsupported numbers and nothing else. Nobody scored whether each one names the right
  cause and next step, because the judge was cut.
- Not built: underpayment against contracted rates (EX11). Human review exists only on the `review-screen` branch,
  as a static page with no login, roles or connection to a billing system. Earlier scorecards said review was
  simulated and the CFO report unit-tested. Both statements were wrong when written, and the harness text is
  corrected. The queue and CFO report were built afterwards, from saved outputs.
- Physical therapy is the only worked example. Other outpatient services bring their own codes, payer rules and edge
  cases, and none of them are tested here.
- Not run: the LLM judge (D-029). The Sonnet extraction comparison ran on dev only (D-030).
- Reuse is untested. `evalkit/` holds no healthcare logic, but I have not built a second workflow on it.
- One holdout run on a small split. I measured run-to-run variance on dev only.
- Before the independent verifier ran, the build agent reproduced the holdout scorecard in a clean clone. Both are on
  record.

## What changes with a client
The pilot I would run is on the `review-screen` branch
([`PILOT_PLAN.md`](../../blob/review-screen/docs/PILOT_PLAN.md)): one clinic group, 60 days in shadow mode, nothing
posted, judged on a held-back set of the client's own labelled remits.

- The rules get signed off first. `golden/v1/CONVENTIONS.md` and the decisions log are the artifacts a controller
  signs, and any later change goes through the approval policy in spec section 11.
- The holdout comes from the client's own labelled remits. A model or prompt upgrade means a new release candidate
  and a new holdout run; model IDs and prompt hashes are already recorded in every run manifest.
- The review screen moves behind the client's login, with roles. Its resolution log (reviewer, reason code,
  timestamp on every REVIEW and BLOCK item) feeds rule tuning.
- Real scans and real X12 variation come in, with their own failure tests. The scan damage and the OCR cutoff get
  set on the client's own dev scans, never on their holdout.
- AUTO_CLEAR starts narrow and widens only while false AUTO_CLEARs stay at zero on the client's data.
- Sizing comes from their numbers: remits per month, minutes per manual tie-out, and the share that can AUTO_CLEAR at
  zero false clears on their holdout. This benchmark supplies only that last figure, and only for synthetic data.
- I would start discovery by sitting with two posters through a close and pulling a month of remits, deposits and the
  suspense account, to replace this build's premises with measured ones.

## What I took from it
- Checking citations in code cost little and caught real errors. It also raised false alarms, and those became the
  one targeted fix.
- A perfect dev score said more about the dev set than about the extractor. The one holdout miss came from a layout
  dev never exercised.
- My first diagnosis of the holdout miss was wrong. The saved raw model response settled it in minutes, which is why
  every run keeps one.
- The gates and approval records slowed me down more than once: pushes, deletions and holdout access all stopped
  until a decision was written down. They also kept a second holdout run from happening by accident.
- The "same failure twice stops the phase" rule paid for itself on OCR. The second blank-value crash forced a sweep
  of every blank path instead of a third patch, and the sweep found problems no run had hit yet.
- Synthetic scans let me choose how hard the test is. I kept that choice on dev, wrote it down, and report it next to
  the results.

## Reproduce
```
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
python tools/check_all.py --spec-hash
pytest -q
r2c eval --split dev --golden golden/v2 --run-id my-regrade --predictions runs/release/v2/dev/outputs
python tools/release.py
```
None of these needs an API key. `tools/release.py` checks release candidate 2 and reports it blocked on its
evaluation gates; to see the v1 release pass, check out tag `v1.0` and run it there. Scanned remits need Tesseract
installed. A fresh pipeline run (`r2c eval --split dev --run-id <id>`) needs `ANTHROPIC_API_KEY` and costs cents. The private deny-list check in the privacy scan reads its hashes from the file
named in `R2C_PRIVATE_DENYLIST`, which is kept out of the repo. Without it, `tools/release.py` reports that one
check as SKIPPED and blocks; every other check reproduces. Spec:
[`BUILD_SPEC.md`](./BUILD_SPEC.md). Decisions: [`DECISIONS.md`](./DECISIONS.md). Case study:
[`CASE_STUDY.md`](./CASE_STUDY.md). Build log, one section per phase:
[`docs/BUILD_LOG.md`](./docs/BUILD_LOG.md).
