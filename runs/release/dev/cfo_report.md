# CFO exception report: run `release/dev`

Generated from the run's saved outputs by `r2c report --queue`. Synthetic data. Every amount below is a remit, deposit or exception amount from those outputs; nothing is estimated.

## 1. Bundles with no output

None: every bundle produced an output.

## 2. Remit-to-cash tie-out by payment month

Remitted is what payers' remittances say they paid; matched is the part tied to a bank deposit. An 835 payment never counts as cash until a deposit matches it. Duplicate remits are excluded.

| Month | Remitted | Matched to deposits | In transit | Not received | Other open |
|---|---|---|---|---|---|
| 2026-10 | $11,880.20 | $10,400.37 | $0.00 | $1,298.86 | $180.97 |
| 2026-11 | $1,231.43 | $1,177.36 | $54.07 | $0.00 | $0.00 |

Unapplied cash (deposits with no remittance): $1,497.27.

## 3. Exceptions by type

| Type | Meaning | Count | BLOCK | REVIEW | Dollars at risk |
|---|---|---|---|---|---|
| EX01 | Remittance claim unmatched, ambiguous, or matched only by the fallback rule (needs confirmation). | 2 | 0 | 2 | $215.35 |
| EX03 | Service line denied by the payer (non-threshold denial reason). | 8 | 0 | 8 | $862.00 |
| EX04 | Recoupment or offset taken by the payer (provider-level adjustment), or a reversal with no correction. | 3 | 0 | 3 | $602.27 |
| EX05 | Balancing failure: the remittance's own amounts do not add up. | 3 | 3 | 0 | $65.00 |
| EX06 | Remittance payment with no bank deposit after the matching window closed. | 5 | 0 | 5 | $1,298.86 |
| EX07 | Bank deposit with no remittance (unapplied cash). | 3 | 0 | 3 | $1,497.27 |
| EX08 | Trace-matched remittance and deposit amounts differ. | 1 | 1 | 0 | $12.50 |
| EX09 | Duplicate remittance. | 1 | 1 | 0 | $222.64 |
| EX10 | Therapy-threshold denial with the KX modifier missing; a rebill candidate. | 7 | 0 | 7 | $766.00 |
| EX12 | Required field missing on the document, or its extraction citation failed. | 2 | 0 | 2 | $570.26 |

## 4. Payer concentration

| Payer | Exceptions | Dollars at risk |
|---|---|---|
| (no remittance) | 3 | $1,497.27 |
| Pinecrest Auto Casualty Mutual (fictional) | 6 | $1,432.25 |
| Harborview Workers Comp Trust (fictional) | 5 | $1,133.93 |
| Great Plains Care Alliance (fictional) | 10 | $709.71 |
| Federal Senior Benefit Program (simulated) | 5 | $623.00 |
| Lakeshore Mutual Health Plan (fictional) | 3 | $437.99 |
| Silverline Senior Advantage Plan (fictional) | 3 | $278.00 |

## 5. Top of the review queue

Ranked BLOCK first, then dollars at risk, then age. The full queue is in `queue.csv`.

| Rank | Disposition | Type | Dollars | Age (days) | Entity | Next step |
|---|---|---|---|---|---|---|
| 1 | BLOCK | EX09 | $222.64 | 24 | dev-007-r2 | Confirm the duplicate and make sure the payment is posted only once. |
| 2 | BLOCK | EX05 | $45.00 | 32 | dev-026-r1 / PCR00101072 / R2 | Check the remittance amounts against the source document before anything is posted. |
| 3 | BLOCK | EX08 | $12.50 | 32 | dev-011-r1 / DEP-100011 | Reconcile the remittance amount to the deposited amount before either is posted. |
| 4 | BLOCK | EX05 | $10.00 | 17 | dev-012-r1 / PCR00100567 / 1 / R1 | Check the remittance amounts against the source document before anything is posted. |
| 5 | BLOCK | EX05 | $10.00 | 17 | dev-012-r1 / PCR00100567 / R2 | Check the remittance amounts against the source document before anything is posted. |
| 6 | REVIEW | EX06 | $645.84 | 45 | dev-030-r1 | Look for the deposit in the bank records; if it has not arrived, follow up with the payer. |
| 7 | REVIEW | EX07 | $546.15 | 42 | DEP-100030 | Identify the remittance this deposit pays; until then the cash stays unapplied. |
| 8 | REVIEW | EX07 | $507.37 | 44 | DEP-100013 | Identify the remittance this deposit pays; until then the cash stays unapplied. |
| 9 | REVIEW | EX12 | $466.26 | 25 | dev-025-r1 / trace_number | Find the missing value on the source document or obtain it from the payer before posting. |
| 10 | REVIEW | EX07 | $443.75 | 28 | DEP-100022 | Identify the remittance this deposit pays; until then the cash stays unapplied. |
