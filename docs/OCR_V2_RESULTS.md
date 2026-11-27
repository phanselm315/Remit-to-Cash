# OCR v2: release candidate 2 results

Release candidate 2 adds scanned paper remits (D-032). Golden set v2 keeps every v1 case and adds a scanned twin of
each paper case: the same document rendered to an image, damaged in code, with no text layer. Tesseract reads the
twin and the v1 extractor reads the OCR text. The expected outputs are the source case's.

Numbers below come from the tracked scorecards in `runs/release/v2/` and `runs/release/history/`. Dev and holdout
are separate runs on separate splits. Scanned, text-layer paper and 835 results are reported apart.

## Disclosure: the scans were tuned on dev
The scan damage is synthetic, so its severity is a choice. After the first dev runs:
- I lowered the speckle noise. At the original settings it alone decided the result.
- I moved the OCR confidence cutoff from 60 to 40.

Both changes were made on dev only (D-034, Peter's approval of 2026-11-26). The v2 holdout was regenerated with the
same generator settings. Nobody opened it until phase v2-7, and it ran once. The before and after numbers, and the
rule used to pick each setting, are in [`OCR_V2_TUNING.md`](./OCR_V2_TUNING.md). The two adjustments to the OCR repair
(D-035, D-036) also came from dev runs.

## How it got here
| Run | Data | What changed | Scanned field accuracy | False AUTO_CLEARs | Result |
|---|---|---|---|---|---|
| v2-001 | original scans | none (baseline) | n/a | n/a | 14 of 15 scanned cases crashed on blank amounts |
| v2-002 | original scans | blank amounts handled, numeric tokens repaired (D-033) | 153/1502 | 0 | 10 scanned cases failed the schema on a blank claim number. That was the second failure with the same root cause, so the phase stopped |
| v2-003 | original scans | blank-value sweep (D-034) | 456/1502 | 0 | schema gate passes |
| tuning runs | tuned scans | cutoff 70, 60, 50, 40, narratives off | 542 to 1066 /1502 | 0 at every cutoff | cutoff 40 chosen |
| v2-004 | tuned scans | cutoff 40 | 1038/1502 | 0 | 12 uncited values, explained below |
| v2-006 | tuned scans | adjustment-code and decimal repairs (D-035, D-036) | 1069/1502 | 0 | release candidate 2 dev run |

v2-005 was stopped before it finished: the decimal repair was approved while it was running.

## Release candidate 2, by input path
| | 835 | Text-layer PDF | Scanned PDF |
|---|---|---|---|
| **Dev (`v2-006`, 45 cases)** | | | |
| False AUTO_CLEARs | 0 | 0 | 0 |
| Items correctly auto-cleared | 29/29 | 44/44 | 10/44 |
| Item dispositions agree | 49/49 | 59/62 | 18/62 |
| Expected exceptions found | 19/19 | 16/16 | 10/16 |
| Exceptions raised | 19 | 19 | 235 |
| **Holdout (`holdout-rc2`, 27 cases)** | | | |
| False AUTO_CLEARs | 0 | 0 | 0 |
| Items correctly auto-cleared | 16/16 | 31/31 | 6/31 |
| Item dispositions agree | 33/33 | 40/40 | 10/40 |
| Expected exceptions found | 14/14 | 7/7 | 3/7 |
| Exceptions raised | 14 | 7 | 128 |

Field accuracy on scanned remits: dev 1069/1502, holdout 640/973. On scans, most field errors are blanks (dev 383 of
433, holdout 315 of 333). A blank sends its item to a person.

**Gates:**
- Dev: 4 PASS, 2 FAIL (G3, G6).
- Holdout: 3 PASS, 3 FAIL (G3, G4, G6).
- G2 (no false AUTO_CLEAR) passes in both.

Release candidate 2 does not meet the release gate (spec section 12: any FAIL blocks).

## What failed, and why
- **Text-layer dev, one model slip.** On dev-029 the model returned EFT while quoting `Payment method: CHECK`. The
  cite check rejected it and the item went to BLOCK. Earlier runs read the same page correctly, so this is run-to-run
  variance, not an OCR effect: the text layer does not pass through any OCR repair.
- **G6, uncited values (dev 4, holdout 4).** Each is a value whose cite the code rejected. The item was blocked.
  - In v2-004, before the decimal repair, there were 12. Ten were correct values with misprinted quotes: decimal
    points read as `,` `-` or `:` (8), `CKECK` for CHECK (1), and a garbled `P�itient` (1). Two were wrong dates
    where OCR misread a digit and the model then read the date day-first. The decimal repair cleared the 8.
  - What remains is the dates, `CKECK`, the dev-029 slip, and on the holdout a misread year (`2926`) and a value from
    a misread claim number.
- **G3, a balancing violation not credited.** Two cases fail G3 for two different reasons.
  - dev-026-scan: the R2 violation was raised. But OCR could not read that claim's payer claim number, so the EX05 is
    keyed `dev-026-r1|None|R2`, and the grader cannot pair it with the expected `dev-026-r1|PCR00101072|R2`.
  - hold-015-scan: OCR lost two of the claim's line paid amounts. A balancing check skips when an input is blank
    (D-033), so R2 had nothing to compare, and each blank raised EX12 instead.
  - In both cases the claim went to a person.
- **G4, one filled value (holdout hold-014-scan).** That page prints only one of allowed and paid on one line. The
  model put the paid amount under allowed and left paid blank. The text-layer copy of the same page was read
  correctly, so this is the model placing a column on an ambiguous line. The claim went to BLOCK.
- **Holdout only: misread claim numbers.**
  - OCR read `PCR00500675` as `PCRO0SO0675` (letters for digits).
  - The claim still matched its ledger claim on the control number, but under a wrong key, so link and item scores
    count it as a miss, and the item went to BLOCK.
  - The token repair covers one O for 0 in that position. It does not cover S for 5, or several letters in one
    number.
  - Dev did not show this pattern. I did not change anything after seeing it on the holdout.
- **Two unreadable claim numbers on one remit share a key** (`<remit>|None`). Neither auto-clears, but the grader
  cannot pair them with expected items.

## Independent verification
A fresh subagent got:
- the spec;
- a clean clone at `09ee8fc`, with no `.env` and no API key;
- the saved `holdout-rc2` files;
- the documented regrade command.

It built the clone's own venv, ran the predictions-only regrade, and compared the scorecards leaf by leaf.

**Verdict: reproduced.**
- Every correctness leaf matches: n_cases, dataset hash, gates, gate summary, false AUTO_CLEARs, material, matching,
  exceptions, dispositions, fields.
- `failures.jsonl` is byte-identical.
- The 11 differing leaves are regrade bookkeeping: run id, mode, pipeline label, regrade commit, narrative status
  and cost, latency.
- The recorded run's commit `1754645` is an ancestor of the clone's HEAD, with no change under `src/r2c` between
  them.

The first attempt was stopped by the project's guard hook, which treats any command that names `golden/` and
contains a redirect as a write. The verifier stopped and reported it. It reran the same regrade as a single command
with no redirect, which the guard allows. The guard was not changed.

## Cost
- Holdout run: extraction $0.0651 over 32 documents, narratives $0.3676.
- Dev run v2-006: $0.1049 and $0.7212.
- The whole build, all versions, is in the README's build line.
