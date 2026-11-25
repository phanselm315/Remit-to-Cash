# Risk Register

Likelihood and impact: H / M / L. Owner is who acts if it fires. Disposition: Open, Mitigated, Accepted, Closed.

| ID | Risk | L | I | Mitigation | Owner | Disposition |
|---|---|---|---|---|---|---|
| R-01 | Ground truth shares a bug with the pipeline, so a wrong answer scores as right. | M | H | `expected/` built from world objects with separate code; import-isolation test; truth invariants checked before any run; mutation tests on gates. | Build | Accepted with residual: the same build wrote the generator, expected outputs and pipeline, so the deterministic 835 path is a consistency check; paper extraction is the real measurement |
| R-02 | Domain inaccuracy (835 balancing, CARC usage, KX threshold behavior) undermines credibility with a healthcare reader. | M | H | Limit to three PT cases; state simulated rules in the README; Peter reviews the rule table at spec approval; cite public X12/CMS concepts only at the level used. | Peter | Open |
| R-03 | The headline reads as a generic extraction demo, not an FDPM workflow. | M | H | Lead README with the cash-application decision, dispositions, and false AUTO_CLEARs; extraction is one section. | Claude | Mitigated by spec |
| R-04 | Overclaiming: implying cash recovered, production use, or misdescribing the author's other work. | M | H | Claim limits in spec §1; release check compares README numbers to the release scorecard. | Claude, Peter | Mitigated: claim limits in README and CASE_STUDY; employer reference removed (D-028) |
| R-05 | Holdout leakage through prompts, few-shot examples, or repeated holdout runs. | M | H | Holdout seed separate; hook blocks reads/edits of holdout during Phases 1 to 6; second holdout run needs approval and is reported. | Build | Mitigated: one holdout run recorded; regrades never count (D-027) |
| R-06 | The model or orchestrator weakens a test or edits expected outputs to get PASS. | M | H | Hooks protect `expected/`, `golden/`, spec; "never" list in CLAUDE.md; verifier diffs those paths. | Build | Open |
| R-07 | Three days is not enough. | H | M | Cut line in spec §13; never cut validity of eval or gates. | Peter | Accepted |
| R-08 | Synthetic data resembles a real entity, or a real client name leaks in. | L | H | Invalid-by-construction IDs; deny-list scan; no material from client work enters this repo. | Build | Open |
| R-09 | API cost or rate limits stall iteration. | L | M | Haiku baseline, $20 cap, cached prompts, small golden set. | Build | Closed: $0.77 of the $20 cap spent |
| R-10 | Subset-sum deposit matching produces a false match. | M | M | Exact sums only, bounded to 8 items, ambiguity goes to REVIEW; dedicated adversarial cases. | Build | Open |
| R-11 | Paper PDF text layer differs from what a real scan produces, so extraction looks easier than reality. | H | M | Include `ocr_degraded` cases; README states the limit plainly. | Claude | Accepted, disclosed |
| R-12 | The local `remit-to-cash` folder sits inside the public Finance-Engineering clone and gets committed there by accident. | M | M | Move it out of that clone, or add it to that repo's `.gitignore`; clone the new repo as a sibling folder. | Peter | Closed: the project is its own repository |
| R-13 | The orchestrator marks a phase complete from its own narrative. | M | H | Phase exits are commands and exit codes in `BUILD_STATE.json`; independent verifier in Phase 7. | Build | Mitigated: phase exits recorded in BUILD_STATE.json; release gate in tools/release.py |
| R-14 | Windows-only failures (encoding, paths) in Peter's environment. | M | L | UTF-8 everywhere; pathlib; run once on Windows before release. | Build | Mitigated: built and released on Windows; LF line endings enforced |
