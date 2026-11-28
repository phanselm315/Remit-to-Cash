"""Build the synthetic world for each golden case from a seed.

Each scenario method creates the ledger, the remittances as issued, the deposits, and the cash fundings,
and declares any intended defect in `case.intended`. Nothing here knows how the pipeline will work.
"""

from __future__ import annotations

import copy
import datetime as dt
import random
from decimal import Decimal

from data_gen import config
from data_gen.common import add_business_days, invalid_npi, money, weekday_on_or_after
from data_gen.truth.world import (
    Adj,
    Case,
    ClaimPay,
    Deposit,
    Funding,
    LedgerClaim,
    LedgerLine,
    LinePay,
    ProviderAdj,
    Remit,
)

ZERO = Decimal("0.00")
AS_OF = dt.date(2026, 11, 20)


class WorldBuilder:
    def __init__(self, seed: int, split: str, id_base: int | None = None, patient_base: int | None = None):
        self.rng = random.Random(seed)
        self.split = split
        base = id_base if id_base is not None else (100000 if split == "dev" else 500000)
        self._claim_n = base
        self._ref_n = base
        self._patient_n = patient_base if patient_base is not None else (1 if split == "dev" else 5001)
        self._deposit_n = base
        self._check_n = self.rng.randint(104000, 108000)
        self.clinic_npi = {cid: invalid_npi(self.rng) for cid in config.CLINICS}

    # ---------------------------------------------------------------- ids
    def claim_id(self) -> str:
        self._claim_n += 1
        return f"CLM-{self._claim_n:06d}"

    def payer_ref(self) -> str:
        self._ref_n += self.rng.randint(1, 40)
        return f"PCR{self._ref_n:08d}"

    def patient(self) -> str:
        self._patient_n += 1
        return f"PATIENT-{self._patient_n:04d}"

    def deposit_id(self) -> str:
        self._deposit_n += 1
        return f"DEP-{self._deposit_n:06d}"

    def check_no(self) -> str:
        self._check_n += self.rng.randint(1, 30)
        return str(self._check_n)

    def eft_trace(self) -> str:
        # 12 digits: never NPI-shaped (10 digits), so the privacy scan's NPI check stays meaningful.
        return str(self.rng.randint(10**11, 10**12 - 1))

    # ------------------------------------------------------------- dates
    def payment_date(self) -> dt.date:
        d = dt.date(2026, 10, 5) + dt.timedelta(days=self.rng.randint(0, 30))
        return weekday_on_or_after(d)

    def dos_before(self, pay_date: dt.date) -> dt.date:
        return weekday_on_or_after(pay_date - dt.timedelta(days=self.rng.randint(14, 32)))

    # ------------------------------------------------------------ claims
    def ledger_claim(
        self,
        payer_id: str,
        clinic_id: str,
        dos: dt.date,
        n_lines: int | None = None,
        patient: str | None = None,
        kx: bool | None = None,
        with_eval: bool | None = None,
    ) -> LedgerClaim:
        rng = self.rng
        n_lines = n_lines or rng.randint(2, 4)
        if with_eval is None:
            with_eval = rng.random() < 0.25
        codes: list[str] = []
        if with_eval:
            codes.append(rng.choice(config.EVAL_CODES))
        pool = config.TIMED_CODES[:]
        rng.shuffle(pool)
        while len(codes) < n_lines:
            codes.append(pool.pop() if pool else rng.choice(config.TIMED_CODES))
        lines = []
        for i, cpt in enumerate(codes, start=1):
            units = 1 if cpt in config.EVAL_CODES else rng.randint(1, 3)
            mods = ["GP"]
            if kx and cpt not in config.EVAL_CODES:
                mods.append("KX")
            if cpt == "97140" and "97530" in codes and rng.random() < 0.5:
                mods.append("59")
            lines.append(LedgerLine(i, cpt, mods, units, money(config.CPT_RATES[cpt] * units)))
        return LedgerClaim(self.claim_id(), patient or self.patient(), clinic_id, payer_id, dos, dos, lines)

    def adjudicate(
        self,
        claim: LedgerClaim,
        mode: str = "paid",
        deny_seqs: set[int] | None = None,
        deny_carc: str | None = None,
        factor: float | None = None,
    ) -> ClaimPay:
        """Payer adjudication. mode: paid | deny_all | deny_some (deny_seqs with deny_carc)."""
        rng = self.rng
        payer = config.PAYERS[claim.payer_id]
        lo, hi = payer["allowed_factor"]
        f = factor if factor is not None else rng.uniform(lo, hi)
        deny_seqs = deny_seqs or set()
        lines: list[LinePay] = []
        copay_left = money(rng.choice([25, 30, 35, 40])) if payer["pr_style"] == "copay" else ZERO
        deductible_left = money(rng.choice([0, 0, 50, 85, 120])) if payer["pr_style"] == "deductible" else ZERO
        for ln in claim.lines:
            charge = ln.billed
            denied = mode == "deny_all" or ln.seq in deny_seqs
            if denied:
                carc = deny_carc or rng.choice(config.GENERIC_DENIAL_CARCS)
                lines.append(
                    LinePay(
                        ln.seq,
                        ln.cpt,
                        list(ln.modifiers),
                        ln.units,
                        charge,
                        ZERO,
                        ZERO,
                        [Adj("CO", carc, charge)],
                        claim.dos_from,
                    )
                )
                continue
            allowed = money(charge * Decimal(str(round(f, 4))))
            adjs = [Adj("CO", "45", charge - allowed)]
            pr = ZERO
            if payer["pr_style"] == "copay" and copay_left > 0:
                amt = min(copay_left, allowed)
                adjs.append(Adj("PR", "3", amt))
                copay_left -= amt
                pr += amt
            elif payer["pr_style"] == "deductible" and deductible_left > 0:
                amt = min(deductible_left, allowed)
                adjs.append(Adj("PR", "1", amt))
                deductible_left -= amt
                pr += amt
            if payer["pr_style"] == "coinsurance20":
                amt = money(allowed * Decimal("0.20"))
                adjs.append(Adj("PR", "2", amt))
                pr += amt
            lines.append(
                LinePay(
                    ln.seq, ln.cpt, list(ln.modifiers), ln.units, charge, allowed, allowed - pr, adjs, claim.dos_from
                )
            )
        paid = sum((lp.paid for lp in lines), ZERO)
        pr_total = sum((a.amount for lp in lines for a in lp.adjs if a.group == "PR"), ZERO)
        status = "denied" if paid == 0 and mode == "deny_all" else "paid"
        return ClaimPay(
            claim.claim_id,
            self.payer_ref(),
            claim.patient_acct,
            status,
            claim.total_billed,
            paid,
            pr_total,
            claim.dos_from,
            lines,
            [],
            true_claim_id=claim.claim_id,
        )

    @staticmethod
    def reversal_of(original: ClaimPay, ref: str) -> ClaimPay:
        rev = copy.deepcopy(original)
        rev.status = "reversal"
        rev.payer_claim_ref = ref
        rev.charge = -rev.charge
        rev.paid = -rev.paid
        rev.patient_resp = -rev.patient_resp
        for lp in rev.lines:
            lp.charge = -lp.charge
            lp.paid = -lp.paid
            lp.allowed = -lp.allowed if lp.allowed is not None else None
            for a in lp.adjs:
                a.amount = -a.amount
        return rev

    # ------------------------------------------------------------ remits
    def remit(
        self,
        doc_id: str,
        fmt: str,
        payer_id: str,
        clinic_id: str,
        claims: list[ClaimPay],
        pay_date: dt.date,
        plbs: list[ProviderAdj] | None = None,
    ) -> Remit:
        plbs = plbs or []
        amount = sum((c.paid for c in claims), ZERO) - sum((p.amount for p in plbs), ZERO)
        method = "EFT" if fmt == "835" else "CHK"
        trace = self.eft_trace() if method == "EFT" else self.check_no()
        return Remit(
            doc_id,
            fmt,
            payer_id,
            config.PAYERS[payer_id]["name"],
            clinic_id,
            self.clinic_npi[clinic_id],
            config.CLINICS[clinic_id]["name"],
            method,
            amount,
            trace,
            pay_date,
            claims,
            plbs,
            {},
            true_trace=trace,
        )

    def eft_deposit(self, r: Remit, amount: Decimal | None = None, lag: int | None = None) -> Deposit:
        lag = lag if lag is not None else self.rng.randint(1, 3)
        alias = config.PAYERS[r.payer_id]["bank_alias"]
        return Deposit(
            self.deposit_id(),
            config.CLINICS[r.clinic_id]["bank_account_id"],
            add_business_days(r.payment_date, lag),
            amount if amount is not None else r.payment_amount,
            f"ACH CREDIT {alias} HCCLAIMPMT TRN {r.trace_number}",
            r.trace_number,
            r.payer_id,
        )

    def check_deposit(
        self, r: Remit, amount: Decimal | None = None, lag: int | None = None, check_no: str | None = None
    ) -> Deposit:
        lag = lag if lag is not None else self.rng.randint(2, 4)
        alias = config.PAYERS[r.payer_id]["bank_alias"]
        return Deposit(
            self.deposit_id(),
            config.CLINICS[r.clinic_id]["bank_account_id"],
            add_business_days(r.payment_date, lag),
            amount if amount is not None else r.payment_amount,
            f"REMOTE DEPOSIT CHK {check_no or r.true_trace} {alias}",
            None,
            r.payer_id,
        )

    # ------------------------------------------------------------ helpers
    def pick(self, path: str, threshold: bool | None = None) -> str:
        options = [
            p
            for p, v in config.PAYERS.items()
            if v["path"] == path and (threshold is None or v["threshold"] == threshold)
        ]
        return self.rng.choice(options)

    def clinic(self) -> str:
        return self.rng.choice(sorted(config.CLINICS))

    @staticmethod
    def doc(case_id: str, n: int, fmt: str) -> str:
        return f"{case_id}-r{n}"

    def simple(
        self,
        case_id: str,
        path: str,
        payer: str | None = None,
        n_claims: int = 1,
        pay_date: dt.date | None = None,
        **claim_kw,
    ) -> tuple[list[LedgerClaim], Remit]:
        payer = payer or self.pick(path, threshold=False)
        clinic = self.clinic()
        pay_date = pay_date or self.payment_date()
        ledger, pays = [], []
        for _ in range(n_claims):
            lc = self.ledger_claim(payer, clinic, self.dos_before(pay_date), **claim_kw)
            ledger.append(lc)
            pays.append(self.adjudicate(lc))
        return ledger, self.remit(self.doc(case_id, 1, path), path, payer, clinic, pays, pay_date)


