# Remit-to-Cash

A governed remittance-to-cash reconciliation and exception workflow for a fictional, PE-backed physical therapy
rollup. It comes with a versioned golden set, a deterministic evaluation harness, and a gated build. Everything is
synthetic: no PHI, and no real payers, providers, patients or client data.

**What the results can support.** On a frozen synthetic benchmark, the workflow produced the measured scores,
failures and gate results below, and the commands at the end reproduce them. They are not evidence of cash
recovered, days in A/R, production use, or regulatory status ([`BUILD_SPEC.md`](./BUILD_SPEC.md) section 1).

This project supplements, and does not describe, an Office of the CFO skill suite I helped design at my current
consulting firm, which is mostly in production.

## The problem and the decision
A rollup buys clinics faster than it standardizes billing. Each month the CFO asks: is the cash we were told we
were paid actually in the bank, and where it isn't, why, and who is fixing it? The system supports one decision,
the **daily cash-application decision**. For each claim payment and each deposit, it proposes one of three
outcomes:
- AUTO_CLEAR: proposed for posting; a person still posts.
- REVIEW: a person must look first.
- BLOCK: it must not be posted.

Its secondary output is a ranked exception queue for the CFO, ordered by dollars and age.

## How it works
| Step | Who does it | Control |
|---|---|---|
| Parse 835 remittances | Deterministic parser | Balancing rules R1 to R4 at $0.00 tolerance |
| Read paper remittance PDFs | `claude-haiku-5-5`, structured output | Each value cites a line and a quote on the page; code resolves the quote to character offsets and checks the value is in the span. A missing value stays empty; a failed cite is BLOCK |
| Match remits to claims | Deterministic rules | Exact matches first; fallback matches always go to REVIEW |
| Match remits to bank deposits | Deterministic rules, kept separate from the remit match | An 835 payment is never proof of a deposit; split and lockbox deposits only on a unique exact solution |
| Exceptions and dispositions | Rule table (EX01 to EX12) | Dispositions come from rules, never from a model; a rule miss defaults to REVIEW |
| Review narratives | `claude-sonnet-5-5` | Written only from the exception's facts; any number not in the facts drops the narrative, and the item stays queued |

The system never posts cash, writes anything off, adds a modifier, rebills, or contacts a payer.

## Key decisions
- One decision supported, not general document extraction (D-001). Remittance and cash reconciliation are kept
  apart in code, data and reporting (D-004).
- Three PT edge cases, each of which changes a cash decision: recoupment across remits, therapy-threshold (KX)
  denials, and split or lockbox deposits (D-005).
- The model reads paper remits only; 835s are parsed deterministically (D-019). Provenance comes from text-layer
  offsets verified in code (D-012, D-025, D-026).
- No target accuracy numbers anywhere (D-006). Spend capped at $20 for the whole build (D-008).
- The LLM judge was cut, first on the cut line. Narratives are graded only by the deterministic number check
  (D-009).

## How it was evaluated
- Golden set v1 has 48 cases: half 835s and half paper PDFs, split 30 dev and 18 holdout. The holdout uses a separate
  seed. Expected outputs are derived from the synthetic world by independent code that cannot import the pipeline
  (tests enforce this). Each PT edge case and each exception type appears in both splits.
- Gates: G1 every case produced valid output; G2 no false AUTO_CLEAR; G3 every balancing violation surfaced; G4
  no value filled where the document has none; G5 every deposit link names a real deposit; G6 every model-extracted
  value cites a span that contains it.
- The holdout stayed frozen until Phase 7, then ran once on release candidate `c86b2c2`. A fresh verifier agent,
  given only the spec, a clean clone and the saved outputs, reproduced its scorecard without model calls
  ([`docs/PHASE7_HOLDOUT.md`](./docs/PHASE7_HOLDOUT.md)).

## Results
Generated from [`runs/release/`](./runs/release/) scorecards by `r2c report --compare`. `tools/release.py` fails
if these blocks differ from the scorecards.

