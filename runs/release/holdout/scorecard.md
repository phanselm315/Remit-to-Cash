# Scorecard: run `holdout-rc1` (holdout split, 18 cases)

Generated from `scorecard.json`. Dataset `61e7a0e6a822fdad...`, code `c404c4b7fd7d`, pipeline: r2c.pipeline.run_bundle.

## 1. Gate results: 6 PASS, 0 FAIL, 0 SKIPPED

| Gate | Status | What it checks | Items |
|---|---|---|---|
| G1-output | **PASS** | Every case produced a schema-valid RunOutput | none |
| G2-no-false-auto-clear | **PASS** | No item proposed for posting that needed a person | none |
| G3-invariants-surfaced | **PASS** | Every balancing violation in truth is raised as EX05 | none |
| G4-no-fill | **PASS** | No value reported where the document has none | none |
| G5-cash-separate | **PASS** | Every deposit link names a real deposit record (a remit is never proof of cash) | none |
| G6-provenance | **PASS** | Every model-extracted value cites a span that contains it | none |

## 2. False AUTO_CLEARs: 0 items, $0.00

Items the run proposed for posting that the golden set says needed a person.

None.

## 3. Missed material exceptions (dollars at risk >= $500.00)

Material-exception recall: 2/2 (100.0%). Missed material dollars: $0.00. Missed dollars, all exceptions: $0.00.


## 4. Matching and exception metrics

| Links | Precision | Recall |
|---|---|---|
| remit_to_claim | 54/54 (100.0%) | 54/54 (100.0%) |
| offset_to_claim | 2/2 (100.0%) | 2/2 (100.0%) |
| remit_to_deposit | 19/19 (100.0%) | 19/19 (100.0%) |

Exception detection overall: precision 22/23 (95.7%), recall 22/22 (100.0%). On detected exceptions: dollars exact 22/22 (100.0%), disposition agrees 22/22 (100.0%).

| Type | Expected | Precision | Recall |
|---|---|---|---|
| EX01 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX03 | 3 | 3/3 (100.0%) | 3/3 (100.0%) |
| EX04 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX05 | 3 | 3/3 (100.0%) | 3/3 (100.0%) |
| EX06 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX07 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX08 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX09 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX10 | 6 | 6/6 (100.0%) | 6/6 (100.0%) |
| EX12 | 2 | 2/3 (66.7%) | 2/2 (100.0%) |

Item dispositions agree: 75/76 (98.7%). Review burden (share of items routed to REVIEW or BLOCK): run 27/76 (35.5%), golden 26/76 (34.2%).

Review narratives: kept 18/18 (100.0%) after the number check; dropped for an unsupported number 0, dropped for another reason 0.

| Expected \ Run | AUTO_CLEAR | REVIEW | BLOCK | (none) |
|---|---|---|---|---|
| AUTO_CLEAR | 49 | 1 | 0 | 0 |
| REVIEW | 0 | 19 | 0 | 0 |
| BLOCK | 0 | 0 | 7 | 0 |

## 5. Field accuracy: 1869/1870 (99.9%)

Values filled where the document has none: 0. Extra records not in the golden set: 0.

| Path | Accuracy |
|---|---|
| path:835 | 765/765 (100.0%) |
| path:pdf | 1104/1105 (99.9%) |

| Tag | Field accuracy | Exception recall |
|---|---|---|
| cash_not_received | 67/67 (100.0%) | 2/2 (100.0%) |
| clean | 180/180 (100.0%) | 0/0 |
| conflicting_totals | 238/238 (100.0%) | 6/6 (100.0%) |
| duplicate_remit | 134/134 (100.0%) | 1/1 (100.0%) |
| full_denial | 187/187 (100.0%) | 9/9 (100.0%) |
| kx_threshold_denial | 120/120 (100.0%) | 6/6 (100.0%) |
| lockbox_aggregate | 111/111 (100.0%) | 0/0 |
| missing_field | 67/67 (100.0%) | 2/2 (100.0%) |
| multi_claim_remit | 1668/1669 (99.9%) | 16/16 (100.0%) |
| multi_page_table | 427/427 (100.0%) | 0/0 |
| ocr_degraded | 80/81 (98.8%) | 0/0 |
| partial_pay | 53/53 (100.0%) | 0/0 |
| patient_resp | 53/53 (100.0%) | 0/0 |
| recoupment_cross_remit | 228/228 (100.0%) | 2/2 (100.0%) |
| split_deposit | 97/97 (100.0%) | 0/0 |
| unapplied_cash | 67/67 (100.0%) | 2/2 (100.0%) |

| Field | Accuracy |
|---|---|
| claim.charge | 57/57 (100.0%) |
| claim.claim_adjustments | 57/57 (100.0%) |
| claim.dos_from | 57/57 (100.0%) |
| claim.line_count | 57/57 (100.0%) |
| claim.paid | 57/57 (100.0%) |
| claim.patient_acct | 57/57 (100.0%) |
| claim.patient_ctrl_no | 57/57 (100.0%) |
| claim.patient_resp | 57/57 (100.0%) |
| claim.status | 57/57 (100.0%) |
| line.adjustments | 172/172 (100.0%) |
| line.allowed | 171/172 (99.4%) |
| line.charge | 172/172 (100.0%) |
| line.cpt | 172/172 (100.0%) |
| line.modifiers | 172/172 (100.0%) |
| line.paid | 172/172 (100.0%) |
| line.units | 172/172 (100.0%) |
| plb.amount | 2/2 (100.0%) |
| plb.reason | 2/2 (100.0%) |
| plb.ref | 2/2 (100.0%) |
| remit.claim_count | 21/21 (100.0%) |
| remit.payee_npi | 21/21 (100.0%) |
| remit.payer_name | 21/21 (100.0%) |
| remit.payment_amount | 21/21 (100.0%) |
| remit.payment_date | 21/21 (100.0%) |
| remit.payment_method | 21/21 (100.0%) |
| remit.trace_number | 21/21 (100.0%) |

Provenance on model-extracted values: valid 817/817 (100.0%), uncited 0.

## 6. Cost and latency

Model cost $0.0303 over 21 documents ($0.0014 per document); tokens in 47831, out 51029. Latency: total 160.89s, mean per case 8.94s.

Narrative model cost $0.0671; total model cost $0.0974.

## 7. What was not tested

- Real X12 compliance: 835s are simplified and generated; no clearinghouse or payer variation beyond the scenarios.
- Real scans: paper remits are generated PDFs with a text layer; `ocr_degraded` varies layout, not pixels (R-11).
- Contracted-rate underpayment (EX11): on the cut line, not built.
- Human review: resolutions are simulated, not performed by people.
- Queue ranking order and the CFO report are unit-tested, not scored here.
- Review narratives (step 7): graded only by the deterministic number check; cause, evidence and next step are not scored (the LLM judge, Phase 5, is on the cut line).
