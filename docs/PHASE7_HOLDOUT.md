# Phase 7: holdout run and verifier reproduction

Release candidate 1 is commit `c86b2c2` (main after PR #5). The holdout was run once, as `holdout-rc1`, with
narratives on, on 2026-11-25. It was generated with a separate seed and stayed frozen until this run. A second
holdout run needs Peter's approval (spec section 11).

## Results: holdout vs. dev run 003
Every number below comes from that run's `scorecard.json`. Dev and holdout are reported side by side and never
averaged together.

| Metric | Dev run 003 (30 cases, `26916ba`) | Holdout rc1 (18 cases, `c86b2c2`) |
|---|---|---|
| Gates (PASS/FAIL/SKIPPED) | 6/0/0 | 6/0/0 |
| False AUTO_CLEARs | 0 ($0.00) | 0 ($0.00) |
| Material-exception recall (≥ $500) | 3/3, $0.00 missed | 2/2, $0.00 missed |
| Missed dollars, all exceptions | $0.00 | $0.00 |
| Exception precision | 35/35 | 22/23 |
| Exception recall | 35/35 | 22/22 |
| Dollars exact on detected exceptions | 35/35 | 22/22 |
| Item dispositions agree | 111/111 | 75/76 |
| Review burden, run vs. golden | 38/111 vs. 38/111 | 27/76 vs. 26/76 |
| Remit-to-claim P/R | 78/78, 78/78 | 54/54, 54/54 |
| Offset-to-claim P/R | 2/2, 2/2 | 2/2, 2/2 |
| Remit-to-deposit P/R | 28/28, 28/28 | 19/19, 19/19 |
| Field accuracy, all | 2625/2625 | 1869/1870 |
| Field accuracy, paper | 1502/1502 | 1104/1105 |
| Field accuracy, 835 | 1123/1123 | 765/765 |
| Provenance valid / uncited / filled | 1117/1117 / 0 / 0 | 817/817 / 0 / 0 |
| Narratives kept after the number check | 30/30 | 18/18 |
| Model cost (extraction + narratives) | $0.1525 | $0.0974 |

## Holdout failures (from the harness's `failures.jsonl`)
There was one root cause, which produced three failure rows. All three are in case hold-013 (`ocr_degraded`,
`multi_claim_remit`):

1. `field_mismatch`, `line.allowed` on line 4 of claim PCR00500758. Expected 37.53; predicted null. The extractor
   reported a printed allowed amount as missing.
2. `exception_spurious`, EX12 (missing field) on that line's `allowed`, with $45.00 at risk. The missing-field rule
   raised it.
3. `item_disposition_mismatch`: the claim payment went to REVIEW instead of AUTO_CLEAR.

The error is conservative. The value was left empty, nothing was filled, and the item went to a person, not to
posting. G2 and G4 hold. Likely cause, not verified: the prompt rule tuned on dev (D-025) tells the model to work out
which column is blank when a row prints fewer amounts than it has columns. On a degraded layout it may have judged a
printed allowed amount to be absent. Confirming this would mean reading the holdout raw response, which this phase
did not do. This is the first holdout-only failure class, and Phase 8 should disclose it.

## Verifier reproduction
- Fresh clone of the GitHub repo at `c86b2c2` in a temporary folder outside the project, with its own virtual
  environment built from the pins. The spec hash check passed. The clone had no `.env` and made no API calls.
- Input: the 18 saved per-case outputs (`runs/holdout-rc1/outputs/*.json`) as `--predictions`.
- Result: `scorecard.json` matches the original on `n_cases`, `dataset_sha256`, `gates`, `gate_summary`,
  `false_auto_clear`, `material`, `matching`, `exceptions`, `dispositions` and `fields`, with no differences.
  `failures.jsonl` is byte-identical. Extraction cost and tokens, recomputed from the saved usage rows, also match
  ($0.0303; 47,831 in, 51,029 out).
- Not reproduced: narratives. A predictions regrade has no narrator, so it reports narratives as SKIPPED. Their result
  (18/18) comes from `runs/holdout-rc1/narratives.jsonl`.
- Caveat: the spec calls for an independent verifier subagent that receives only the spec, the repo and the release
  command. This reproduction was done by the build session in a clean clone. It reproduces the numbers but is not
  that independent pass.
