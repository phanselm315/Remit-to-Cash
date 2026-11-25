"""Golden set v1: schema validity, coverage, manifest integrity."""

import hashlib
import json
from decimal import Decimal

from helpers import GOLDEN, dev_cases, oracle_output

from r2c.schema import RunOutput
from r2c.schema.entities import Remittance

EXCEPTION_TYPES = {"EX01", "EX03", "EX04", "EX05", "EX06", "EX07", "EX08", "EX09", "EX10", "EX12"}
PT_EDGE_TAGS = {"recoupment_cross_remit", "kx_threshold_denial", "split_deposit", "lockbox_aggregate"}


def test_sizes_and_split():
    m = json.loads((GOLDEN / "manifest.json").read_text())
    dev, hold = m["splits"]["dev"], m["splits"]["holdout"]
    assert (dev["n_cases"], dev["n_835"], dev["n_pdf"]) == (30, 15, 15)
    assert (hold["n_cases"], hold["n_835"], hold["n_pdf"]) == (18, 9, 9)
    assert dev["seed"] != hold["seed"]
    assert dev["problems"] == [] and hold["problems"] == []


def test_every_exception_type_and_pt_edge_case_in_both_splits():
    m = json.loads((GOLDEN / "manifest.json").read_text())
    for split in ("dev", "holdout"):
        s = m["splits"][split]
        assert EXCEPTION_TYPES <= set(s["exception_counts"]), split
        assert PT_EDGE_TAGS <= set(s["tag_counts"]), split


def test_dev_files_match_manifest():
    m = json.loads((GOLDEN / "manifest.json").read_text())
    for rel, h in m["splits"]["dev"]["files"].items():
        assert hashlib.sha256((GOLDEN / rel).read_bytes()).hexdigest() == h, rel


def test_expected_outputs_validate_against_output_contract():
    for c in dev_cases():
        RunOutput.model_validate(oracle_output(c, with_cites=False))
        assert c["rationale"] and c["tags"] and c["expected_gate_behavior"]


def _src(doc, v, method):
    return {"v": v, "src": {"doc_id": doc}, "conf": "doc" if v is not None else "missing", "method": method}


def test_expected_extraction_fits_domain_schema():
    for c in dev_cases():
        for r in c["expected"]["extraction"]:
            doc = r["doc_id"]
            meth = "x12_parse" if r["format"] == "835" else "llm_extract"
            S = lambda v, doc=doc, meth=meth: _src(doc, v, meth)  # noqa: E731
            Remittance.model_validate(
                {
                    "remit_id": doc,
                    "source_doc": doc,
                    "format": r["format"],
                    "payer_name": S(r["payer_name"]),
                    "payee_npi": S(r["payee_npi"]),
                    "payment_method": S(r["payment_method"]),
                    "payment_amount": S(Decimal(r["payment_amount"])),
                    "trace_number": S(r["trace_number"]),
                    "payment_date": S(r["payment_date"]),
                    "claims": [
                        {
                            "payer_claim_ref": S(cl["payer_claim_ref"]),
                            "patient_ctrl_no": S(cl["patient_ctrl_no"]),
                            "patient_acct": S(cl["patient_acct"]),
                            "status": S(cl["status"]),
                            "charge": S(cl["charge"]),
                            "paid": S(cl["paid"]),
                            "patient_resp": S(cl["patient_resp"]),
                            "dos_from": S(cl["dos_from"]),
                            "lines": [
                                {
                                    "seq": ln["seq"],
                                    "cpt": S(ln["cpt"]),
                                    "modifiers": S(ln["modifiers"]),
                                    "units": S(ln["units"]),
                                    "charge": S(ln["charge"]),
                                    "allowed": S(ln["allowed"]),
                                    "paid": S(ln["paid"]),
                                    "adjustments": [
                                        {"group": a["group"], "carc": a["carc"], "amount": S(a["amount"])}
                                        for a in ln["adjustments"]
                                    ],
                                }
                                for ln in cl["lines"]
                            ],
                        }
                        for cl in r["claims"]
                    ],
                    "provider_adjustments": [
                        {"reason": S(p["reason"]), "ref_claim": S(p["ref"]), "amount": S(p["amount"])}
                        for p in r["provider_adjustments"]
                    ],
                }
            )


def test_missing_values_stay_null_in_ground_truth():
    c = next(c for c in dev_cases() if "missing_field" in c["tags"])
    r = c["expected"]["extraction"][0]
    assert r["trace_number"] is None
    assert any(ln["allowed"] is None for cl in r["claims"] for ln in cl["lines"])
