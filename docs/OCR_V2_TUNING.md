# OCR v2 tuning (D-034, dev only)

Peter approved, on 2026-11-26, one tuning pass on the two OCR settings: the synthetic scan damage and the OCR
confidence cutoff. Both were tuned on the dev split only. The v2 holdout stayed unopened; the generator rebuilt it
with the new damage setting and printed counts only. Expected outputs did not change: a scanned twin prints the same
values as its source.

## 1. Scan damage

**Measure:** the share of printed numeric values (amounts, IDs, dates, codes) that Tesseract reads exactly. It is
measured against the source PDF's text layer, with no model calls. Dev scanned twins only.

**Finding:** at the first settings, speckle noise decided the result.

| Damage at cutoff 0 | Light | Medium | Heavy |
|---|---|---|---|
| Original settings | 90% | 74% | 56% |
| Original, speckle removed | 92% | 97% | 57% |
| Undamaged scan (format only: JPEG or threshold) | 92% | 93% | 89% |
| **Tuned (speckle 0.0001 / 0.0005 / 0.001 of pixels)** | **92%** | **90%** | **76%** |

**Rule used:**
- Light reads about as well as an undamaged scan.
- Each level down reads measurably worse.
- Heavy stays heavy: a fax-style threshold, with a quarter of numeric values unread at any cutoff.

Only the speckle density changed. Watermark, stray marks, skew, blur, JPEG and threshold are as they were.

**OCR ceiling:** even an undamaged scan reads only about 92% of numeric values. Most of the gap is one token. Tesseract
reads the adjustment code `CO-45` as `co-45`, `CcO-45` and similar, and with low confidence, so it is masked. The
extractor then leaves the adjustment blank, the line no longer balances, and the item goes to review. That is outside
these two settings and is listed as a candidate change, not made.

## 2. OCR confidence cutoff

A word read below the cutoff is printed as `?` and the extractor leaves it blank. Full dev runs, narratives off,
tuned scans:

| Cutoff | Scanned fields correct | Blank | Wrong value | False auto-clears | Scanned items auto-cleared (of 44) | Uncited |
|---|---|---|---|---|---|---|
| 70 | 542/1502 (36%) | 946 | 14 | 0 | 6 | 5 |
| 60 (was) | 783/1502 (52%) | 675 | 44 | 0 | 8 | 9 |
| 50 | 857/1502 (57%) | 604 | 41 | 0 | 9 | 6 |
| **40 (chosen)** | **1066/1502 (71%)** | **388** | **48** | **0** | **9** | **11** |

Text-layer PDFs and 835s did not change at any cutoff. The cutoff only applies to scans.

**Rule used:** the most scanned fields read correctly, with zero false auto-clears and no rise in wrong values.

**Wrong values:**
- They are the dangerous kind. A confident misread cites cleanly against the OCR text.
- Going from 60 to 40 they hold at 41 to 48 across the runs; run-to-run noise on text-layer cases is about one field.
- At 70 they drop to 14, but blanks double.
- Every wrong value in these runs was stopped downstream by a balancing check, the ledger match or the cash match. None
  reached an auto-clear.

**Why not lower:**
- 30 was not run.
- At the OCR level, misreads rise faster below 40 (the light-level counts go from 11 to 17 to 22 at cutoffs 40, 30 and
  0).

## 3. Not changed, and still open

- **`CO-45` read with low confidence:** the single largest source of blank adjustments, of spurious EX05s from
  unbalanced lines, and so of scanned items not auto-clearing.
- **Two unreadable payer claim numbers on one remit share a key** (`<remit>|None`). Both stay at REVIEW or BLOCK, so
  nothing auto-clears, but the grader cannot pair them with expected items.
- **dev-026-scan R2** is still missed (G3), and a handful of values are uncited (G6).