# ====================================================================== scenarios


def build_case(b: WorldBuilder, case_id: str, scenario: str) -> Case:
    fn = SCENARIOS[scenario]
    case = fn(b, case_id)
    case.scenario = scenario
    case.split = b.split
    return case


def _case(
    case_id: str,
    path: str,
    tags: list[str],
    rationale: str,
    ledger,
    remits,
    deposits,
    fundings,
    intended=None,
    gates=None,
    as_of: dt.date = AS_OF,
) -> Case:
    return Case(
        case_id,
        "",
        path,
        "",
        tags,
        rationale,
        as_of,
        ledger,
        remits,
        deposits,
        fundings,
        intended or {},
        gates or ["inventory: all inputs accounted for"],
    )


def _fund(r: Remit, d: Deposit) -> Funding:
    return Funding(r.doc_id, d.deposit_id, d.amount)


# ---------------------------------------------------------------- 835 path


def e_clean(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "835")
    d = b.eft_deposit(r)
    return _case(
        cid,
        "835",
        ["clean"],
        "One clean EFT claim payment that ties to its deposit by trace; eligible for AUTO_CLEAR.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def e_multi_claim_secondary_key(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "835", n_claims=4)
    # Payer printed its own patient control number on one claim; acct, DOS, charge and payer still match exactly.
    victim = r.claims[b.rng.randrange(len(r.claims))]
    victim.patient_ctrl_no = f"PCN{b.rng.randint(1000000, 9999999)}"
    d = b.eft_deposit(r)
    return _case(
        cid,
        "835",
        ["multi_claim_remit", "clean"],
        "Four-claim EFT remit; one claim carries a payer-assigned control number and must match on the "
        "exact secondary key (rule 6.2.2), which still allows AUTO_CLEAR.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def e_partial_patient_resp(b: WorldBuilder, cid: str) -> Case:
    payer = b.rng.choice(["P02", "P03"])
    ledger, r = b.simple(cid, "835", payer=payer, n_claims=2)
    d = b.eft_deposit(r)
    return _case(
        cid,
        "835",
        ["partial_pay", "patient_resp", "multi_claim_remit"],
        "Contractual reductions plus deductible or coinsurance; patient responsibility must equal the PR "
        "adjustments (R4). No exception expected.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def e_full_denial(b: WorldBuilder, cid: str) -> Case:
    payer = b.pick("835", threshold=False)
    clinic, pd = b.clinic(), b.payment_date()
    c1 = b.ledger_claim(payer, clinic, b.dos_before(pd))
    c2 = b.ledger_claim(payer, clinic, b.dos_before(pd))
    p1 = b.adjudicate(c1)
    p2 = b.adjudicate(c2, mode="deny_all", deny_carc=b.rng.choice(config.GENERIC_DENIAL_CARCS))
    r = b.remit(b.doc(cid, 1, "835"), "835", payer, clinic, [p1, p2], pd)
    d = b.eft_deposit(r)
    return _case(
        cid,
        "835",
        ["full_denial", "multi_claim_remit"],
        "One paid claim and one fully denied claim (non-threshold CARC); each denied line is EX03 REVIEW.",
        [c1, c2],
        [r],
        [d],
        [_fund(r, d)],
    )


def _reversal_setup(b: WorldBuilder, cid: str, corrected: bool) -> Case:
    payer = b.pick("835", threshold=False)
    clinic, pd = b.clinic(), b.payment_date()
    prior = b.ledger_claim(payer, clinic, b.dos_before(pd - dt.timedelta(days=30)))
    original = b.adjudicate(prior, factor=0.50)
    prior.prior_paid = original.paid
    prior.prior_payer_claim_ref = original.payer_claim_ref
    rev = b.reversal_of(original, original.payer_claim_ref)
    pays = [rev]
    if corrected:
        corr = b.adjudicate(prior, factor=0.72)
        pays.append(corr)
    other = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=3)
    op = b.adjudicate(other)
    # make sure the remit pays a positive amount
    pays.append(op)
    r = b.remit(b.doc(cid, 1, "835"), "835", payer, clinic, pays, pd)
    if r.payment_amount <= 0:
        extra = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=4, with_eval=True)
        r.claims.append(b.adjudicate(extra))
        r.payment_amount = sum((c.paid for c in r.claims), ZERO)
        ledger = [prior, other, extra]
    else:
        ledger = [prior, other]
    d = b.eft_deposit(r)
    if corrected:
        tags, why = (
            ["reversal_correction", "multi_claim_remit"],
            (
                "Payer reverses a prior payment and re-pays it corrected in the same remit; the reversal pairs with "
                "the original by payer claim ref and no EX04 is raised."
            ),
        )
    else:
        tags, why = (
            ["reversal_correction", "multi_claim_remit"],
            (
                "Payer reverses a prior payment with no corrected payment in the bundle: EX04 REVIEW for the reversed "
                "amount; the other claim is unaffected."
            ),
        )
    return _case(cid, "835", tags, why, ledger, [r], [d], [_fund(r, d)])


def e_reversal_corrected(b, cid):
    return _reversal_setup(b, cid, corrected=True)


def e_reversal_uncorrected(b, cid):
    return _reversal_setup(b, cid, corrected=False)


def e_duplicate(b: WorldBuilder, cid: str) -> Case:
    ledger, r1 = b.simple(cid, "835", n_claims=2)
    r2 = copy.deepcopy(r1)
    r2.doc_id = b.doc(cid, 2, "835")
    d = b.eft_deposit(r1)
    return _case(
        cid,
        "835",
        ["duplicate_remit", "multi_claim_remit"],
        "The same 835 (same trace and amount) arrives twice; the second copy is EX09 BLOCK and is not "
        "counted again. The first posts normally.",
        ledger,
        [r1, r2],
        [d],
        [_fund(r1, d)],
        intended={"duplicates": [r2.doc_id]},
    )


def _recoupment(b: WorldBuilder, cid: str, path: str) -> Case:
    payer = b.pick(path, threshold=False)
    clinic, pd = b.clinic(), b.payment_date()
    claim_a = b.ledger_claim(payer, clinic, b.dos_before(pd - dt.timedelta(days=45)), n_lines=3)
    orig = b.adjudicate(claim_a)
    claim_a.prior_paid = orig.paid
    claim_a.prior_payer_claim_ref = orig.payer_claim_ref
    ledger, pays = [claim_a], []
    for _ in range(3):
        lc = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=b.rng.randint(3, 4), with_eval=True)
        ledger.append(lc)
        pays.append(b.adjudicate(lc))
    total = sum((p.paid for p in pays), ZERO)
    offset = min(money(b.rng.choice([180, 240, 315, 520, 575, 610])), money(orig.paid))
    offset = min(offset, money(total * Decimal("0.6")))
    plb = ProviderAdj("WO", claim_a.claim_id, offset, true_claim_id=claim_a.claim_id)
    r = b.remit(b.doc(cid, 1, path), path, payer, clinic, pays, pd, [plb])
    d = b.eft_deposit(r) if path == "835" else b.check_deposit(r)
    return _case(
        cid,
        path,
        ["recoupment_cross_remit", "multi_claim_remit"],
        "Payer recoups an earlier overpayment on another claim by offsetting this remit (provider-level "
        "adjustment). EX04 links the offset to the earlier claim; the short cash is not an underpayment "
        "of this remit's claims.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def e_recoupment(b, cid):
    return _recoupment(b, cid, "835")


def _kx(b: WorldBuilder, cid: str, path: str, with_generic: bool) -> Case:
    payer = b.pick(path, threshold=True)
    clinic, pd = b.clinic(), b.payment_date()
    ok = b.ledger_claim(payer, clinic, b.dos_before(pd), kx=True)
    bad = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=3, kx=False, with_eval=False)
    p_ok = b.adjudicate(ok)
    if with_generic:
        # line 1 lacks KX and hits the simulated threshold; line 2 carries KX (added) but is denied for another reason
        bad.lines[1].modifiers.append("KX")
        p_bad = b.adjudicate(bad, mode="deny_some", deny_seqs={1}, deny_carc=config.THRESHOLD_CARC)
        p_bad.lines[1] = b.adjudicate(
            LedgerClaim(bad.claim_id, bad.patient_acct, clinic, payer, bad.dos_from, bad.dos_to, [bad.lines[1]]),
            mode="deny_all",
            deny_carc="50",
        ).lines[0]
        p_bad.paid = sum((lp.paid for lp in p_bad.lines), ZERO)
        p_bad.patient_resp = sum((a.amount for lp in p_bad.lines for a in lp.adjs if a.group == "PR"), ZERO)
        tags = ["kx_threshold_denial", "partial_pay"]
        why = (
            "Simulated therapy threshold: a line without KX is denied (CARC 119) and is EX10 only; another line "
            "with KX denied for a different reason is EX03. EX10 takes precedence on the same line."
        )
    else:
        p_bad = b.adjudicate(bad, mode="deny_all", deny_carc=config.THRESHOLD_CARC)
        tags = ["kx_threshold_denial", "full_denial"]
        why = (
            "Simulated therapy threshold: therapy lines without the KX modifier are denied (CARC 119). Each is "
            "EX10 'KX missing, rebill candidate' REVIEW; the system never adds the modifier."
        )
    r = b.remit(b.doc(cid, 1, path), path, payer, clinic, [p_ok, p_bad], pd)
    d = b.eft_deposit(r) if path == "835" else b.check_deposit(r)
    return _case(cid, path, tags, why, [ok, bad], [r], [d], [_fund(r, d)])


