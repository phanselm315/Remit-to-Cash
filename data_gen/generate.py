"""Generate golden set v1: world -> documents -> independent expected outputs -> manifest.

Usage:
  python -m data_gen.generate --out golden/v1 --split dev|holdout|all
  python -m data_gen.generate --out golden/v2 --version v2   # v2: scanned twins + a fresh holdout seed (D-032)
  python -m data_gen.generate --verify golden/v1          # regenerate in a temp dir and compare hashes

Holdout output is written and hashed but never printed (spec section 8; R-05).
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import shutil
import sys
import tempfile
from collections import Counter
from pathlib import Path

from data_gen import config
from data_gen.expected.derive import consistency_with_truth, derive
from data_gen.render.pdf import render_pdf
from data_gen.render.scan import scan_pdf
from data_gen.render.x835 import render_835
from data_gen.truth.build import build_split
from data_gen.truth.invariants import check_case
from data_gen.truth.world import Case

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_VERSION = "v1"


def sha256_bytes(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def _csv(rows: list[dict], fields: list[str]) -> bytes:
    buf = io.StringIO(newline="")
    wr = csv.DictWriter(buf, fieldnames=fields, lineterminator="\n")
    wr.writeheader()
    for row in rows:
        wr.writerow(row)
    return buf.getvalue().encode("utf-8")


def render_inputs(case: Case, control_base: int) -> dict[str, bytes]:
    files: dict[str, bytes] = {}
    for i, r in enumerate(case.remits):
        if r.fmt == "835":
            files[f"remits/{r.doc_id}.835"] = render_835(r, control_base + i).encode("utf-8")
        else:
            seed = int(sha256_bytes(r.doc_id.encode())[:8], 16)
            files[f"remits/{r.doc_id}.pdf"] = render_pdf(r, seed)
    files["ledger_claims.csv"] = _csv(
        [
            {
                "claim_id": c.claim_id,
                "patient_acct": c.patient_acct,
                "clinic_id": c.clinic_id,
                "payer_id": c.payer_id,
                "dos_from": c.dos_from.isoformat(),
                "dos_to": c.dos_to.isoformat(),
                "total_billed": f"{c.total_billed:.2f}",
                "prior_paid": f"{c.prior_paid:.2f}",
                "prior_payer_claim_ref": c.prior_payer_claim_ref or "",
            }
            for c in case.ledger
        ],
        [
            "claim_id",
            "patient_acct",
            "clinic_id",
            "payer_id",
            "dos_from",
            "dos_to",
            "total_billed",
            "prior_paid",
            "prior_payer_claim_ref",
        ],
    )
    files["ledger_lines.csv"] = _csv(
        [
            {
                "claim_id": c.claim_id,
                "seq": ln.seq,
                "cpt": ln.cpt,
                "modifiers": ":".join(ln.modifiers),
                "units": ln.units,
                "billed": f"{ln.billed:.2f}",
            }
            for c in case.ledger
            for ln in c.lines
        ],
        ["claim_id", "seq", "cpt", "modifiers", "units", "billed"],
    )
    files["bank_deposits.csv"] = _csv(
        [
            {
                "deposit_id": d.deposit_id,
                "bank_account_id": d.bank_account_id,
                "date": d.date.isoformat(),
                "amount": f"{d.amount:.2f}",
                "description": d.description,
                "trace_ref": d.trace_ref or "",
            }
            for d in case.deposits
        ],
        ["deposit_id", "bank_account_id", "date", "amount", "description", "trace_ref"],
    )
    files["bundle.json"] = (
        json.dumps({"bundle_id": case.case_id, "as_of": case.as_of.isoformat()}, indent=2) + "\n"
    ).encode("utf-8")
    return files


def pdf_values_present(pdf: bytes, record: dict) -> list[str]:
    """Self-check: every non-null value the model is expected to extract is recoverable from the text layer."""
    import pdfplumber

    with pdfplumber.open(io.BytesIO(pdf)) as doc:
        text = "\n".join(p.extract_text() or "" for p in doc.pages)
    flat = text.replace(",", "").replace("$", "")
    missing = []

    def need(v: object, label: str) -> None:
        if v is None:
            return
        s = str(v)
        if s.startswith("-"):
            s = s[1:]
        if s not in flat and s not in text:
            missing.append(f"{label}={s}")

    for k in ("payer_name", "payee_npi", "payment_amount", "trace_number"):
        need(record[k], k)
    for c in record["claims"]:
        for k in ("payer_claim_ref", "patient_ctrl_no", "patient_acct", "charge", "paid", "patient_resp"):
            need(c[k], f"{c['payer_claim_ref']}.{k}")
        for ln in c["lines"]:
            for k in ("cpt", "charge", "allowed", "paid"):
                need(ln[k], f"{c['payer_claim_ref']}#{ln['seq']}.{k}")
    return missing


def _clear_readonly(func, path, exc) -> None:
    """Windows can leave a regenerated folder read-only; clear the flag and retry instead of failing."""
    import os
    import stat

    os.chmod(path, stat.S_IWRITE | stat.S_IREAD | stat.S_IEXEC)
    func(path)


def split_seed(split: str, version: str) -> int:
    if split == "dev":
        return config.DEV_SEED
    return {"v2": config.HOLDOUT_SEED_V2, "v3": config.HOLDOUT_SEED_V3}.get(version, config.HOLDOUT_SEED)


def split_groups(split: str, version: str) -> list[list]:
    """Case groups for a split. Each group keeps its own 835 control-number sequence, so a case moved between golden
    versions renders byte-identical inputs. v3 dev adds the spent v2 holdout (D-037); the v3 holdout is new."""
    if version == "v3":
        if split == "dev":
            return [build_split("dev", config.DEV_SEED), build_split("holdout", config.HOLDOUT_SEED_V2)]
        return [
            build_split(
                "holdout",
                config.HOLDOUT_SEED_V3,
                prefix=config.V3_HOLDOUT_PREFIX,
                id_base=config.V3_HOLDOUT_ID_BASE,
                patient_base=config.V3_HOLDOUT_PATIENT_BASE,
            )
        ]
    return [build_split(split, split_seed(split, version))]


def scanned_twin(files: dict[str, bytes], twin_id: str) -> tuple[dict[str, bytes], list[str]]:
    """Same bundle with every paper remit replaced by a scanned copy (no text layer). The documents print the same
    values, so the twin reuses its source case's expected outputs."""
    out = dict(files)
    levels = []
    for rel, data in files.items():
        if rel.endswith(".pdf"):
            out[rel], level = scan_pdf(data, int(sha256_bytes(("scan:" + rel).encode())[:8], 16))
            levels.append(level)
    meta = json.loads(files["bundle.json"])
    meta["bundle_id"] = twin_id
    out["bundle.json"] = (json.dumps(meta, indent=2) + "\n").encode("utf-8")
    return out, sorted(set(levels))


