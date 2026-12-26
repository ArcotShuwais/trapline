# TrapLine

TrapLine: low-cost agentic honeypot for scam profiling. TN Police Hackathon 2026.

TrapLine helps a cyber crime investigator engage a suspect account, collect payment
handles, phone numbers and links, link accounts across platforms, and export a case
file with a SHA-256 seal. It is strictly passive and defensive. All demo data is
synthetic.

## Status

- Stage 1: backend core, done. Case model, scope gate, 5-state decoy loop, 4 agents,
  extraction with confidence tags, correlation graph, PDF/CSV/XLSX exports.
- Stage 2 to 5: dashboard, Telegram connector, e-commerce agent, seeds and docs.

## Start (one command)

```bash
./scripts/dev.sh
```

The API runs on port 8000. Health check: `http://localhost:8000/api/health`.
Interactive docs: `http://localhost:8000/docs`.

No key is needed. With no environment set, the reply model runs in `mock` mode:
deterministic, offline, and good enough for a full demo.

## Tests

```bash
cd backend && ../.venv/bin/pytest -q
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

## API quick look

```bash
curl -X POST localhost:8000/api/admin/seed
curl localhost:8000/api/cases
curl -X POST "localhost:8000/api/cases/<case_id>/exports?fmt=pdf"
```

## Legal

Synthetic data only. TrapLine never transfers money, never opens suspicious links,
never contacts anyone outside the approved accounts, and never replies before an
officer approves the engagement scope.
