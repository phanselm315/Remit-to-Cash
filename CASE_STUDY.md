# Case study: scoping a cash-application workflow where the model does only what it can be checked on

## Why remittance-to-cash
A PE-backed rollup inherits a different billing process with every clinic it buys. The question the CFO and the
sponsor keep asking is concrete and recurring: is the cash we were told we were paid actually in the bank? I
scoped the product to the decision behind that question, the daily cash-application call (propose for posting,
send to a person, or block), rather than to "document extraction". A narrow decision has a defensible right answer,
so ground truth can be built before any model runs. A broad one gives a demo.

## Why these three edge cases
Each of the three changes a cash decision, and each is a place where a reconciliation can look done when it isn't:
- **Recoupment across remits.** A payer claws back an old overpayment by shorting a new remit. Treated naively, the
  new claims look underpaid, and the offset is never tied back to the claim it belongs to.
- **Therapy-threshold denials without KX.** These are rebill candidates. The system flags them and never adds the
  modifier.
- **Split and lockbox deposits.** One remit paid by two checks, or several checks in one bank line. The system
  matches many-to-one and one-to-many only when exactly one exact solution exists. Otherwise it leaves the items
  open for a person rather than guessing.

Clinical coding, the 8-minute rule and authorization logic were deliberately left out. They add domain risk without
adding evidence about the cash decision.

## What the model is and is not allowed to do
- The model reads paper remittance PDFs and writes review narratives. Nothing else.
- 835s are parsed deterministically. Matching, balancing, exceptions and dispositions are rules. A rule miss
  defaults to REVIEW, never to AUTO_CLEAR.
- Every extracted value must cite where it is printed. Code, not the model, checks that the cited span contains it.
  A value the document lacks stays empty. A value that cannot be verified blocks the item.
- A narrative may use only numbers that appear in the exception's facts; otherwise it is dropped. The queue never
  depends on a narrative.
- The system never posts, writes off, rebills, or contacts a payer. AUTO_CLEAR means "proposed for posting".

## What the numbers do and do not show
They show how this workflow scored on a frozen synthetic benchmark. The holdout was run once on the release
candidate, and an independent verifier reproduced its scorecard from saved outputs. They do not show performance on
real remittances, scanned paper, or real payer variation. They do not show that the narratives are good beyond
"contains no unsupported number", because the LLM judge was cut. The dev set turned out not to discriminate:
extraction was perfect on it. So the holdout's single conservative miss, on a degraded layout, is the most
informative result in the project. The README's tables report it alongside everything else, generated from the run
scorecards.

## How it was built
The spec, rules, tolerances and golden set were locked before any pipeline code existed. Every phase had
machine-checked exit criteria recorded in a state file. Changes to rules, ground truth, model choice, spend or the
holdout needed a recorded approval. The guardrails cost time: pushes, deletions and one holdout verification step
were refused until an explicit decision was recorded. That is the point of having them.