def write_split(split: str, out: Path, quiet: bool, version: str = "v1") -> dict:
    groups = split_groups(split, version)
    cases = [c for g in groups for c in g]
    numbered = [(n, c) for g in groups for n, c in enumerate(g)]
    split_dir = out / split
    if split_dir.exists():
        shutil.rmtree(split_dir, onexc=_clear_readonly)
    file_hashes: dict[str, str] = {}
    problems: list[str] = []
    tag_counts: Counter = Counter()
    ex_counts: Counter = Counter()
    for n, case in numbered:
        errs = check_case(case)
        expected = derive(case)
        errs += consistency_with_truth(case, expected)
        files = render_inputs(case, control_base=1000 * (n + 1))
        for r in expected["extraction"]:
            if r["format"] == "pdf":
                errs += [
                    f"{r['doc_id']}: not in text layer: {x}"
                    for x in pdf_values_present(files[f"remits/{r['doc_id']}.pdf"], r)
                ]
        if errs:
            problems.append(
                f"{case.case_id}: {len(errs)} problem(s)" if split == "holdout" and quiet else f"{case.case_id}: {errs}"
            )
        variants = [(case.case_id, files, case.tags, case.rationale)]
        if version in ("v2", "v3") and case.path == "pdf":
            twin_id = f"{case.case_id}-scan"
            twin_files, levels = scanned_twin(files, twin_id)
            variants.append(
                (
                    twin_id,
                    twin_files,
                    case.tags
                    + ["scanned"]
                    + [f"scan_{lv}" for lv in levels]
                    + (config.RC2_FAILURE_TAGS.get(twin_id, []) if version == "v3" and split == "dev" else []),
                    f"Scanned copy of {case.case_id} (no text layer; read through OCR). {case.rationale}",
                )
            )
        for case_id, vfiles, tags, rationale in variants:
            cdir = split_dir / case_id
            input_hashes = {}
            for rel, data in sorted(vfiles.items()):
                p = cdir / "inputs" / rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(data)
                input_hashes[rel] = sha256_bytes(data)
            record = {
                "case_id": case_id,
                "split": split,
                "path": case.path,
                "scenario": case.scenario,
                "tags": tags,
                "rationale": rationale,
                "expected_gate_behavior": case.expected_gate_behavior,
                "primary_doc": case.remits[0].doc_id if case.remits else None,
                "input_hashes": input_hashes,
                "expected": expected,
            }
            data = (json.dumps(record, indent=2, sort_keys=False) + "\n").encode("utf-8")
            (cdir / "case.json").write_bytes(data)
            for rel, h in input_hashes.items():
                file_hashes[f"{split}/{case_id}/inputs/{rel}"] = h
            file_hashes[f"{split}/{case_id}/case.json"] = sha256_bytes(data)
            tag_counts.update(tags)
            ex_counts.update(e["type"] for e in expected["exceptions"])
    aggregate = sha256_bytes("\n".join(f"{k} {v}" for k, v in sorted(file_hashes.items())).encode())
    n_twins = sum(c.path == "pdf" for c in cases) if version in ("v2", "v3") else 0
    return {
        "seed": split_seed(split, version),
        "n_cases": len(cases) + n_twins,
        "n_835": sum(c.path == "835" for c in cases),
        "n_pdf": sum(c.path == "pdf" for c in cases) + n_twins,
        "n_scanned": n_twins,
        "tag_counts": dict(sorted(tag_counts.items())),
        "exception_counts": dict(sorted(ex_counts.items())),
        "aggregate_sha256": aggregate,
        "files": dict(sorted(file_hashes.items())),
        "problems": problems,
    }


