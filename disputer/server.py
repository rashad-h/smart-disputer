"""One review screen. Stdlib only.
python -m disputer.server --client hughes --notice mock/hughes/dispute_notice_DP-2026-0412.json --extra mock/hughes data/pack/this-week/hughes
Run 1 uses the client folder only. Run 2 adds the --extra folders. Same code for both."""
import argparse, html, json
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, quote, urlparse
from .agent import Case
from . import sources as S

A = None
OUT = Path("out")
STATE = {"run": 1}
E = html.escape


def load(name):
    p = OUT / name
    return json.loads(p.read_text()) if p.exists() else {}


def save(name, data):
    OUT.mkdir(exist_ok=True)
    (OUT / name).write_text(json.dumps(data, indent=2, ensure_ascii=False))


def build():
    extra = [Path(e) for e in A.extra] if STATE["run"] == 2 else []
    case = Case(A.pack, A.client, A.notice, extra, load("answers.json")).run()
    d = load("decisions.json").get(f"{case['case_id']}#run{STATE['run']}")
    if d:
        case["approval"] = d
    save("case.json", case)
    return case


def mock_tag(m):
    return '<span class="mock">MOCK</span>' if m else '<span class="real">PACK</span>'


def ev_html(e):
    s = e["source"]
    link = f"/source?path={quote(s['path'])}&q={quote(e.get('quote', ''))}&loc={quote(s.get('locator', ''))}"
    who = f"<b>{E(e['author'])}:</b> " if e.get("author") else ""
    q = f"<q>{E(e['quote'])}</q>" if e.get("quote") else "<i>checked in code</i>"
    note = f"<div class='note'>{E(e['note'])}</div>" if e.get("note") else ""
    return (f"<li>{who}{q}{note}<a class='src' target='_blank' href='{link}'>{mock_tag(s['mock'])} {E(s['path'])} · {E(s.get('locator', ''))}"
            f"{' · ' + E(s['date']) if s.get('date') else ''}</a></li>")


CSS = """body{font:15px/1.45 -apple-system,Segoe UI,sans-serif;margin:0;background:#f5f5f2;color:#1b1b1b}
header{background:#14213d;color:#fff;padding:14px 28px;display:flex;gap:28px;align-items:center;flex-wrap:wrap}
header h1{font-size:19px;margin:0}.big{font-size:26px;font-weight:700}.k{font-size:11px;text-transform:uppercase;opacity:.75;letter-spacing:.05em}
main{max-width:1080px;margin:18px auto;padding:0 18px}.card{background:#fff;border:1px solid #ddd;border-radius:8px;padding:14px 18px;margin:12px 0}
h2{font-size:15px;margin:0 0 8px;text-transform:uppercase;letter-spacing:.04em;color:#444}
.item{border-left:5px solid #bbb;padding:6px 12px;margin:9px 0}.found{border-color:#2a9d5c}.not_found{border-color:#c0392b}.conflict{border-color:#e08e0b}
.st{font-size:11px;font-weight:700;padding:2px 7px;border-radius:10px;color:#fff;margin-left:6px}.st.found{background:#2a9d5c}.st.not_found{background:#c0392b}.st.conflict{background:#e08e0b}
ul{margin:6px 0;padding-left:18px}li{margin:6px 0}q{font-style:italic}.note{color:#555;font-size:13px}
a.src{display:block;font-size:12px;color:#1a4fa3;text-decoration:none;font-family:ui-monospace,monospace}a.src:hover{text-decoration:underline}
.mock{background:#b5179e;color:#fff;font-size:10px;font-weight:700;padding:1px 5px;border-radius:3px}.real{background:#457b9d;color:#fff;font-size:10px;font-weight:700;padding:1px 5px;border-radius:3px}
.risk{background:#fff1f0;border:1px solid #e0a09a}.flag{background:#fff8e1;border:1px solid #e0c46c}.q{background:#eef4ff;border:1px solid #9db8e8}
button,input[type=submit]{font:inherit;padding:7px 14px;border-radius:6px;border:1px solid #14213d;background:#14213d;color:#fff;cursor:pointer}
button.alt{background:#fff;color:#14213d}input[type=text]{font:inherit;padding:7px;width:340px;border:1px solid #999;border-radius:6px}
.rec{font-size:20px;font-weight:700}.fight{color:#1e7a45}.needs_evidence{color:#b9770e}.partial_refund,.accept{color:#a93226}
.bar form{display:inline}.on{outline:3px solid #fca311}mark{background:#ffe066}pre{white-space:pre-wrap;background:#fff;padding:18px;border:1px solid #ddd;border-radius:8px}"""


