"""Independent derivation of expected outputs from world objects (spec section 8, step 3).

This module must not import anything from src/r2c (enforced by tests/test_import_isolation.py). It applies the
locked rules of spec sections 6 and 7 to the world's as-issued remittances, ledger and deposits, written
separately from the pipeline so a shared bug cannot make a wrong answer score as right (R-01).

Conventions that the spec leaves implicit are written down in golden/v1/CONVENTIONS.md and applied here.
"""

from __future__ import annotations

import datetime as dt
from decimal import Decimal
from itertools import combinations

from data_gen import config
from data_gen.common import business_day_window
from data_gen.truth.world import Case, ClaimPay, Deposit, LinePay, Remit

ZERO = Decimal("0.00")
MAX_SHAPE_ITEMS = 8

DISPOSITION = {
    "EX01": "REVIEW",
    "EX03": "REVIEW",
    "EX04": "REVIEW",
    "EX05": "BLOCK",
    "EX06": "REVIEW",
    "EX07": "REVIEW",
    "EX08": "BLOCK",
    "EX09": "BLOCK",
    "EX10": "REVIEW",
    "EX12": "REVIEW",
}


def m(x: Decimal | None) -> str | None:
    return None if x is None else f"{x:.2f}"


def _s(xs) -> Decimal:
    return sum(xs, ZERO)


# ------------------------------------------------------------------ extraction truth


def extraction_record(r: Remit) -> dict:
    return {
        "doc_id": r.doc_id,
        "format": r.fmt,
        "payer_name": r.payer_name,
        "payee_npi": r.payee_npi,
        "payment_method": r.method,
        "payment_amount": m(r.payment_amount),
        "trace_number": r.trace_number,
        "payment_date": r.payment_date.isoformat(),
        "claims": [
            {
                "payer_claim_ref": c.payer_claim_ref,
                "patient_ctrl_no": c.patient_ctrl_no,
                "patient_acct": c.patient_acct,
                "status": c.status,
                "charge": m(c.charge),
                "paid": m(c.paid),
                "patient_resp": m(c.patient_resp),
                "dos_from": c.dos_from.isoformat(),
                "claim_adjustments": [{"group": a.group, "carc": a.carc, "amount": m(a.amount)} for a in c.claim_adjs],
                "lines": [
                    {
                        "seq": lp.seq,
                        "cpt": lp.cpt,
                        "modifiers": list(lp.modifiers),
                        "units": lp.units,
                        "charge": m(lp.charge),
                        "allowed": m(lp.allowed),
                        "paid": m(lp.paid),
                        "adjustments": [{"group": a.group, "carc": a.carc, "amount": m(a.amount)} for a in lp.adjs],
                    }
                    for lp in c.lines
                ],
            }
            for c in r.claims
        ],
        "provider_adjustments": [{"reason": p.reason, "ref": p.ref, "amount": m(p.amount)} for p in r.plbs],
    }


# ------------------------------------------------------------------ helpers


def cp_key(r: Remit, c: ClaimPay) -> str:
    return f"{r.doc_id}|{c.payer_claim_ref}"


def line_key(r: Remit, c: ClaimPay, lp: LinePay) -> str:
    return f"{r.doc_id}|{c.payer_claim_ref}|{lp.seq}"


def is_denied(lp: LinePay) -> bool:
    return lp.charge > 0 and lp.paid == 0 and any(a.group in ("CO", "PI", "OA") and a.carc != "45" for a in lp.adjs)


def in_window(pay_date: dt.date, dep_date: dt.date) -> bool:
    lo, hi = business_day_window(pay_date)
    return lo <= dep_date <= hi


def hint_ok(dep: Deposit, remits) -> bool:
    return dep.payer_hint is None or all(r.payer_id == dep.payer_hint for r in remits)


# ------------------------------------------------------------------ derivation


