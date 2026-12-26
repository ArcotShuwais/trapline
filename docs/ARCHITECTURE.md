# TrapLine architecture

TrapLine is four agents on one small backend, one dashboard, and optional platform
connectors. The reply model is a **mock by default**: deterministic, offline, no key,
no cost. A real model can be plugged in through `FREE_MODEL_BASE_URL`, and if it
fails the mock answers instead.

## The four agents, abstract to files

| Agent (concept) | What it does | Where it lives |
| --- | --- | --- |
| Conversation Management Agent | Holds the 5-state decoy loop, the 6-message window, the 30-word cap, pause, takeover and stop. Writes the decoy reply. | `backend/app/agents/conversation.py` |
| Information Extraction Agent | Finds UPI, phone, IFSC, account, email, wallet and URL in every suspect message. Tags each one observed, unverified claim or inference. No model call. | `backend/app/agents/extraction.py`, plus `backend/app/blocklist.py` for link checks |
| Intelligence Correlation Agent | Builds the account and indicator graph, the exact-match and wording-only edges, and the campaign groups. Never says two accounts are one person. | `backend/app/agents/correlation.py` |
| Reporting Agent | Writes the PDF, CSV and XLSX case file and seals each one with a SHA-256 hash. | `backend/app/agents/reporting.py` |

Around them:

- `backend/app/agents/web.py` - the browsing agent. Generic discovery only, hard
  step cap, clean halt on a CAPTCHA, a login wall, no contact route or a timeout.
- `backend/app/connectors/` - Telegram bot (long polling) and the Meta webhook.
  Instagram and X are marked placeholders.
- `backend/app/routers/` - the HTTP surface: cases, chat, intel, connectors, shops,
  web agent, system.
- `dashboard/` - Vite + React + TypeScript. Five screens and the web agent panel.

## The cost story

1. **70 percent is deterministic.** Extraction, blocklist heuristics, intent
   triage, state movement, correlation and exports are plain Python rules. They cost
   nothing and never call a model.
2. **The model sees little.** Only the last 6 messages go to the reply model
   (`TRAPLINE_CONTEXT_WINDOW`), not the whole chat.
3. **The reply is short.** Every reply is cut to 1 or 2 sentences and at most 30
   words (`TRAPLINE_REPLY_MAX_WORDS`), so each turn is a few hundred tokens at most.
4. **A small model is enough.** The job is one short, polite reply inside a fixed
   plan. A 7B model on a CPU, or the mock, is plenty for a demo.
5. **No paid service.** Telegram long polling needs no public URL and no paid tier.
   The Meta webhook is free. Instagram and X are not connected because they need an
   approval or a paid plan.
6. **Offline first.** The default mock, the local blocklist heuristic and the two
   test shops mean the demo runs with the network cable out.

## Data and safety

- SQLite by default (`data/trapline.db`), Postgres optional.
- Raw messages are stored word for word and never rewritten.
- AI summaries live in their own table, apart from the raw messages.
- No reply is sent until the officer approves the scope. The backend enforces it.
- TrapLine never sends money, never opens a seller link, and never solves a CAPTCHA.
- Every export carries a hash, and the dashboard can re-hash the file to check it.

## Request flow

```
suspect message
   -> connector (Telegram, Meta) or dashboard demo button
   -> ConversationAgent.handle_inbound
        -> scope gate, status gate, turn limit
        -> Extraction -> indicators with confidence tags
        -> reply model (mock by default) -> 30-word cap
        -> state advance
   -> reply goes back out through the same connector
   -> dashboard polls, graph and exports read the same rows
```
