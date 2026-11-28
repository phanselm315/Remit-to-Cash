# v3 plan: clear the OCR release gate (release candidate 3)

Status: **done, stopped before the holdout.** Approved by Peter on 2026-11-28 (D-037). He added one rule: a repaired
identifier must match exactly one ledger claim, or the item is blocked. Option A was added and option B declined
(D-038), and no v3 holdout was run. Results are in [`V3_RESULTS.md`](./V3_RESULTS.md). Two deviations from the text
below:
- The moved v2 holdout cases kept their ids (`hold-NNN`) so their documents stay byte-identical. The new holdout uses
  its own id range (`h3-NNN`) instead.
- The identifier repair covers `PCR`, `CLM-` and `PATIENT-` only, because NPI and trace numbers showed no misreads on
  dev.

Written 2026-11-27, after the single v2 holdout run (`holdout-rc2`) and its independent reproduction.

## Goal
Release candidate 3 passes the release gate (spec section 12) on scanned paper: all six evaluation gates PASS on dev
and on a fresh holdout run once, with no false AUTO_CLEARs. If it does not, stop and document it the same way v2 was
documented. There is no second holdout run and no tuning after the holdout.

## Rules fixed in advance (pre-registered)
- **Damage and cutoff stay frozen.** Scan damage settings and the OCR cutoff (40) do not change in v3. Tuning them
  again would move the target.
- **The v2 holdout is spent.** Its 9 scanned cases and their 9 text-layer sources move into dev, where everyone can see
  them. The new holdout gets a new seed and is generated with the same settings. It stays unopened until phase v3-7
  and runs once.
- **Every fix ships with a regression test** that fails on the commit before the fix. `check_all --phase v3-6` checks
  this.
- **Stop rule:** the same failure twice with the same root cause stops the phase (CLAUDE.md). A fix that needs a
  schema, rule, tolerance or expected-output change stops for approval.
- **Report as before:** scanned results apart from text-layer paper and 835s; the README blocks are generated from
  scorecards; the tuning disclosure stays.

## Step 1: the rc2 failures become dev cases (golden v3)
- golden v3 dev contains:
  - all 45 v2 dev cases;
  - the 18 v2 holdout cases (9 text-layer, 9 scanned), renamed `dev-v2h-NNN`;
  - their expected outputs, unchanged.
- Each rc2 failure class is tagged so the scorecard reports it on its own:
  - `id_misread`: hold-011, hold-013, hold-014 scans;
  - `column_gap`: hold-014;
  - `lost_amount`: hold-015;
  - `scan_date_misread`: hold-012.
- The holdout gets a fresh seed (`HOLDOUT_SEED_V3`), the same case mix as v2, and scanned twins at the frozen damage
  settings.
- The generator prints counts only. `--verify` must pass, and the hooks must block the v3 holdout until phase v3-7.
- **Baseline:** one dev run on unchanged rc2 code (`v3-000`). It shows the new dev cases fail the way the holdout did,
  before anything is fixed.

## Step 2: three fixes, each in its own commit, after its test
### Fix 1: ID-field character repair
- **Failure:** OCR reads letters for digits inside identifiers, for example `PCRO0SO0675` (O for 0, S for 5). The claim
  matched only by control number, under a wrong key, and the item went to BLOCK.
- **Fix:** in OCR text only, repair a token whose shape is a known identifier:
  - payer claim number `PCR` + 8 digits;
  - control number `CLM-` + 6 digits;
  - account `PATIENT-` + 4 digits;
  - NPI, 10 digits;
  - check or trace number, 6 to 9 digits.

  Inside the digit part, map O/o/Q/D to 0, S/s to 5, I/l/| to 1, B to 8 and Z to 2. Do it only when the mapped token
  fits the shape exactly. The prefix must already read correctly.
- **Guard:** this extends D-033's repair; it does not replace it. A masked word (`?`) is never repaired.
- **Measure first:** on the dev scans, count IDs read exactly before and after, and IDs read wrong. A mapping that adds
  wrong IDs is dropped.

### Fix 2: column placement by word position
- **Failure:** on a line that prints only one of allowed and paid, the model put the paid amount under allowed
  (G4 fill, hold-014). The text layer of the same page was read correctly, but OCR text carries no column position.
