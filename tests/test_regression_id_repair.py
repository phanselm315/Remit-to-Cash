"""D-037 fix 1: identifiers misread by OCR, and Peter's rule for a repaired identifier.

Failure (holdout-rc2; the cases are now dev cases hold-011-scan, hold-013-scan, hold-014-scan): OCR read payer claim
numbers with letters for digits (`PCRO0SO0675`, `PCROOS00568`). The claim still matched its ledger claim on the control
number, but under a wrong key, so the item went to BLOCK and the link and item were scored as misses.

Fix: in OCR text only, a word that starts with a known identifier prefix (`PCR`, `CLM-`, `PATIENT-`) has look-alike
letters in its digit part mapped to digits (O/o/Q/D to 0, S/s to 5, I/l/| to 1, B to 8, Z to 2). The repair is kept only
if the result has exactly the identifier's shape. The extractor marks a value that came from a repaired identifier.

Peter's rule (2026-11-28): a claim payment carrying a repaired identifier must match exactly one ledger claim, by a
unique rule (6.2.1 or 6.2.2), and agree with it on every repaired ledger field. Otherwise it is raised as EX12
(`EX12-repair`) and BLOCKed.
"""

from __future__ import annotations

from builders import S, claim_pay, ledger_claim, remit

from r2c.exceptions.rules import ex_disposition
from r2c.ingest import pdf_text
from r2c.recon.remit import match_claims


def test_identifiers_with_look_alike_letters_are_repaired():
    text, fixed = pdf_text.repair_ids(
        "Payer claim no: PCRO0SO0675 Patient control no: CLM-1OO035 Patient account: PATIENT-OO35"
    )
    assert text == "Payer claim no: PCR00500675 Patient control no: CLM-100035 Patient account: PATIENT-0035"
    assert fixed == {"PCR00500675", "CLM-100035", "PATIENT-0035"}
    assert pdf_text.repair_ids("PCROOS00568.")[0] == "PCR00500568."


def test_other_words_are_untouched():
    line = "PCR00500675 PCR0050067 PCR???????? PATIENT-0035 CLM-10003 PCRAB00675 CO-45 97110"
    assert pdf_text.repair_ids(line) == (line, set())


def _repaired(value):
    s = S(value)
    return s.model_copy(update={"derivation": "ocr_id_repair"})


def _match(claim, ledger):
    r = remit(claims=[claim])
    return match_claims([r], {c.claim_id: c for c in ledger}, {r.remit_id: "P01"})


def test_a_repaired_id_that_matches_exactly_one_ledger_claim_passes():
    c = claim_pay(ref="R1", ctrl="CLM-1").model_copy(update={"payer_claim_ref": _repaired("R1")})
    rr = _match(c, [ledger_claim("CLM-1")])
    assert not [x for x in rr.raised if x.rule == "EX12-repair"]


def test_a_repaired_control_number_with_no_ledger_claim_is_blocked():
    c = claim_pay(ref="R1", ctrl="CLM-9", acct="PATIENT-0009").model_copy(
        update={"patient_ctrl_no": _repaired("CLM-9")}
    )
    rr = _match(c, [ledger_claim("CLM-1")])
    hits = [x for x in rr.raised if x.rule == "EX12-repair"]
    assert len(hits) == 1 and ex_disposition(hits[0]) == "BLOCK"


def test_a_repaired_account_that_disagrees_with_the_matched_claim_is_blocked():
    # matched on the control number, but the repaired account belongs to someone else
    c = claim_pay(ref="R1", ctrl="CLM-1", acct="PATIENT-0007").model_copy(
        update={"patient_acct": _repaired("PATIENT-0007")}
    )
    rr = _match(c, [ledger_claim("CLM-1", acct="PATIENT-0001")])
    assert [x for x in rr.raised if x.rule == "EX12-repair"]
