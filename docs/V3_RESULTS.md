# v3 results: release candidate 3, blocked by G6 by design, no holdout

The v3 round followed [`V3_PLAN.md`](./V3_PLAN.md) (D-037) and Peter's two decisions of 2026-11-28 (D-038).

Every number below comes from tracked scorecards:
- dev run `v3-002`: `runs/release/v3/dev/`;
- baseline `v3-000` and first fix run `v3-001`: `runs/release/history/`.

The cases are the same 72 golden v3 dev cases throughout: v2 dev plus the spent v2 holdout. Scanned, text-layer and
835 results are reported apart. The scan damage and the OCR cutoff did not change in v3.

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

## What did not improve
- **Scanned items rarely auto-clear:** 19 of 75 on dev.
- **The review load on scans is high**, because most scanned errors are still blanks or blocked values. That is the
  safe direction, but it is the gap a client would care about.
- **Scanned-date misreads** remain the weakest field class.

## Cost
- The v3 runs cost:
  - baseline without narratives, about $0.17;
  - v3-001, $1.19;
  - v3-002, $1.13.
- Total build spend is in the README's build line.