- **Fix:** Tesseract already returns a box for every word.
  1. Find the table header (`BILLED ALLOWED PAID`) and take each amount column's x-range from it.
  2. On each table row, when an amount column has no word in its x-range, print a gap marker (`--`) in its place.
  3. Show the model the marker, with one prompt line: "`--` in an amount column means the document leaves it blank".
- **Guard:** the marker is never a value. The cite check rejects any value cited to `--`.
- **Prompt change:** the prompt edit is a prompt change, so it gets its own regression test and a recorded prompt hash
  (D-007).
- **Text layer:** unchanged. It already reads these lines correctly.

### Fix 3: lost paid amounts (targeted re-read)
- **Failure:** OCR masked line paid amounts as low confidence. A balancing check whose input is blank is skipped
  (D-033), so the R2 violation was never raised (G3, hold-015).
- **Fix:** a second OCR pass on that word only, for a masked word in an amount column:
  - crop its box with a small margin and upscale it;
  - OCR it as a single word with a digits-only character set (`0-9 . ,`);
  - accept the read only if it parses as an amount and its confidence is at or above the same cutoff (40);
  - otherwise it stays masked.
- **Guard:** the cutoff and the "never guess" rule are unchanged. This is a better read, not a looser one. Every
  re-read is logged in the run's raw folder so a reviewer can see which values came from it.
- **Measure first:** on the dev scans, count amounts read exactly before and after, and amounts read wrong. If wrong
  reads go up, the fix is dropped.

### Also needed: a key for a claim whose number cannot be read
- **Failure:** two claims on one remit whose payer claim numbers are both unreadable share the key `<remit>|None`.
  Neither auto-clears, but:
  - the grader cannot pair them with expected items;
  - the narrative recheck cannot tell their exceptions apart. That makes `tools/release.py`'s dev regrade differ from
    the recorded run on narratives: 191 of 195 kept on recheck, against 195 recorded, all 4 on dev-020-scan.
- **Fix:** give an unreadable claim a positional key (`<remit>|?<n>`, its order on the remit).
- **Approval:** this changes the item-key convention in `golden/v2/CONVENTIONS.md` terms, so it needs approval. It
  ships with a test, like the others.

## Step 3: dev runs and the v3-6 exit
1. Dev run `v3-001` after the three fixes, with narratives on.
2. Each remaining failure is diagnosed from saved raw responses.
3. A fix outside this plan stops for approval.
4. `check_all --phase v3-6` must pass:
   - spec hash;
   - golden v1, v2 and v3 verify;
   - each v3 regression test fails before its fix;
   - OCR failure modes;
   - full suite, lint and types;
   - dev run complete on committed code;
   - all six gates PASS on dev.

## Step 4: holdout, once (needs Peter's approval at that point)
- Open phase v3-7.
- Run the single v3 holdout (`holdout-rc3`), with narratives on, while nothing is edited.
- A fresh verifier agent regrades it in a clean clone with no key.
- Point the release gate at rc3 and run `tools/release.py`.

## Step 5: write-up
- Add rc3 rows to the version table and headline (generated).
- Add `docs/V3_RESULTS.md`, with results by input path either way.
- Update the README status box.
- If the gate passes, tag `v2.0`, the first OCR release. If not, document the block, as for rc2.

## Approvals needed (recorded in BUILD_STATE before each step)
1. **Golden set v3:** the v2 holdout moves into dev, plus a new holdout seed. This is a golden set change.
2. **The three fixes**, including Fix 2's prompt change, and the positional key for unreadable claim numbers.
3. **Spend:** about $2 to $3 against the cap. Spent so far: about $7.35 of $20.
4. **The single v3 holdout run**, asked for after v3-6 passes.

## Estimate
- About half a day of build time.
- Model spend:
  - two dev runs with narratives, about $0.85 each;
  - one baseline dev run without narratives, about $0.15;
  - the holdout, about $0.50.

## What could go wrong
- **Column x-ranges drift on skewed heavy scans.** Mitigation: assign by the nearest column center, not a strict
  range, and test on the heavy dev scans.
- **ID repair maps a real letter in an unknown ID format.** Mitigation: only the listed shapes, and the prefix must
  read exactly.
- **The re-read turns a blank into a wrong amount.** Mitigation: the same cutoff, digits-only reading, and the
  before/after count on dev. The balancing checks still run behind it.
- **A fresh holdout finds a fourth failure class.** That is the honest outcome: document it and stop.
