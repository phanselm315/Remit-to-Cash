import hashlib
import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("privacy_scan", ROOT / "tools" / "privacy_scan.py")
ps = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ps)


def _valid_npi() -> str:
    from data_gen.common import npi_check_digit

    first9 = "123456789"
    return first9 + str(npi_check_digit(first9))


def test_scanner_catches_planted_hits(tmp_path, monkeypatch):
    private = tmp_path / "priv.sha256"
    private.write_text(hashlib.sha256(b"zebra quartz").hexdigest() + "\n")
    monkeypatch.setattr(ps, "PRIVATE_HASHES", private)
    f = tmp_path / "planted.txt"
    # planted values are assembled at runtime so this tracked file never trips the scan itself
    ssn = "-".join(["123", "45", "6789"])
    payer = "Aet" + "na"
    key = "sk-" + "ant-" + "abcdefghijklmnop"
    f.write_text(
        f"NPI {_valid_npi()}\nSSN {ssn}\nPaid by {payer}\nC:\\Users\\someone\\x\n"
        f"our firm Zebra Quartz LLC\nkey {key}\n"
    )
    hits = " | ".join(ps.scan([f]))
    for needle in ("NPI check digit", "ssn", payer.lower(), "local path", "private deny-list", "anthropic_key"):
        assert needle in hits, needle


def test_invalid_npis_pass_quietly(tmp_path):
    import random

    from data_gen.common import invalid_npi

    f = tmp_path / "ok.txt"
    f.write_text(" ".join(invalid_npi(random.Random(i)) for i in range(50)))
    assert ps.scan([f]) == []
