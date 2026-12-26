#!/usr/bin/env bash
# TrapLine one-command start: API on 8000, dashboard on 3000.
# First run installs Python packages and node packages. No key is needed.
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

if [ ! -d "$ROOT/dashboard/node_modules" ]; then
  echo "Installing dashboard packages (first run only)..."
  (cd "$ROOT/dashboard" && npm install --no-fund --no-audit)
fi

(
  cd "$ROOT/backend"
  uvicorn app.main:app --host 0.0.0.0 --port 8000
) &
API_PID=$!
trap 'kill "$API_PID" 2>/dev/null || true' EXIT INT TERM

echo ""
echo "TrapLine is starting."
echo "  Dashboard : http://localhost:3000   (use this on your phone)"
echo "  API       : http://localhost:8000/api/health"
echo "  API docs  : http://localhost:8000/docs"
echo "  Stop      : press Ctrl+C"
echo ""

cd "$ROOT/dashboard"
npm run dev
