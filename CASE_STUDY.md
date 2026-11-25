# Case study: a cash-application workflow where the model only does what code can check

## Why remittance-to-cash
A PE-backed rollup inherits a different billing process with every clinic it buys. The CFO and the sponsor keep asking
one question: is the cash we were told we were paid actually in the bank? I scoped the product to the decision behind
that question, the daily cash-application call. Propose for posting, send to a person, or block. A narrow decision
has a defensible right answer, so I could build the ground truth before any model ran.

## Why these three edge cases
Each one changes a cash decision, and each one is a place where a reconciliation looks finished when it isn't.
- **Recoupment across remits.** A payer claws back an old overpayment by shorting a new remit. Handled naively, the
  new claims look underpaid and the offset never ties back to the claim it belongs to.
- **Therapy-threshold denials without KX.** CARC 119 on a threshold payer with no KX modifier. These are rebill
  candidates. The system flags them and never adds the modifier.
- **Split and lockbox deposits.** One remit paid by two checks, or several checks landing as one bank line. The system
  matches many-to-one and one-to-many only when the amounts add up exactly one way. Anything ambiguous stays open for a
  person.

I left out clinical coding, the 8-minute rule and authorization logic. Each adds domain risk and tells you nothing
new about the cash decision.

## What the model is allowed to do
- It reads paper remittance PDFs and writes review narratives. That is the whole list.
- 835s go through a parser. Matching, balancing, exceptions and dispositions are rules. A rule miss defaults to
  REVIEW.
- Every extracted value cites where it is printed, and code checks that the cited span contains it. A value the
  document lacks stays empty. A value code cannot verify blocks the item.
- A narrative can use only numbers that appear in the exception's facts. Otherwise it is dropped, and the queue never
  depends on it.
- The system never posts, writes off, rebills or contacts a payer. AUTO_CLEAR means proposed for posting.

## What the numbers show
They show how this workflow scored on a frozen synthetic benchmark. The holdout ran once on the release candidate,
and an independent verifier reproduced its scorecard from saved outputs. Real remittances, scanned paper and real
payer variation are untested. So is narrative quality beyond "contains no unsupported number", because I cut the
judge. Dev turned out too easy to separate one version from another, since extraction was perfect on it. That makes
the holdout's one conservative miss, on a degraded layout, the most useful result in the project. The README reports
it next to everything else, in tables generated from the run scorecards.

## How I built it
I locked the spec, rules, tolerances and golden set before writing any pipeline code. Every phase had exit criteria
that a script checked and recorded in a state file. Changes to rules, ground truth, model choice, spend or the
holdout needed a recorded approval. The guardrails cost time. Pushes, deletions and one holdout verification step
were all refused until I recorded a decision. That was the intent.
