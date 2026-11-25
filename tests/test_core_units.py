"""Unit tests for the deterministic core (spec sections 6 and 7). Calls go through module attributes so the
mutation tests in test_pipeline_835.py can patch them."""

import datetime as dt
import shutil
from pathlib import Path

import pytest
from builders import D, claim_pay, deposit, ledger_claim, line, remit

import r2c.exceptions.rules as rules
import r2c.recon.cash as cash
import r2c.recon.invariants as inv
import r2c.recon.remit as rm
from r2c.ingest.inventory import InventoryError, take_inventory
from r2c.ingest.tables import payer_hint
from r2c.recon.common import bdays

AS_OF = dt.date(2026, 11, 20)
P = {"r1": "P01", "r2": "P01", "r3": "P04", "c1": "P04", "c2": "P04", "c3": "P05"}


# ---- invariants
def test_balanced_remit_raises_nothing():
    assert inv.check_remit(remit()) == []


def test_line_imbalance_raises_r1_and_r2_with_residual():
    bad = remit(claims=[claim_pay(lines=[line(adjs=(("CO", "45", "31.00"),))])])
    got = {(x.rule, str(x.dollars)) for x in inv.check_remit(bad)}
    assert got == {("R1", "1.00"), ("R2", "1.00")}


def test_payment_imbalance_raises_r3_only():
    got = inv.check_remit(remit(amount="69.99"))
    assert [(x.rule, str(x.dollars)) for x in got] == [("R3", "0.01")]


def test_patient_resp_mismatch_raises_r4():
    c = claim_pay(lines=[line(paid="50.00", adjs=(("CO", "45", "30.00"), ("PR", "2", "20.00")))])
    c.patient_resp.v = D("15.00")
    assert [x.rule for x in inv.check_remit(remit(claims=[c]))] == ["R4"]


# ---- remit to claim
def test_match_rules_and_fallback():
    led = {"CLM-1": ledger_claim()}
    exact = remit(claims=[claim_pay(ctrl="CLM-1")])
    assert rm.match_claims([exact], led, P).match_rule == {"r1|R1": "6.2.1"}
    secondary = remit(claims=[claim_pay(ctrl="PCN9")])
    rr = rm.match_claims([secondary], led, P)
    assert rr.match_rule == {"r1|R1": "6.2.2"} and not rr.raised
    fallback = remit(claims=[claim_pay(ctrl="PCN9", dos=dt.date(2026, 10, 6))])
    rr = rm.match_claims([fallback], led, P)
    assert rr.match_rule == {"r1|R1": "6.2.3"} and [x.type for x in rr.raised] == ["EX01"]


def test_ambiguous_and_unmatched_get_no_link():
    led = {"CLM-1": ledger_claim(), "CLM-2": ledger_claim(cid="CLM-2", dos=dt.date(2026, 10, 7))}
    rr = rm.match_claims([remit(claims=[claim_pay(ctrl="X", dos=dt.date(2026, 10, 6))])], led, P)
    assert rr.claim_links == [] and [x.type for x in rr.raised] == ["EX01"]
    rr = rm.match_claims([remit(claims=[claim_pay(ctrl="X", acct="PATIENT-0099")])], led, P)
    assert rr.claim_links == [] and [x.type for x in rr.raised] == ["EX01"]


def test_duplicate_is_blocked_and_not_counted():
    led = {"CLM-1": ledger_claim()}
    rr = rm.match_claims([remit("r1"), remit("r2")], led, P)
    assert [r.remit_id for r in rr.duplicates] == ["r2"] and len(rr.claim_links) == 1
    assert [(x.type, x.entity) for x in rr.raised] == [("EX09", "r2")]


def test_uncorrected_reversal_is_ex04_corrected_is_not():
    led = {"CLM-1": ledger_claim(prior_ref="OLD")}
    rev = claim_pay(
        ref="OLD", status="reversal", lines=[line(charge="-100.00", paid="-60.00", adjs=(("CO", "45", "-40.00"),))]
    )
    rr = rm.match_claims([remit(claims=[rev, claim_pay(ref="NEW2", ctrl="CLM-9", acct="PATIENT-0099")])], led, P)
    assert ("EX04", "r1|OLD") in {(x.type, x.entity) for x in rr.raised}
    rr = rm.match_claims([remit(claims=[rev, claim_pay(ref="NEW")])], led, P)
    assert "EX04" not in {x.type for x in rr.raised}


def test_plb_offset_links_to_claim_and_raises_ex04():
    led = {"CLM-1": ledger_claim(), "CLM-0": ledger_claim(cid="CLM-0", acct="PATIENT-0002")}
    rr = rm.match_claims([remit(plbs=[("WO", "CLM-0", "20.00")])], led, P)
    assert rr.offset_links == [{"remit_id": "r1", "index": 1, "claim_id": "CLM-0"}]
    assert [(x.type, str(x.dollars)) for x in rr.raised] == [("EX04", "20.00")]


# ---- cash
def test_eft_trace_match_and_mismatch():
    r = remit(trace="T9")
    cr = cash.reconcile_cash([r], [deposit(trace="T9")], AS_OF, P)
    assert cr.links == [{"remit_id": "r1", "deposit_id": "DEP-1", "rule": "6.3.1"}] and not cr.raised
    cr = cash.reconcile_cash([r], [deposit(trace="T9", amount="69.00")], AS_OF, P)
    assert cr.links == [] and [(x.type, str(x.dollars)) for x in cr.raised] == [("EX08", "1.00")]


