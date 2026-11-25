# Failure taxonomy (Phase 4)

Sources: dev runs 001 and 002 (`runs/<id>/failures.jsonl`) plus three diagnostic extraction calls on dev-029 made on
2026-11-25 to see the model's raw cites (raw responses were not stored by runs 001 and 002). Dev split only.

| Run | Failure rows | Kinds |
|---|---|---|
| 001 | 0 | none |
| 002 | 4 | 2 `exception_spurious` (EX12-cite on `line.modifiers`, dev-029), 2 `item_disposition_mismatch` (their claim payments went to BLOCK instead of REVIEW) |

## F1. Multi-token modifier cited with a partial quote (fixed: Phase 4 fix 1)
- Seen: run 002, dev-029, rows printing `97140 GP 59`. The extracted value `GP 59` was correct (field accuracy 100%),
  but the cite did not contain `59`, so the code check raised EX12-cite (BLOCK). Two claim payments that golden routes
  to REVIEW went to BLOCK. Not a false AUTO_CLEAR: the error is conservative, but it adds review burden and is wrong.
- Root cause: the quote is model-chosen; for a list value spread over several tokens the model sometimes quotes only
  the first token. The span check is right to refuse it. Diagnostic calls also showed quotes of the full `GP 59`.
- Related weakness found while diagnosing: modifiers were checked by substring, so a span `GP 59` would have
  "contained" a wrong modifier `5`.
- Fix: for modifiers, code locates the value's printed form (codes separated by single spaces, whole tokens) on the
  cited line and uses that as the span; every modifier must be a whole token in it. The quote is a hint only.
  Regression: `tests/test_regression_modifier_cites.py` (fails at the pre-fix commit, passes after).

## F2. Modifier value carried onto a row that does not print it (caught; not fixed)
- Seen: diagnostic call 1 of 3 on dev-029 returned `GP 59` for a 97140 row that prints only `GP`, quoting `GP`. The
  cite check failed and would raise EX12-cite (BLOCK) on that claim, and the value would score as a field error.
- This is a real extraction error, caught by the control. It did not occur in runs 001 or 002. Candidate for the
  second Phase 4 change (prompt: modifiers are read per row, never copied from another row) only if it recurs in the
  variance runs.

## F3. Watermark letter inside a printed amount (holdout only; caught conservatively; not fixed)
- Seen: the single holdout run, case hold-013 (`ocr_degraded`). A vertical "COPY" watermark put a letter inside an
  allowed amount in the PDF text layer (`3Y7.53` for 37.53). The model left the value blank, EX12 fired, and the claim
  went to REVIEW where the answer was AUTO_CLEAR. Nothing was filled and nothing was wrongly cleared.
- Root cause confirmed from the saved raw response after the run; the first write-up guessed the dev-tuned prompt rule
  (D-025) and was wrong. Details: `docs/PHASE7_HOLDOUT.md`.
- Why dev missed it: dev's watermark letters only landed on otherwise empty lines.
- A fix (cleaning watermark characters out of numbers before the cite check) needs a new release candidate and a
  second holdout run, which needs approval.

## Not seen
No field errors, missed exceptions, wrong dollars, matching errors, filled values, or invalid citations on other
fields in either run. With 1502/1502 paper fields correct twice, dev is not discriminating; the holdout (Phase 7) is
the real test, and the dev-tuned prompt rule (D-025) should be kept in mind when reading it.

## After fix 1: runs 003 and 004 (same commit 2e5cff9, dev)

| Run | Gates P/F/S | False AUTO_CLEAR | Material recall | Exception precision | Exception recall | Dispositions agree | Paper fields | Cites valid | Narratives kept | Cost |
|---|---|---|---|---|---|---|---|---|---|---|
| 001 | 6/0/0 | 0 | 3/3 | 35/35 | 35/35 | 111/111 | 1502/1502 | 1117/1117 | not run | $0.0434 |
| 002 | 6/0/0 | 0 | 3/3 | 35/37 | 35/35 | 109/111 | 1502/1502 | 1117/1117 | 30/30 | $0.1525 |
| 003 | 6/0/0 | 0 | 3/3 | 35/35 | 35/35 | 111/111 | 1502/1502 | 1117/1117 | 30/30 | $0.1525 |
| 004 | 6/0/0 | 0 | 3/3 | 35/35 | 35/35 | 111/111 | 1502/1502 | 1117/1117 | 30/30 | $0.1519 |

Run-to-run variance (003 vs 004, same code): every scored metric identical; extraction output identical on 15/15
paper cases; cite spans identical on 14/15 (one case cited a different, equally valid occurrence); narrative text
identical on 0/30 (all 30 passed the number check both times). F2 did not recur. With two clean runs the second Phase 4
change is not used: there is no remaining dev failure to target.