def derive(case: Case) -> dict:
    ledger = {c.claim_id: c for c in case.ledger}
    exceptions: list[dict] = []
    remit_by_doc = {r.doc_id: r for r in case.remits}

    def ex(
        code: str, entity: str, dollars: Decimal, rule: str, doc_ids: list[str], dep_ids: list[str], detail: str
    ) -> None:
        exceptions.append(
            {
                "type": code,
                "entity": entity,
                "dollars_at_risk": m(abs(dollars)),
                "disposition": DISPOSITION[code],
                "rule_id": rule,
                "detail": detail,
                "_docs": doc_ids,
                "_deps": dep_ids,
            }
        )

    # 1. duplicates (6.2.5): same trace number and payment amount already seen, in doc_id order
    seen: set[tuple[str, Decimal]] = set()
    dup_docs: set[str] = set()
    for r in sorted(case.remits, key=lambda x: x.doc_id):
        if r.trace_number is None:
            continue
        k = (r.trace_number, r.payment_amount)
        if k in seen:
            dup_docs.add(r.doc_id)
            ex("EX09", r.doc_id, r.payment_amount, "6.2.5", [r.doc_id], [], "same trace and amount already seen")
        seen.add(k)
    live = [r for r in sorted(case.remits, key=lambda x: x.doc_id) if r.doc_id not in dup_docs]

    # 2. balancing invariants R1-R4, tolerance $0.00
    for r in live:
        for c in r.claims:
            for lp in c.lines:
                resid = (lp.charge - lp.paid) - _s(a.amount for a in lp.adjs)
                if resid != 0:
                    ex("EX05", f"{line_key(r, c, lp)}|R1", resid, "R1", [r.doc_id], [], "line does not balance")
            all_adj = _s(a.amount for a in c.claim_adjs) + _s(a.amount for lp in c.lines for a in lp.adjs)
            resid = (c.charge - c.paid) - all_adj
            if resid == 0:
                resid = c.paid - _s(lp.paid for lp in c.lines)
            if resid != 0:
                ex("EX05", f"{cp_key(r, c)}|R2", resid, "R2", [r.doc_id], [], "claim does not balance")
            pr = _s(a.amount for lp in c.lines for a in lp.adjs if a.group == "PR") + _s(
                a.amount for a in c.claim_adjs if a.group == "PR"
            )
            if c.patient_resp != pr:
                ex(
                    "EX05",
                    f"{cp_key(r, c)}|R4",
                    c.patient_resp - pr,
                    "R4",
                    [r.doc_id],
                    [],
                    "patient responsibility differs from PR adjustments",
                )
        resid = r.payment_amount - (_s(c.paid for c in r.claims) - _s(p.amount for p in r.plbs))
        if resid != 0:
            ex("EX05", f"{r.doc_id}|R3", resid, "R3", [r.doc_id], [], "payment does not balance")

    # 3. remit-to-claim matching (6.2.1-6.2.3)
    claim_links: list[dict] = []
    link_rule: dict[str, str] = {}
    linked_claim: dict[str, str] = {}
    for r in live:
        for c in r.claims:
            key = cp_key(r, c)
            claim_id, rule = None, None
            if c.patient_ctrl_no in ledger:
                claim_id, rule = c.patient_ctrl_no, "6.2.1"
            else:
                exact = [
                    lc
                    for lc in case.ledger
                    if lc.patient_acct == c.patient_acct
                    and lc.dos_from == c.dos_from
                    and lc.total_billed == c.charge
                    and lc.payer_id == r.payer_id
                ]
                if len(exact) == 1:
                    claim_id, rule = exact[0].claim_id, "6.2.2"
                else:
                    cands = [
                        lc
                        for lc in case.ledger
                        if lc.patient_acct == c.patient_acct
                        and lc.payer_id == r.payer_id
                        and abs((lc.dos_from - c.dos_from).days) <= 3
                    ]
                    if len(cands) == 1 and cands[0].total_billed == c.charge:
                        claim_id, rule = cands[0].claim_id, "6.2.3"
                        ex("EX01", key, c.paid, "6.2.3", [r.doc_id], [], "fallback match needs confirmation")
                    else:
                        why = "ambiguous" if len(cands) > 1 else "unmatched"
                        ex("EX01", key, c.paid, "6.2.3", [r.doc_id], [], f"claim {why}")
            if claim_id and rule:
                claim_links.append(
                    {"remit_id": r.doc_id, "payer_claim_ref": c.payer_claim_ref, "claim_id": claim_id, "rule": rule}
                )
                link_rule[key] = rule
                linked_claim[key] = claim_id

    # 4. reversals (6.2.4)
    for r in live:
        for c in r.claims:
            if c.status != "reversal":
                continue
            key = cp_key(r, c)
            cid = linked_claim.get(key)
            paired = cid is not None and ledger[cid].prior_payer_claim_ref == c.payer_claim_ref
            corrected = cid is not None and any(
                c2.status == "paid" and linked_claim.get(cp_key(r2, c2)) == cid for r2 in live for c2 in r2.claims
            )
            if not (paired and corrected):
                ex(
                    "EX04",
                    key,
                    c.paid,
                    "6.2.4",
                    [r.doc_id],
                    [],
                    "reversal without corrected payment" if paired else "reversal without matching original",
                )

    # 5. denials (EX10 takes precedence over EX03 on the same line)
    for r in live:
        threshold_payer = config.PAYERS[r.payer_id]["threshold"]
        for c in r.claims:
            for lp in c.lines:
                if not is_denied(lp):
                    continue
                carcs = {a.carc for a in lp.adjs if a.group in ("CO", "PI", "OA")}
                if threshold_payer and config.THRESHOLD_CARC in carcs and "KX" not in lp.modifiers:
                    ex(
                        "EX10",
                        line_key(r, c, lp),
                        lp.charge,
                        "EX10",
                        [r.doc_id],
                        [],
                        "threshold denial, KX missing, rebill candidate",
                    )
                else:
                    ex(
                        "EX03",
                        line_key(r, c, lp),
                        lp.charge,
                        "EX03",
                        [r.doc_id],
                        [],
                        f"denied, CARC {','.join(sorted(carcs))}",
                    )

    # 6. provider-level adjustments (recoupment / offset)
    offset_links: list[dict] = []
    for r in live:
        for i, p in enumerate(r.plbs, start=1):
            ex("EX04", f"{r.doc_id}|PLB{i}", p.amount, "EX04-PLB", [r.doc_id], [], f"provider adjustment {p.reason}")
            if p.ref in ledger:
                offset_links.append({"remit_id": r.doc_id, "index": i, "claim_id": p.ref})

    # 7. missing required fields
    for r in live:
        if r.trace_number is None:
            ex(
                "EX12",
                f"{r.doc_id}|trace_number",
                r.payment_amount,
                "EX12-missing",
                [r.doc_id],
                [],
                "check/trace number missing",
            )
        for c in r.claims:
            for lp in c.lines:
                if lp.allowed is None:
                    ex(
                        "EX12",
                        f"{line_key(r, c, lp)}|allowed",
                        lp.charge,
                        "EX12-missing",
                        [r.doc_id],
                        [],
                        "allowed amount missing",
                    )

    # 8. cash reconciliation (6.3), from deposit records only
    deposit_links: list[dict] = []
    linked_docs: set[str] = set()
    linked_deps: set[str] = set()
    ex08_docs: set[str] = set()
    ex08_deps: set[str] = set()
    for r in live:
        if r.method != "EFT":
            continue
        hits = [
            d
            for d in case.deposits
            if d.trace_ref is not None and d.trace_ref == r.trace_number and in_window(r.payment_date, d.date)
        ]
        if len(hits) == 1:
            d = hits[0]
            if d.amount == r.payment_amount:
                deposit_links.append({"remit_id": r.doc_id, "deposit_id": d.deposit_id, "rule": "6.3.1"})
                linked_docs.add(r.doc_id)
                linked_deps.add(d.deposit_id)
            else:
                ex(
                    "EX08",
                    f"{r.doc_id}|{d.deposit_id}",
                    r.payment_amount - d.amount,
                    "6.3.5",
                    [r.doc_id],
                    [d.deposit_id],
                    "trace matched, amounts differ",
                )
                ex08_docs.add(r.doc_id)
                ex08_deps.add(d.deposit_id)

    open_r = [r for r in live if r.method == "CHK" and r.doc_id not in linked_docs]
    open_d = [d for d in case.deposits if d.trace_ref is None and d.deposit_id not in linked_deps]
    solutions: list[tuple[frozenset, frozenset, str]] = []
    bound_hit = len(open_r) > MAX_SHAPE_ITEMS or len(open_d) > MAX_SHAPE_ITEMS
    if not bound_hit:
        for d in open_d:
            ok_r = [r for r in open_r if in_window(r.payment_date, d.date) and hint_ok(d, [r])]
            for n in range(1, len(ok_r) + 1):
                for combo in combinations(ok_r, n):
                    if _s(r.payment_amount for r in combo) == d.amount:
                        solutions.append(
                            (
                                frozenset(r.doc_id for r in combo),
                                frozenset([d.deposit_id]),
                                "6.3.2-1:1" if n == 1 else "6.3.2-n:1",
                            )
                        )
        for r in open_r:
            ok_d = [d for d in open_d if in_window(r.payment_date, d.date) and hint_ok(d, [r])]
            for n in range(2, len(ok_d) + 1):
                for dcombo in combinations(ok_d, n):
                    if _s(d.amount for d in dcombo) == r.payment_amount:
                        solutions.append((frozenset([r.doc_id]), frozenset(d.deposit_id for d in dcombo), "6.3.2-1:n"))
    for i, (rs, ds, rule) in enumerate(solutions):
        clash = any(j != i and (rs & rs2 or ds & ds2) for j, (rs2, ds2, _) in enumerate(solutions))
        if clash:
            continue
        for doc in sorted(rs):
            for dep in sorted(ds):
                deposit_links.append({"remit_id": doc, "deposit_id": dep, "rule": rule})
        linked_docs |= rs
        linked_deps |= ds

    in_transit: list[str] = []
    for r in live:
        if r.doc_id in linked_docs or r.doc_id in ex08_docs:
            continue
        _, hi = business_day_window(r.payment_date)
        if case.as_of <= hi:
            in_transit.append(r.doc_id)
        else:
            ex("EX06", r.doc_id, r.payment_amount, "6.3.3", [r.doc_id], [], "no deposit inside the window")
    for d in case.deposits:
        if d.deposit_id not in linked_deps and d.deposit_id not in ex08_deps:
            ex("EX07", d.deposit_id, d.amount, "6.3.4", [], [d.deposit_id], "deposit with no remittance")

    # 9. age and dispositions
    deps_of: dict[str, list[str]] = {}
    docs_of: dict[str, list[str]] = {}
    for lk in deposit_links:
        deps_of.setdefault(lk["remit_id"], []).append(lk["deposit_id"])
        docs_of.setdefault(lk["deposit_id"], []).append(lk["remit_id"])
    dep_by_id = {d.deposit_id: d for d in case.deposits}
    for e in exceptions:
        docs = list(e["_docs"])
        deps = list(e["_deps"])
        for doc in docs:
            deps += deps_of.get(doc, [])
        dates = [remit_by_doc[x].payment_date for x in docs] + [dep_by_id[x].date for x in deps]
        e["age_days"] = (case.as_of - min(dates)).days

    def remit_level(doc: str) -> list[dict]:
        """Exceptions on the remit itself (not on one of its claim payments or lines)."""
        r = remit_by_doc[doc]
        cp_prefixes = tuple(f"{doc}|{c.payer_claim_ref}" for c in r.claims)
        return [e for e in exceptions if doc in e["_docs"] and not e["entity"].startswith(cp_prefixes)]

    def worst(exs: list[dict]) -> str:
        return "BLOCK" if any(e["disposition"] == "BLOCK" for e in exs) else "REVIEW"

    cp_disp: dict[str, str] = {}
    for r in sorted(case.remits, key=lambda x: x.doc_id):
        for c in r.claims:
            key = cp_key(r, c)
            if r.doc_id in dup_docs:
                cp_disp[key] = "BLOCK"
                continue
            own = [e for e in exceptions if e["entity"] == key or e["entity"].startswith(key + "|")]
            linked = own + remit_level(r.doc_id)
            for dep in deps_of.get(r.doc_id, []):
                linked += [e for e in exceptions if dep in e["_deps"]]
            ok = link_rule.get(key) in ("6.2.1", "6.2.2") and r.doc_id in linked_docs and not linked
            cp_disp[key] = "AUTO_CLEAR" if ok else worst(linked)
    dep_disp: dict[str, str] = {}
    for d in case.deposits:
        linked = [e for e in exceptions if d.deposit_id in e["_deps"]]
        for doc in docs_of.get(d.deposit_id, []):
            linked += remit_level(doc)
        ok = d.deposit_id in linked_deps and not linked
        dep_disp[d.deposit_id] = "AUTO_CLEAR" if ok else worst(linked)

    for e in exceptions:
        e.pop("_docs")
        e.pop("_deps")
    exceptions.sort(key=lambda e: (e["type"], e["entity"]))
    return {
        "as_of": case.as_of.isoformat(),
        "extraction": [extraction_record(r) for r in sorted(case.remits, key=lambda x: x.doc_id)],
        "claim_links": sorted(claim_links, key=lambda x: (x["remit_id"], x["payer_claim_ref"])),
        "offset_links": offset_links,
        "deposit_links": sorted(deposit_links, key=lambda x: (x["remit_id"], x["deposit_id"])),
        "in_transit": sorted(in_transit),
        "exceptions": exceptions,
        "dispositions": {"claim_payments": cp_disp, "deposits": dep_disp},
    }


