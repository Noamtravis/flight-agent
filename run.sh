#!/usr/bin/env bash
# Starts the app on http://localhost:8000 (API + built UI).
#   ./run.sh        real agent
#   ./run.sh demo   scripted offline demo (no keys needed)
set -euo pipefail
cd "$(dirname "$0")/backend"
[ -d .venv ] || { echo "Run ./setup.sh first"; exit 1; }
[ "${1:-}" = "demo" ] && export DEMO_MODE=1
( sleep 2 && (open http://localhost:8000 2>/dev/null || xdg-open http://localhost:8000 2>/dev/null || true) ) &
exec .venv/bin/uvicorn app.server:app --port 8000
