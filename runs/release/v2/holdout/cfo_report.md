# CFO exception report: run `holdout-rc2`

Generated from the run's saved outputs by `r2c report --queue`. Synthetic data. Every amount below is a remit, deposit or exception amount from those outputs; nothing is estimated.

## 1. Bundles with no output

None: every bundle produced an output.

## 2. Remit-to-cash tie-out by payment month

Remitted is what payers' remittances say they paid; matched is the part tied to a bank deposit. An 835 payment never counts as cash until a deposit matches it. Duplicate remits are excluded.

| Month | Remitted | Matched to deposits | In transit | Not received | Other open |
|---|---|---|---|---|---|
| 2026-10 | $12,719.33 | $11,605.83 | $0.00 | $819.65 | $293.85 |
| 2026-11 | $1,188.93 | $1,188.93 | $0.00 | $0.00 | $0.00 |
| 2926-07 | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| unknown | $407.30 | $0.00 | $0.00 | $407.30 | $0.00 |

Unapplied cash (deposits with no remittance): $2,415.44.

## 3. Exceptions by type

| Type | Meaning | Count | BLOCK | REVIEW | Dollars at risk |
|---|---|---|---|---|---|
| EX01 | Remittance claim unmatched, ambiguous, or matched only by the fallback rule (needs confirmation). | 2 | 0 | 2 | $210.64 |
| EX03 | Service line denied by the payer (non-threshold denial reason). | 2 | 0 | 2 | $231.00 |
| EX04 | Recoupment or offset taken by the payer (provider-level adjustment), or a reversal with no correction. | 3 | 0 | 3 | $683.81 |
| EX05 | Balancing failure: the remittance's own amounts do not add up. | 33 | 33 | 0 | $1,425.42 |
| EX06 | Remittance payment with no bank deposit after the matching window closed. | 5 | 0 | 5 | $1,226.95 |
| EX07 | Bank deposit with no remittance (unapplied cash). | 4 | 0 | 4 | $2,415.44 |
| EX08 | Trace-matched remittance and deposit amounts differ. | 1 | 1 | 0 | $2.62 |
| EX09 | Duplicate remittance. | 1 | 1 | 0 | $372.30 |
| EX10 | Therapy-threshold denial with the KX modifier missing; a rebill candidate. | 7 | 0 | 7 | $846.00 |
| EX12 | Required field missing on the document, or its extraction citation failed. | 91 | 15 | 76 | $9,839.32 |

## 4. Payer concentration

| Payer | Exceptions | Dollars at risk |
|---|---|---|
| Pinecrest Auto Casualty Mutual (fictional) | 87 | $8,358.48 |
| Harborview Workers Comp Trust (fictional) | 35 | $3,766.74 |
| (no remittance) | 4 | $2,415.44 |
| Silverline Senior Advantage Plan (fictional) | 10 | $1,055.00 |
| Lakeshore Mutual Health Plan (fictional) | 3 | $899.58 |
| Great Plains Care Alliance (fictional) | 7 | $464.26 |
| Federal Senior Benefit Program (simulated) | 3 | $294.00 |

## 5. Top of the review queue

Ranked BLOCK first, then dollars at risk, then age. The full queue is in `queue.csv`.

| Rank | Disposition | Type | Dollars | Age (days) | Entity | Next step |
|---|---|---|---|---|---|---|
| 1 | BLOCK | EX09 | $372.30 | 30 | hold-006-r2 | Confirm the duplicate and make sure the payment is posted only once. |
| 2 | BLOCK | EX12 | $272.91 | 44 | hold-012-r3 / None / dos_from | Find the missing value on the source document or obtain it from the payer before posting. |
| 3 | BLOCK | EX05 | $263.00 | 0 | hold-014-r1 / PCRO0S00692 / 3 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 4 | BLOCK | EX12 | $229.30 | 25 | hold-013-r1 / PCRO0SO0675 / patient_acct | Find the missing value on the source document or obtain it from the payer before posting. |
| 5 | BLOCK | EX12 | $160.00 | 18 | hold-015-r1 / None / 1 / adj1.amount | Find the missing value on the source document or obtain it from the payer before posting. |
| 6 | BLOCK | EX05 | $156.00 | 44 | hold-017-r1 / PCR00501061 / 3 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 7 | BLOCK | EX12 | $135.00 | 28 | hold-016-r1 / PCR00500775 / 1 / adj1.amount | Find the missing value on the source document or obtain it from the payer before posting. |
| 8 | BLOCK | EX05 | $126.00 | 44 | hold-017-r1 / PCR00501061 / 1 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 9 | BLOCK | EX12 | $126.00 | 28 | hold-016-r1 / PCR00500886 / 1 / modifiers | Find the missing value on the source document or obtain it from the payer before posting. |
| 10 | BLOCK | EX12 | $126.00 | 18 | hold-015-r1 / PCR00500753 / 3 / modifiers | Find the missing value on the source document or obtain it from the payer before posting. |
