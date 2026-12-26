#!/usr/bin/env bash
# Fill a fresh TrapLine database with three synthetic demo cases.
# Safe to run again: use --reset to replace what is there.
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"

if [ ! -d "$ROOT/.venv" ]; then
  echo "No Python environment yet. Run ./scripts/dev.sh once first, then run this again."
  exit 1
fi

cd "$ROOT/backend"
../.venv/bin/python -m app.seed_full "$@"
