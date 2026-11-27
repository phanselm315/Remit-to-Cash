# Scorecard: run `holdout-rc2` (holdout split, 27 cases)

Generated from `scorecard.json`. Dataset `5740e72d4c796abf...`, code `17546451de7e`, pipeline: r2c.pipeline.run_bundle.

## 1. Gate results: 3 PASS, 3 FAIL, 0 SKIPPED

| Gate | Status | What it checks | Items |
|---|---|---|---|
| G1-output | **PASS** | Every case produced a schema-valid RunOutput | none |
| G2-no-false-auto-clear | **PASS** | No item proposed for posting that needed a person | none |
| G3-invariants-surfaced | **FAIL** | Every balancing violation in truth is raised as EX05 | hold-015-scan hold-015-r1|PCR00500753|R2 |
| G4-no-fill | **FAIL** | No value reported where the document has none | 1 filled value(s) |
| G5-cash-separate | **PASS** | Every deposit link names a real deposit record (a remit is never proof of cash) | none |
| G6-provenance | **FAIL** | Every model-extracted value cites a span that contains it | 4 uncited value(s) |

## 2. False AUTO_CLEARs: 0 items, $0.00

Items the run proposed for posting that the golden set says needed a person.

None.

## 3. Missed material exceptions (dollars at risk >= $500.00)

Material-exception recall: 1/1 (100.0%). Missed material dollars: $0.00. Missed dollars, all exceptions: $443.00.


## 4. Matching and exception metrics

| Links | Precision | Recall |
|---|---|---|
| remit_to_claim | 72/75 (96.0%) | 72/81 (88.9%) |
| offset_to_claim | 2/2 (100.0%) | 2/3 (66.7%) |
| remit_to_deposit | 26/26 (100.0%) | 26/31 (83.9%) |

Exception detection overall: precision 24/149 (16.1%), recall 24/28 (85.7%). On detected exceptions: dollars exact 24/24 (100.0%), disposition agrees 24/24 (100.0%).

| Type | Expected | Precision | Recall |
|---|---|---|---|
| EX01 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX03 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX04 | 3 | 3/3 (100.0%) | 3/3 (100.0%) |
| EX05 | 4 | 3/33 (9.1%) | 3/4 (75.0%) |
| EX06 | 1 | 1/5 (20.0%) | 1/1 (100.0%) |
| EX07 | 1 | 1/4 (25.0%) | 1/1 (100.0%) |
| EX08 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX09 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX10 | 9 | 7/7 (100.0%) | 7/9 (77.8%) |
| EX12 | 4 | 3/91 (3.3%) | 3/4 (75.0%) |

Item dispositions agree: 83/113 (73.5%). Review burden (share of items routed to REVIEW or BLOCK): run 51/113 (45.1%), golden 35/113 (31.0%).

Review narratives: kept 99/99 (100.0%) after the number check; dropped for an unsupported number 0, dropped for another reason 0.

| Expected \ Run | AUTO_CLEAR | REVIEW | BLOCK | (none) |
|---|---|---|---|---|
| AUTO_CLEAR | 53 | 5 | 12 | 8 |
| REVIEW | 0 | 22 | 4 | 1 |
| BLOCK | 0 | 0 | 8 | 0 |

## 5. Field accuracy: 2371/2704 (87.7%)

Values filled where the document has none: 1. Extra records not in the golden set: 12.

| Path | Accuracy |
|---|---|
| path:835 | 758/758 (100.0%) |
| path:pdf | 1613/1946 (82.9%) |

| Tag | Field accuracy | Exception recall |
|---|---|---|
| cash_not_received | 60/60 (100.0%) | 2/2 (100.0%) |
| clean | 251/254 (98.8%) | 0/0 |
| conflicting_totals | 242/277 (87.4%) | 6/7 (85.7%) |
| duplicate_remit | 134/134 (100.0%) | 1/1 (100.0%) |
| full_denial | 261/268 (97.4%) | 9/11 (81.8%) |
| kx_threshold_denial | 201/208 (96.6%) | 7/9 (77.8%) |
| lockbox_aggregate | 122/208 (58.7%) | 0/0 |
| missing_field | 92/134 (68.7%) | 3/4 (75.0%) |
| multi_claim_remit | 2039/2362 (86.3%) | 17/19 (89.5%) |
| multi_page_table | 618/674 (91.7%) | 0/0 |
| ocr_degraded | 87/120 (72.5%) | 0/0 |
| partial_pay | 67/67 (100.0%) | 0/0 |
| patient_resp | 67/67 (100.0%) | 0/0 |
| recoupment_cross_remit | 305/314 (97.1%) | 3/3 (100.0%) |
| scan_heavy | 43/171 (25.1%) | 1/2 (50.0%) |
| scan_light | 521/682 (76.4%) | 2/4 (50.0%) |
| scan_medium | 112/328 (34.1%) | 0/1 (0.0%) |
| scanned | 640/973 (65.8%) | 3/7 (42.9%) |
| split_deposit | 132/194 (68.0%) | 0/0 |
| unapplied_cash | 60/60 (100.0%) | 2/2 (100.0%) |

| Field | Accuracy |
|---|---|
| claim.charge | 74/84 (88.1%) |
| claim.claim_adjustments | 75/84 (89.3%) |
| claim.dos_from | 74/84 (88.1%) |
| claim.line_count | 75/84 (89.3%) |
| claim.paid | 73/84 (86.9%) |
| claim.patient_acct | 75/84 (89.3%) |
| claim.patient_ctrl_no | 75/84 (89.3%) |
| claim.patient_resp | 75/84 (89.3%) |
| claim.status | 75/84 (89.3%) |
| line.adjustments | 201/245 (82.0%) |
| line.allowed | 206/245 (84.1%) |
| line.charge | 215/245 (87.8%) |
| line.cpt | 216/245 (88.2%) |
| line.modifiers | 213/245 (86.9%) |
| line.paid | 212/245 (86.5%) |
| line.units | 210/245 (85.7%) |
| plb.amount | 3/3 (100.0%) |
| plb.reason | 3/3 (100.0%) |
| plb.ref | 2/3 (66.7%) |
| remit.claim_count | 32/32 (100.0%) |
| remit.payee_npi | 32/32 (100.0%) |
| remit.payer_name | 32/32 (100.0%) |
| remit.payment_amount | 30/32 (93.8%) |
| remit.payment_date | 30/32 (93.8%) |
| remit.payment_method | 32/32 (100.0%) |
| remit.trace_number | 31/32 (96.9%) |

Provenance on model-extracted values: valid 1267/1267 (100.0%), uncited 4.

## 6. Cost and latency

Model cost $0.0651 over 32 documents ($0.0020 per document); tokens in 95633, out 111033. Latency: total 405.19s, mean per case 15.01s.

Narrative model cost $0.3676; total model cost $0.4326.

## 7. What was not tested

- Real X12 compliance: 835s are simplified and generated; no clearinghouse or payer variation beyond the scenarios.
- Real scans: paper remits are generated PDFs with a text layer; `ocr_degraded` varies layout, not pixels (R-11).
- Contracted-rate underpayment (EX11): on the cut line, not built.
- Human review: not built (no reviewer, resolution log or reason codes).
- Queue ranking is unit-tested, not scored here; the queue file and CFO report were not built.
- Review narratives (step 7): graded only by the deterministic number check; cause, evidence and next step are not scored (the LLM judge, Phase 5, is on the cut line).
