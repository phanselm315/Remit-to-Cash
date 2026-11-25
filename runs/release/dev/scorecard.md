# Scorecard: run `release/dev` (dev split, 30 cases)

Generated from `scorecard.json`. Dataset `8a2f08d1ae4333eb...`, code `0d6457911e10`, pipeline: r2c.pipeline.run_bundle.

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

Material-exception recall: 3/3 (100.0%). Missed material dollars: $0.00. Missed dollars, all exceptions: $0.00.


## 4. Matching and exception metrics

| Links | Precision | Recall |
|---|---|---|
| remit_to_claim | 78/78 (100.0%) | 78/78 (100.0%) |
| offset_to_claim | 2/2 (100.0%) | 2/2 (100.0%) |
| remit_to_deposit | 28/28 (100.0%) | 28/28 (100.0%) |

Exception detection overall: precision 35/35 (100.0%), recall 35/35 (100.0%). On detected exceptions: dollars exact 35/35 (100.0%), disposition agrees 35/35 (100.0%).

| Type | Expected | Precision | Recall |
|---|---|---|---|
| EX01 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX03 | 8 | 8/8 (100.0%) | 8/8 (100.0%) |
| EX04 | 3 | 3/3 (100.0%) | 3/3 (100.0%) |
| EX05 | 3 | 3/3 (100.0%) | 3/3 (100.0%) |
| EX06 | 5 | 5/5 (100.0%) | 5/5 (100.0%) |
| EX07 | 3 | 3/3 (100.0%) | 3/3 (100.0%) |
| EX08 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX09 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX10 | 7 | 7/7 (100.0%) | 7/7 (100.0%) |
| EX12 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |

Item dispositions agree: 111/111 (100.0%). Review burden (share of items routed to REVIEW or BLOCK): run 38/111 (34.2%), golden 38/111 (34.2%).

Review narratives: kept 30/30 (100.0%) after the number check; dropped for an unsupported number 0, dropped for another reason 0.

| Expected \ Run | AUTO_CLEAR | REVIEW | BLOCK | (none) |
|---|---|---|---|---|
| AUTO_CLEAR | 73 | 0 | 0 | 0 |
| REVIEW | 0 | 31 | 0 | 0 |
| BLOCK | 0 | 0 | 7 | 0 |

## 5. Field accuracy: 2625/2625 (100.0%)

Values filled where the document has none: 0. Extra records not in the golden set: 0.

| Path | Accuracy |
|---|---|
| path:835 | 1123/1123 (100.0%) |
| path:pdf | 1502/1502 (100.0%) |

| Tag | Field accuracy | Exception recall |
|---|---|---|
| cash_not_received | 164/164 (100.0%) | 4/4 (100.0%) |
| clean | 293/293 (100.0%) | 0/0 |
| conflicting_totals | 187/187 (100.0%) | 4/4 (100.0%) |
| duplicate_remit | 120/120 (100.0%) | 1/1 (100.0%) |
| full_denial | 282/282 (100.0%) | 12/12 (100.0%) |
| kx_threshold_denial | 215/215 (100.0%) | 8/8 (100.0%) |
| lockbox_aggregate | 201/201 (100.0%) | 4/4 (100.0%) |
| missing_field | 67/67 (100.0%) | 2/2 (100.0%) |
| multi_claim_remit | 2320/2320 (100.0%) | 27/27 (100.0%) |
| multi_page_table | 404/404 (100.0%) | 0/0 |
| ocr_degraded | 127/127 (100.0%) | 1/1 (100.0%) |
| partial_pay | 289/289 (100.0%) | 3/3 (100.0%) |
| patient_resp | 81/81 (100.0%) | 0/0 |
| recoupment_cross_remit | 221/221 (100.0%) | 2/2 (100.0%) |
| reversal_correction | 143/143 (100.0%) | 1/1 (100.0%) |
| split_deposit | 97/97 (100.0%) | 0/0 |
| unapplied_cash | 134/134 (100.0%) | 4/4 (100.0%) |

| Field | Accuracy |
|---|---|
| claim.charge | 81/81 (100.0%) |
| claim.claim_adjustments | 81/81 (100.0%) |
| claim.dos_from | 81/81 (100.0%) |
| claim.line_count | 81/81 (100.0%) |
| claim.paid | 81/81 (100.0%) |
| claim.patient_acct | 81/81 (100.0%) |
| claim.patient_ctrl_no | 81/81 (100.0%) |
| claim.patient_resp | 81/81 (100.0%) |
| claim.status | 81/81 (100.0%) |
| line.adjustments | 235/235 (100.0%) |
| line.allowed | 235/235 (100.0%) |
| line.charge | 235/235 (100.0%) |
| line.cpt | 235/235 (100.0%) |
| line.modifiers | 235/235 (100.0%) |
| line.paid | 235/235 (100.0%) |
| line.units | 235/235 (100.0%) |
| plb.amount | 2/2 (100.0%) |
| plb.reason | 2/2 (100.0%) |
| plb.ref | 2/2 (100.0%) |
| remit.claim_count | 35/35 (100.0%) |
| remit.payee_npi | 35/35 (100.0%) |
| remit.payer_name | 35/35 (100.0%) |
| remit.payment_amount | 35/35 (100.0%) |
| remit.payment_date | 35/35 (100.0%) |
| remit.payment_method | 35/35 (100.0%) |
| remit.trace_number | 35/35 (100.0%) |

Provenance on model-extracted values: valid 1117/1117 (100.0%), uncited 0.

## 6. Cost and latency

Model cost $0.0431 over 35 documents ($0.0012 per document); tokens in 79077, out 70420. Latency: total 227.01s, mean per case 7.57s.

Narrative model cost $0.1093; total model cost $0.1524.

## 7. What was not tested

- Real X12 compliance: 835s are simplified and generated; no clearinghouse or payer variation beyond the scenarios.
- Real scans: paper remits are generated PDFs with a text layer; `ocr_degraded` varies layout, not pixels (R-11).
- Contracted-rate underpayment (EX11): on the cut line, not built.
- Human review: resolutions are simulated, not performed by people.
- Queue ranking order and the CFO report are unit-tested, not scored here.
- Holdout split: frozen until Phase 7; this run is dev only.
- Review narratives (step 7): graded only by the deterministic number check; cause, evidence and next step are not scored (the LLM judge, Phase 5, is on the cut line).
