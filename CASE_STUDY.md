# Case study: a cash-application workflow where the model only does what code can check

I wrote this against the work of a forward-deployed product role in financial services: take a finance workflow, decide
where an agent acts and where a person decides, define how success is measured, and ship something a finance team can
trust. Each section answers one product question from this project's actual artifacts.

## 1. How I found the problem
I started from the question a rollup's CFO and sponsor ask every month: is the cash we were told we were paid actually
in the bank, and where it isn't, why, and who owns the fix? A PE-backed physical therapy rollup makes that question sharp,
because every acquired clinic brings its own billing system, payers, cash processes, and bank accounts. I narrowed it to one recurring
decision, the daily cash-application call, because a narrow decision has a defensible right answer. That let me build
the ground truth before any model ran. The scenario is synthetic, and the spec says so ([`BUILD_SPEC.md`](./BUILD_SPEC.md)
section 2). I chose healthcare on purpose: my background is private capital, PE-backed PT rollups live with this mess,
and it let me show the method outside my home domain. With a client, discovery comes first: sit with two posters
through a close, and pull a month of remits, deposits and the suspense account to measure what this build assumes.

## 2. Users and decision-makers
- The rollup CFO is the buyer. The CFO needs cash tied out to remits by month, and exceptions ranked by dollars.
- The sponsor's operating partner reads the same output to see whether acquired clinics are converging on one cash
  process.
- The revenue cycle manager owns the daily queue and needs the evidence and next action for each item.
- Cash posters use it every day. Their requirement is simple: no silent auto-post.
- The controller owns the control, and needs remittance and bank reconciliation kept apart, no plugs and an audit
  trail.

## 3. The workflow before
The spec states this as a design premise. I did not measure it. Posters match 835s and paper EOBs to bank lines by
hand. Recoupments get netted silently. Unapplied cash sits in suspense. Denials are worked from payer portals with no
dollar ranking. Each habit points at a failure the system has to catch: a recoupment treated as an underpayment, a
deposit assumed because an 835 says it was paid, a threshold denial rebilled without review.

## 4. What the system automates and what it leaves to people
- 835s go through a deterministic parser. The model reads paper remittance PDFs only, because that is where reading is
  the hard part (D-019).
- Every extracted value cites where it is printed, and code checks that the cited span contains it. A value the
  document lacks stays empty. A value code cannot verify blocks the item.
- Matching, balancing (R1 to R4 at $0.00 tolerance), exceptions and dispositions are rules. The exception taxonomy,
  EX01 to EX12, is the human-review boundary: AUTO_CLEAR only when the match is exact, every invariant holds, the
  deposit is matched and nothing is flagged. A rule miss defaults to REVIEW.
- Remittance and cash reconciliation stay separate. An 835 payment never counts as proof of a deposit (D-004).
- The system never posts, writes off, adds a modifier, rebills or contacts a payer. AUTO_CLEAR means proposed for
  posting, and a person posts.
- Narratives explain REVIEW items, using only numbers in the exception's facts. The queue never depends on them.

## 5. How I measured success
I set no accuracy targets (D-006). I defined what correct means first: a 48-case golden set with expected outputs
derived by separate code that cannot import the pipeline, and six gates. The gates cover valid output, no false
AUTO_CLEAR, every balancing violation surfaced, no filled values, every deposit link real, and every model value
cited. The scorecard reports false AUTO_CLEARs and missed material exceptions first, then matching, exceptions, field
accuracy, cost and what was not tested. The README's results come straight from those scorecards.

## 6. How I tested and governed it
- Model risk: one model call for extraction and one for narratives, each with a code check behind it. Model choice is
  config, recorded in every run manifest (D-007).
- Holdout: frozen until Phase 7, run once on the release candidate. A second run needs a recorded approval.
- Independent verification: a separate agent got only the spec, a clean clone and the saved outputs, and reproduced
  the holdout scorecard without model calls.
- Audit trail: every phase exit is a recorded command and exit code, every decision is in `DECISIONS.md`, every
  approval is in `BUILD_STATE.json`, and raw model responses are kept per run.
- Spend: every call is priced into a ledger, and a call that could cross the $20 cap is refused before it is sent.
- Data governance: all data is synthetic, and a privacy scan checks for secrets, PHI-like patterns, real-looking NPIs,
  deny-listed names and local paths before release. The private deny-list lives outside the repo; without it that
  check reports SKIPPED and the release blocks.
- Failure modes: tests show that missing input, a malformed PDF, an API failure, a spend-cap refusal and a check that
  could not run each behave as specified. None of them ends in a pass.

## 7. How it would be adopted and maintained
This build stops at a measured benchmark, so adoption is a plan. A team would start with REVIEW-heavy operation and
widen AUTO_CLEAR only as false AUTO_CLEARs stay at zero on their own data. A reviewer gets a ranked `queue.csv` (each
exception with dollars at risk, age, rule detail, next step and its narrative), and the CFO gets `cfo_report.md` with
the remit-to-cash tie-out by month. Both are generated from saved outputs. The resolution log (reviewer, reason code,
timestamp) is not built; it is the next piece a client team would need. Sizing comes from the client's own numbers:
remits per month, minutes per manual tie-out, and the share that can AUTO_CLEAR at zero false clears on their holdout.
The harness is the maintenance loop: each change ships with a regression test that fails
before the fix, the scorecard is regenerated, and the release gate blocks on any FAIL or SKIPPED check. The reusable
part is `evalkit/`, which knows nothing about healthcare. A second workflow, such as a bank reconciliation or a close
checklist, would replace the schema, rules, prompts and golden set and keep the harness, the gates and the release
process. I have not built that second workflow, so the reuse is untested.

## What the numbers do not show
Real remittances, scanned paper and real payer variation are untested. So is narrative quality beyond "contains no
unsupported number", because I cut the LLM judge. Dev turned out too easy to separate one version from another. That
makes the holdout's one conservative miss the most useful result in the project. A watermark letter landed inside a
printed amount, the model left it blank, and the item went to a person. My first diagnosis was wrong; the saved raw
response corrected it. The fix I would ship as release candidate 2 strips known watermark characters from numbers in
code, keeps the cite check strict, adds a dev regression case, and takes one more holdout run with approval. A larger
extraction model matched the baseline on dev at many times the cost, so dev cannot say whether it would have helped
here. The README reports all of it.
