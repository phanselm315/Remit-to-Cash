# v3 results: release candidate 3, blocked by G6 by design, no holdout

The v3 round followed [`V3_PLAN.md`](./V3_PLAN.md) (D-037) and Peter's two decisions of 2026-11-28 (D-038).

Every number below comes from tracked scorecards:
- dev run `v3-002`: `runs/release/v3/dev/`;
- baseline `v3-000` and first fix run `v3-001`: `runs/release/history/`.

The cases are the same 72 golden v3 dev cases throughout: v2 dev plus the spent v2 holdout. Scanned, text-layer and
835 results are reported apart. The scan damage and the OCR cutoff did not change in v3.

## What a G6 fail means, in plain words
Every number the system reads off a scanned remittance has to come with a pointer to the exact spot on the page
where it was printed. Code then checks that the number really is printed there. When the check fails, the system
does not trust the number: it keeps it on screen, marks it unverified, and holds that payment for a person to look
at. It is never posted automatically. G6 is the count of numbers held this way.

So a G6 fail is not a wrong number getting through. It is the system saying "I could not prove this one; a person
should check it." In the latest v3 count, 8 numbers were held. Half were real misreads by the scanner, such as a year
read as `2926`, that a person would have had to fix anyway. The other half were right, but the scan was too damaged
for the system to prove it, so those cost a reviewer a few seconds each. In every v3 run, no payment was cleared that
should have gone to a person.

The release gate requires G6 to be zero. The only way to reach zero on these scans today would be to delete the
numbers the system cannot prove, so the reviewer sees a blank instead of what was read. Peter declined that (D-038),
so v3 stays blocked by its own gate.

## Outcome
- **G1 to G5 pass on dev; G6 fails.** There are no false AUTO_CLEARs in any v3 run.
- **G6 fails by design.** Peter declined to make G6 pass by blanking values whose cite fails (option B). A value the
  cite check rejects stays in the output, uncited, and its item is BLOCKed, so a reviewer sees what the model read and
  why it was stopped. G6 counts every such value. Because release requires every gate to pass, release candidate 3 is
  blocked.
- **No v3 holdout run.** The plan ran the holdout only after every gate passed on dev. Peter chose not to run it, so
  the v3 holdout (`golden/v3/holdout`, new seed) stays unopened. All v3 numbers are dev numbers. Part of the dev set is
  the former v2 holdout, whose failures were known when the fixes were written, so these numbers are not a holdout
  result.

## What changed, run by run (scanned remits, 24 cases)
| Run | Change | Scanned fields correct | Scanned items correctly auto-cleared | Gates failing |
|---|---|---|---|---|
| v3-000 | rc2 code on golden v3 (baseline) | 1713/2475 | 16/75 | G3, G6 |
| v3-001 | four fixes (D-037) | 1798/2475 | 16/75 | G3, G6 |
| v3-002 | identifiers read below the cutoff recovered (D-038) | 2104/2475 | 19/75 | G6 |

The large step in v3-002 comes from claim numbers. With its payer claim number read, a claim pairs with its expected
record, so all of its fields are scored instead of counting as missing.

On the dev scans, identifiers read exactly:
- 205 of 230 before v3;
- 208 after fix 1;
- 221 after option A.

None was read wrong.

Text-layer PDFs and 835s:
- 835s were unchanged and exact.
- Text-layer paper agreed on 101 of 102 item dispositions in v3-002. The one miss is a model slip, 2025 for 2026 in a
  service date. The cite check caught it and the item went to BLOCK.

## The fixes
Each fix has a regression test that fails on the commit before it.

