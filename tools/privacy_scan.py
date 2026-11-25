"""Privacy scan (spec section 12): secrets, PHI-like patterns, real-looking NPIs, deny-listed names, local paths,
.env files. Scans tracked text files and the text layer of every PDF under golden/.

Pattern scans are imperfect: a clean result means none of these patterns matched, not that no sensitive data
exists. Exit 0 = clean, 1 = hits (hard stop per spec section 11).
"""

from __future__ import annotations

import hashlib
import io
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from data_gen.common import npi_is_valid  # noqa: E402

SECRET_PATTERNS = {
    "anthropic_key": re.compile(r"sk-ant-[A-Za-z0-9_-]{10,}"),
    "aws_key": re.compile(r"AKIA[0-9A-Z]{16}"),
    "private_key": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
    "github_token": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "generic_secret_assign": re.compile(r"(?i)(api[_-]?key|secret|password)\s*[:=]\s*['\"][^'\"\s]{12,}['\"]"),
}
PHI_PATTERNS = {
    "ssn": re.compile(r"(?<!\d)\d{3}-\d{2}-\d{4}(?!\d)"),
    "dob_label": re.compile(r"(?i)\b(date of birth|DOB)\b\s*[:=]"),
    "email": re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}"),
    "us_phone": re.compile(r"(?<!\d)\(?\d{3}\)?[ .-]\d{3}[ .-]\d{4}(?!\d)"),
    "mrn_label": re.compile(r"(?i)\b(MRN|medical record (number|no))\b"),
}
# Windows user folders with \, escaped \\ (as in JSON) or / separators; macOS and Linux home folders.
LOCAL_PATH = re.compile(r"(?i)([A-Z]:[\\/]+Users[\\/]+|/Users/[a-z]|/home/[a-z]+/)")
TEN_DIGITS = re.compile(r"(?<!\d)[12]\d{9}(?!\d)")

# Public names of real payers and PT providers that must never appear in synthetic data.
DENY_PUBLIC = [
    "aetna",
    "cigna",
    "unitedhealthcare",
    "united healthcare",
    "humana",
    "anthem",
    "blue cross",
    "blue shield",
    "kaiser",
    "centene",
    "molina",
    "highmark",
    "wellcare",
    "tricare",
    "optum",
    "ati physical therapy",
    "upstream rehabilitation",
    "select medical",
    "athletico",
    "pt solutions",
    "confluent health",
    "ivy rehab",
    "benchmark physical therapy",
    "results physiotherapy",
    "novacare",
    "physiotherapy associates",
]
# Private terms (employer, clients) are stored only as SHA-256 of the lowercased phrase, one per line, in a file
# OUTSIDE the repository. Its path comes from R2C_PRIVATE_DENYLIST (environment or the gitignored .env). Short
# phrases can be confirmed by guessing, so even their hashes stay out of a public repo. Without the file the private
# check cannot run, and the scan reports it as SKIPPED (exit 2), never as clean.
PRIVATE_ENV = "R2C_PRIVATE_DENYLIST"


def _private_hashes_path() -> Path | None:
    import os

    if not os.environ.get(PRIVATE_ENV):
        env_file = ROOT / ".env"
        if env_file.exists():
            for line in env_file.read_text(encoding="utf-8").splitlines():
                k, _, v = line.strip().partition("=")
                if k.strip() == PRIVATE_ENV and v.strip():
                    os.environ.setdefault(PRIVATE_ENV, v.strip().strip('"').strip("'"))
    raw = os.environ.get(PRIVATE_ENV)
    return Path(raw) if raw else None


PRIVATE_HASHES: Path | None = _private_hashes_path()

ALLOW_FILES = {"tools/privacy_scan.py"}  # contains the patterns themselves
EMAIL_ALLOW = {"noreply@anthropic.com"}


def tracked_files() -> list[Path]:
    out = subprocess.run(
        ["git", "ls-files", "-co", "--exclude-standard"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    return [ROOT / p for p in out if (ROOT / p).is_file()]


def pdf_text(p: Path) -> str:
    import pdfplumber

    with pdfplumber.open(io.BytesIO(p.read_bytes())) as doc:
        return "\n".join(pg.extract_text() or "" for pg in doc.pages)


def ngrams(text: str, n_max: int = 3):
    words = re.findall(r"[a-z0-9]+", text.lower())
    for n in range(1, n_max + 1):
        for i in range(len(words) - n + 1):
            yield " ".join(words[i : i + n])


def scan(paths: list[Path] | None = None) -> list[str]:
    hits: list[str] = []
    private = set()
    if PRIVATE_HASHES is not None and PRIVATE_HASHES.exists():
        private = {
            ln.strip() for ln in PRIVATE_HASHES.read_text().splitlines() if ln.strip() and not ln.startswith("#")
        }
    for p in paths or tracked_files():
        rel = p.relative_to(ROOT).as_posix() if p.is_relative_to(ROOT) else p.as_posix()
        # runs/ is gitignored except the tracked release run, which is published and must be scanned
        if rel.startswith(".venv/") or (rel.startswith("runs/") and not rel.startswith("runs/release/")):
            continue
        if p.name.startswith(".env") and p.name != ".env.example":
            hits.append(f"{rel}: .env file present")
            continue
        if p.suffix == ".pdf":
            text = pdf_text(p)
        else:
            try:
                text = p.read_text(encoding="utf-8")
            except (UnicodeDecodeError, OSError):
                continue
        if rel in ALLOW_FILES:
            continue
        for name, rx in SECRET_PATTERNS.items():
            if rx.search(text):
                hits.append(f"{rel}: secret pattern {name}")
        for name, rx in PHI_PATTERNS.items():
            for m in rx.finditer(text):
                if name == "email" and m.group(0) in EMAIL_ALLOW:
                    continue
                hits.append(f"{rel}: PHI-like pattern {name}: {m.group(0)[:40]}")
                break
        if LOCAL_PATH.search(text):
            hits.append(f"{rel}: local path")
        for m in TEN_DIGITS.finditer(text):
            if npi_is_valid(m.group(0)):
                hits.append(f"{rel}: 10-digit number passes the NPI check digit: {m.group(0)}")
        low = text.lower()
        for term in DENY_PUBLIC:
            if re.search(r"\b" + re.escape(term) + r"\b", low):
                hits.append(f"{rel}: deny-listed name '{term}'")
        if private:
            for g in ngrams(text):
                if hashlib.sha256(g.encode()).hexdigest() in private:
                    hits.append(f"{rel}: private deny-list term (hashed)")
                    break
    return hits


def private_list_available() -> bool:
    return PRIVATE_HASHES is not None and PRIVATE_HASHES.is_file()


def main() -> int:
    hits = scan()
    for h in hits:
        print(h)
    print(f"privacy scan: {len(hits)} hit(s). Pattern scans are imperfect; a clean result is not proof of absence.")
    if hits:
        return 1
    if not private_list_available():
        print(f"private deny-list check: SKIPPED ({PRIVATE_ENV} not set or file missing); the scan is not clean")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
