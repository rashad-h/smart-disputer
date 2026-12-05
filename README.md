# Smart Disputer
[![Decisions dashboard](https://img.shields.io/badge/Decisions-Dashboard-blue)](https://rashad-h.app.n8n.cloud/webhook/smart-disputer-dashboard)
[![n8n form](https://img.shields.io/badge/n8n-Form-blue)](https://rashad-h.app.n8n.cloud/form/smart-disputer)

Route: Advise, reached Level 1
Clients: Hughes Build & Renovate
What it does: Takes a "not as described" card dispute against a builder, checks it against the firm's own files, and gives the accountant a fight-or-settle recommendation where every quote traces to a source file.
Already existed before 10:00: n8n Cloud; the Keane & Keith data pack
Showcase: yes

## How it works

The case runs as one n8n Cloud workflow:

1. Form trigger: pick Run 1 (pack files only) or Run 2 (adds the mock agreement and chat).
2. HTTP nodes fetch the files (pack files plus our mock files).
3. Claude applies the "not as described" checklist: charge, delivery, acceptance, agreed scope, and the link between the complaint and that scope. It also checks for an earlier refund.
4. A code step checks every quote is an exact substring of its source file and drops any that are not.
5. If something is missing or unclear, it asks Sam through an n8n form.
6. Fiona approves or rejects through an n8n form. The decision is saved to an n8n Data Table, shown on a live dashboard page served by a second n8n workflow.

Run 1 (real pack files plus the mock dispute notice): 3 of 5 points found. It will not recommend fighting and asks Sam for the signed agreement and messages.
Run 2 (adds the mock agreement and chat, no code change): flags Sam's 9 Nov "ill take a look at the shower tmrw" as a risk, answers it with his 10 Nov "i havent touched it" and clauses 3 and 6 of the agreement, asks Sam one question, then recommends fighting with 5 of 5.

## Real vs mocked

Real, from the pack (unedited):
- `clients/hughes/email/13_2026-11-13_osei_extension_final.eml`
- `clients/hughes/email/14_2026-11-17_re_osei_extension_final.eml`
- `clients/hughes/bank/transactions-2026-10.json` (hug-ob-202610-0067, £660.00 deposit, 29 Oct)
- `clients/hughes/bank/transactions-2026-11.json` (hug-ob-202611-0040, £1,320.00 final, 17 Nov)

Mocked by us (in `mock/`, see `mock/README.md`):
- Dispute notice DP-2026-0412 (£1,320.00 plus £20.00 fee). In the pack Hannah paid by bank transfer; the card payment is mocked.
- Signed works agreement (PDF)
- WhatsApp chat between Hannah and Sam
- Sam's message to Fiona

## What it never does

- Gives a win probability. It shows evidence coverage (for example 3 of 5).
- Judges the quality of the work.
- Uses a quote it cannot find word for word in a source file.
- Recommends fighting when evidence is missing. It asks instead.
- Sends anything without Fiona's approval.

## Run it

- Case form: https://rashad-h.app.n8n.cloud/form/smart-disputer (pick Run 1 or Run 2; each Claude step takes about 40 seconds)
- Decisions dashboard: https://rashad-h.app.n8n.cloud/webhook/smart-disputer-dashboard

## Team

- [rashad-h](https://github.com/rashad-h): Planning, Methodology, n8n workflow, mock files, README 
- [brainthra](https://github.com/brainthra): Planning, Methodology, n8n workflow, mock files, README
- [N-Bhar](https://github.com/N-Bhar): Planning, Methodology, presentation
- [tvs-ml](https://github.com/tvs-ml): Planning, Methodology, presentation

## Credit

Keane & Keith synthetic data, Alfrd (CC BY 4.0). Source: github.com/1337Xcode/alfrd-keane-keith-pack
