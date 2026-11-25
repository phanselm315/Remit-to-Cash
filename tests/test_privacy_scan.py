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
    win_path = "C:" + "\\Users\\someone\\x"
    f.write_text(
        f"NPI {_valid_npi()}\nSSN {ssn}\nPaid by {payer}\n{win_path}\nour firm Zebra Quartz LLC\nkey {key}\n"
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


def test_local_paths_in_every_spelling_are_caught(tmp_path):
    user = "some" + "one"
    spellings = [
        "C:" + "\\Users\\" + user + "\\x",  # plain Windows
        "C:" + "\\\\Users\\\\" + user,  # escaped, as inside JSON text
        "C:" + "/Users/" + user + "/x",  # forward slashes
        "/home/" + user + "/x",
    ]
    for i, path in enumerate(spellings):
        f = tmp_path / f"p{i}.txt"
        f.write_text(f"pipeline: {path}\n")
        assert any("local path" in h for h in ps.scan([f])), path


def test_release_run_files_are_scanned():
    import inspect

    assert 'not rel.startswith("runs/release/")' in inspect.getsource(ps.scan)


def test_private_denylist_missing_is_skipped_never_clean(tmp_path, monkeypatch, capsys):
    clean = tmp_path / "clean.txt"
    clean.write_text("nothing sensitive here\n")
    monkeypatch.setattr(ps, "tracked_files", lambda: [clean])
    monkeypatch.setattr(ps, "PRIVATE_HASHES", None)
    assert ps.main() == 2 and "SKIPPED" in capsys.readouterr().out
    monkeypatch.setattr(ps, "PRIVATE_HASHES", tmp_path / "missing.sha256")
    assert ps.main() == 2
    present = tmp_path / "priv.sha256"
    present.write_text(hashlib.sha256(b"zebra quartz").hexdigest() + "\n")
    monkeypatch.setattr(ps, "PRIVATE_HASHES", present)
    assert ps.main() == 0


def test_private_denylist_is_not_in_the_repo():
    assert not (ROOT / "tools" / "denylist_private.sha256").exists()
