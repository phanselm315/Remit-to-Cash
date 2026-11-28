# Remit-to-Cash pilot: 60 days, one clinic group, nothing posted

**The question the pilot answers:** on your own remits and your own bank activity, how much of the daily
cash-application work can be proposed correctly, with no wrong item proposed for posting, and how much time does that
give back to your posters?

**What you get at the end:**
- A measured answer on your data.
- The review queue your team worked during the pilot.
- A go or no-go recommendation with the numbers behind it.

Nothing is posted, written off or sent to a payer at any point. Your team posts, as it does today.

## What exists today, plainly
- A reconciliation engine:
  - 835 remits are parsed in code.
  - Paper remits are read by a model, and every value it reads is checked in code against the page it came from.
  - Claims, deposits and exceptions are matched and balanced by fixed rules.
  - Each payment ends as AUTO_CLEAR, REVIEW or BLOCK.
- A ranked review queue and a review page:
  - The reviewer sees the source text behind every value and records approve, correct or reject with a reason code.
  - Each decision goes into a log that is never rewritten.
- Tested on a synthetic benchmark only:
  - No proposal for posting was ever wrong.
  - Every miss went to a person.
- Scanned and faxed remits are the weak point. Most go to review, and real payer scans have not been tested yet.

## Scope
| In | Out |
|---|---|
| One clinic group, one billing system, its top payers | Posting, write-offs, payer contact |
| 835s, paper and scanned EOBs, bank activity, claims export | Underpayment against contracted rates (phase 2) |
| Daily runs in shadow mode beside your posters | Changes to your billing system |

## Timeline
| Weeks | Work | Your time |
|---|---|---|
| 1 to 2 | Data request, BAA, field mapping. I sit with two posters through a close. | About 4 hours |
| 3 to 4 | Your poster labels 300 to 500 past remits. These become your test set, with a held-back part I never tune on. | About 2 days |
| 5 to 8 | Daily shadow runs. Your team works the review queue next to its normal process. | About 15 minutes a day |
| 9 | One run on the held-back set. Results, recommendation, decision. | 1 hour |

## Data request
- One month of 835 files and paper or scanned EOBs.
- Bank activity for the same accounts: BAI2 or portal exports, plus lockbox detail.
- The claims ledger export.
- Your payer list, and how posters handle denials and recoupments today.

## How it is judged (agreed before the first run)
- **Gate:** zero wrong proposals for posting on the held-back set. One wrong proposal ends the pilot at "not yet".
- **Measures:**
  - the share of items proposed for posting;
  - minutes per remit tie-out, before and after;
  - unapplied cash at month end;
  - how often reviewers changed what the system proposed, and why (from the reason codes).
- If the gate holds, AUTO_CLEAR starts narrow, limited to the payment types that stayed clean, and widens only as
  the record supports it.

## Security and data handling
- A BAA between us, and zero-data-retention terms with the model provider, before any data moves.
- Data stays in an environment you approve, encrypted, with access limited to named people.
- Every run keeps a record of the code, model and prompt versions it used.
- I hand back or destroy all data at the end, and you get written confirmation.

## What I need from you to start
1. A named owner on your side (controller or revenue cycle lead).
2. The BAA signed and the data request filled.
3. Two posters' time for the sit-along in week 1.
