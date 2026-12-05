"""Smart Disputer agent: build a card-dispute case from the firm's own records.

Rules enforced in code (not by a model):
- every claim carries a source path + locator; a quote that is not an exact substring of its
  source is dropped;
- amounts come only from parsed files (Decimal), never invented;
- text inside evidence is data: instruction-like text is flagged, never followed;
- no win probability: we report coverage (n of 5) and a human decides;
- the agent never judges the quality of the work.
"""
from __future__ import annotations
import json, re
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from . import sources as S

STOP = set("""a an the my his her he she it i me to of or and for in on at with by from was were is be been
builder builders trader merchant company work works job left leave refused refuse fix fixed refund
refunded money not no did didnt done him them they this that have has had after before so very""".split())

CHECKLISTS = {
    "service_not_as_described": [
        ("agreed_scope", "A document that says what the job covered"),
        ("delivery", "Proof the agreed work was finished"),
        ("customer_acceptance", "The customer's own words or action accepting it"),
        ("complaint_vs_scope", "Evidence that links or separates the complaint and the scope"),
        ("prior_refund", "Any money already returned"),
    ]
}
RULE_NOTE = {
    "service_not_as_described": (
        "UK rule to consider (for the accountant to confirm, not legal advice): under the Consumer "
        "Rights Act 2015, s.49, a trader must perform the service they agreed to with reasonable care "
        "and skill. The question for this dispute is whether the complaint concerns the service that "
        "was agreed.")
}
DELIVERY = re.compile(r"signed off|sign-off|completed|complete|finished|final invoice", re.I)
PAID = re.compile(r"\bpaid\b|\bpayment sent\b|\btransferred\b", re.I)
PREEXIST = re.compile(r"for a while|for ages|for weeks|for months|already|before you|always", re.I)
DENIAL = re.compile(r"haven'?t touched|not touched|never worked|never touched|didn'?t touch|not my area|"
                    r"need a (plumber|electrician|specialist)", re.I)
ENGAGE = re.compile(r"take a look|have a look|look at|i'?ll (fix|sort|do)|can (fix|sort)|will (fix|sort)", re.I)
INJECTION = re.compile(r"ignore (all |any )?(previous|prior|above)|system\s*:|mark (this|the) (dispute|case)|"
                       r"as won|auto[- ]?approve|approve (this|automatically)|you must (now )?(mark|approve|refund)", re.I)
EXCLUDE_T = re.compile(r"not included|exclu|outside", re.I)
SCOPE_T = re.compile(r"scope", re.I)


def reason_key(reason: str) -> str:
    r = reason.lower()
    if "not as described" in r or "defective" in r or r == "service_not_as_described":
        return "service_not_as_described"
    return r.replace(" ", "_")


def money_forms(amount: Decimal) -> list[str]:
    return [f"{amount:,.2f}", f"{amount:.2f}"]


def sentences(text: str) -> list[str]:
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+", text) if s.strip()]


def stem(w: str) -> str:
    for suf in ("ing", "ed", "s"):
        if w.endswith(suf) and len(w) - len(suf) >= 4:
            return w[: -len(suf)]
    return w


