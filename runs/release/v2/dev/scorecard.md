# Scorecard: run `v2-006` (dev split, 45 cases)

Generated from `scorecard.json`. Dataset `08459589b4739f9a...`, code `036708755d8d`, pipeline: r2c.pipeline.run_bundle.

## 1. Gate results: 4 PASS, 2 FAIL, 0 SKIPPED

| Gate | Status | What it checks | Items |
|---|---|---|---|
| G1-output | **PASS** | Every case produced a schema-valid RunOutput | none |
| G2-no-false-auto-clear | **PASS** | No item proposed for posting that needed a person | none |
| G3-invariants-surfaced | **FAIL** | Every balancing violation in truth is raised as EX05 | dev-026-scan dev-026-r1|PCR00101072|R2 |
| G4-no-fill | **PASS** | No value reported where the document has none | none |
| G5-cash-separate | **PASS** | Every deposit link names a real deposit record (a remit is never proof of cash) | none |
| G6-provenance | **FAIL** | Every model-extracted value cites a span that contains it | 4 uncited value(s) |

## 2. False AUTO_CLEARs: 0 items, $0.00

Items the run proposed for posting that the golden set says needed a person.

None.

## 3. Missed material exceptions (dollars at risk >= $500.00)

Material-exception recall: 5/5 (100.0%). Missed material dollars: $0.00. Missed dollars, all exceptions: $571.00.


## 4. Matching and exception metrics

| Links | Precision | Recall |
|---|---|---|
| remit_to_claim | 115/115 (100.0%) | 115/124 (92.7%) |
| offset_to_claim | 2/2 (100.0%) | 2/3 (66.7%) |
| remit_to_deposit | 38/38 (100.0%) | 38/44 (86.4%) |

Exception detection overall: precision 45/273 (16.5%), recall 45/51 (88.2%). On detected exceptions: dollars exact 45/45 (100.0%), disposition agrees 45/45 (100.0%).

| Type | Expected | Precision | Recall |
|---|---|---|---|
| EX01 | 2 | 2/3 (66.7%) | 2/2 (100.0%) |
| EX03 | 11 | 10/11 (90.9%) | 10/11 (90.9%) |
| EX04 | 4 | 4/4 (100.0%) | 4/4 (100.0%) |
| EX05 | 4 | 3/64 (4.7%) | 3/4 (75.0%) |
| EX06 | 9 | 9/15 (60.0%) | 9/9 (100.0%) |
| EX07 | 5 | 5/9 (55.6%) | 5/5 (100.0%) |
| EX08 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX09 | 1 | 1/1 (100.0%) | 1/1 (100.0%) |
| EX10 | 10 | 7/7 (100.0%) | 7/10 (70.0%) |
| EX12 | 4 | 3/158 (1.9%) | 3/4 (75.0%) |

Item dispositions agree: 126/173 (72.8%). Review burden (share of items routed to REVIEW or BLOCK): run 82/173 (47.4%), golden 56/173 (32.4%).

Review narratives: kept 195/195 (100.0%) after the number check; dropped for an unsupported number 0, dropped for another reason 0.

| Expected \ Run | AUTO_CLEAR | REVIEW | BLOCK | (none) |
|---|---|---|---|---|
| AUTO_CLEAR | 83 | 9 | 19 | 6 |
| REVIEW | 0 | 36 | 11 | 1 |
| BLOCK | 0 | 0 | 7 | 1 |

## 5. Field accuracy: 3693/4127 (89.5%)

Values filled where the document has none: 0. Extra records not in the golden set: 0.

| Path | Accuracy |
|---|---|
| path:835 | 1123/1123 (100.0%) |
| path:pdf | 2570/3004 (85.6%) |

