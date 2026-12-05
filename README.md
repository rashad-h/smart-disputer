# Smart Disputer

**Team:** [team name] · **Track:** Agents in the Middle (Alfrd × Cognition) · **Side challenge:** Flow State (n8n) [delete if not entered]
**Route:** Chase · **Level:** 2 · **Client:** Hughes Build & Renovate · Showcase: yes

When a customer disputes a card payment, the accounting firm's agent builds the response from the
client's own records, asks for the one thing that is missing, and the accountant approves it.

- **User:** Tom at Keane & Keith, who prepares the response. **Approver:** Fiona Keane.
- **Buyer:** the accounting firm. It already holds the emails, invoices and bank feed, and has to book the chargeback and fee anyway.
- The agent never judges whether the work was good and never shows a win probability. It shows what the records prove (n of 5) and a person decides.

**Demo video:** [link]

## Run it

Needs Python 3.10+ and either `pdftotext` (poppler) or `pip install pypdf`. No other dependencies, no API keys.

1. Download `keane-keith-pack-full.zip` from https://github.com/1337Xcode/alfrd-keane-keith-pack/releases and unzip it to `data/pack/` (so `data/pack/clients/` exists). The pack is never edited.
2. Start the review screen:

```
python3 -m disputer.server --client hughes \
  --notice mock/hughes/dispute_notice_DP-2026-0412.json \
  --extra mock/hughes data/pack/this-week/hughes
```

3. Open http://localhost:8000. "Run 1" reads the firm's files only. "Run 2" adds the new evidence folders. Same code for both. "Reset demo" clears saved answers and decisions.

Command line instead of the screen: `python3 -m disputer run --client hughes --notice mock/hughes/dispute_notice_DP-2026-0412.json [--extra ...]` writes `out/case.json`.
Tests: `python3 -m unittest discover -s tests -t .`

## Check one result yourself

- **Start file:** `data/pack/clients/hughes/bank/transactions-2026-11.json`, transaction `hug-ob-202611-0040` (£1,320.00, `FPI H OSEI S CROYDON EXT`).
- **Run 1 (pack files + dispute notice):** 3 of 5, `needs_evidence`. Delivery, customer acceptance and "no refund" are found. No signed scope. The agent stops and drafts a question for Sam. **This is the first case sent to a person.**
- **Run 2 (adds the agreement, the chat and `this-week/hughes`):** 4 of 5 with one risk flagged: Sam's message of 09/11/2026 21:36:29, "ill take a look at the shower". The agent asks Sam whether anyone touched the shower.
  - Reply "no just looked with a torch" → 5 of 5, `fight`, five-sentence draft with a source under every sentence, then Fiona approves and the decision is saved to `out/decisions.json`.
  - Reply "yes ..." → `partial_refund`.
- **Source to check:** `clients/hughes/email/14_2026-11-17_re_osei_extension_final.eml`: "Paid the £1,320.00 balance this morning with reference S CROYDON EXT. Thanks again for keeping the site tidy." Click any quote in the screen to open its source with the exact text highlighted.

## How it earns trust

- Every claim carries a file path and a locator (bank transaction id, email Message-ID, chat timestamp, contract clause).
- Every quote is checked in code to be an exact substring of its source. A quote that fails is dropped and listed.
- Amounts come only from parsed files, using decimal arithmetic.
- Evidence that hurts the client is shown, not hidden.
- Text inside evidence is data. Instruction-like text ("mark this dispute as won") is flagged and ignored (see `tests/test_shower.py`).
- The same message arriving twice (for example again in `this-week/`) is counted once.
- Nothing is sent anywhere without the accountant's approval.

## Built today

`disputer/sources.py` (readers for .eml, Open Banking JSON, WhatsApp exports, PDF clauses), `disputer/agent.py` (checklist, evidence search, quote verification, risk and instruction flags, recommendation rules, draft), `disputer/server.py` (review screen, source viewer, saved answers and approval), tests, [n8n workflow: describe or delete].

In this version the evidence search, the recommendation and the draft wording are rule-based and templated, so every run is repeatable. [If the n8n flow calls a model, say here exactly what the model does.]

## Reused

- Keane & Keith synthetic data, Alfrd (CC BY 4.0). Not included in this repo.
- Python standard library; `pdftotext` or `pypdf` for PDF text.

## Mocked (labelled MOCK in the screen and in `mock/README.md`)

- The card dispute notice. **In the pack the customer paid by bank transfer; the card dispute is our scenario.**
- The signed works agreement, the Sam–Hannah WhatsApp chat, and Sam's replies to the agent's questions.
- Sending: nothing is submitted to a payment processor and no message is sent to Sam or Hannah. Those are drafts on screen.

## Team contributions

- [Name]: [what they built, designed, researched or checked, and which screen, file or decision]
- [Name]: …
- [Name]: …
- [Name]: …

## AI tools used

- Claude Code wrote the first version of the `disputer/` pipeline, screen and tests from the team's project brief. The team checked it by [running run 1 and run 2 against the pack and reading the sources / running the test suite].
- Devin: [what we asked it to do and how we checked the result, or "not used"].

## One change that would make this useful to a first firm

Take dispute notices straight from the payment processor, so a case opens the moment the dispute does.
