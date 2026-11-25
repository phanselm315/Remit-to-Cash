# Golden set v1: expected-output conventions

The spec (sections 6 to 8) fixes the rules. This file writes down how `data_gen/expected/derive.py` applies them
where the spec leaves a detail implicit. The pipeline must follow the same conventions; changing any of them is a
rules change and needs approval (spec section 11). Recorded as D-022 in DECISIONS.md.

## Case layout
```
golden/v1/<split>/<case_id>/
  inputs/                 # the only folder the pipeline may read
    bundle.json           # bundle_id, as_of
    remits/<doc_id>.835 | <doc_id>.pdf
    ledger_claims.csv  ledger_lines.csv  bank_deposits.csv
  case.json               # tags, rationale, expected gate behavior, input hashes, expected outputs
```
A case is one **primary** remittance artifact (`primary_doc`) plus its ledger rows and bank lines. Two scenarios
need **companion** artifacts in the same bundle: lockbox aggregates (three paper remits, one deposit) and duplicate
remits (the original and its copy). The 24 x 835 / 24 x PDF split counts primary artifacts.

## Keys used for grading
| Object | Key |
|---|---|
| Remittance | `doc_id` (file stem) |
| Claim payment | `doc_id\|payer_claim_ref` |
| Line | `doc_id\|payer_claim_ref\|seq` (835: `REF*6R`; paper: row order) |
| Provider adjustment | `doc_id\|PLB<i>` (1-based, document order) |
| Deposit | `deposit_id` |
| Exception | `(type, entity)`; EX05 entity ends with the failing rule (`\|R1`..`\|R4`); EX08 is `doc_id\|deposit_id`; EX12 ends with the missing field |

## Rules as applied
- **Money and dates.** Two-place strings; ISO dates. Business days are Monday to Friday, no holidays.
- **Balancing (R1 to R4).** One EX05 per failing rule per entity. A line that fails R1 also makes its claim fail R2,
  so both are raised; no residual is absorbed. R2's residual is `(charge - paid) - sum(adjustments)`, or, when that
  is zero, `paid - sum(line paid)`.
- **Claim matching.** 6.2.1 needs the control number to be a ledger claim id. 6.2.2 needs exactly one exact
  (patient_acct, dos_from, charge, payer) match. 6.2.3: exactly one candidate within plus or minus 3 days with equal
  charge is a derived match plus EX01; otherwise EX01 with no link.
- **Reversals.** A reversal pairs with the ledger claim's prior payer claim ref. It is corrected when the bundle holds a
  paid claim payment linked to the same claim. Uncorrected or unpaired reversals are EX04 for the reversed amount.
- **Denied line.** Charge above zero, paid zero, and at least one CO/PI/OA adjustment other than CARC 45. On a
  threshold payer (simulated: P03, P06) a denied line carrying CARC 119 without KX is EX10, otherwise EX03.
  One denial exception per line.
- **Provider adjustments.** Every PLB is EX04 for its amount; when its reference is a ledger claim id, an offset link
  ties it to that claim. The remit's claim payments get no underpayment exception for the short cash.
- **Duplicates.** Remits are processed in `doc_id` order; a later remit with the same trace number and payment amount
  is EX09 BLOCK and gets no claim or deposit links.
- **Missing required fields** used in v1: check/trace number (EX12, payment amount at risk) and a line's allowed
  amount (EX12, line charge at risk). Both stay null.
- **EFT cash.** One trace-matched deposit inside the window: equal amount is a 6.3.1 link; unequal is EX08 BLOCK with
  the residual and no link (and no EX06/EX07 for that pair).
- **Check cash.** Exact solutions are enumerated over open check remits and trace-less deposits inside the window
  (payer hint narrows only when the deposit has one), up to 8 items: 1:1, n:1 (lockbox) and 1:n (split). A solution
  is accepted only when no other solution shares any of its items. Items left open become EX06 (remit, window closed)
  or EX07 (deposit); a remit whose window is still open on `as_of` is in transit, with no exception.
- **Age.** `as_of` minus the earliest payment or deposit date on the exception's remits and their linked deposits
  (EX07: the deposit date).

## Dispositions
Items are claim payments and deposits.
- A **claim payment** is AUTO_CLEAR only when it matched by 6.2.1 or 6.2.2, its remit has a deposit link, and no
  exception sits on it, its lines, its remit (remit-level exceptions: PLB EX04, R3 EX05, EX06, EX08, EX09, EX12 on a
  remit field) or its linked deposits. Otherwise BLOCK if any of those is BLOCK, else REVIEW. So a recoupment remit's
  claims are REVIEW even though they carry no exception of their own; an in-transit remit's claims are REVIEW.
- A **deposit** is AUTO_CLEAR only when it is linked and neither it nor its linked remits carry a remit-level
  exception. Claim-level exceptions (for example a denied line) do not hold back the deposit.
- Claim payments in a duplicate remit are BLOCK.

## Coverage notes
Every exception type in the taxonomy except EX11 (cut line) and every PT edge case appear in both splits. Dev-only
variants: corrected and uncorrected reversals, in-transit remits, the ambiguous lockbox, and KX precedence. The
period bundle for the CFO-report test is built with the report (not in v1 case files yet).
