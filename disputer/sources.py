"""Read the firm's records exactly as they arrive. Nothing here edits a source file.

Every record keeps: path (relative to its root), a locator, a date, and mock=True/False.
Stdlib only, plus `pdftotext` (poppler) or `pypdf` for PDF text.
"""
from __future__ import annotations
import email, email.policy, json, re, shutil, subprocess
from pathlib import Path

WS = re.compile(r"\s+")


def norm(text: str) -> str:
    """Collapse whitespace. Quotes are verified against this form of the source."""
    return WS.sub(" ", text.replace("\u200e", "")).strip()


def pdf_text(path: Path) -> str:
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", "-layout", str(path), "-"], capture_output=True)
        if out.returncode == 0:
            return out.stdout.decode("utf-8", "replace")
    try:
        from pypdf import PdfReader
        return "\n".join(p.extract_text() or "" for p in PdfReader(str(path)).pages)
    except Exception:
        return ""


class Root:
    """A folder of evidence. mock=True for anything outside the data pack."""

    def __init__(self, path: Path, base: Path, mock: bool):
        self.path, self.base, self.mock = Path(path), Path(base), mock

    def rel(self, p: Path) -> str:
        try:
            return str(Path(p).resolve().relative_to(self.base.resolve()))
        except ValueError:
            return str(p)


def load_bank(root: Root) -> list[dict]:
    rows = []
    for f in sorted(root.path.rglob("transactions-*.json")):
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except Exception:
            continue
        for t in data.get("Data", {}).get("Transaction", []):
            rows.append({
                "kind": "bank", "path": root.rel(f), "locator": t.get("TransactionId", ""),
                "date": (t.get("BookingDateTime") or "")[:10],
                "amount": (t.get("Amount") or {}).get("Amount", ""),
                "direction": t.get("CreditDebitIndicator", ""),
                "reference": t.get("TransactionReference", ""),
                "text": t.get("TransactionInformation", ""), "mock": root.mock,
            })
    return rows


def load_emails(root: Root) -> list[dict]:
    out = []
    for f in sorted(root.path.rglob("*.eml")):
        msg = email.message_from_bytes(f.read_bytes(), policy=email.policy.default)
        part = msg.get_body(preferencelist=("plain",))
        body = part.get_content() if part else ""
        own = "\n".join(l for l in body.splitlines() if not l.lstrip().startswith(">"))
        try:
            date = email.utils.parsedate_to_datetime(msg["Date"]).date().isoformat()
        except Exception:
            date = ""
        out.append({
            "kind": "email", "path": root.rel(f), "locator": str(msg.get("Message-ID", "body")).strip(),
            "date": date, "from": str(msg.get("From", "")), "to": str(msg.get("To", "")),
            "subject": str(msg.get("Subject", "")), "text": norm(own), "mock": root.mock,
            "attachments": [a.get_filename() for a in msg.iter_attachments() if a.get_filename()],
        })
    return out


CHAT_A = re.compile(r"^\[(\d\d)/(\d\d)/(\d{4}), (\d\d:\d\d:\d\d)\] ([^:]+): (.*)$")
CHAT_B = re.compile(r"^(\d\d)/(\d\d)/(\d{4}), (\d\d:\d\d) - ([^:]+): (.*)$")


def load_chats(root: Root) -> list[dict]:
    """WhatsApp exports. Two layouts are understood; unknown lines are kept as continuations."""
    lines = []
    for f in sorted(root.path.rglob("*.txt")):
        if "whatsapp" not in str(f).lower():
            continue
        cur = None
        for raw in f.read_text(encoding="utf-8", errors="replace").splitlines():
            raw = raw.replace("\u200e", "")
            m = CHAT_A.match(raw) or CHAT_B.match(raw)
            if m:
                d, mo, y, tm, who, text = m.groups()
                cur = {"kind": "chat", "path": root.rel(f), "locator": f"{d}/{mo}/{y}, {tm}",
                       "date": f"{y}-{mo}-{d}", "time": tm, "author": who.strip(),
                       "text": text.strip(), "mock": root.mock, "chat": f.parent.name}
                lines.append(cur)
            elif cur and raw.strip():
                cur["text"] += " " + raw.strip()
    return lines


CLAUSE = re.compile(r"^\s{0,3}(\d{1,2})\.\s+([A-Z][A-Za-z ,\-]+)$")


def load_documents(root: Root) -> list[dict]:
    """PDF documents split into numbered clauses (e.g. a works agreement)."""
    docs = []
    for f in sorted(root.path.rglob("*.pdf")):
        text = pdf_text(f)
        if not text.strip():
            continue
        clauses, cur = [], None
        for line in text.splitlines():
            m = CLAUSE.match(line)
            if m:
                cur = {"number": int(m.group(1)), "title": m.group(2).strip(), "lines": []}
                clauses.append(cur)
            elif cur is not None:
                cur["lines"].append(line)
        for c in clauses:
            c["text"] = norm(" ".join(c.pop("lines")))
        docs.append({"kind": "document", "path": root.rel(f), "text": norm(text),
                     "clauses": clauses, "mock": root.mock})
    return docs


def source_text(base: Path, rel: str) -> str:
    """Normalised text of a source file, used to verify quotes and to show the source."""
    p = (Path(base) / rel)
    if not p.exists():
        return ""
    if p.suffix.lower() == ".pdf":
        return norm(pdf_text(p))
    if p.suffix.lower() == ".eml":
        msg = email.message_from_bytes(p.read_bytes(), policy=email.policy.default)
        part = msg.get_body(preferencelist=("plain",))
        return norm(part.get_content() if part else "")
    return norm(p.read_text(encoding="utf-8", errors="replace"))