def page(c):
    d, cov, rec = c["dispute"], c["coverage"], c["recommendation"]
    h = [f"<!doctype html><meta charset=utf-8><title>Smart Disputer · {E(c['case_id'])}</title><style>{CSS}</style>"]
    h.append(f"<header><h1>Smart Disputer</h1><div><div class=k>Case {mock_tag(d['mock'])}</div>{E(c['case_id'])} · {E(c['client'])} v {E(c['customer'])}</div>"
             f"<div><div class=k>At stake</div><span class=big>£{E(d['at_stake'])}</span> (£{E(d['amount'])} + £{E(d['fee'])} fee)</div>"
             f"<div><div class=k>Respond by</div>{E(str(d['respond_by']))}</div>"
             f"<div><div class=k>Evidence</div><span class=big>{cov['found']} of {cov['total']}</span></div></header><main>")
    r = STATE["run"]
    h.append(f"<div class='card bar'><form method=post action=/run><button name=run value=1 class='{'on' if r == 1 else 'alt'}'>Run 1: firm's files only</button> "
             f"<button name=run value=2 class='{'on' if r == 2 else 'alt'}'>Run 2: + new evidence folders</button></form> "
             f"<form method=post action=/reset><button class=alt>Reset demo</button></form>"
             f"<div class=note>Read: {c['inputs']['counts']['bank_transactions']} bank lines, {c['inputs']['counts']['emails']} emails, "
             f"{c['inputs']['counts']['chat_messages']} chat messages, {c['inputs']['counts']['documents']} PDFs from "
             + ", ".join(f"<code>{E(Path(x['path']).name)}</code>{' ' + mock_tag(True) if x['mock'] else ''}" for x in c['inputs']['roots']) + "</div></div>")
    h.append(f"<div class=card><h2>Dispute notice {mock_tag(d['mock'])}</h2>{E(str(d['reason']))}. Customer says: <q>{E(d['statement'])}</q>"
             f"<a class=src target=_blank href='/source?path={quote(d['source']['path'])}'>{E(d['source']['path'])}</a>"
             f"<div class=note>In the data pack the customer paid by bank transfer. The card dispute is a mocked scenario.</div></div>")
    h.append(f"<div class=card><h2>Recommendation</h2><div class='rec {rec['action']}'>{E(rec['action'].replace('_', ' ').upper())}</div>"
             + "".join(f"<div>{E(x)}</div>" for x in rec["reasons"]) + "<div class=note>No win probability is shown. The accountant decides.</div></div>")
    for q in c["open_questions"]:
        if q["answer"]:
            h.append(f"<div class='card q'><h2>Question for the client · answered</h2>{E(q['text'])}<br><b>Answer:</b> <q>{E(q['answer'])}</q> <span class=note>saved {E(str(q['answered_at']))}</span></div>")
        else:
            h.append(f"<div class='card q'><h2>Question for the client · waiting</h2>{E(q['text'])}<form method=post action=/answer style='margin-top:8px'>"
                     f"<input type=hidden name=id value='{E(q['id'])}'><input type=text name=answer placeholder=\"Client's reply\"> <input type=submit value='Save reply'></form></div>")
    for k in c["risks"]:
        h.append(f"<div class='card risk'><h2>⚠ Risk · {E(k['status'])}</h2>{E(k['summary'])}<ul>{''.join(ev_html(e) for e in k['evidence'])}</ul></div>")
    for k in c["flags"]:
        h.append(f"<div class='card flag'><h2>Instruction found inside evidence · ignored</h2>{E(k['summary'])}<ul>{''.join(ev_html(e) for e in k['evidence'])}</ul></div>")
    h.append("<div class=card><h2>Evidence checklist</h2>")
    for i in c["checklist"]:
        h.append(f"<div class='item {i['status']}'><b>{E(i['label'])}</b><span class='st {i['status']}'>{E(i['status'].replace('_', ' '))}</span>"
                 f"<div>{E(i['summary'])}</div><ul>{''.join(ev_html(e) for e in i['evidence'])}</ul></div>")
    h.append("</div>")
    if c["payments"]:
        h.append("<div class=card><h2>Payments on this reference (bank feed)</h2><ul>" + "".join(
            f"<li>£{E(p['amount'])} {E(p['direction'])} on {E(p['date'])}{' · <b>disputed charge</b>' if p['is_disputed_charge'] else ''}"
            f"<a class=src target=_blank href='/source?path={quote(p['source']['path'])}&q={quote(p['source']['locator'])}'>{mock_tag(p['source']['mock'])} {E(p['source']['path'])} · {E(p['source']['locator'])}</a></li>"
            for p in c["payments"]) + "</ul></div>")
    if c["draft_response"]:
        h.append("<div class=card><h2>Draft response (every sentence has a source)</h2><ol>")
        for s in c["draft_response"]:
            cs = s.get("client_statement")
            extra = f"<li>Client statement: <q>{E(str(cs['answer']))}</q> <span class=note>saved {E(str(cs['answered_at']))}</span></li>" if cs and cs.get("answer") else ""
            h.append(f"<li>{E(s['sentence'])}<ul>{''.join(ev_html(e) for e in s['sources'])}{extra}</ul></li>")
        h.append(f"</ol><div class=note>{E(c['rule_note'])}</div></div>")
        h.append(f"<div class=card><h2>Draft note for the client to send the customer</h2>{E(c['draft_customer_note'])}</div>")
    ap = c["approval"]
    if ap["status"] != "pending":
        h.append(f"<div class=card><h2>Accountant decision</h2><div class=rec>{E(ap['status'].upper())}</div>by {E(str(ap['by']))} at {E(str(ap['at']))} · saved to <code>out/decisions.json</code></div>")
    elif rec["action"] != "needs_evidence":
        h.append("<div class=card><h2>Accountant approval</h2><form method=post action=/decide><input type=text name=by value='Fiona Keane' style='width:180px'> "
                 "<button name=status value=approved>Approve</button> <button class=alt name=status value=rejected>Reject</button></form>"
                 "<div class=note>Nothing is sent anywhere. Submitting to a card processor is not built.</div></div>")
    else:
        h.append("<div class=card><h2>Accountant approval</h2><div class=note>Not ready for approval: evidence is missing.</div></div>")
    if c["dropped_claims"]:
        h.append(f"<div class=card><h2>Dropped claims</h2><pre>{E(json.dumps(c['dropped_claims'], indent=1))}</pre></div>")
    h.append("</main>")
    return "".join(h)


