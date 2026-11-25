"""Ground truth must not share code with the pipeline (spec section 8, step 3; R-01), and evalkit stays domain-free."""

import ast
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def imported_modules(path: Path) -> set[str]:
    mods: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            mods |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom) and node.module:
            mods.add(node.module)
    return mods


def _files(sub: str):
    return sorted((ROOT / sub).rglob("*.py"))


def test_data_gen_never_imports_pipeline():
    files = _files("data_gen")
    assert files
    for f in files:
        bad = {m for m in imported_modules(f) if m == "r2c" or m.startswith(("r2c.", "src"))}
        assert not bad, f"{f} imports {bad}"


def test_pipeline_never_imports_ground_truth():
    for f in _files("src/r2c"):
        bad = {m for m in imported_modules(f) if m.startswith("data_gen")}
        assert not bad, f"{f} imports {bad}"


def test_pipeline_modules_never_read_golden_case_files():
    # Only the harness (evaluation.py) may open case.json; pipeline code sees an inputs/ folder only.
    for f in _files("src/r2c"):
        if f.name in ("evaluation.py", "cli.py"):
            continue
        text = f.read_text(encoding="utf-8")
        assert "case.json" not in text and "golden" not in text, f"{f} references golden data"


def test_evalkit_is_domain_free():
    words = re.compile(r"(?i)\b(remit\w*|claim\w*|payer\w*|deposit\w*|835|cpt|carc|npi|patient\w*|clinic\w*)\b")
    for f in _files("evalkit"):
        mods = imported_modules(f)
        assert not {m for m in mods if m.startswith(("r2c", "data_gen"))}, f"{f} imports domain code"
        hits = words.findall(f.read_text(encoding="utf-8"))
        assert not hits, f"{f} mentions domain terms {sorted(set(hits))}"


def test_isolation_check_detects_a_violation(tmp_path):
    p = tmp_path / "bad.py"
    p.write_text("from r2c.recon import match\n")
    assert "r2c.recon" in imported_modules(p)