def e_kx(b, cid):
    return _kx(b, cid, "835", with_generic=False)


def e_kx_with_generic_denial(b, cid):
    return _kx(b, cid, "835", with_generic=True)


def e_eft_amount_mismatch(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "835", n_claims=2)
    short = money(b.rng.choice([12.50, 35.00, 0.01 * b.rng.randint(100, 900)]))
    d = b.eft_deposit(r, amount=r.payment_amount - short)
    return _case(
        cid,
        "835",
        ["conflicting_totals", "multi_claim_remit"],
        "The deposit carries the remit's trace number but a smaller amount; EX08 BLOCK with the residual. "
        "Neither amount overwrites the other.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
        intended={"short_funded": [r.doc_id]},
    )


def _imbalance_line(b: WorldBuilder, r: Remit) -> dict:
    cp = r.claims[0]
    lp = cp.lines[0]
    delta = money(b.rng.choice([1.00, 4.50, 10.00]))
    lp.adjs[0].amount += delta  # payer printed a CO-45 amount that does not reconcile
    return {"doc_id": r.doc_id, "payer_claim_ref": cp.payer_claim_ref, "seq": lp.seq, "delta": str(delta)}


def e_line_imbalance(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "835", n_claims=2)
    info = _imbalance_line(b, r)
    d = b.eft_deposit(r)
    return _case(
        cid,
        "835",
        ["conflicting_totals", "multi_claim_remit"],
        "A line's printed adjustment does not reconcile charge to paid: R1 fails on the line and R2 on its "
        "claim. EX05 BLOCK; no plug.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
        intended={"imbalanced": [info]},
        gates=["inventory: all inputs accounted for", "balancing: EX05 raised, never absorbed"],
    )


