# TrapLine

TrapLine: low-cost agentic honeypot for scam profiling. TN Police Hackathon 2026.

TrapLine helps a cyber crime investigator engage a suspect account, collect payment
handles, phone numbers and links, link accounts across platforms, and export a case
file with a SHA-256 seal. It is strictly passive and defensive. All demo data is
synthetic.

## Status

- Stage 1: backend core. Case model, scope gate, 5-state decoy loop, 4 agents,
  extraction with confidence tags, correlation graph, PDF/CSV/XLSX exports.
- Stage 2: investigator dashboard in the signal map style, on port 3000.
- Stage 3: platform connectors. Telegram bot (long polling), Meta webhook for WhatsApp
  Cloud API and Messenger test mode, and two clearly marked placeholders for
  Instagram and X.
- Stage 4: browsing agent with a headless browser, two synthetic test shops and a
  Web agent panel.
- Stage 5: demo seed, docs, screenshots and a full bug pass.

## From clone to running app, five commands

```bash
1  git clone https://github.com/ArcotShuwais/trapline.git
2  cd trapline
3  bash scripts/dev.sh              # installs Python and node packages on the first run
4  open http://localhost:3000       # dashboard, also works on your phone
5  bash scripts/seed.sh --reset     # three synthetic cases, then press Refresh
```

That is the whole setup. No key, no database server, no paid service. The reply model
runs in `mock` mode by default: deterministic, offline, and free.

- Dashboard: `http://localhost:3000`
- API health: `http://localhost:8000/api/health`
- API docs: `http://localhost:8000/docs`
- Test shops: `http://localhost:8000/shops`

Run the two shell scripts with `bash` so they work even when the clone loses the
executable bit. Step 5 is optional: without it the dashboard shows an empty state and
**New case** or **Load demo case** makes the first case.

The web agent needs one extra step, once per machine:

```bash
python -m playwright install chromium
TRAPLINE_WEB_AGENT=1 bash scripts/dev.sh
```

## Demo and design docs

- `docs/DEMO.md`: the exact click order for a five-minute stage demo.
- `docs/ARCHITECTURE.md`: the four agents mapped to their files, and the cost story.
- `docs/screenshots/`: every screen, taken from the seeded data.

## Screens

- **Cases**: the case list, with type, status and last activity, the platform
  connection list, and **New case** for a fresh file with a police-style number.
- **CASE**: suspect profile, approved scope, transcripts, evidence chips, controls.
- **LIVE**: the live decoy chat with the five stages, pause, takeover and stop.
- **MAP**: the link map. Click a line or a row to read the reason and strength.
- **FILES**: one-click PDF, CSV and XLSX, plus a hash check for each file.
- **WEB**: start the browsing agent on a test shop, watch the steps, read the halt
  reason and the evidence it found.

## Connectors

Every connector is optional. With no tokens the app behaves exactly as before, and
the Cases screen says in plain words what is missing. No connector uses a paid
service, and no token is ever shown on screen or written to a log.

- **Telegram**: real Bot API with long polling, so no public URL is needed. Messages
  from a chat linked to a case become suspect messages; the decoy reply goes back
  through the same bot. Evidence, tags and the map are the same as in the demo.
- **WhatsApp Cloud API and Messenger (test mode)**: one Meta webhook at
  `/api/connectors/meta/webhook`. The GET request answers the verify-token check;
  the POST request takes messages. A bad payload is ignored with a plain message.
- **Instagram and X**: placeholders only, marked "Pending platform approval". They
  never claim to be connected.

## Web agent

The browsing agent opens one seller page in a headless browser, finds the contact
route by generic rules only (a chat opener by role and label, a form with inputs and
a submit button, or a mailto and tel link), sends the opener, reads the answer and
records every step as a message on the case. Evidence and tags are the same as the
rest of the pipeline.

It stops with one plain sentence on a CAPTCHA, a login wall, a page with no contact
route, or a timeout. It never solves a CAPTCHA, never logs in and never opens a link
the seller sends. A step cap and a page timeout are always set.

It is off by default. To use it:

```bash
python -m playwright install chromium   # once, needs internet
export TRAPLINE_WEB_AGENT=1
./scripts/dev.sh
```

The test shops are served by the same app: `/shops/a` (enquiry form), `/shops/b`
(chat widget), `/shops/captcha`, `/shops/login`. All seller details are fake.

## Tests

```bash
cd backend && ../.venv/bin/pytest -q
cd dashboard && npm run build
```

A full browser click-through is in `scripts/e2e.py`. With the app running and the seed
loaded, it clicks every screen and button, runs the exports and checks their hashes:

```bash
.venv/bin/python scripts/e2e.py
```

## Optional settings

Copy `.env.example` values into your environment, or save them as project secrets.

- `TRAPLINE_LLM_MODE=mock` (default) or `openai_compat`.
- `FREE_MODEL_BASE_URL`, `FREE_MODEL_API_KEY`, `FREE_MODEL_NAME` for Ollama, vLLM or a
  free-tier key. If the model fails, TrapLine falls back to the mock and says so.
- `TRAPLINE_BLOCKLIST_ONLINE=1` asks URLhaus about links. Off by default so the demo
  works offline; the local heuristic always runs.
- `TELEGRAM_BOT_TOKEN` for the Telegram bot. The reader starts at boot and uses long
  polling, so no public URL is needed.
- `META_VERIFY_TOKEN`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`,
  `MESSENGER_PAGE_TOKEN` for the Meta webhook at `/api/connectors/meta/webhook`.
- `TRAPLINE_TELEGRAM_POLL=0` keeps the saved token but turns the reader off.
- `TRAPLINE_WEB_AGENT=1` turns the browsing agent on. `TRAPLINE_WEB_MAX_STEPS` and
  `TRAPLINE_WEB_TIMEOUT` set the step cap and the page timeout.
- `DATABASE_URL` for Postgres. Default is a SQLite file in `data/`.

## Folders

```
backend/   FastAPI app, agents, connectors, shops, tests
dashboard/ Vite + React + TypeScript dashboard
scripts/   dev.sh (one command), seed.sh (demo data), e2e.py (browser click-through)
docs/      DEMO.md, ARCHITECTURE.md and screenshots
```

Design tokens for the whole dashboard live in `dashboard/src/tokens.css`.

## Legal

Synthetic data only. TrapLine never transfers money, never opens suspicious links,
never contacts anyone outside the approved accounts, and never replies before an
officer approves the engagement scope.
