# CFO exception report: run `v3-002`

Generated from the run's saved outputs by `r2c report --queue`. Synthetic data. Every amount below is a remit, deposit or exception amount from those outputs; nothing is estimated.

## 1. Bundles with no output

None: every bundle produced an output.

## 2. Remit-to-cash tie-out by payment month

Remitted is what payers' remittances say they paid; matched is the part tied to a bank deposit. An 835 payment never counts as cash until a deposit matches it. Duplicate remits are excluded.

| Month | Remitted | Matched to deposits | In transit | Not received | Other open |
|---|---|---|---|---|---|
| 2026-03 | $69.83 | $0.00 | $0.00 | $69.83 | $0.00 |
| 2026-10 | $32,996.20 | $29,004.67 | $0.00 | $3,516.71 | $474.82 |
| 2026-11 | $3,026.77 | $2,366.29 | $54.07 | $606.41 | $0.00 |
| 2926-07 | $0.00 | $0.00 | $0.00 | $0.00 | $0.00 |
| unknown | $407.30 | $0.00 | $0.00 | $407.30 | $0.00 |

Unapplied cash (deposits with no remittance): $6,182.09.

## 3. Exceptions by type

| Type | Meaning | Count | BLOCK | REVIEW | Dollars at risk |
|---|---|---|---|---|---|
| EX01 | Remittance claim unmatched, ambiguous, or matched only by the fallback rule (needs confirmation). | 5 | 0 | 5 | $425.99 |
| EX03 | Service line denied by the payer (non-threshold denial reason). | 13 | 0 | 13 | $1,393.00 |
| EX04 | Recoupment or offset taken by the payer (provider-level adjustment), or a reversal with no correction. | 7 | 0 | 7 | $1,660.75 |
| EX05 | Balancing failure: the remittance's own amounts do not add up. | 108 | 108 | 0 | $3,948.25 |
| EX06 | Remittance payment with no bank deposit after the matching window closed. | 19 | 0 | 19 | $4,600.25 |
| EX07 | Bank deposit with no remittance (unapplied cash). | 12 | 0 | 12 | $6,182.09 |
| EX08 | Trace-matched remittance and deposit amounts differ. | 2 | 2 | 0 | $15.12 |
| EX09 | Duplicate remittance. | 2 | 2 | 0 | $594.94 |
| EX10 | Therapy-threshold denial with the KX modifier missing; a rebill candidate. | 14 | 0 | 14 | $1,612.00 |
| EX12 | Required field missing on the document, or its extraction citation failed. | 221 | 34 | 187 | $22,228.45 |

## 4. Payer concentration

| Payer | Exceptions | Dollars at risk |
|---|---|---|
| Pinecrest Auto Casualty Mutual (fictional) | 216 | $20,238.61 |
| Harborview Workers Comp Trust (fictional) | 114 | $10,468.65 |
| (no remittance) | 12 | $6,182.09 |
| Lakeshore Mutual Health Plan (fictional) | 6 | $1,337.57 |
| Silverline Senior Advantage Plan (fictional) | 12 | $1,207.00 |
| Great Plains Care Alliance (fictional) | 17 | $1,173.97 |
| Silverline Senior Advantage Plan | 18 | $1,135.95 |
| Federal Senior Benefit Program (simulated) | 8 | $917.00 |

## 5. Top of the review queue

Ranked BLOCK first, then dollars at risk, then age. The full queue is in `queue.csv`.

| Rank | Disposition | Type | Dollars | Age (days) | Entity | Next step |
|---|---|---|---|---|---|---|
| 1 | BLOCK | EX12 | $407.30 | 0 | hold-014-r1 / payment_date | Find the missing value on the source document or obtain it from the payer before posting. |
| 2 | BLOCK | EX09 | $372.30 | 30 | hold-006-r2 | Confirm the duplicate and make sure the payment is posted only once. |
| 3 | BLOCK | EX12 | $305.27 | 32 | dev-026-r1 / PCR00101072 / status | Find the missing value on the source document or obtain it from the payer before posting. |
| 4 | BLOCK | EX12 | $299.98 | 21 | dev-027-r1 / PCR00101220 / patient_acct | Find the missing value on the source document or obtain it from the payer before posting. |
| 5 | BLOCK | EX12 | $270.72 | 21 | dev-027-r1 / PCR00101271 / dos_from | Find the missing value on the source document or obtain it from the payer before posting. |
| 6 | BLOCK | EX05 | $263.00 | 0 | hold-014-r1 / PCR00500692 / 3 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 7 | BLOCK | EX12 | $232.42 | 28 | hold-016-r1 / PCR00500775 / dos_from | Find the missing value on the source document or obtain it from the payer before posting. |
| 8 | BLOCK | EX12 | $229.30 | 25 | hold-013-r1 / PCR00500675 / patient_acct | Find the missing value on the source document or obtain it from the payer before posting. |
| 9 | BLOCK | EX09 | $222.64 | 24 | dev-007-r2 | Confirm the duplicate and make sure the payment is posted only once. |
| 10 | BLOCK | EX12 | $220.15 | 21 | dev-027-r1 / PCR00101235 / dos_from | Find the missing value on the source document or obtain it from the payer before posting. |