def e_cash_not_received_and_unapplied(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "835", n_claims=2)
    other = b.pick("835", threshold=False)
    stray_trace = b.eft_trace()
    stray = Deposit(
        b.deposit_id(),
        config.CLINICS[r.clinic_id]["bank_account_id"],
        add_business_days(r.payment_date, 2),
        money(b.rng.randint(150, 1400) + 0.37),
        f"ACH CREDIT {config.PAYERS[other]['bank_alias']} HCCLAIMPMT TRN {stray_trace}",
        stray_trace,
        other,
    )
    return _case(
        cid,
        "835",
        ["cash_not_received", "unapplied_cash", "multi_claim_remit"],
        "The 835 says it paid but no deposit arrived inside the window (EX06); separately an ACH credit "
        "arrived with no remittance (EX07). The 835 is not proof of cash.",
        ledger,
        [r],
        [stray],
        [],
        intended={"unfunded_remits": [r.doc_id], "unapplied_deposits": [stray.deposit_id]},
    )


def e_in_transit(b: WorldBuilder, cid: str) -> Case:
    as_of = AS_OF
    pd = add_business_days(as_of, -3)
    ledger, r = b.simple(cid, "835", pay_date=pd)
    return _case(
        cid,
        "835",
        ["cash_not_received"],
        "Payment dated three business days before as_of with no deposit yet: the window is still open, so "
        "the remit is in transit, not an exception, and it cannot auto-clear.",
        ledger,
        [r],
        [],
        [],
        intended={"unfunded_remits": [r.doc_id], "in_transit": [r.doc_id]},
        as_of=as_of,
    )


