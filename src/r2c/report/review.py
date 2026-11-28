"""Human review screen and resolution log (D-039), built from a run's saved outputs only.

    r2c report --review RUN_DIR --inputs-root DIR   # writes RUN_DIR/review.html
    r2c review import DECISIONS.jsonl --run RUN_DIR # validates, appends to RUN_DIR/resolutions.jsonl

The page is one self-contained HTML file: no server, no external script, no network call. It lists the review queue
in the rule table's order and shows, for each item, the values the system read and the text each value was cited
from, with the cited characters highlighted. A reviewer approves, corrects or rejects each item with a reason code and
a note. Decisions stay in the browser until exported as JSON lines; the import command checks them against the run
and appends them to an append-only resolution log.

Nothing here posts cash or changes a run. A decision records what a person decided, and the posting itself happens in
the customer's own system.
"""

from __future__ import annotations

import datetime as dt
import html
import json
from pathlib import Path

from r2c.ingest.pdf_text import page_texts
from r2c.report.queue import load_run, queue_rows

ACTIONS = {
    "approve": "Agree with the proposed disposition",
    "correct": "A value or match is wrong; give the corrected value",
    "reject": "The exception or its disposition is wrong",
}
# Starter list for the customer's controller to sign off (D-039); every code is explained on the page.
REASON_CODES = {
    "CONFIRMED": "The exception is real and is handled as proposed",
    "VALUE_FIXED": "A value on the document was misread; corrected from the source",
    "MATCH_FIXED": "The remit was matched to the wrong claim or deposit, or not matched; corrected",
    "PAYER_ERROR": "The payer paid or reported it wrong; follow up with the payer",
    "DUPLICATE": "Confirmed duplicate; post once",
    "CASH_PENDING": "Deposit not yet in the bank; recheck later",
    "NOT_AN_EXCEPTION": "False alarm; nothing is wrong",
    "OTHER": "None of the above; the note says why",
}
_REMIT_FIELDS = ("payer_name", "payee_npi", "payment_method", "payment_amount", "trace_number", "payment_date")
_CLAIM_FIELDS = ("patient_ctrl_no", "patient_acct", "status", "dos_from", "charge", "paid", "patient_resp")
_LINE_FIELDS = ("cpt", "modifiers", "units", "charge", "allowed", "paid")


class ReviewImportError(ValueError):
    pass


def _e(x: object) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _snippet(texts: list[str], page: int, span: tuple[int, int], pad: int = 60) -> str:
    """The cited line, with the cited characters marked."""
    if page < 1 or page > len(texts):
        return ""
    t = texts[page - 1]
    s, e = span
    a = t.rfind("\n", 0, s) + 1
    b = t.find("\n", e)
    b = len(t) if b < 0 else b
    a, b = max(a, s - pad), min(b, e + pad)
    return f"{_e(t[a:s])}<mark>{_e(t[s:e])}</mark>{_e(t[e:b])}"