def source_page(case, path, q, loc):
    absolute = case["files"].get(path)
    if not absolute:
        return "<p>Unknown source.</p>"
    p = Path(absolute)
    if p.suffix == ".json":
        text = p.read_text(encoding="utf-8")
        i = text.find(q) if q else -1
        if loc and loc in text:
            i = text.find(loc)
        if i >= 0:
            a = text.rfind("{", 0, text.rfind("{", 0, i)) if "Amount" in text[:i][-400:] else text.rfind("{", 0, i)
            a = text.rfind("      {", 0, i)
            text = text[max(a, 0): i + 900]
    else:
        text = S.source_text(p.parent, p.name)
        if p.suffix == ".txt":
            text = "\n".join(S.norm(l) for l in p.read_text(encoding="utf-8", errors="replace").splitlines())
    body = E(text)
    for needle in (q, loc):
        if needle and E(needle) in body:
            body = body.replace(E(needle), f"<mark id=hit>{E(needle)}</mark>", 1)
    return (f"<!doctype html><meta charset=utf-8><style>{CSS}</style><main><h2>{E(path)}</h2><div class=note>Read-only view of the source file. "
            f"The highlighted text is an exact match.</div><pre>{body}</pre></main><script>var h=document.getElementById('hit');if(h)h.scrollIntoView({{block:'center'}})</script>")


class H(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def send(self, body, ctype="text/html; charset=utf-8"):
        b = body.encode()
        self.send_response(200); self.send_header("Content-Type", ctype); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

    def do_GET(self):
        u = urlparse(self.path); qs = parse_qs(u.query)
        case = build()
        if u.path == "/source":
            return self.send(source_page(case, qs.get("path", [""])[0], qs.get("q", [""])[0], qs.get("loc", [""])[0]))
        if u.path == "/case.json":
            return self.send(json.dumps(case, indent=2, ensure_ascii=False), "application/json")
        self.send(page(case))

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        f = {k: v[0] for k, v in parse_qs(self.rfile.read(n).decode()).items()}
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if self.path == "/run":
            STATE["run"] = 2 if f.get("run") == "2" else 1
        elif self.path == "/reset":
            STATE["run"] = 1
            for x in ("answers.json", "decisions.json"):
                (OUT / x).unlink(missing_ok=True)
        elif self.path == "/answer" and f.get("answer", "").strip():
            a = load("answers.json"); a[f["id"]] = {"answer": f["answer"].strip(), "answered_at": now}; save("answers.json", a)
        elif self.path == "/decide":
            case = build(); d = load("decisions.json")
            d[f"{case['case_id']}#run{STATE['run']}"] = {"status": f.get("status"), "by": f.get("by"), "at": now,
                                                         "recommendation": case["recommendation"]["action"], "amount": case["dispute"]["amount"]}
            save("decisions.json", d)
        self.send_response(303); self.send_header("Location", "/"); self.end_headers()


def main():
    global A
    ap = argparse.ArgumentParser()
    ap.add_argument("--pack", default="data/pack"); ap.add_argument("--client", required=True); ap.add_argument("--notice", required=True)
    ap.add_argument("--extra", nargs="*", default=[]); ap.add_argument("--port", type=int, default=8000)
    A = ap.parse_args()
    print(f"Smart Disputer on http://localhost:{A.port}")
    ThreadingHTTPServer(("127.0.0.1", A.port), H).serve_forever()


if __name__ == "__main__":
    main()