def _fallback_claims(b: WorldBuilder, r: Remit, ledger: list[LedgerClaim], clinic: str, payer: str) -> dict:
    """Add one claim that matches only by fallback (DOS printed 1 day off) and one ambiguous claim."""
    pd = r.payment_date
    # fallback: one candidate, equal charge
    fb = b.ledger_claim(payer, clinic, b.dos_before(pd))
    ledger.append(fb)
    fbp = b.adjudicate(fb)
    fbp.patient_ctrl_no = f"PCN{b.rng.randint(1000000, 9999999)}"
    fbp.dos_from = fb.dos_from + dt.timedelta(days=1)
    for lp in fbp.lines:
        lp.dos = fbp.dos_from
    # ambiguous: same patient has two ledger claims within 3 days with equal charge
    pat = b.patient()
    dos1 = b.dos_before(pd)
    a1 = b.ledger_claim(payer, clinic, dos1, n_lines=2, patient=pat, with_eval=False)
    a2 = copy.deepcopy(a1)
    a2.claim_id = b.claim_id()
    a2.dos_from = a2.dos_to = dos1 + dt.timedelta(days=2)
    ledger.extend([a1, a2])
    ap = b.adjudicate(a1)
    ap.patient_ctrl_no = f"PCN{b.rng.randint(1000000, 9999999)}"
    ap.dos_from = dos1 + dt.timedelta(days=1)
    for lp in ap.lines:
        lp.dos = ap.dos_from
    r.claims.extend([fbp, ap])
    r.payment_amount = sum((c.paid for c in r.claims), ZERO) - sum((p.amount for p in r.plbs), ZERO)
    return {"fallback": fbp.payer_claim_ref, "ambiguous": ap.payer_claim_ref}


