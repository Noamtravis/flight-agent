#!/usr/bin/env bash
# One-time setup (macOS/Linux): Python venv, deps, UI build, keys.
set -euo pipefail
cd "$(dirname "$0")"

# --- Python 3.10+ ----------------------------------------------------------
PY=""
for c in python3.13 python3.12 python3.11 python3.10 python3; do
  if command -v "$c" >/dev/null && "$c" -c 'import sys; sys.exit(sys.version_info < (3,10))' 2>/dev/null; then PY="$c"; break; fi
done
[ -n "$PY" ] || { echo "✗ Python 3.10+ is required (brew install python@3.12)"; exit 1; }
command -v npm >/dev/null || { echo "✗ Node 18+ is required (brew install node)"; exit 1; }

echo "▶ backend ($PY)"
cd backend
[ -x .venv/bin/python ] || "$PY" -m venv .venv
# Some Homebrew Pythons create a venv without pip — bootstrap it if missing.
.venv/bin/python -m pip --version >/dev/null 2>&1 || .venv/bin/python -m ensurepip --upgrade >/dev/null
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q -r requirements.txt
[ -f .env ] || cp .env.example .env

echo "▶ frontend"
cd ../frontend
npm install --silent
npm run build >/dev/null
cd ..

set_env() {  # set_env KEY VALUE  -> writes into backend/.env
  local key="$1" val="$2"
  if grep -q "^$key=" backend/.env; then
    sed -i.bak "s|^$key=.*|$key=$val|" backend/.env && rm -f backend/.env.bak
  else
    echo "$key=$val" >> backend/.env
  fi
}

# --- Claude auth -----------------------------------------------------------
if ! grep -qE '^(CLAUDE_CODE_OAUTH_TOKEN|ANTHROPIC_API_KEY)=.+' backend/.env; then
  CLAUDE_BIN="$(command -v claude || find backend/.venv -path '*claude_agent_sdk/_bundled/claude' | head -1)"
  echo
  echo "▶ Claude login — a browser window opens; sign in with your Claude account."
  echo "  At the end it prints a token that starts with sk-ant-oat…"
  "$CLAUDE_BIN" setup-token || true
  echo
  read -r -p "Paste the token here (or an API key sk-ant-api…): " TOKEN
  if [[ "$TOKEN" == sk-ant-api* ]]; then set_env ANTHROPIC_API_KEY "$TOKEN"; else set_env CLAUDE_CODE_OAUTH_TOKEN "$TOKEN"; fi
fi

# --- SerpApi (optional) -----------------------------------------------------
if ! grep -qE '^SERPAPI_KEY=.+' backend/.env; then
  echo
  read -r -p "SerpApi key for live prices (Enter to skip and use mock data): " SERP
  [ -n "$SERP" ] && set_env SERPAPI_KEY "$SERP"
fi

echo
echo "✓ Ready. Start with:  ./run.sh        (or ./run.sh demo — offline, no keys)"
