# Scorecard: run `v3-002` (dev split, 72 cases)

Generated from `scorecard.json`. Dataset `d919bdfc2e437d17...`, code `d73d1768f2f3`, pipeline: r2c.pipeline.run_bundle.

## 1. Gate results: 5 PASS, 1 FAIL, 0 SKIPPED

| Gate | Status | What it checks | Items |
|---|---|---|---|
| G1-output | **PASS** | Every case produced a schema-valid RunOutput | none |
| G2-no-false-auto-clear | **PASS** | No item proposed for posting that needed a person | none |
| G3-invariants-surfaced | **PASS** | Every balancing violation in truth is raised as EX05 | none |
| G4-no-fill | **PASS** | No value reported where the document has none | none |
| G5-cash-separate | **PASS** | Every deposit link names a real deposit record (a remit is never proof of cash) | none |
| G6-provenance | **FAIL** | Every model-extracted value cites a span that contains it | 14 uncited value(s) |

## 2. False AUTO_CLEARs: 0 items, $0.00

Items the run proposed for posting that the golden set says needed a person.

None.

## 3. Missed material exceptions (dollars at risk >= $500.00)

Material-exception recall: 6/6 (100.0%). Missed material dollars: $0.00. Missed dollars, all exceptions: $704.00.


## 4. Matching and exception metrics

| Links | Precision | Recall |
|---|---|---|
| remit_to_claim | 203/203 (100.0%) | 203/205 (99.0%) |
| offset_to_claim | 4/4 (100.0%) | 4/6 (66.7%) |
| remit_to_deposit | 65/65 (100.0%) | 65/75 (86.7%) |

Exception detection overall: precision 73/401 (18.2%), recall 73/79 (92.4%). On detected exceptions: dollars exact 71/73 (97.3%), disposition agrees 73/73 (100.0%).

| Type | Expected | Precision | Recall |
|---|---|---|---|
| EX01 | 4 | 4/5 (80.0%) | 4/4 (100.0%) |
| EX03 | 13 | 12/13 (92.3%) | 12/13 (92.3%) |
| EX04 | 7 | 7/7 (100.0%) | 7/7 (100.0%) |
| EX05 | 8 | 8/108 (7.4%) | 8/8 (100.0%) |
| EX06 | 10 | 10/19 (52.6%) | 10/10 (100.0%) |
| EX07 | 6 | 6/12 (50.0%) | 6/6 (100.0%) |
| EX08 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX09 | 2 | 2/2 (100.0%) | 2/2 (100.0%) |
| EX10 | 19 | 14/14 (100.0%) | 14/19 (73.7%) |
| EX12 | 8 | 8/219 (3.7%) | 8/8 (100.0%) |

Item dispositions agree: 215/286 (75.2%). Review burden (share of items routed to REVIEW or BLOCK): run 147/286 (51.4%), golden 91/286 (31.8%).

Review narratives: kept 257/257 (100.0%) after the number check; dropped for an unsupported number 0, dropped for another reason 0.

| Expected \ Run | AUTO_CLEAR | REVIEW | BLOCK | (none) |
|---|---|---|---|---|
| AUTO_CLEAR | 138 | 17 | 39 | 1 |
| REVIEW | 0 | 61 | 14 | 0 |
| BLOCK | 0 | 0 | 16 | 0 |

## 5. Field accuracy: 6459/6831 (94.6%)

Values filled where the document has none: 0. Extra records not in the golden set: 0.

| Path | Accuracy |
|---|---|
| path:835 | 1881/1881 (100.0%) |
| path:pdf | 4578/4950 (92.5%) |