def e_fallback_dos(b: WorldBuilder, cid: str) -> Case:
    payer = b.pick("835", threshold=False)
    clinic, pd = b.clinic(), b.payment_date()
    base = b.ledger_claim(payer, clinic, b.dos_before(pd))
    r = b.remit(b.doc(cid, 1, "835"), "835", payer, clinic, [b.adjudicate(base)], pd)
    ledger = [base]
    info = _fallback_claims(b, r, ledger, clinic, payer)
    d = b.eft_deposit(r)
    return _case(
        cid,
        "835",
        ["multi_claim_remit"],
        "One claim has a payer-assigned control number and a DOS one day off: a single equal-charge candidate gives a "
        "derived match plus EX01. Another matches two ledger claims within 3 days: EX01 unmatched.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
        intended={"claim_match": info},
    )


def e_fallback_dos_and_imbalance(b: WorldBuilder, cid: str) -> Case:
    case = e_fallback_dos(b, cid)
    r = case.remits[0]
    info = _imbalance_line(b, r)
    case.intended["imbalanced"] = [info]
    case.tags = case.tags + ["conflicting_totals"]
    case.rationale += " Separately, a line's printed adjustment does not reconcile (EX05 BLOCK)."
    return case


# ---------------------------------------------------------------- paper path


def p_clean(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=b.rng.randint(1, 2))
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["clean"],
        "Clean paper remit paid by one check, deposited one-to-one with a payer hint in the bank description.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def p_partial(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=2, n_lines=3)
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["partial_pay", "multi_claim_remit"],
        "Paper remit paying below billed after fee schedule reductions; balances, no exception.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def p_full_denial(b: WorldBuilder, cid: str) -> Case:
    payer = b.pick("pdf", threshold=False)
    clinic, pd = b.clinic(), b.payment_date()
    c1 = b.ledger_claim(payer, clinic, b.dos_before(pd))
    c2 = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=2)
    r = b.remit(
        b.doc(cid, 1, "pdf"),
        "pdf",
        payer,
        clinic,
        [b.adjudicate(c1), b.adjudicate(c2, mode="deny_all", deny_carc="197")],
        pd,
    )
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["full_denial", "multi_claim_remit"],
        "Paper remit with a fully denied claim (CARC 197); EX03 per denied line.",
        [c1, c2],
        [r],
        [d],
        [_fund(r, d)],
    )