def test_eft_outside_window_is_not_matched():
    r = remit(trace="T9")
    late = deposit(trace="T9", date=bdays(dt.date(2026, 10, 5), 6))
    cr = cash.reconcile_cash([r], [late], AS_OF, P)
    assert {x.type for x in cr.raised} == {"EX06", "EX07"}


def test_check_shapes_one_to_one_many_to_one_one_to_many():
    c1 = remit("c1", method="CHK", trace="1", payer="Harborview Workers Comp Trust (fictional)")
    assert cash.reconcile_cash([c1], [deposit(hint="P04")], AS_OF, P).links[0]["rule"] == "6.3.2-1:1"
    c2 = remit(
        "c2",
        method="CHK",
        trace="2",
        claims=[claim_pay(lines=[line(charge="50.00", paid="40.00", adjs=(("CO", "45", "10.00"),))])],
    )
    lock = deposit(amount="110.00")
    cr = cash.reconcile_cash([c1, c2], [lock], AS_OF, P)
    assert {lk["rule"] for lk in cr.links} == {"6.3.2-n:1"} and len(cr.links) == 2
    split = cash.reconcile_cash([c1], [deposit("D1", "30.00"), deposit("D2", "40.00", dt.date(2026, 10, 8))], AS_OF, P)
    assert {lk["rule"] for lk in split.links} == {"6.3.2-1:n"} and len(split.links) == 2


def test_ambiguous_shape_is_left_open():
    c1 = remit("c1", method="CHK", trace="1")
    c2 = remit("c2", method="CHK", trace="2")
    cr = cash.reconcile_cash([c1, c2], [deposit(amount="70.00")], AS_OF, P)
    assert cr.links == [] and sorted(x.type for x in cr.raised) == ["EX06", "EX06", "EX07"]


def test_payer_hint_narrows_and_wrong_hint_blocks_match():
    c1 = remit("c1", method="CHK", trace="1", payer="Harborview Workers Comp Trust (fictional)")
    assert cash.reconcile_cash([c1], [deposit(hint="P05")], AS_OF, P).links == []


def test_in_transit_is_not_an_exception():
    r = remit(pay_date=bdays(AS_OF, -3))
    cr = cash.reconcile_cash([r], [], AS_OF, P)
    assert cr.in_transit == ["r1"] and cr.raised == []


def test_remit_is_never_proof_of_cash():
    cr = cash.reconcile_cash([remit()], [], AS_OF, P)
    assert cr.links == [] and [x.type for x in cr.raised] == ["EX06"]


# ---- rules and dispositions
def test_threshold_denial_precedence():
    kx_missing = line(paid="0.00", allowed="0.00", adjs=(("CO", "119", "100.00"),))
    kx_present = line(seq=2, paid="0.00", allowed="0.00", adjs=(("CO", "119", "100.00"),), mods=("GP", "KX"))
    r = remit(claims=[claim_pay(lines=[kx_missing, kx_present])], payer="Federal Senior Benefit Program (simulated)")
    got = sorted((x.type, x.entity) for x in rules.denial_rules([r], {"r1": "P03"}))
    assert got == [("EX03", "r1|R1|2"), ("EX10", "r1|R1|1")]


def test_pr_only_zero_pay_is_not_a_denial():
    deductible = line(paid="0.00", adjs=(("CO", "45", "30.00"), ("PR", "1", "70.00")))
    assert rules.denial_rules([remit(claims=[claim_pay(lines=[deductible])])], P) == []


def test_missing_allowed_and_trace_raise_ex12():
    r = remit(trace=None, claims=[claim_pay(lines=[line(allowed=None)])])
    assert sorted(x.entity for x in rules.missing_field_rules([r])) == ["r1|R1|1|allowed", "r1|trace_number"]


def test_auto_clear_needs_everything_and_defaults_to_review():
    r = remit()
    deps = [deposit(trace="T1")]
    links = [{"remit_id": "r1", "deposit_id": "DEP-1", "rule": "6.3.1"}]
    cps, ds = rules.dispose([r], [], deps, [], {"r1|R1": "6.2.1"}, links)
    assert cps == {"r1|R1": "AUTO_CLEAR"} and ds == {"DEP-1": "AUTO_CLEAR"}
    cps, _ = rules.dispose([r], [], deps, [], {"r1|R1": "6.2.3"}, links)
    assert cps == {"r1|R1": "REVIEW"}
    cps, ds = rules.dispose([r], [], deps, [], {"r1|R1": "6.2.1"}, [])
    assert cps == {"r1|R1": "REVIEW"} and ds == {"DEP-1": "REVIEW"}


def test_queue_ranking_block_first_then_dollars_then_age():
    ex = [
        {"ex_id": "a", "disposition": "REVIEW", "dollars_at_risk": "900.00", "age_days": 1},
        {"ex_id": "b", "disposition": "BLOCK", "dollars_at_risk": "1.00", "age_days": 1},
        {"ex_id": "c", "disposition": "REVIEW", "dollars_at_risk": "900.00", "age_days": 9},
    ]
    assert [e["ex_id"] for e in rules.rank_queue(ex)] == ["b", "c", "a"]


# ---- ingest
def test_payer_hint_parsed_from_description_only():
    assert payer_hint("REMOTE DEPOSIT CHK 1234 HARBORVIEW WC") == "P04"
    assert payer_hint("LOCKBOX DEPOSIT 3 ITEMS") is None


def test_inventory_stops_on_unknown_file(tmp_path):
    src = Path(__file__).resolve().parents[1] / "golden/v1/dev/dev-001/inputs"
    dst = tmp_path / "inputs"
    shutil.copytree(src, dst)
    take_inventory(dst)
    (dst / "stray.xlsx").write_bytes(b"x")
    with pytest.raises(InventoryError):
        take_inventory(dst)