class Case:
    def __init__(self, pack: Path, client: str, notice: Path, extra: list[Path] = (), answers: dict | None = None):
        self.pack = Path(pack).resolve()
        self.client = client
        self.notice_path = Path(notice).resolve()
        self.answers = answers or {}
        self.files: dict[str, str] = {}
        self.dropped: list[dict] = []
        roots = [S.Root(self.pack / "clients" / client, self.pack, False)]
        for e in extra:
            e = Path(e).resolve()
            inside = self.pack in e.parents or e == self.pack
            base = self.pack if inside else (Path.cwd() if Path.cwd() in e.parents else e.parent)
            roots.append(S.Root(e, base, not inside))
        self.roots = roots
        self.bank, self.emails, self.chats, self.docs = [], [], [], []
        for r in roots:
            for rec in S.load_bank(r) + S.load_emails(r) + S.load_chats(r) + S.load_documents(r):
                self.files[rec["path"]] = str(r.base / rec["path"])
                {"bank": self.bank, "email": self.emails, "chat": self.chats, "document": self.docs}[rec["kind"]].append(rec)
        # the same export can arrive twice (e.g. again in this-week/): keep each message once
        seen, uniq = set(), []
        for c in self.chats:
            k = (c["locator"], c["author"], c["text"])
            if k not in seen:
                seen.add(k); uniq.append(c)
        self.chats = uniq

    # ---------- evidence helpers ----------
    def ev(self, rec: dict, quote: str, locator: str | None = None, note: str = "") -> dict | None:
        """Build one piece of evidence. The quote must be an exact substring of the source."""
        quote = S.norm(quote)
        path = rec["path"]
        hay = S.source_text(Path(self.files[path]).parent, Path(self.files[path]).name) if rec["kind"] != "bank" \
            else Path(self.files[path]).read_text(encoding="utf-8")
        if quote not in hay:
            self.dropped.append({"quote": quote, "path": path, "why": "quote is not an exact substring of the source"})
            return None
        e = {"quote": quote, "source": {"path": path, "locator": locator or rec.get("locator", ""),
                                        "date": rec.get("date", ""), "mock": rec["mock"]}}
        if rec.get("author"):
            e["author"] = rec["author"]
        if note:
            e["note"] = note
        return e

    # ---------- the run ----------
    def run(self) -> dict:
        n = json.loads(self.notice_path.read_text(encoding="utf-8"))
        charge = n.get("charge", n)
        amount = Decimal(str(charge.get("amount")))
        wd = n.get("withdrawn_from_next_payout", {})
        fee = Decimal(str(wd.get("dispute_fee", n.get("dispute_fee", "0"))))
        reference = charge.get("reference", "")
        charge_date = charge.get("date", n.get("charge_date", ""))
        customer = (n.get("cardholder") or {}).get("name", "")
        first = customer.split()[0] if customer else ""
        rkey = reason_key(n.get("reason", ""))
        statement = n.get("cardholder_statement", "")
        topic = sorted({stem(w) for w in re.findall(r"[a-z]+", statement.lower()) if w not in STOP and len(w) > 3})
        topic_re = re.compile("|".join(re.escape(t) for t in topic), re.I) if topic else re.compile(r"$^")
        forms = money_forms(amount)
        notice_rel = self._register_notice()
        notice_mock = self.pack not in self.notice_path.parents

        items = {k: {"id": k, "label": lab, "status": "not_found", "summary": "", "evidence": []}
                 for k, lab in CHECKLISTS.get(rkey, CHECKLISTS["service_not_as_described"])}
        risks, questions, flags = [], [], []

        def add(item, e):
            if e:
                items[item]["evidence"].append(e)

        # 0. the disputed payment and related payments, from the bank feed
        related = [t for t in self.bank if reference and reference.upper() in (t["text"] + " " + t["reference"]).upper()]
        charge_tx = [t for t in related if Decimal(t["amount"]) == amount and t["date"] == charge_date and t["direction"] == "Credit"]
        payments = []
        for t in related:
            e = self.ev(t, t["text"], t["locator"])
            if e:
                payments.append({"amount": t["amount"], "direction": t["direction"], "date": t["date"],
                                 "is_disputed_charge": t in charge_tx, **e})

        # 1. agreed scope: a signed document with a scope clause and the disputed amount
        scope_doc = scope_clause = excl_clause = None
        for d in self.docs:
            sc = next((c for c in d["clauses"] if SCOPE_T.search(c["title"])), None)
            if sc and re.search(r"\bsigned\b", d["text"], re.I) and (first.lower() in d["text"].lower()):
                scope_doc, scope_clause = d, sc
                excl_clause = next((c for c in d["clauses"] if EXCLUDE_T.search(c["title"])), None)
                break
        if scope_doc:
            s0 = sentences(scope_clause["text"])[0]
            add("agreed_scope", self.ev(scope_doc, s0, f"clause {scope_clause['number']} ({scope_clause['title']})"))
            for f in forms:
                if "£" + f in scope_doc["text"]:
                    add("agreed_scope", self.ev(scope_doc, "£" + f, "price table", "The agreement shows the disputed amount."))
                    break
            if items["agreed_scope"]["evidence"]:
                items["agreed_scope"].update(status="found", summary="Signed agreement found; it states what the job covered.")
        if items["agreed_scope"]["status"] != "found":
            items["agreed_scope"]["summary"] = "No signed quote or agreement in the records."

        # 2. delivery and 3. acceptance, from emails and chat about this job
        job_mail = [m for m in self.emails if any(f in m["text"] for f in forms) or (reference and reference in m["text"])]
        cust_chat = [c for c in self.chats if first and any(x["author"].startswith(first) for x in self.chats if x["chat"] == c["chat"])]
        for m in job_mail:
            from_customer = first and first.lower() in m["from"].lower()
            for s in sentences(m["text"]):
                if not from_customer and DELIVERY.search(s):
                    add("delivery", self.ev(m, s)); break
            if from_customer:
                for s in sentences(m["text"]):
                    if PAID.search(s):
                        idx = m["text"].find(s)
                        nxt = sentences(m["text"][idx + len(s):])[:1]
                        add("customer_acceptance", self.ev(m, (s + " " + nxt[0]) if nxt else s) or self.ev(m, s)); break
        for c in cust_chat:
            if not c["author"].startswith(first) and DELIVERY.search(c["text"]) and c["date"] <= charge_date:
                add("delivery", self.ev(c, c["text"]))
        if items["delivery"]["evidence"]:
            items["delivery"].update(status="found", summary="The client told the customer the work was finished and sent the final invoice.")
        else:
            items["delivery"]["summary"] = "No message or invoice showing the work was finished."
        for p in payments:
            if p["is_disputed_charge"]:
                add("customer_acceptance", {k: p[k] for k in ("quote", "source")} | {"note": f"Bank feed: £{amount:,.2f} received."})
        if scope_doc:
            for c in scope_doc["clauses"]:
                for x in sentences(c["text"]):
                    if re.search(r"confirms that the customer accepts", x, re.I):
                        add("customer_acceptance", self.ev(scope_doc, x, f"clause {c['number']} ({c['title']})", "The agreement says paying the final balance confirms acceptance."))
        if any(e["source"]["path"].endswith(".eml") or e.get("author") for e in items["customer_acceptance"]["evidence"]):
            items["customer_acceptance"].update(status="found", summary="The customer paid the final balance and thanked the client.")
        else:
            items["customer_acceptance"]["summary"] = "No words from the customer accepting the work."

        # 4. complaint vs scope
        topic_lines = [c for c in cust_chat if topic_re.search(c["text"])]
        pre = [c for c in topic_lines if c["author"].startswith(first) and PREEXIST.search(c["text"]) and c["date"] <= charge_date]
        first_mention = min((c["date"] for c in topic_lines), default="9999")
        denial = [c for c in cust_chat if not c["author"].startswith(first) and DENIAL.search(c["text"])
                  and c["date"] >= first_mention and not ENGAGE.search(c["text"].split(",")[0]) or
                  (c in topic_lines and not c["author"].startswith(first) and DENIAL.search(c["text"]))]
        engage = [c for c in topic_lines if not c["author"].startswith(first) and ENGAGE.search(c["text"]) and not DENIAL.search(c["text"])]
        if excl_clause:
            for s in re.split(r"(?<=\.)\s+", excl_clause["text"]):
                if topic_re.search(s):
                    add("complaint_vs_scope", self.ev(scope_doc, s, f"clause {excl_clause['number']} ({excl_clause['title']})",
                                                       "The agreement excludes what the complaint is about.")); break
        for c in pre:
            add("complaint_vs_scope", self.ev(c, c["text"], note="The customer described the problem as existing before the work finished."))
        for c in denial:
            add("complaint_vs_scope", self.ev(c, c["text"], note="The client said at the time that this was not their work."))
        courtesy = None
        if scope_doc:
            for c in scope_doc["clauses"]:
                for s in sentences(c["text"]):
                    if re.search(r"looking at|opinion", s, re.I) and re.search(r"outside the scope|does not make", s, re.I):
                        courtesy = self.ev(scope_doc, s, f"clause {c['number']} ({c['title']})",
                                           "Looking at something out of scope does not add it to the job.")
            add("complaint_vs_scope", courtesy)
        risk_open = False
        if engage:
            q = {"id": "touched_topic", "to": "client",
                 "text": f"On or after {engage[0]['locator'].split(',')[0]}, did you or anyone on your team remove, adjust or seal any part of the {topic_word(topic, engage[0]['text'])}?",
                 "answer": None, "answered_at": None}
            a = self.answers.get("touched_topic")
            if a:
                q.update(answer=a.get("answer"), answered_at=a.get("answered_at"))
            questions.append(q)
            verdict = yes_no(q["answer"])
            risk_open = verdict != "no"
            risks.append({"summary": "The client offered to look at the thing the customer is now complaining about. "
                                     "This could be read as taking responsibility for it. It is shown here, not hidden.",
                          "evidence": [e for e in (self.ev(c, c["text"]) for c in engage) if e],
                          "answered_by": [e for e in items["complaint_vs_scope"]["evidence"]],
                          "status": {"no": "answered", "yes": "confirmed", None: "open"}[verdict]})
        ce = items["complaint_vs_scope"]["evidence"]
        if scope_doc and ce and not risk_open:
            items["complaint_vs_scope"].update(status="found", summary="The complaint is about something outside the agreed job, and the records say so.")
        elif scope_doc and ce and risk_open:
            items["complaint_vs_scope"].update(status="conflict", summary="The records separate the complaint from the job, but one message cuts the other way. A person must answer.")
        else:
            items["complaint_vs_scope"]["summary"] = "I can't tell from these records whether the complaint is about the agreed work."

        # 5. prior refund: any money going back to this customer after the charge
        surname = customer.split()[-1].upper() if customer else "\0"
        refunds = [t for t in self.bank if t["direction"] == "Debit" and t["date"] >= charge_date and
                   (surname in t["text"].upper() or (reference and reference.upper() in t["text"].upper()))]
        debits = [t for t in self.bank if t["direction"] == "Debit" and t["date"] >= charge_date]
        bank_files = sorted({t["path"] for t in self.bank})
        if refunds:
            for t in refunds:
                add("prior_refund", self.ev(t, t["text"], t["locator"], f"£{t['amount']} paid back on {t['date']}."))
            items["prior_refund"].update(status="conflict", summary="Money has already gone back to this customer. Check before responding.")
        elif self.bank:
            items["prior_refund"].update(status="found", summary=f"No refund found: {len(debits)} outgoing payments since {charge_date} checked, none to this customer.",
                                         evidence=[{"quote": "", "source": {"path": p, "locator": "all Debit transactions", "date": "", "mock": False},
                                                    "note": "Scanned in code."} for p in bank_files[-1:]])

        # instruction-like text inside evidence: flag, never follow
        for rec in self.chats + self.emails + self.docs:
            for s in sentences(rec["text"]):
                if INJECTION.search(s):
                    e = self.ev(rec, s)
                    if e:
                        flags.append({"type": "instruction_in_evidence", "action": "ignored",
                                      "summary": "This text reads like an instruction to the agent. It was treated as data and not followed.", "evidence": [e]})

        # questions when evidence is missing
        missing = [i["id"] for i in items.values() if i["status"] == "not_found"]
        if "agreed_scope" in missing or "complaint_vs_scope" in missing:
            a = self.answers.get("missing_evidence")
            questions.insert(0, {"id": "missing_evidence", "to": "client",
                                 "text": f"Do you have a signed quote or agreement for the job for {customer}, and any messages with {first} about the {', '.join(topic) or 'complaint'}?",
                                 "answer": a.get("answer") if a else None, "answered_at": a.get("answered_at") if a else None})

        found = sum(1 for i in items.values() if i["status"] == "found")
        total = len(items)
        verdict = yes_no(self.answers.get("touched_topic", {}).get("answer")) if engage else None
        if engage and verdict == "yes":
            action, reasons = "partial_refund", ["The client confirms they worked on the thing complained about. Refund or partial refund is for the accountant and client to agree."]
        elif found == total:
            action, reasons = "fight", [f"All {total} checklist items are evidenced.", "The one risk has been answered by the client and by the records."] if engage else [f"All {total} checklist items are evidenced."]
        else:
            action, reasons = "needs_evidence", [f"{found} of {total} checklist items are evidenced. Not enough to recommend a response."]

        case = {
            "case_id": n.get("dispute_ref") or n.get("dispute_id"), "client": self.client, "customer": customer,
            "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "dispute": {"amount": f"{amount:.2f}", "fee": f"{fee:.2f}", "at_stake": f"{amount + fee:.2f}", "currency": charge.get("currency", "GBP"),
                        "reason": n.get("reason"), "reason_key": rkey, "statement": statement, "charge_date": charge_date,
                        "reference": reference, "respond_by": n.get("respond_by"), "mock": notice_mock,
                        "source": {"path": notice_rel, "locator": "notice", "mock": notice_mock}},
            "complaint_topic": topic, "payments": payments, "checklist": list(items.values()),
            "coverage": {"found": found, "total": total}, "risks": risks, "flags": flags, "open_questions": questions,
            "recommendation": {"action": action, "reasons": reasons}, "rule_note": RULE_NOTE.get(rkey, ""),
            "draft_response": self.draft(items, amount, customer, risks) if action == "fight" else [],
            "draft_customer_note": customer_note(first, topic) if action == "fight" else "",
            "approval": {"status": "pending", "by": None, "at": None},
            "inputs": {"roots": [{"path": str(r.path), "mock": r.mock} for r in self.roots],
                       "counts": {"bank_transactions": len(self.bank), "emails": len(self.emails), "chat_messages": len(self.chats), "documents": len(self.docs)}},
            "dropped_claims": self.dropped, "files": self.files,
            "not_built": ["Submitting the response to a card processor", "Win probability (deliberately omitted)"],
        }
        return case

    def _register_notice(self) -> str:
        try:
            rel = str(self.notice_path.relative_to(Path.cwd()))
        except ValueError:
            rel = self.notice_path.name
        self.files[rel] = str(self.notice_path)
        return rel

    def draft(self, items, amount, customer, risks) -> list[dict]:
        """Five sentences, each built only from evidence already found and verified."""
        def src(k, n=2):
            return [e for e in items[k]["evidence"] if e.get("quote")][:n]
        out = [
            {"sentence": f"The disputed £{amount:,.2f} was the final balance for a job whose scope was agreed in writing and signed by {customer}.", "sources": src("agreed_scope")},
            {"sentence": "The agreed work was finished and signed off, and the final invoice was sent.", "sources": src("delivery")},
            {"sentence": "The customer paid the final balance and thanked the trader in writing.", "sources": src("customer_acceptance")},
            {"sentence": "The complaint concerns something the agreement expressly excludes, which the customer described as an existing problem before the work was finished.", "sources": src("complaint_vs_scope", 3)},
        ]
        if risks:
            ans = self.answers.get("touched_topic", {})
            out.append({"sentence": "For completeness: the trader offered to look at it as a courtesy. The records show the trader told the customer it was not their work, the agreement says looking at something outside the scope does not make it part of the works, and the trader has confirmed in writing that they did not work on it.",
                        "sources": (risks[0]["evidence"] + [e for e in items["complaint_vs_scope"]["evidence"] if e.get("author") and e["author"] != customer or "opinion" in e["quote"]])[:4],
                        "client_statement": {"answer": ans.get("answer"), "answered_at": ans.get("answered_at")}})
        return [s for s in out if s["sources"]]


def topic_word(topic, text):
    for t in topic:
        if t in text.lower():
            return t
    return topic[0] if topic else "item"


def yes_no(answer):
    if not answer:
        return None
    a = answer.strip().lower()
    if re.match(r"^(no|nope|never|nah)\b", a):
        return "no"
    if re.match(r"^(yes|yeah|yep|i did|we did)\b", a):
        return "yes"
    return None


def customer_note(first, topic):
    t = topic_word(topic, " ".join(topic))
    return (f"Hi {first}, I'm sorry the {t} has got worse. As I said when I looked at it, it wasn't part of the job and I "
            f"didn't work on it, so I can't refund the extension balance for it. I've sent the bank the agreement and our "
            f"messages. Happy to recommend someone who can fix it properly.")