def p_multi_claim(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=4)
    d = b.check_deposit(r)
    return _case(
        cid, "pdf", ["multi_claim_remit", "clean"], "Four-claim paper remit, clean.", ledger, [r], [d], [_fund(r, d)]
    )


def p_split_deposit(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=3, n_lines=3)
    part1 = money(r.payment_amount * Decimal(str(round(b.rng.uniform(0.35, 0.65), 2))))
    second_check = b.check_no()
    d1 = b.check_deposit(r, amount=part1, lag=2)
    d2 = b.check_deposit(r, amount=r.payment_amount - part1, lag=4, check_no=second_check)
    r.render["second_check"] = second_check
    return _case(
        cid,
        "pdf",
        ["split_deposit", "multi_claim_remit"],
        "One paper remittance paid by two checks deposited on different days; the two deposits sum exactly "
        "to the remit (one-to-many shape), the unique exact solution.",
        ledger,
        [r],
        [d1, d2],
        [_fund(r, d1), _fund(r, d2)],
    )


def _lockbox(b: WorldBuilder, cid: str, ambiguous: bool) -> Case:
    clinic = b.clinic()
    pd = b.payment_date()
    ledger, remits = [], []
    for i in range(1, 4):
        payer = b.pick("pdf", threshold=False)
        lc = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=b.rng.randint(2, 3))
        ledger.append(lc)
        remits.append(
            b.remit(
                b.doc(cid, i, "pdf"),
                "pdf",
                payer,
                clinic,
                [b.adjudicate(lc)],
                add_business_days(pd, b.rng.randint(0, 1)),
            )
        )
    bank = config.CLINICS[clinic]["bank_account_id"]
    dep_date = add_business_days(max(r.payment_date for r in remits), 2)
    if ambiguous:
        # r3 pays exactly what r2 pays, so {r1, r2} and {r1, r3} both sum to the deposit.
        r2, r3 = remits[1], remits[2]
        ledger[2] = copy.deepcopy(ledger[1])
        ledger[2].claim_id = b.claim_id()
        ledger[2].patient_acct = b.patient()
        ledger[2].payer_id = r2.payer_id
        cp = copy.deepcopy(r2.claims[0])
        cp.patient_ctrl_no = ledger[2].claim_id
        cp.true_claim_id = ledger[2].claim_id
        cp.patient_acct = ledger[2].patient_acct
        cp.payer_claim_ref = b.payer_ref()
        remits[2] = b.remit(r3.doc_id, "pdf", r2.payer_id, clinic, [cp], r3.payment_date)
        funded = remits[:2]
        amount = sum((r.payment_amount for r in funded), ZERO)
        dep = Deposit(b.deposit_id(), bank, dep_date, amount, f"LOCKBOX DEPOSIT {len(funded)} ITEMS", None, None)
        return _case(
            cid,
            "pdf",
            ["lockbox_aggregate", "multi_claim_remit"],
            "Adversarial lockbox: two different subsets of open check remits sum exactly to the deposit, so "
            "nothing is matched or guessed; all items stay in REVIEW.",
            ledger,
            remits,
            [dep],
            [Funding(r.doc_id, dep.deposit_id, r.payment_amount) for r in funded],
            intended={"ambiguous_cash": True, "unfunded_remits": [remits[2].doc_id]},
        )
    amount = sum((r.payment_amount for r in remits), ZERO)
    dep = Deposit(b.deposit_id(), bank, dep_date, amount, f"LOCKBOX DEPOSIT {len(remits)} ITEMS", None, None)
    fundings = [Funding(r.doc_id, dep.deposit_id, r.payment_amount) for r in remits]
    return _case(
        cid,
        "pdf",
        ["lockbox_aggregate", "multi_claim_remit"],
        "Three paper checks from different payers deposited as one lockbox line with no payer hint; only "
        "the full set sums to the deposit (many-to-one shape).",
        ledger,
        remits,
        [dep],
        fundings,
    )


def p_lockbox(b, cid):
    return _lockbox(b, cid, ambiguous=False)


def p_lockbox_ambiguous(b, cid):
    return _lockbox(b, cid, ambiguous=True)


