"""Fictional reference data and scenario plans for golden set v1.

Every organization here is fictional. Names are checked against the deny-list by tools/privacy_scan.py.
"""

from __future__ import annotations

from decimal import Decimal
from typing import Any

GENERATOR_VERSION = "1.0.0"
DEV_SEED = 20261125
HOLDOUT_SEED = 77031991  # separate seed (spec section 8); holdout is never opened before Phase 7
# Golden set v2 (OCR, D-032): dev reuses DEV_SEED; the v1 holdout is spent, so v2 draws a fresh one.
HOLDOUT_SEED_V2 = 52119077
# v3 (D-037): the v2 holdout is spent and moves into dev; the v3 holdout gets its own seed and its own id range
# (case ids h3-NNN, claims from CLM-700001, patients from PATIENT-7002) so nothing collides with the moved cases.
HOLDOUT_SEED_V3 = 30886417
V3_HOLDOUT_PREFIX = "h3"
V3_HOLDOUT_ID_BASE = 700000
V3_HOLDOUT_PATIENT_BASE = 7001
# rc2 holdout failure classes, tagged on the moved cases so the scorecard reports each on its own (D-037)
RC2_FAILURE_TAGS = {
    "hold-011-scan": ["id_misread"],
    "hold-012-scan": ["scan_date_misread"],
    "hold-013-scan": ["id_misread"],
    "hold-014-scan": ["id_misread", "column_gap"],
    "hold-015-scan": ["lost_amount"],
}

CLINICS: dict[str, dict[str, Any]] = {
    "C01": {"name": "Northwind Motion PT - Alder Street (fictional)", "bank_account_id": "BA-01"},
    "C02": {"name": "Northwind Motion PT - Quarry Road (fictional)", "bank_account_id": "BA-02"},
    "C03": {"name": "Brightfield Movement Clinic (fictional)", "bank_account_id": "BA-03"},
    "C04": {"name": "Tallgrass Rehab Studio (fictional)", "bank_account_id": "BA-04"},
}

# payer_id -> attributes. path: which remittance format the payer uses in this world.
# bank_alias: the token the bank prints in deposit descriptions (payer_hint is parsed from it).
PAYERS: dict[str, dict[str, Any]] = {
    "P01": {
        "name": "Lakeshore Mutual Health Plan (fictional)",
        "path": "835",
        "bank_alias": "LAKESHORE MUT",
        "allowed_factor": (0.62, 0.78),
        "pr_style": "copay",
        "threshold": False,
    },
    "P02": {
        "name": "Great Plains Care Alliance (fictional)",
        "path": "835",
        "bank_alias": "GRT PLAINS CA",
        "allowed_factor": (0.58, 0.74),
        "pr_style": "deductible",
        "threshold": False,
    },
    "P03": {
        "name": "Federal Senior Benefit Program (simulated)",
        "path": "835",
        "bank_alias": "FED SR BENEFIT",
        "allowed_factor": (0.50, 0.60),
        "pr_style": "coinsurance20",
        "threshold": True,
    },
    "P04": {
        "name": "Harborview Workers Comp Trust (fictional)",
        "path": "pdf",
        "bank_alias": "HARBORVIEW WC",
        "allowed_factor": (0.70, 0.85),
        "pr_style": "none",
        "threshold": False,
    },
    "P05": {
        "name": "Pinecrest Auto Casualty Mutual (fictional)",
        "path": "pdf",
        "bank_alias": "PINECREST AUTO",
        "allowed_factor": (0.66, 0.82),
        "pr_style": "none",
        "threshold": False,
    },
    "P06": {
        "name": "Silverline Senior Advantage Plan (fictional)",
        "path": "pdf",
        "bank_alias": "SILVERLINE SR",
        "allowed_factor": (0.50, 0.62),
        "pr_style": "coinsurance20",
        "threshold": True,
    },
}

# PT code set (97xxx). Billed rate per unit.
CPT_RATES = {
    "97161": Decimal("135.00"),  # PT eval, low complexity (untimed, 1 unit)
    "97162": Decimal("160.00"),  # PT eval, moderate complexity
    "97110": Decimal("45.00"),  # therapeutic exercise
    "97112": Decimal("48.00"),  # neuromuscular re-education
    "97140": Decimal("42.00"),  # manual therapy
    "97530": Decimal("52.00"),  # therapeutic activities
}
TIMED_CODES = ["97110", "97112", "97140", "97530"]
EVAL_CODES = ["97161", "97162"]

# Simulated therapy-threshold denial reason (D-005, edge case 2). Simulated, not CMS policy.
THRESHOLD_CARC = "119"
GENERIC_DENIAL_CARCS = ["50", "96", "197"]

# Scenario plans: one entry per case. 24 x 835 and 24 x paper PDF; 30 dev / 18 holdout (D-010).
DEV_PLAN = [
    # 835 path (15)
    "e_clean",
    "e_multi_claim_secondary_key",
    "e_partial_patient_resp",
    "e_full_denial",
    "e_reversal_corrected",
    "e_reversal_uncorrected",
    "e_duplicate",
    "e_recoupment",
    "e_kx",
    "e_kx_with_generic_denial",
    "e_eft_amount_mismatch",
    "e_line_imbalance",
    "e_cash_not_received_and_unapplied",
    "e_in_transit",
    "e_fallback_dos",
    # paper path (15)
    "p_clean",
    "p_partial",
    "p_full_denial",
    "p_multi_claim",
    "p_split_deposit",
    "p_lockbox",
    "p_lockbox_ambiguous",
    "p_ocr_degraded",
    "p_ocr_degraded_partial",
    "p_missing_fields",
    "p_conflicting_claim_total",
    "p_multi_page",
    "p_kx",
    "p_recoupment",
    "p_unapplied_and_not_received",
]
HOLDOUT_PLAN = [
    # 835 path (9)
    "e_multi_claim_secondary_key",
    "e_partial_patient_resp",
    "e_full_denial",
    "e_recoupment",
    "e_kx",
    "e_duplicate",
    "e_eft_amount_mismatch",
    "e_cash_not_received_and_unapplied",
    "e_fallback_dos_and_imbalance",
    # paper path (9)
    "p_clean",
    "p_split_deposit",
    "p_lockbox",
    "p_ocr_degraded",
    "p_missing_fields",
    "p_conflicting_claim_total",
    "p_multi_page",
    "p_kx",
    "p_recoupment",
]
MATERIAL_THRESHOLD = Decimal("500.00")  # D-011 reporting cut, not a target