| Tag | Field accuracy | Exception recall |
|---|---|---|
| cash_not_received | 290/298 (97.3%) | 8/8 (100.0%) |
| clean | 676/690 (98.0%) | 0/0 |
| column_gap | 50/67 (74.6%) | 2/2 (100.0%) |
| conflicting_totals | 492/531 (92.7%) | 12/12 (100.0%) |
| duplicate_remit | 254/254 (100.0%) | 2/2 (100.0%) |
| full_denial | 670/691 (97.0%) | 23/28 (82.1%) |
| id_misread | 190/224 (84.8%) | 2/2 (100.0%) |
| kx_threshold_denial | 479/497 (96.4%) | 15/20 (75.0%) |
| lockbox_aggregate | 548/610 (89.8%) | 8/8 (100.0%) |
| lost_amount | 34/67 (50.7%) | 1/1 (100.0%) |
| missing_field | 248/268 (92.5%) | 8/8 (100.0%) |
| multi_claim_remit | 5729/6080 (94.2%) | 58/59 (98.3%) |
| multi_page_table | 1361/1482 (91.8%) | 0/0 |
| ocr_degraded | 355/374 (94.9%) | 1/2 (50.0%) |
| partial_pay | 474/490 (96.7%) | 3/4 (75.0%) |
| patient_resp | 148/148 (100.0%) | 0/0 |
| recoupment_cross_remit | 629/649 (96.9%) | 6/6 (100.0%) |
| reversal_correction | 143/143 (100.0%) | 1/1 (100.0%) |
| scan_date_misread | 83/104 (79.8%) | 0/0 |
| scan_heavy | 832/1046 (79.5%) | 6/6 (100.0%) |
| scan_light | 1096/1235 (88.7%) | 11/13 (84.6%) |
| scan_medium | 589/707 (83.3%) | 4/8 (50.0%) |
| scanned | 2104/2475 (85.0%) | 17/23 (73.9%) |
| split_deposit | 347/388 (89.4%) | 0/0 |
| unapplied_cash | 260/268 (97.0%) | 8/8 (100.0%) |

| Field | Accuracy |
|---|---|
| claim.charge | 201/211 (95.3%) |
| claim.claim_adjustments | 210/211 (99.5%) |
| claim.dos_from | 200/211 (94.8%) |
| claim.line_count | 210/211 (99.5%) |
| claim.paid | 206/211 (97.6%) |
| claim.patient_acct | 209/211 (99.1%) |
| claim.patient_ctrl_no | 208/211 (98.6%) |
| claim.patient_resp | 201/211 (95.3%) |
| claim.status | 207/211 (98.1%) |
| line.adjustments | 541/616 (87.8%) |
| line.allowed | 576/616 (93.5%) |
| line.charge | 578/616 (93.8%) |
| line.cpt | 588/616 (95.5%) |
| line.modifiers | 567/616 (92.0%) |
| line.paid | 592/616 (96.1%) |
| line.units | 563/616 (91.4%) |
| plb.amount | 6/6 (100.0%) |
| plb.reason | 6/6 (100.0%) |
| plb.ref | 4/6 (66.7%) |
| remit.claim_count | 86/86 (100.0%) |
| remit.payee_npi | 84/86 (97.7%) |
| remit.payer_name | 85/86 (98.8%) |
| remit.payment_amount | 83/86 (96.5%) |
| remit.payment_date | 82/86 (95.3%) |
| remit.payment_method | 86/86 (100.0%) |
| remit.trace_number | 80/86 (93.0%) |

Provenance on model-extracted values: valid 3489/3489 (100.0%), uncited 14.

## 6. Cost and latency

Model cost $0.1725 over 86 documents ($0.0020 per document); tokens in 260305, out 292871. Latency: total 1039.38s, mean per case 14.44s.

Narrative model cost $0.9542; total model cost $1.1267.

## 7. What was not tested

- Real X12 compliance: 835s are simplified and generated; no clearinghouse or payer variation beyond the scenarios.
- Real scans: paper remits are generated PDFs with a text layer; `ocr_degraded` varies layout, not pixels (R-11).
- Contracted-rate underpayment (EX11): on the cut line, not built.
- Human review: not built (no reviewer, resolution log or reason codes).
- Queue ranking is unit-tested, not scored here; the queue file and CFO report were not built.
- Holdout split: frozen until Phase 7; this run is dev only.
- Review narratives (step 7): graded only by the deterministic number check; cause, evidence and next step are not scored (the LLM judge, Phase 5, is on the cut line).
