# CFO exception report: run `v2-006`

Generated from the run's saved outputs by `r2c report --queue`. Synthetic data. Every amount below is a remit, deposit or exception amount from those outputs; nothing is estimated.

## 1. Bundles with no output

None: every bundle produced an output.

## 2. Remit-to-cash tie-out by payment month

Remitted is what payers' remittances say they paid; matched is the part tied to a bank deposit. An 835 payment never counts as cash until a deposit matches it. Duplicate remits are excluded.

| Month | Remitted | Matched to deposits | In transit | Not received | Other open |
|---|---|---|---|---|---|
| 2026-03 | $69.83 | $0.00 | $0.00 | $69.83 | $0.00 |
| 2026-10 | $20,276.87 | $16,918.74 | $0.00 | $3,177.16 | $180.97 |
| 2026-11 | $1,837.84 | $1,177.36 | $54.07 | $606.41 | $0.00 |

Unapplied cash (deposits with no remittance): $4,246.75.

## 3. Exceptions by type

| Type | Meaning | Count | BLOCK | REVIEW | Dollars at risk |
|---|---|---|---|---|---|
| EX01 | Remittance claim unmatched, ambiguous, or matched only by the fallback rule (needs confirmation). | 3 | 0 | 3 | $215.35 |
| EX03 | Service line denied by the payer (non-threshold denial reason). | 11 | 0 | 11 | $1,162.00 |
| EX04 | Recoupment or offset taken by the payer (provider-level adjustment), or a reversal with no correction. | 4 | 0 | 4 | $976.94 |
| EX05 | Balancing failure: the remittance's own amounts do not add up. | 66 | 66 | 0 | $2,337.18 |
| EX06 | Remittance payment with no bank deposit after the matching window closed. | 15 | 0 | 15 | $3,853.40 |
| EX07 | Bank deposit with no remittance (unapplied cash). | 9 | 0 | 9 | $4,246.75 |
| EX08 | Trace-matched remittance and deposit amounts differ. | 1 | 1 | 0 | $12.50 |
| EX09 | Duplicate remittance. | 1 | 1 | 0 | $222.64 |
| EX10 | Therapy-threshold denial with the KX modifier missing; a rebill candidate. | 7 | 0 | 7 | $766.00 |
| EX12 | Required field missing on the document, or its extraction citation failed. | 163 | 17 | 146 | $15,420.33 |

## 4. Payer concentration

| Payer | Exceptions | Dollars at risk |
|---|---|---|
| Pinecrest Auto Casualty Mutual (fictional) | 142 | $12,859.37 |
| Harborview Workers Comp Trust (fictional) | 92 | $9,019.37 |
| (no remittance) | 25 | $5,285.65 |
| Great Plains Care Alliance (fictional) | 10 | $709.71 |
| Federal Senior Benefit Program (simulated) | 5 | $623.00 |
| Lakeshore Mutual Health Plan (fictional) | 3 | $437.99 |
| Silverline Senior Advantage Plan (fictional) | 3 | $278.00 |

## 5. Top of the review queue

Ranked BLOCK first, then dollars at risk, then age. The full queue is in `queue.csv`.

| Rank | Disposition | Type | Dollars | Age (days) | Entity | Next step |
|---|---|---|---|---|---|---|
| 1 | BLOCK | EX12 | $480.10 | 39 | dev-029-r1 / payment_method | Find the missing value on the source document or obtain it from the payer before posting. |
| 2 | BLOCK | EX12 | $270.72 | 21 | dev-027-r1 / PCR00101271 / dos_from | Find the missing value on the source document or obtain it from the payer before posting. |
| 3 | BLOCK | EX09 | $222.64 | 24 | dev-007-r2 | Confirm the duplicate and make sure the payment is posted only once. |
| 4 | BLOCK | EX12 | $220.15 | 21 | dev-027-r1 / PCR00101235 / dos_from | Find the missing value on the source document or obtain it from the payer before posting. |
| 5 | BLOCK | EX12 | $156.00 | 18 | dev-017-r1 / PCR00100747 / 3 / adj1.amount | Find the missing value on the source document or obtain it from the payer before posting. |
| 6 | BLOCK | EX05 | $144.00 | 21 | dev-024-r1 / PCR00101004 / 2 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 7 | BLOCK | EX05 | $144.00 | 21 | dev-024-r1 / PCR00101004 / R2 | Check the remittance amounts against the source document before anything is posted. |
| 8 | BLOCK | EX12 | $135.00 | 21 | dev-027-r1 / PCR00101275 / 2 / modifiers | Find the missing value on the source document or obtain it from the payer before posting. |
| 9 | BLOCK | EX12 | $126.00 | 32 | dev-026-r1 / None / 3 / modifiers | Find the missing value on the source document or obtain it from the payer before posting. |
| 10 | BLOCK | EX12 | $126.00 | 22 | dev-028-r1 / PCR00101309 / 1 / modifiers | Find the missing value on the source document or obtain it from the payer before posting. |