| Fix | What it does | Guard |
|---|---|---|
| ID repair (D-037 fix 1) | `PCRO0SO0675` becomes `PCR00500675` in OCR text, inside known identifier shapes only | Peter's rule: a claim carrying a repaired identifier must match exactly one ledger claim, by a unique rule, and agree with it, or it is BLOCKed (`EX12-repair`) |
| Column gaps (fix 2) | prints `--` where a scanned table row leaves an amount column empty, using the word positions under the BILLED / ALLOWED / PAID header | only a dated row with exactly one of the three columns empty; any word in the column, readable or not, counts as printed. On dev it marked the 2 rows whose source is short and no others |
| Second read (fix 3) | a masked amount-shaped word is cropped, enlarged and read again, digits only | kept only at or above the same cutoff; every second read is logged with the raw responses. On dev: 21 of 70 recovered, each checked against the source word at the same position, none wrong |
| Positional key (fix 4) | a claim whose number cannot be read is keyed `<remit>\|?n` | keeps two such claims as two items |
| Masked identifiers (D-038, option A) | an identifier read below the cutoff is recovered when its only problem is look-alike letters | a word that already has the full shape stays masked, since then its digits are uncertain (`CLM-200077` for `CLM-100077` on dev). A recovered identifier counts as repaired, so Peter's rule applies |

A digits-only second read was tried first for identifiers. It returned the right characters with zero confidence, so
it could not clear the cutoff, and the shape-based recovery replaced it.

## G6 in v3-002: 14 uncited values, all blocked
- **8 correct values whose quote the cite check rejected:**
  - `CKECK` for CHECK (2);
  - a status;
  - three patient accounts quoted from a misread line;
  - two amounts.
- **6 wrong values the cite check stopped:**
  - three dates where OCR misread a digit and the model then read the date day-first or with the wrong year (for
    example `2926`);
  - two amounts with an OCR-misread digit (`97.99` for 97.00, `42.56` for 42.00);
  - the text-layer model slip (2025 for 2026).

In every case the value was rejected by code, and its item went to BLOCK. None reached an auto-clear.

## After v3-002: the cite fix, 14 to 8 (December 2026, D-039)
Five of the eight correct values above were rejected only because OCR damaged the label next to the value
(`??????? account: PATIENT-0046`), and the model's quote cleaned the label up, so the quote no longer matched the line.
The value itself was printed intact on the line the model cited.

- **Fix (kept):** when the quote does not match, code looks for the value's own printed form on the cited line. It is
  accepted only when the quote itself holds that printed form and the form occurs exactly once on the line, so a cite
  cannot move to another column (the existing gap-marker test still holds). A value not printed on the line still
  fails. Test: `tests/test_regression_quote_label_drift.py`.
- **Fix (tried and reverted):** joining an amount OCR split around its point (`48 .00`). In dev run v3-003 it
  rescued one right value and also made a misread (`42. 56` for 42.00) pass its cite, so the cite check stopped
  flagging that misread. Peter reverted it on 2026-12-19.
- **Re-reading from the saved OCR second reads** was planned and dropped: second reads exist only for words read
  below the cutoff, and none of the misread values was one.

Measured:
- Offline replay of v3-002's saved model responses with the kept fix (no model calls): 14 uncited to 9.
- Dev run v3-003 with both fixes ($1.12): G1 to G5 pass, 6 uncited, false AUTO_CLEARs 0. The run is local only
  (`runs/` is gitignored) and is not a release scorecard.
- Offline replay of v3-003 with the split-amount join reverted (the two documents whose text the join changed reuse
  their v3-002 responses; no model calls): **8 uncited**, G1 to G5 pass, false AUTO_CLEARs 0. This is the current
  code's count.

The 8 held values in that last count:
- **4 wrong, correctly held:** two payment dates and one service date misread by OCR (`2926-07-16`, `2026-03-22`,
  `2026-08-16`), and one amount (`42.56` for 42.00).
- **4 right, held because the scan could not prove them:** CHK printed as `CKECK`, a CPT code, a unit count, and
  `48.00` printed as `48 .00`.

The model's reads vary slightly between runs, so the right-but-held values are not the same set each run (the CPT
code and the unit count were new in v3-003). The release scorecard for v3 is still v3-002.

## What did not improve
- **Scanned items rarely auto-clear:** 19 of 75 on dev.
- **The review load on scans is high**, because most scanned errors are still blanks or blocked values. That is the
  safe direction, but it is the gap a client would care about.
- **Scanned-date misreads** remain the weakest field class.

## Cost
- The v3 runs cost:
  - baseline without narratives, about $0.17;
  - v3-001, $1.19;
  - v3-002, $1.13;
  - v3-003, $1.12.
- Total build spend is in the README's build line.
