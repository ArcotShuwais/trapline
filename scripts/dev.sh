#!/usr/bin/env bash
# TrapLine one-command start.
# Stage 1: backend only. The dashboard and storefronts are added in later stages.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [ ! -d "$ROOT/.venv" ]; then
  echo "Creating Python environment (first run only)..."
  python3 -m venv "$ROOT/.venv"
fi
# shellcheck disable=SC1091
source "$ROOT/.venv/bin/activate"

if [ ! -f "$ROOT/.venv/.deps-ok" ]; then
  echo "Installing Python packages (first run only)..."
  pip install -q -r "$ROOT/backend/requirements.txt"
  touch "$ROOT/.venv/.deps-ok"
fi

echo "TrapLine API on http://0.0.0.0:8000  (docs at /docs, health at /api/health)"
cd "$ROOT/backend"
exec uvicorn app.main:app --host 0.0.0.0 --port 8000
