# Decisions

Each entry: decision, rationale, who decided, reversibility. **Open** entries need Peter. Changes after the spec locks are appended, never rewritten.

| ID | Decision | Rationale | Decided by | Reversible |
|---|---|---|---|---|
| D-001 | Framing: PT rollup **remittance-to-cash reconciliation and exception management**, not general medical document extraction or denial intelligence. | Supports one operating decision (can this cash be proposed for posting), has defensible synthetic ground truth, fits 3 days. Extraction alone looks like a generic demo; denial intelligence needs payer policy and clinical depth that can't be verified synthetically. | Claude, following the ChatGPT review and coordinator brief | Yes, before Phase 1 |
| D-002 | The revised planning prompt was used as the brief and the spec was drafted directly, instead of running it in a separate planning chat. | Saves a round trip; the prompt's required sections all map to spec sections. | Coordinator, Claude | n/a |
| D-003 | Spec capped at about 10 pages. | Readable in one sitting by Peter and by an interviewer; detail goes in code and tests. | Coordinator | Yes |
| D-004 | Remittance reconciliation and bank (cash) reconciliation are separate modules, outputs, and scorecard sections. An 835 payment is never proof of a deposit. | The most common way a reconciliation looks proven when it isn't. | Coordinator, Claude | No (core control) |
| D-005 | PT-specific edge cases limited to three: recoupment across remits, KX/threshold denials, split and aggregated deposits. 8-minute rule, plan-of-care, and authorization logic deferred. | Each of the three changes a cash-application decision. More would add domain risk without adding evidence. | Coordinator, Claude | Yes |
| D-006 | No target accuracy numbers anywhere. The 68% → 94% figures in the earlier draft are dropped. | Results are reported as measured, including negative ones. | Peter (original prompt), coordinator | No |
| D-007 | Models: extraction baseline `claude-haiku-5-5`; one candidate iteration is moving extraction to `claude-sonnet-5-5`; narratives `claude-sonnet-5-5`; judge `claude-opus-5-5` (a different model from the extractor). All are config values recorded in each run manifest. | Matches Peter's existing convention (Haiku for extraction, Sonnet for reasoning) and makes "did a bigger model help" a measured question, not an assumption. | Claude | Yes, by config |
| D-008 | API spend cap for the full build: **$20**, tracked in `costs.json`; exceeding it needs approval. Runs on a dedicated key with its own spend limit. | At 48 cases a dev run should cost well under a dollar on Haiku; $20 covers iteration, and the judge is first on the cut line if spend runs high. | Peter, 2026-11-24 | Yes |
| D-009 | LLM judge on the cut line from day one; it scores narratives only and never overrides a deterministic result. | The judge is the least load-bearing part of the evidence. | Coordinator | Yes |
| D-010 | Golden set: 48 cases (24 835, 24 paper PDF), 30 dev / 18 holdout, separate holdout seed. | Large enough to cover each exception type in both splits; small enough to spot-check by hand. | Claude | Yes, before Phase 1 |
| D-011 | Material-exception reporting cut: dollars at risk ≥ $500. A reporting line, not a pass/fail target. | A missed large recoupment should be visible even when ordinary fields score well. | Claude | Yes |
| D-012 | Provenance via PDF text-layer character offsets verified by code, not the API's citations feature. | The API's citations can't be combined with structured output; offsets plus a substring check give both. | Claude | Yes |
| D-013 | Approval posture: balanced (§11 of the spec). | Peter wants to approve only consequential items. | Peter (original prompt) | Yes |
| D-014 | Repository: `phanselm315/remit-to-cash`, **private** until the release gate passes, then public with Peter's approval. Finance-Engineering gets a project row at release, nothing before. | Keeps drafts out of public view without blocking work. | Coordinator, Peter | Yes |
| D-015 | Local working folder on Peter's machine renamed to `remit-to-cash` (it sits, untracked, inside the Finance-Engineering clone). | Peter's request. See R-12 for the risk of it being committed there. | Peter | Yes |
| D-016 | Python 3.12, pydantic v2, no database, JSON/CSV files, `Decimal` money. | Smallest dependency surface for a 3-day build. | Claude | Yes |
| D-018 | Public README refers to the current firm generically ("an Office of the CFO skill suite I helped design at my current consulting firm, mostly in production"); no firm name, no client detail. | Accuracy without exposing employer or client information. | Peter, 2026-11-24 | Yes |
| D-019 | The model reads paper remits only; 835s are parsed deterministically. | An LLM on structured X12 adds risk and no evidence. | Peter, 2026-11-24 | Yes |
| D-020 | README carries a generated version-over-version comparison table (baseline, each targeted change, holdout), measured numbers only, by tag, with numerators and denominators. | Shows the iteration loop as evidence, which is the idea from the original healthcare draft, without its placeholder figures. | Peter, 2026-11-24 | Yes |
| D-017 | Synthetic identifiers deliberately invalid (NPIs fail the check digit, unassigned TIN prefix, no patient names). | Makes accidental resemblance to a real entity detectable by a test. | Claude | Yes |

## Resolved questions

Q-1 (firm naming) → D-018. Q-2 (model reads paper remits only) → D-019. Q-3 (spend cap) → D-008 at $20. All answered by Peter on 2026-11-24.
