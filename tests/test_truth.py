"""Truth invariants and truth-vs-rules consistency on the dev world (holdout is checked by the generator's
--verify, which reports counts only)."""

import copy
from decimal import Decimal

from data_gen.expected.derive import consistency_with_truth, derive
from data_gen.truth.build import build_split
from data_gen.truth.invariants import check_case


def test_dev_world_invariants_hold():
    for case in build_split("dev"):
        assert check_case(case) == [], case.case_id


def test_dev_rules_recover_truth():
    for case in build_split("dev"):
        assert consistency_with_truth(case, derive(case)) == [], case.case_id


def test_invariant_check_catches_undeclared_imbalance():
    case = copy.deepcopy(next(c for c in build_split("dev") if c.scenario == "e_clean"))
    case.remits[0].claims[0].lines[0].paid += Decimal("1.00")
    assert any("undeclared imbalance" in e for e in check_case(case))


def test_invariant_check_catches_unexplained_deposit():
    case = copy.deepcopy(next(c for c in build_split("dev") if c.scenario == "p_clean"))
    case.deposits[0].amount += Decimal("0.01")
    assert any("not fully explained" in e for e in check_case(case))


def test_consistency_check_catches_wrong_link():
    case = next(c for c in build_split("dev") if c.scenario == "e_multi_claim_secondary_key")
    exp = derive(case)
    exp["claim_links"][0]["claim_id"] = "CLM-999999"
    assert consistency_with_truth(case, exp)