| Tag | Field accuracy | Exception recall |
|---|---|---|
| cash_not_received | 230/238 (96.6%) | 6/6 (100.0%) |
| clean | 425/436 (97.5%) | 0/0 |
| conflicting_totals | 219/254 (86.2%) | 4/5 (80.0%) |
| duplicate_remit | 120/120 (100.0%) | 1/1 (100.0%) |
| full_denial | 403/423 (95.3%) | 14/17 (82.4%) |
| kx_threshold_denial | 273/289 (94.5%) | 8/11 (72.7%) |
| lockbox_aggregate | 347/402 (86.3%) | 8/8 (100.0%) |
| missing_field | 103/134 (76.9%) | 3/4 (75.0%) |
| multi_claim_remit | 3300/3718 (88.8%) | 37/40 (92.5%) |
| multi_page_table | 640/808 (79.2%) | 0/0 |
| ocr_degraded | 238/254 (93.7%) | 1/2 (50.0%) |
| partial_pay | 403/423 (95.3%) | 3/4 (75.0%) |
| patient_resp | 81/81 (100.0%) | 0/0 |
| recoupment_cross_remit | 322/335 (96.1%) | 3/3 (100.0%) |
| reversal_correction | 143/143 (100.0%) | 1/1 (100.0%) |
| scan_heavy | 568/875 (64.9%) | 4/4 (100.0%) |
| scan_light | 438/553 (79.2%) | 8/9 (88.9%) |
| scan_medium | 282/379 (74.4%) | 2/7 (28.6%) |
| scanned | 1069/1502 (71.2%) | 10/16 (62.5%) |
| split_deposit | 126/194 (64.9%) | 0/0 |
| unapplied_cash | 200/208 (96.2%) | 6/6 (100.0%) |

| Field | Accuracy |
|---|---|
| claim.charge | 115/127 (90.6%) |
| claim.claim_adjustments | 119/127 (93.7%) |
| claim.dos_from | 115/127 (90.6%) |
| claim.line_count | 119/127 (93.7%) |
| claim.paid | 118/127 (92.9%) |
| claim.patient_acct | 118/127 (92.9%) |
| claim.patient_ctrl_no | 117/127 (92.1%) |
| claim.patient_resp | 112/127 (88.2%) |
| claim.status | 117/127 (92.1%) |
| line.adjustments | 305/371 (82.2%) |
| line.allowed | 322/371 (86.8%) |
| line.charge | 327/371 (88.1%) |
| line.cpt | 337/371 (90.8%) |
| line.modifiers | 321/371 (86.5%) |
| line.paid | 333/371 (89.8%) |
| line.units | 324/371 (87.3%) |
| plb.amount | 3/3 (100.0%) |
| plb.reason | 3/3 (100.0%) |
| plb.ref | 2/3 (66.7%) |
| remit.claim_count | 54/54 (100.0%) |
| remit.payee_npi | 52/54 (96.3%) |
| remit.payer_name | 53/54 (98.1%) |
| remit.payment_amount | 53/54 (98.1%) |
| remit.payment_date | 52/54 (96.3%) |
| remit.payment_method | 53/54 (98.1%) |
| remit.trace_number | 49/54 (90.7%) |

Provenance on model-extracted values: valid 1966/1966 (100.0%), uncited 4.

## 6. Cost and latency

Model cost $0.1049 over 54 documents ($0.0019 per document); tokens in 161732, out 177410. Latency: total 640.86s, mean per case 14.24s.

Narrative model cost $0.7212; total model cost $0.8260.

## 7. What was not tested

- Real X12 compliance: 835s are simplified and generated; no clearinghouse or payer variation beyond the scenarios.
- Real scans: paper remits are generated PDFs with a text layer; `ocr_degraded` varies layout, not pixels (R-11).
- Contracted-rate underpayment (EX11): on the cut line, not built.
- Human review: not built (no reviewer, resolution log or reason codes).
- Queue ranking is unit-tested, not scored here; the queue file and CFO report were not built.
- Holdout split: frozen until Phase 7; this run is dev only.
- Review narratives (step 7): graded only by the deterministic number check; cause, evidence and next step are not scored (the LLM judge, Phase 5, is on the cut line).