def _evidence(out: dict, entity: str, texts_of) -> str:
    parts = entity.split("|")
    doc = parts[0]
    remit = next((r for r in out.get("extraction", []) if r["doc_id"] == doc), None)
    if remit is None:  # a deposit-level item: show its links instead
        links = [x for x in out.get("deposit_links", []) if x.get("deposit_id") == doc]
        if not links:
            return '<p class="muted">No remittance document for this item.</p>'
        lis = "".join(f"<li>{_e(x.get('remit_id'))} → {_e(x.get('deposit_id'))}</li>" for x in links)
        return f'<p class="muted">Deposit links in this run:</p><ul class="links">{lis}</ul>'
    cites = out.get("provenance", {}).get(doc, {})
    texts = texts_of(doc) if remit.get("format") == "pdf" else None
    rows: list[str] = []

    def row(label: str, key: str, value: object) -> None:
        c = cites.get(key)
        if remit.get("format") != "pdf":
            src = '<span class="muted">parsed from the 835</span>'
        elif value is None:
            src = '<span class="muted">blank: not printed or unreadable</span>'
        elif c and texts:
            src = f"<code>p{c['page']}: {_snippet(texts, c['page'], tuple(c['span']))}</code>"
        else:
            src = '<span class="warn">uncited: the cite check rejected it, so the item is blocked</span>'
        rows.append(f"<tr><th>{_e(label)}</th><td>{_e(value)}</td><td>{src}</td></tr>")

    for f in _REMIT_FIELDS:
        row(f"remit.{f}", f"{doc}::remit.{f}", remit.get(f))
    claims = remit.get("claims", [])
    claim = None
    if len(parts) > 1:
        ref = parts[1]
        claim = next((c for c in claims if str(c.get("payer_claim_ref")) == ref), None)
        if claim is None and ref.startswith("?") and ref[1:].isdigit() and int(ref[1:]) <= len(claims):
            claim = claims[int(ref[1:]) - 1]  # unreadable claim number: keyed by position
    if claim is not None:
        ck = f"{doc}|{claim.get('payer_claim_ref')}"
        row("claim.payer_claim_ref", f"{ck}::claim.payer_claim_ref", claim.get("payer_claim_ref"))
        for f in _CLAIM_FIELDS:
            row(f"claim.{f}", f"{ck}::claim.{f}", claim.get(f))
        seq = parts[2] if len(parts) > 2 and parts[2].isdigit() else None
        for ln in claim.get("lines", []):
            if seq is not None and str(ln.get("seq")) != seq:
                continue
            for f in _LINE_FIELDS:
                row(f"line {ln.get('seq')}.{f}", f"{ck}|{ln.get('seq')}::line.{f}", ln.get(f))
    table = f'<table class="ev"><tr><th>Field</th><th>Value</th><th>Cited from</th></tr>{"".join(rows)}</table>'
    if texts:  # the whole page, so a reviewer can find a value the system left blank or could not verify
        pages = "".join(f"<pre>{_e(t)}</pre>" for t in texts)
        table += f'<details class="src"><summary>Source text of {_e(doc)}</summary>{pages}</details>'
    return table


def _run_id(run_dir: Path) -> str:
    """The run id recorded in the run's manifest (a tracked release run's folder name is not its id)."""
    m = run_dir / "manifest.json"
    if m.exists():
        return str(json.loads(m.read_text(encoding="utf-8")).get("run_id") or run_dir.name)
    return run_dir.name


def build_review(run_dir: Path, inputs_root: Path) -> str:
    outputs, narr, missing = load_run(run_dir)
    rows = queue_rows(outputs, narr)
    run_id = _run_id(run_dir)
    cache: dict[tuple[str, str], list[str]] = {}

    def texts_for(cid: str):
        def get(doc: str) -> list[str] | None:
            if (cid, doc) not in cache:
                pdf = inputs_root / cid / "inputs" / "remits" / f"{doc}.pdf"
                cache[(cid, doc)] = page_texts(pdf) if pdf.exists() else []
            return cache[(cid, doc)] or None

        return get

    cards = []
    for r in rows:
        cid = r["ex_id"].split("|")[0]
        ev = _evidence(outputs[cid], r["entity"], texts_for(cid))
        narrative = f'<p class="narr">{_e(r["narrative"])}</p>' if r.get("narrative") else ""
        cards.append(
            f'<article class="item" data-id="{_e(r["ex_id"])}" data-disp="{_e(r["disposition"])}" '
            f'data-type="{_e(r["type"])}">'
            f'<header><span class="rank">#{r["rank"]}</span><span class="badge {_e(r["disposition"]).lower()}">'
            f'{_e(r["disposition"])}</span><span class="type">{_e(r["type"])}</span>'
            f'<span class="amt">${_e(r["dollars_at_risk"])}</span><span class="age">{_e(r["age_days"])} days</span>'
            f"</header>"
            f'<p class="meta">{_e(r["payer"])} · <code>{_e(r["entity"])}</code> · rule {_e(r["rule_id"])}</p>'
            f'<p class="detail">{_e(r["detail"])}</p><p class="next"><b>Next step:</b> {_e(r["next_step"])}</p>'
            f"{narrative}<details><summary>Evidence</summary>{ev}</details>"
            f'<div class="decide"><select class="action"><option value="">Decision…</option>'
            + "".join(f'<option value="{k}" title="{_e(v)}">{k}</option>' for k, v in ACTIONS.items())
            + '</select><select class="reason"><option value="">Reason code…</option>'
            + "".join(f'<option value="{k}" title="{_e(v)}">{k}</option>' for k, v in REASON_CODES.items())
            + '</select><input class="value" placeholder="Corrected value (for correct)">'
            '<input class="note" placeholder="Note"><span class="saved"></span></div></article>'
        )
    codes = "".join(f"<li><b>{k}</b>: {_e(v)}</li>" for k, v in REASON_CODES.items())
    skipped = (
        f'<p class="warn">Cases with no saved output (not in this queue): {_e(", ".join(missing))}</p>'
        if missing
        else ""
    )
    counts = {d: sum(r["disposition"] == d for r in rows) for d in ("BLOCK", "REVIEW")}
    return _PAGE.format(
        run=_e(run_id),
        run_json=json.dumps(run_id).replace("</", "<\\/"),  # safe inside <script>
        n=len(rows),
        block=counts["BLOCK"],
        review=counts["REVIEW"],
        types="".join(f'<option value="{t}">{t}</option>' for t in sorted({r["type"] for r in rows})),
        cards="\n".join(cards),
        codes=codes,
        skipped=skipped,
    )