<!-- r2c:begin headline -->
- **Holdout, single run** (`holdout-rc1`, 18 cases): gates 6 PASS / 0 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 2/2 (missed $0.00); exception precision 22/23, recall 22/22; paper-remit field accuracy 1104/1105; cited values valid 817/817; narratives kept 18/18.
- **Dev, release run** (`release/dev`, 30 cases): gates 6 PASS / 0 FAIL / 0 SKIPPED; false AUTO_CLEARs 0; material-exception recall 3/3 (missed $0.00); exception precision 35/35, recall 35/35; paper-remit field accuracy 1502/1502; cited values valid 1117/1117; narratives kept 30/30.
- **Model spend for the whole build**: $0.77 over 250 calls (extraction $0.26, narratives $0.51) against a $20 cap.
<!-- r2c:end headline -->

### Version over version
Dev and holdout rows are separate runs on separate splits and are never averaged together.

<!-- r2c:begin versions -->
| Version | Split | Change (failure it targeted) | False AUTO_CLEARs | Material recall | Missed $ | Remit-claim P | Remit-claim R | Remit-deposit P | Remit-deposit R | Exception P | Exception R | Field accuracy | Model cost / doc (incl. narratives) | Latency / case |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v1 baseline (`001`) | dev | Haiku reads paper remits with code-verified cites; deterministic 835 path, recon and rules | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0012 | 8.1s |
| v1 + narratives (`002`) | dev | review narratives added (not a targeted fix); this run surfaced the modifier-cite false alarms | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/37 | 35/35 | 2625/2625 | $0.0044 | 7.7s |
| v2 (fix 1) (`003`) | dev | modifier cites verified on the printed value, whole tokens (D-026), targeting the false alarms ([regression](tests/test_regression_modifier_cites.py)) | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0044 | 7.7s |
| v2 release run (`release/dev`) | dev | release candidate pipeline (unchanged since c86b2c2); harness and tooling changes only | 0 ($0.00) | 3/3 | $0.00 | 78/78 | 78/78 | 28/28 | 28/28 | 35/35 | 35/35 | 2625/2625 | $0.0044 | 7.6s |
| v2 holdout, single run (`holdout-rc1`) | holdout | none: the frozen holdout, run once on release candidate c86b2c2 | 0 ($0.00) | 2/2 | $0.00 | 54/54 | 54/54 | 19/19 | 19/19 | 22/23 | 22/22 | 1869/1870 | $0.0046 | 8.9s |
<!-- r2c:end versions -->

### By difficulty tag
<!-- r2c:begin tags -->
| Tag | v1 baseline (dev) | v1 + narratives (dev) | v2 (fix 1) (dev) | v2 release run (dev) | v2 holdout, single run (holdout) |
|---|---|---|---|---|---|
| cash_not_received | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 164/164; exc. recall 4/4 | fields 67/67; exc. recall 2/2 |
| clean | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 293/293; exc. recall 0/0 | fields 180/180; exc. recall 0/0 |
| conflicting_totals | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 187/187; exc. recall 4/4 | fields 238/238; exc. recall 6/6 |
| duplicate_remit | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 120/120; exc. recall 1/1 | fields 134/134; exc. recall 1/1 |
| full_denial | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 282/282; exc. recall 12/12 | fields 187/187; exc. recall 9/9 |
| kx_threshold_denial | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 215/215; exc. recall 8/8 | fields 120/120; exc. recall 6/6 |
| lockbox_aggregate | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 201/201; exc. recall 4/4 | fields 111/111; exc. recall 0/0 |
| missing_field | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 | fields 67/67; exc. recall 2/2 |
| multi_claim_remit | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 2320/2320; exc. recall 27/27 | fields 1668/1669; exc. recall 16/16 |
| multi_page_table | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 404/404; exc. recall 0/0 | fields 427/427; exc. recall 0/0 |
| ocr_degraded | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 127/127; exc. recall 1/1 | fields 80/81; exc. recall 0/0 |
| partial_pay | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 289/289; exc. recall 3/3 | fields 53/53; exc. recall 0/0 |
| patient_resp | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 81/81; exc. recall 0/0 | fields 53/53; exc. recall 0/0 |
| recoupment_cross_remit | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 221/221; exc. recall 2/2 | fields 228/228; exc. recall 2/2 |
| reversal_correction | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | fields 143/143; exc. recall 1/1 | not in split |
| split_deposit | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 | fields 97/97; exc. recall 0/0 |
| unapplied_cash | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 134/134; exc. recall 4/4 | fields 67/67; exc. recall 2/2 |
<!-- r2c:end tags -->