def consistency_with_truth(case: Case, exp: dict) -> list[str]:
    """Cross-check: what the rules derive must agree with what the world says happened, except where the case
    declares that the rules should not be able to recover the truth (ambiguity, duplicates, shortfalls)."""
    errs: list[str] = []
    amb = case.intended.get("claim_match", {}).get("ambiguous")
    links = {(x["remit_id"], x["payer_claim_ref"]): x["claim_id"] for x in exp["claim_links"]}
    dups = set(case.intended.get("duplicates", []))
    for r in case.remits:
        if r.doc_id in dups:
            continue
        for c in r.claims:
            got = links.get((r.doc_id, c.payer_claim_ref))
            if c.payer_claim_ref == amb:
                if got is not None:
                    errs.append(f"{r.doc_id}/{c.payer_claim_ref}: declared ambiguous but matched")
            elif got != c.true_claim_id:
                errs.append(f"{r.doc_id}/{c.payer_claim_ref}: derived {got}, truth {c.true_claim_id}")
    derived = {(x["remit_id"], x["deposit_id"]) for x in exp["deposit_links"]}
    truth = {
        (f.doc_id, f.deposit_id) for f in case.fundings if f.doc_id not in set(case.intended.get("short_funded", []))
    }
    if case.intended.get("ambiguous_cash"):
        if derived:
            errs.append("declared ambiguous cash but derived links")
    elif derived != truth:
        errs.append(f"deposit links {sorted(derived)} != fundings {sorted(truth)}")
    return errs
