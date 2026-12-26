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
- Stage 3 to 5: Telegram connector, e-commerce agent, docs and demo script.

## Start (one command)

```bash
./scripts/dev.sh
```

If the file is not marked executable after a clone, run `bash scripts/dev.sh` instead.

- Dashboard: `http://localhost:3000`
- API: `http://localhost:8000/api/health`
- API docs: `http://localhost:8000/docs`

The first run installs Python and node packages. After that the command starts both
parts. No key is needed: the reply model runs in `mock` mode, which is deterministic
and works with no internet.

Open the dashboard and press **Load demo case** to add one synthetic case.

## Screens

- **Cases**: the case list, with type, status and last activity.
- **CASE**: suspect profile, approved scope, transcripts, evidence chips, controls.
- **LIVE**: the live decoy chat with the five stages, pause, takeover and stop.
- **MAP**: the link map. Click a line or a row to read the reason and strength.
- **FILES**: one-click PDF, CSV and XLSX, plus a hash check for each file.

## Tests

```bash
cd backend && ../.venv/bin/pytest -q
cd dashboard && npm run build
```

## Optional settings

Copy `.env.example` values into your environment, or save them as project secrets.

- `TRAPLINE_LLM_MODE=mock` (default) or `openai_compat`.
- `FREE_MODEL_BASE_URL`, `FREE_MODEL_API_KEY`, `FREE_MODEL_NAME` for Ollama, vLLM or a
  free-tier key. If the model fails, TrapLine falls back to the mock and says so.
- `TRAPLINE_BLOCKLIST_ONLINE=1` asks URLhaus about links. Off by default so the demo
  works offline; the local heuristic always runs.
- `TELEGRAM_BOT_TOKEN` is picked up at boot when present (used from Stage 3).
- `DATABASE_URL` for Postgres. Default is a SQLite file in `data/`.

## Folders

```
backend/   FastAPI app, agents, connectors, tests
dashboard/ Vite + React + TypeScript dashboard
scripts/   dev.sh (one command) and shots.py (local screenshots)
docs/      screenshots and design notes
```

Design tokens for the whole dashboard live in `dashboard/src/tokens.css`.

## Legal

Synthetic data only. TrapLine never transfers money, never opens suspicious links,
never contacts anyone outside the approved accounts, and never replies before an
officer approves the engagement scope.
