"""D-037 fix 4: claims whose payer claim number cannot be read.

Failure (v2 dev run v2-006, case dev-020-scan): two claims on one remit had unreadable payer claim numbers, and both
were keyed `<remit>|None`. They merged into one claim payment item. Their exceptions could not be told apart, so the
release gate's narrative recheck dropped 4 of 195 narratives.

Fix: a claim with no payer claim number is keyed by its position on the remit, `<remit>|?<n>`. This keeps the items
apart. It does not let the grader pair them with expected items, which are keyed by the real number.
"""

from __future__ import annotations

from builders import claim_pay, ledger_claim, remit

from r2c.recon.common import cp_key
from r2c.recon.remit import match_claims


def test_unreadable_payer_claim_numbers_get_positional_keys():
    a = claim_pay(ref=None, ctrl="CLM-1")
    b = claim_pay(ref=None, ctrl="CLM-2", acct="PATIENT-0002")
    r = remit(claims=[a, b])
    assert [cp_key(r, c) for c in r.claims] == ["r1|?1", "r1|?2"]


def test_two_unreadable_claims_stay_two_items():
    r = remit(claims=[claim_pay(ref=None, ctrl="CLM-1"), claim_pay(ref=None, ctrl="CLM-2", acct="PATIENT-0002")])
    ledger = {"CLM-1": ledger_claim("CLM-1"), "CLM-2": ledger_claim("CLM-2", acct="PATIENT-0002")}
    rr = match_claims([r], ledger, {"r1": "P01"})
    assert rr.matched_claim == {"r1|?1": "CLM-1", "r1|?2": "CLM-2"}


def test_a_readable_number_keeps_its_key():
    r = remit(claims=[claim_pay(ref="PCR00000001")])
    assert cp_key(r, r.claims[0]) == "r1|PCR00000001"