def p_ocr_degraded(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=2)
    r.render["degraded"] = True
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["ocr_degraded", "multi_claim_remit"],
        "Degraded layout: varied labels, date formats, "
        "spacing noise and a watermark; values are unchanged and must still be extracted exactly.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def p_ocr_degraded_partial(b: WorldBuilder, cid: str) -> Case:
    payer = b.pick("pdf", threshold=False)
    clinic, pd = b.clinic(), b.payment_date()
    c1 = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=3)
    c2 = b.ledger_claim(payer, clinic, b.dos_before(pd), n_lines=3)
    r = b.remit(
        b.doc(cid, 1, "pdf"),
        "pdf",
        payer,
        clinic,
        [b.adjudicate(c1), b.adjudicate(c2, mode="deny_some", deny_seqs={2}, deny_carc="96")],
        pd,
    )
    r.render["degraded"] = True
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["ocr_degraded", "partial_pay", "multi_claim_remit"],
        "Degraded layout with one denied line (CARC 96) inside an otherwise paid claim; EX03 on that line.",
        [c1, c2],
        [r],
        [d],
        [_fund(r, d)],
    )


def p_missing_fields(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=2, n_lines=3)
    r.trace_number = None  # check number not printed
    lp = r.claims[0].lines[1]
    lp.allowed = None  # allowed amount column blank on one line
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["missing_field", "multi_claim_remit"],
        "Check number and one line's allowed amount are not printed. Both stay null (EX12 REVIEW); nothing "
        "is filled. Cash still matches on amount.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
        intended={
            "missing": [
                {"doc_id": r.doc_id, "field": "trace_number"},
                {"doc_id": r.doc_id, "field": "allowed", "payer_claim_ref": r.claims[0].payer_claim_ref, "seq": lp.seq},
            ]
        },
    )


def p_conflicting_claim_total(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=2, n_lines=3)
    cp = r.claims[1]
    delta = money(b.rng.choice([5.00, 20.00, 45.00]))
    cp.paid += delta  # printed claim total paid disagrees with its lines
    r.payment_amount = sum((c.paid for c in r.claims), ZERO)
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["conflicting_totals", "multi_claim_remit"],
        "A claim's printed total paid disagrees with the sum of its lines (R2). EX05 BLOCK with the residual; "
        "the check amount equals the printed remit total.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
        intended={"imbalanced": [{"doc_id": r.doc_id, "payer_claim_ref": cp.payer_claim_ref, "delta": str(delta)}]},
        gates=["inventory: all inputs accounted for", "balancing: EX05 raised, never absorbed"],
    )


def p_multi_page(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=b.rng.randint(11, 14))
    r.render["multi_page"] = True
    d = b.check_deposit(r)
    return _case(
        cid,
        "pdf",
        ["multi_page_table", "multi_claim_remit"],
        "Claim table continues across pages with repeated headers; every claim must be extracted once.",
        ledger,
        [r],
        [d],
        [_fund(r, d)],
    )


def p_kx(b, cid):
    return _kx(b, cid, "pdf", with_generic=False)


def p_recoupment(b, cid):
    return _recoupment(b, cid, "pdf")


def p_unapplied_and_not_received(b: WorldBuilder, cid: str) -> Case:
    ledger, r = b.simple(cid, "pdf", n_claims=2)
    other = [p for p in config.PAYERS if config.PAYERS[p]["path"] == "pdf" and p != r.payer_id][0]
    stray = Deposit(
        b.deposit_id(),
        config.CLINICS[r.clinic_id]["bank_account_id"],
        add_business_days(r.payment_date, 3),
        money(b.rng.randint(90, 700) + 0.15),
        f"REMOTE DEPOSIT CHK {b.check_no()} {config.PAYERS[other]['bank_alias']}",
        None,
        other,
    )
    return _case(
        cid,
        "pdf",
        ["cash_not_received", "unapplied_cash", "multi_claim_remit"],
        "A paper remit whose check never reached the bank (EX06) and a deposited check from another payer "
        "with no remittance (EX07).",
        ledger,
        [r],
        [stray],
        [],
        intended={"unfunded_remits": [r.doc_id], "unapplied_deposits": [stray.deposit_id]},
    )


SCENARIOS = {name: fn for name, fn in globals().items() if name.startswith(("e_", "p_")) and callable(fn)}


def build_split(
    split: str,
    seed: int | None = None,
    prefix: str | None = None,
    id_base: int | None = None,
    patient_base: int | None = None,
) -> list[Case]:
    if seed is None:
        seed = config.DEV_SEED if split == "dev" else config.HOLDOUT_SEED
    plan = config.DEV_PLAN if split == "dev" else config.HOLDOUT_PLAN
    b = WorldBuilder(seed, split, id_base, patient_base)
    prefix = prefix or ("dev" if split == "dev" else "hold")
    return [build_case(b, f"{prefix}-{i:03d}", scen) for i, scen in enumerate(plan, start=1)]