def generate(out: Path, splits: list[str], version: str = "v1") -> dict:
    out.mkdir(parents=True, exist_ok=True)
    manifest_path = out / "manifest.json"
    manifest = json.loads(manifest_path.read_text()) if manifest_path.exists() else {}
    manifest.update(
        {
            "golden_version": version,
            "schema_version": SCHEMA_VERSION,
            "generator_version": config.GENERATOR_VERSION,
            "spec_sha256": sha256_bytes((ROOT / "BUILD_SPEC.md").read_bytes()),
            "note": "All data synthetic. Holdout is frozen: generated with a separate seed, hashed here, "
            "and not opened by the build loop before Phase 7.",
        }
    )
    manifest.setdefault("splits", {})
    for s in splits:
        manifest["splits"][s] = write_split(s, out, quiet=True, version=version)
    manifest_path.write_text(json.dumps(manifest, indent=2) + "\n")
    return manifest


def verify(golden: Path) -> int:
    """Regenerate into a temp dir and compare every hash with the committed manifest."""
    committed = json.loads((golden / "manifest.json").read_text())
    with tempfile.TemporaryDirectory() as tmp:
        fresh = generate(Path(tmp), list(committed["splits"]), committed.get("golden_version", "v1"))
    rc = 0
    for s, info in committed["splits"].items():
        n_prob = len(fresh["splits"][s]["problems"])
        print(f"{s}: truth invariants and truth-vs-rules cross-check: {n_prob} problem case(s)")
        rc |= 1 if n_prob else 0
        same = fresh["splits"][s]["aggregate_sha256"] == info["aggregate_sha256"]
        print(f"{s}: regenerated aggregate hash {'matches' if same else 'DIFFERS'}")
        rc |= 0 if same else 1
        # also check the files on disk still match the manifest
        for rel, h in info["files"].items():
            p = golden / rel
            if not p.exists() or sha256_bytes(p.read_bytes()) != h:
                print(f"{s}: on-disk file differs from manifest: {rel if s == 'dev' else '(holdout file)'}")
                rc = 1
                if s == "holdout":
                    break
    return rc


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="golden/v1")
    ap.add_argument("--split", choices=["dev", "holdout", "all"], default="all")
    ap.add_argument("--verify", metavar="GOLDEN_DIR")
    ap.add_argument("--version", choices=["v1", "v2", "v3"], default="v1")
    a = ap.parse_args(argv)
    if a.verify:
        return verify(Path(a.verify))
    splits = ["dev", "holdout"] if a.split == "all" else [a.split]
    m = generate(Path(a.out), splits, a.version)
    rc = 0
    for s in splits:
        info = m["splits"][s]
        print(
            f"{s}: {info['n_cases']} cases ({info['n_835']} x 835, {info['n_pdf']} x pdf), "
            f"aggregate {info['aggregate_sha256'][:16]}..., problems: {len(info['problems'])}"
        )
        for p in info["problems"]:
            print("  ", p)
        rc |= 1 if info["problems"] else 0
    return rc


if __name__ == "__main__":
    sys.exit(main())
