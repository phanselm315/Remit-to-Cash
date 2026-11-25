# Phase 7: holdout run and verifier reproduction

Release candidate 1 is commit `c404c4b` (main after PR #5). The holdout was run once, as `holdout-rc1`, with
narratives on, on 2026-11-25. It was generated with a separate seed and stayed frozen until this run. A second
holdout run needs Peter's approval (spec section 11).

## Results: holdout vs. dev run 003
Every number below comes from that run's `scorecard.json`. Dev and holdout are reported side by side and never
averaged together.

| Metric | Dev run 003 (30 cases, `2e5cff9`) | Holdout rc1 (18 cases, `c404c4b`) |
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
posting. G2 and G4 hold. This is the first holdout-only failure class, and Phase 8 discloses it.

**Cause (confirmed after the run).** When Phase 7 closed, the cause was recorded as a guess: the blank-column prompt
rule tuned on dev (D-025). On 2026-11-25, after the single run was complete, I read the saved raw model response
(`runs/holdout-rc1/raw/`). The guess was wrong. The case carries a vertical "COPY" watermark, and in the PDF text
layer one watermark letter landed inside the printed allowed amount. The line reached the model as
`10/14/2026 97110 GP 1 45.00 3Y7.53 37.53 CO-45 7.47`. The model read the charge, paid amount and adjustment
correctly and returned the allowed amount as blank, because `3Y7.53` is not a valid amount and the prompt says to
leave unreadable values blank. Code then raised EX12 (missing field) and dispositions sent the claim to REVIEW. Had
the model guessed 37.53, the cite check would have blocked it, since that string is not at that spot in the text
layer. The dev `ocr_degraded` cases use the same watermark, but there its letters only landed on otherwise empty
lines. Reading the raw response is analysis of the finished run; it changes no recorded result and is not a second
run.

## Verifier reproduction
- Fresh clone of the GitHub repo at `c404c4b` in a temporary folder outside the project, with its own virtual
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
  that independent pass. The independent pass below closes this caveat.

## Independent verifier (spec section 11, Phase 7)
On 2026-11-25 a fresh subagent ran the check. It was given only `BUILD_SPEC.md`, a clean clone at `0955cf5`
(outside the project folder, no `.env`, no API key in its environment), the saved `holdout-rc1` run files, and the
documented CLI regrade command. It was not told the build session's conclusions. The regrade path was enabled by
D-027, under Peter's recorded `holdout_regrade` approval.

- Command, run in the clone's own venv built from the pins:
  `env -u ANTHROPIC_API_KEY r2c eval --split holdout --run-id verify-holdout-rc1 --predictions <saved outputs>`.
  It exited 0 and made no API call. `BUILD_STATE.json` was not modified, so the regrade did not count as a holdout
  run.
- **Verdict: reproduced on every correctness measure.** These all match: gates (6/0/0), false AUTO_CLEARs (0),
  material (2/2, $0.00 missed), matching (54/54, 2/2, 19/19), exceptions, dispositions, every field-accuracy leaf,
  and `failures.jsonl` (0 differences).
- Differences, all expected for a regrade and none of them a correctness measure (18 of about 400 leaves):
  - run id, pipeline label, `mode`, and code commit (`c404c4b` vs. `0955cf5`);
  - grading-only latency;
  - narratives (SKIPPED in the regrade; recorded 18/18), with their cost removed from the total. Extraction cost
    and tokens match, but they are carried from the saved outputs.
- Checks:
  - The recorded `scorecard.md` has the same content as `render_markdown(scorecard.json)`; only the line endings
    differ (CRLF on disk, LF from the function).
  - The recorded dataset hash equals the clone's `golden/v1/manifest.json` holdout hash.
  - `c404c4b` is an ancestor of `0955cf5`, and between them `src/r2c` changed only in `cli.py` and
    `evaluation.py` (`mode`). Grading logic and prompt hashes are unchanged.
- Not reproducible from saved outputs: the pipeline itself and the model calls, latency, the 18 narratives and
  their number check, the actual model identities (the manifest reads them from config), and the LLM judge (not
  run).
- Follow-ups the verifier noted, for Phase 8 (all three resolved in Phase 8, with tests):
  - A regrade's `pipeline` label contains an absolute local path, including the Windows username. A release run
    must not carry it (privacy scan: local paths).
  - `pipeline_ran` reads True on a regrade; it means "some case produced output".
  - The regrade does not re-run the narrative number check on the saved `narratives.jsonl`.
