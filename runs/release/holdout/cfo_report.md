# CFO exception report: run `holdout-rc1`

Generated from the run's saved outputs by `r2c report --queue`. Synthetic data. Every amount below is a remit, deposit or exception amount from those outputs; nothing is estimated.

## 1. Bundles with no output

None: every bundle produced an output.

## 2. Remit-to-cash tie-out by payment month

Remitted is what payers' remittances say they paid; matched is the part tied to a bank deposit. An 835 payment never counts as cash until a deposit matches it. Duplicate remits are excluded.

| Month | Remitted | Matched to deposits | In transit | Not received | Other open |
|---|---|---|---|---|---|
| 2026-10 | $9,835.93 | $9,254.89 | $0.00 | $453.86 | $127.18 |
| 2026-11 | $389.12 | $389.12 | $0.00 | $0.00 | $0.00 |

Unapplied cash (deposits with no remittance): $1,131.37.

## 3. Exceptions by type

| Type | Meaning | Count | BLOCK | REVIEW | Dollars at risk |
|---|---|---|---|---|---|
| EX01 | Remittance claim unmatched, ambiguous, or matched only by the fallback rule (needs confirmation). | 2 | 0 | 2 | $334.49 |
| EX03 | Service line denied by the payer (non-threshold denial reason). | 3 | 0 | 3 | $231.00 |
| EX04 | Recoupment or offset taken by the payer (provider-level adjustment), or a reversal with no correction. | 2 | 0 | 2 | $373.20 |
| EX05 | Balancing failure: the remittance's own amounts do not add up. | 3 | 3 | 0 | $65.00 |
| EX06 | Remittance payment with no bank deposit after the matching window closed. | 1 | 0 | 1 | $453.86 |
| EX07 | Bank deposit with no remittance (unapplied cash). | 1 | 0 | 1 | $1,131.37 |
| EX08 | Trace-matched remittance and deposit amounts differ. | 1 | 1 | 0 | $12.50 |
| EX09 | Duplicate remittance. | 1 | 1 | 0 | $341.78 |
| EX10 | Therapy-threshold denial with the KX modifier missing; a rebill candidate. | 6 | 0 | 6 | $473.00 |
| EX12 | Required field missing on the document, or its extraction citation failed. | 3 | 0 | 3 | $713.07 |

## 4. Payer concentration

| Payer | Exceptions | Dollars at risk |
|---|---|---|
| (no remittance) | 1 | $1,131.37 |
| Great Plains Care Alliance (fictional) | 6 | $842.34 |
| Harborview Workers Comp Trust (fictional) | 4 | $758.07 |
| Lakeshore Mutual Health Plan (fictional) | 5 | $696.27 |
| Federal Senior Benefit Program (simulated) | 3 | $238.00 |
| Silverline Senior Advantage Plan (fictional) | 3 | $235.00 |
| Pinecrest Auto Casualty Mutual (fictional) | 1 | $228.22 |

## 5. Top of the review queue

Ranked BLOCK first, then dollars at risk, then age. The full queue is in `queue.csv`.

| Rank | Disposition | Type | Dollars | Age (days) | Entity | Next step |
|---|---|---|---|---|---|---|
| 1 | BLOCK | EX09 | $341.78 | 21 | hold-006-r2 | Confirm the duplicate and make sure the payment is posted only once. |
| 2 | BLOCK | EX05 | $45.00 | 28 | hold-015-r1 / PCR00500873 / R2 | Check the remittance amounts against the source document before anything is posted. |
| 3 | BLOCK | EX08 | $12.50 | 32 | hold-007-r1 / DEP-500007 | Reconcile the remittance amount to the deposited amount before either is posted. |
| 4 | BLOCK | EX05 | $10.00 | 22 | hold-009-r1 / PCR00500491 / 1 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 5 | BLOCK | EX05 | $10.00 | 22 | hold-009-r1 / PCR00500491 / R2 | Check the remittance amounts against the source document before anything is posted. |
| 6 | REVIEW | EX07 | $1,131.37 | 37 | DEP-500008 | Identify the remittance this deposit pays; until then the cash stays unapplied. |
| 7 | REVIEW | EX12 | $584.07 | 32 | hold-014-r1 / trace_number | Find the missing value on the source document or obtain it from the payer before posting. |
| 8 | REVIEW | EX06 | $453.86 | 39 | hold-008-r1 | Look for the deposit in the bank records; if it has not arrived, follow up with the payer. |
| 9 | REVIEW | EX04 | $228.22 | 28 | hold-018-r1 / PLB1 | Confirm the offset or reversal against the original claim and record it before posting. |
| 10 | REVIEW | EX01 | $175.34 | 22 | hold-009-r1 / PCR00500496 | Confirm or correct the claim match against the claims ledger before the payment is posted. |
