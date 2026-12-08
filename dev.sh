#!/usr/bin/env bash
# Run the whole app locally with one command:  ./dev.sh
# First run sets everything up (Python venv, packages). Ctrl+C stops both servers.
# All data is live from TA'AL's API; there is no demo or sample data. Needs backend/.env (see backend/.env.example).
set -euo pipefail
cd "$(dirname "$0")"
ROOT=$(pwd)

say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
die() { printf '\033[31m%s\033[0m\n' "$*" >&2; exit 1; }

command -v python3 >/dev/null || die "Python 3.12+ is needed: https://www.python.org/downloads/"
command -v npm >/dev/null || die "Node 22+ is needed: https://nodejs.org/"
[ "$(node -p 'process.versions.node.split(".")[0]')" -ge 22 ] || die "Node 22+ is needed (you have $(node -v)): https://nodejs.org/"
python3 -c 'import sys; sys.exit(sys.version_info < (3, 12))' || die "Python 3.12+ is needed (found $(python3 --version))."

# --- backend setup (only does work when something changed) ---
cd "$ROOT/backend"
if [ ! -x .venv/bin/python ]; then
  say "Creating Python environment"
  python3 -m venv .venv
fi
if [ ! -f .venv/.installed ] || [ requirements.txt -nt .venv/.installed ]; then
  say "Installing backend packages"
  .venv/bin/pip install -q -r requirements.txt
  touch .venv/.installed
fi
if [ ! -f .env ]; then
  die "backend/.env is missing. Copy backend/.env.example to backend/.env and fill in TAAL_LOGIN_NAME and TAAL_LOGIN_PASSWORD."
fi
.venv/bin/python -m app.taal.check >/dev/null || die "Cannot read live data from TA'AL. Run: cd backend && .venv/bin/python -m app.taal.check"

# --- frontend setup ---
cd "$ROOT/frontend"
if [ ! -d node_modules ] || [ package-lock.json -nt node_modules/.package-lock.json ]; then
  say "Installing frontend packages"
  npm install --silent
fi

# --- run both; stop both on Ctrl+C or if either one exits ---
BACKEND=; FRONTEND=
cleanup() {
  trap - EXIT INT TERM
  echo; say "Stopping"
  for pid in $BACKEND $FRONTEND; do pkill -TERM -P "$pid" 2>/dev/null || true; kill -TERM "$pid" 2>/dev/null || true; done
  wait 2>/dev/null || true
}
trap cleanup EXIT INT TERM
(cd "$ROOT/backend" && exec .venv/bin/uvicorn app.main:app --reload --port 8000 --log-level warning) &
BACKEND=$!
(cd "$ROOT/frontend" && exec npm run dev -- --strictPort) &
FRONTEND=$!

say "Open http://localhost:5173   (sign in with your TA'AL editor username and password)   Ctrl+C to stop"
while kill -0 $BACKEND 2>/dev/null && kill -0 $FRONTEND 2>/dev/null; do sleep 1; done  # macOS bash 3.2 has no 'wait -n'