def write_review(run_dir: Path, inputs_root: Path) -> Path:
    p = run_dir / "review.html"
    p.write_text(build_review(run_dir, inputs_root), encoding="utf-8", newline="\n")
    return p


def import_decisions(decisions_file: Path, run_dir: Path) -> dict:
    """Validate exported decisions against the run and append them to RUN_DIR/resolutions.jsonl (append-only; a later
    decision on the same item supersedes an earlier one when read, and both stay on record). Raises on any invalid
    line, before anything is written."""
    outputs, narr, _ = load_run(run_dir)
    items = {r["ex_id"]: r for r in queue_rows(outputs, narr)}
    rows = []
    for n, line in enumerate(decisions_file.read_text(encoding="utf-8").splitlines(), start=1):
        if not line.strip():
            continue
        try:
            d = json.loads(line)
        except json.JSONDecodeError as err:
            raise ReviewImportError(f"line {n}: not JSON ({err})") from err
        problems = []
        if d.get("run_id") != _run_id(run_dir):
            problems.append(f"run_id {d.get('run_id')!r} is not {_run_id(run_dir)!r}")
        if d.get("ex_id") not in items:
            problems.append(f"ex_id {d.get('ex_id')!r} is not in this run's queue")
        if d.get("action") not in ACTIONS:
            problems.append(f"action {d.get('action')!r} is not one of {sorted(ACTIONS)}")
        if d.get("reason_code") not in REASON_CODES:
            problems.append(f"reason_code {d.get('reason_code')!r} is not a known code")
        if not str(d.get("reviewer") or "").strip():
            problems.append("reviewer is missing")
        if d.get("action") == "correct" and not str(d.get("corrected_value") or "").strip():
            problems.append("a correction needs corrected_value")
        if d.get("reason_code") == "OTHER" and not str(d.get("note") or "").strip():
            problems.append("reason OTHER needs a note")
        try:
            dt.datetime.fromisoformat(str(d.get("decided_at")))
        except ValueError:
            problems.append(f"decided_at {d.get('decided_at')!r} is not an ISO timestamp")
        if problems:
            raise ReviewImportError(f"line {n}: " + "; ".join(problems))
        item = items[d["ex_id"]]
        rows.append(
            {
                "run_id": d["run_id"],
                "ex_id": d["ex_id"],
                "proposed_disposition": item["disposition"],
                "type": item["type"],
                "dollars_at_risk": item["dollars_at_risk"],
                "action": d["action"],
                "reason_code": d["reason_code"],
                "corrected_value": d.get("corrected_value") or None,
                "note": d.get("note") or "",
                "reviewer": str(d["reviewer"]).strip(),
                "decided_at": d["decided_at"],
                "imported_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
            }
        )
    log = run_dir / "resolutions.jsonl"
    with log.open("a", encoding="utf-8", newline="\n") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    latest: dict[str, dict] = {}
    for ln in log.read_text(encoding="utf-8").splitlines():
        if ln.strip():
            r = json.loads(ln)
            latest[r["ex_id"]] = r
    return {
        "imported": len(rows),
        "decided_items": len(latest),
        "open_items": len(items) - len(set(latest) & set(items)),
        "by_action": {a: sum(r["action"] == a for r in latest.values()) for a in ACTIONS},
    }


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Remit Review Queue</title>
<style>
:root {{ --bg:#fbfaf8; --fg:#1f2328; --muted:#6a6f76; --card:#fff; --line:#e4e2dd; --block:#b42318; --review:#9a6700;
  --mark:#fde68a; --warn:#b42318; --accent:#1f6feb; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ --bg:#111315; --fg:#e8e6e3; --muted:#9aa0a6;
  --card:#1a1d20; --line:#2c3035; --block:#ff7b72; --review:#e3b341; --mark:#6b5a12; --warn:#ff7b72;
  --accent:#58a6ff; }} }}
:root[data-theme="dark"] {{ --bg:#111315; --fg:#e8e6e3; --muted:#9aa0a6; --card:#1a1d20; --line:#2c3035;
  --block:#ff7b72; --review:#e3b341; --mark:#6b5a12; --warn:#ff7b72; --accent:#58a6ff; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--bg); color:var(--fg); font:15px/1.45 system-ui,-apple-system,Segoe UI,sans-serif; }}
main {{ max-width:1100px; margin:0 auto; padding:16px; }}
h1 {{ font-size:22px; margin:8px 0 4px; }}
.muted, .meta {{ color:var(--muted); }} .warn {{ color:var(--warn); }}
.bar {{ display:flex; flex-wrap:wrap; gap:8px; align-items:center; margin:12px 0; position:sticky; top:0;
  background:var(--bg); padding:8px 0; z-index:1; border-bottom:1px solid var(--line); }}
.bar input, .bar select, .bar button, .decide select, .decide input {{ font:inherit; padding:6px 8px;
  border:1px solid var(--line); border-radius:6px; background:var(--card); color:var(--fg); }}
.bar button {{ cursor:pointer; border-color:var(--accent); color:var(--accent); }}
.item {{ background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px 14px; margin:10px 0; }}
.item header {{ display:flex; flex-wrap:wrap; gap:10px; align-items:baseline; font-weight:600; }}
.badge {{ padding:1px 8px; border-radius:999px; font-size:12px; border:1px solid currentColor; }}
.badge.block {{ color:var(--block); }} .badge.review {{ color:var(--review); }}
.amt {{ margin-left:auto; }} .rank, .age {{ color:var(--muted); font-weight:400; }}
.detail {{ margin:6px 0; }} .narr {{ border-left:3px solid var(--line); padding-left:10px; color:var(--muted); }}
details summary {{ cursor:pointer; color:var(--accent); }}
.ev {{ width:100%; border-collapse:collapse; margin-top:8px; font-size:13px; display:block; overflow-x:auto; }}
.ev th, .ev td {{ text-align:left; padding:4px 6px; border-top:1px solid var(--line); vertical-align:top; }}
.ev code {{ white-space:pre-wrap; word-break:break-word; }}
.src pre {{ white-space:pre-wrap; font:12px/1.4 ui-monospace,Consolas,monospace; border:1px solid var(--line);
  border-radius:6px; padding:8px; overflow-x:auto; }}
mark {{ background:var(--mark); color:inherit; border-radius:2px; }}
.decide {{ display:flex; flex-wrap:wrap; gap:6px; margin-top:10px; }} .decide input.note {{ flex:1; min-width:160px; }}
.saved {{ color:var(--muted); font-size:12px; align-self:center; }}
.item.done {{ opacity:.65; }}
code {{ font-family:ui-monospace,SFMono-Regular,Consolas,monospace; font-size:12.5px; }}
footer {{ color:var(--muted); font-size:13px; margin:24px 0; }}
</style></head>
<body><main>
<h1>Review queue · run <code>{run}</code></h1>
<p class="muted">{n} items ({block} BLOCK, {review} REVIEW), ranked BLOCK first, then dollars at risk, then age. Nothing
here posts: a decision records what you decided, and posting happens in your own system. Decisions stay in this
browser until you export them.</p>
{skipped}
<div class="bar"><input id="who" placeholder="Reviewer name"><select id="fdisp"><option value="">All dispositions
</option><option>BLOCK</option><option>REVIEW</option></select><select id="ftype"><option value="">All types</option>
{types}</select><input id="q" placeholder="Search"><label><input type="checkbox" id="open"> Open only</label>
<span id="count" class="muted"></span><button id="export">Export decisions</button>
<span id="status" class="warn" role="status"></span></div>
{cards}
<footer><p><b>Reason codes</b> (a starter list for your controller to sign off):</p><ul>{codes}</ul>
<p>Import the export with <code>r2c review import decisions.jsonl --run RUN_DIR</code>: every line is checked against
this run and appended to <code>resolutions.jsonl</code>, which is never rewritten.</p></footer>
</main>
<script>
(function () {{
  var RUN = {run_json};
  var KEY = "r2c-review-" + RUN;
  function load() {{ try {{ return JSON.parse(localStorage.getItem(KEY) || "{{}}"); }} catch (e) {{ return {{}}; }} }}
  function save(s) {{ try {{ localStorage.setItem(KEY, JSON.stringify(s)); }} catch (e) {{}} }}
  var state = load();
  var who = document.getElementById("who");
  try {{ who.value = localStorage.getItem("r2c-reviewer") || ""; }} catch (e) {{}}
  who.addEventListener("change", function () {{
    try {{ localStorage.setItem("r2c-reviewer", who.value); }} catch (e) {{}}
  }});
  var items = Array.prototype.slice.call(document.querySelectorAll(".item"));
  items.forEach(function (el) {{
    var id = el.dataset.id, d = state[id] || {{}};
    var f = {{ action: el.querySelector(".action"), reason: el.querySelector(".reason"),
      value: el.querySelector(".value"), note: el.querySelector(".note") }};
    f.action.value = d.action || ""; f.reason.value = d.reason_code || "";
    f.value.value = d.corrected_value || ""; f.note.value = d.note || "";
    function mark() {{ el.classList.toggle("done", !!(state[id] && state[id].action && state[id].reason_code)); }}
    mark();
    ["change", "input"].forEach(function (ev) {{
      el.querySelector(".decide").addEventListener(ev, function () {{
        state[id] = {{ action: f.action.value, reason_code: f.reason.value, corrected_value: f.value.value,
          note: f.note.value, decided_at: new Date().toISOString() }};
        save(state); mark(); el.querySelector(".saved").textContent = "saved in this browser"; filter();
      }});
    }});
  }});
  function filter() {{
    var dsp = document.getElementById("fdisp").value, ty = document.getElementById("ftype").value;
    var q = document.getElementById("q").value.toLowerCase(), open = document.getElementById("open").checked, n = 0;
    items.forEach(function (el) {{
      var s = state[el.dataset.id], done = !!(s && s.action && s.reason_code);
      var show = (!dsp || el.dataset.disp === dsp) && (!ty || el.dataset.type === ty) &&
        (!q || el.textContent.toLowerCase().indexOf(q) >= 0) && (!open || !done);
      el.style.display = show ? "" : "none"; if (show) n++;
    }});
    document.getElementById("count").textContent = n + " shown";
  }}
  ["fdisp", "ftype", "q", "open"].forEach(function (i) {{
    document.getElementById(i).addEventListener("input", filter);
    document.getElementById(i).addEventListener("change", filter);
  }});
  filter();
  document.getElementById("export").addEventListener("click", function () {{
    var st = document.getElementById("status"); st.textContent = "";
    if (!who.value.trim()) {{ st.textContent = "Enter your name as reviewer first."; who.focus(); return; }}
    var lines = Object.keys(state).filter(function (k) {{ return state[k].action && state[k].reason_code; }})
      .map(function (k) {{ var s = state[k]; return JSON.stringify({{ run_id: RUN, ex_id: k, action: s.action,
        reason_code: s.reason_code, corrected_value: s.corrected_value || null, note: s.note || "",
        reviewer: who.value.trim(), decided_at: s.decided_at }}); }});
    var blob = new Blob([lines.join("\\n") + "\\n"], {{ type: "application/x-ndjson" }});
    var a = document.createElement("a"); a.href = URL.createObjectURL(blob);
    a.download = "decisions-" + RUN + ".jsonl"; document.body.appendChild(a); a.click(); a.remove();
  }});
}})();
</script></body></html>
"""