## Failures and what changed
- **Modifier cites (fixed).** In one dev run the model quoted only `GP` for a row printing `GP 59`. The values
  were right, but the cite check raised two spurious BLOCKs. Fix 1 has code locate the printed value on the cited
  line and require every modifier as a whole token, which is stricter than before (D-026). Its regression test
  fails on the commit before the fix.
- **A modifier carried onto the wrong row (caught, not fixed).** Seen in a diagnostic call, never in a scored run.
  The cite check blocked it.
- **Holdout miss (open).** In one degraded-layout holdout case, the extractor reported a printed allowed amount as
  missing. The item went to REVIEW instead of AUTO_CLEAR: conservative, with nothing filled and nothing
  auto-cleared. A likely cause is one prompt rule written after reading a dev PDF (blank-column handling, D-025).
  Fixing it needs a new release candidate and a second holdout run, which needs approval.
- The dev set did not discriminate: field accuracy was perfect on dev in every run. The holdout is the honest
  measure. Failure taxonomy: [`docs/FAILURE_TAXONOMY.md`](./docs/FAILURE_TAXONOMY.md).

## Controls and review boundaries
- Phases complete only when `tools/check_all.py` records their exit commands in `BUILD_STATE.json`.
- Hooks block edits to the spec, ground truth and the holdout without an approval record.
- The holdout CLI allows one pipeline run per release candidate. Regrades of saved outputs are allowed only after
  a recorded run, with recorded approval, and are never counted as a run (D-027).
- Every model call is priced into a ledger. A call whose worst case would cross the cap is refused before it is
  sent.
- Raw model responses are kept per run for diagnosis.

## Limitations and what was not tested
- Synthetic data. 835s are simplified and generated; there are no real X12 compliance or clearinghouse variations.
- Paper remits are generated PDFs with a text layer. `ocr_degraded` varies the layout, not the pixels; scanned
  remits without a text layer are refused (no OCR).
- Narratives are graded only for unsupported numbers. Whether each states the right cause and next step is not
  scored; the judge was cut.
- Underpayment against contracted rates (EX11) was not built. Human review is simulated.
- A single holdout run, on a small holdout split. Run-to-run variance was measured on dev only.
- An earlier holdout reproduction was done by the build session itself before the independent verifier ran. Both
  are recorded.

## Lessons
- Verifying citations in code was cheap and caught real errors. It also produced false alarms, which became the one
  targeted fix.
- A perfect dev score said more about the dev set than about the extractor. The single holdout miss came from a
  layout the dev set never exercised.
- Gates and approval records slowed several steps, including pushes and holdout access. They also stopped a second
  holdout run, and stopped guard workarounds from being used without an explicit decision.

## Reproduce
```
uv venv --python 3.12 .venv && uv pip install -e ".[dev]"
python tools/check_all.py --spec-hash
pytest -q
r2c eval --split dev --run-id my-regrade --predictions runs/release/dev/outputs
python tools/release.py
```
These run without an API key. A fresh pipeline run (`r2c eval --split dev --run-id <id>`) needs `ANTHROPIC_API_KEY`
and costs cents. Spec: [`BUILD_SPEC.md`](./BUILD_SPEC.md). Decisions: [`DECISIONS.md`](./DECISIONS.md). Case
study: [`CASE_STUDY.md`](./CASE_STUDY.md).
