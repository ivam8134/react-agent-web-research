#!/usr/bin/env bash
# ReAct Research Studio: one-command launcher for Kali Linux (and other Debian-based Linux).
#
#   chmod +x run_app.sh      (once)
#   ./run_app.sh             install what is missing, check Ollama, start the app, open the browser
#
# Options:
#   --port 8765        use another port
#   --no-browser       do not open the browser
#   --full             also install requirements.txt (notebook, charts, Gradio app)
# Environment: OLLAMA_HOST (default http://localhost:11434), REACT_MODEL (default llama3:latest)
set -euo pipefail

cd "$(dirname "$(readlink -f "$0")")"
PORT=8765; OPEN="yes"; FULL="no"
while [ $# -gt 0 ]; do
  case "$1" in
    --port) PORT="$2"; shift 2 ;;
    --no-browser) OPEN="no"; shift ;;
    --full) FULL="yes"; shift ;;
    -h|--help) sed -n '2,13p' "$0"; exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done

MODEL="${REACT_MODEL:-llama3:latest}"
OLLAMA_URL="${OLLAMA_HOST:-http://localhost:11434}"
case "$OLLAMA_URL" in http*) ;; *) OLLAMA_URL="http://$OLLAMA_URL" ;; esac
say()  { printf '\033[1;35m[studio]\033[0m %s\n' "$*"; }
warn() { printf '\033[1;33m[studio]\033[0m %s\n' "$*"; }
fail() { printf '\033[1;31m[studio]\033[0m %s\n' "$*"; exit 1; }

# 1. Python 3.10+
command -v python3 >/dev/null || fail "python3 is missing. Install it:  sudo apt install python3 python3-venv"
python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)' \
  || fail "Python 3.10 or newer is needed (found $(python3 --version))."

# 2. Virtual environment (Kali protects the system Python, so packages go in ./venv)
if [ ! -x venv/bin/python ]; then
  say "Creating the virtual environment in ./venv ..."
  python3 -m venv venv || fail "Cannot create a venv. Install it:  sudo apt install python3-venv"
fi
PY="venv/bin/python"
REQ="requirements-app.txt"; [ "$FULL" = "yes" ] && REQ="requirements.txt"
STAMP="venv/.installed-$(basename "$REQ")"
if [ ! -f "$STAMP" ] || [ "$REQ" -nt "$STAMP" ]; then
  say "Installing Python packages from $REQ (first run only) ..."
  "$PY" -m pip install --quiet --upgrade pip
  "$PY" -m pip install --quiet -r "$REQ" || fail "pip install failed. Check your internet connection and run again."
  touch "$STAMP"
fi

# 3. Ollama: installed, running, model present
mkdir -p logs
if ! command -v ollama >/dev/null; then
  warn "Ollama is not installed. Install it with:  curl -fsSL https://ollama.com/install.sh | sh"
  warn "The app will still open, but every question will show 'LLM error' until Ollama runs."
elif ! curl -s --max-time 2 "$OLLAMA_URL/api/tags" >/dev/null; then
  say "Starting Ollama in the background (log: logs/ollama.log) ..."
  nohup ollama serve > logs/ollama.log 2>&1 &
  for _ in $(seq 1 20); do
    curl -s --max-time 1 "$OLLAMA_URL/api/tags" >/dev/null && break
    sleep 1
  done
  curl -s --max-time 2 "$OLLAMA_URL/api/tags" >/dev/null \
    && say "Ollama is running." || warn "Ollama did not answer at $OLLAMA_URL. See logs/ollama.log"
else
  say "Ollama is running at $OLLAMA_URL."
fi
if command -v ollama >/dev/null && curl -s --max-time 2 "$OLLAMA_URL/api/tags" >/dev/null; then
  if ! curl -s "$OLLAMA_URL/api/tags" | grep -q "\"$MODEL\""; then
    warn "Model $MODEL is not installed."
    read -r -p "Download it now with 'ollama pull $MODEL' (about 4.7 GB)? [y/N] " ans || ans=""
    if [ "${ans,,}" = "y" ]; then ollama pull "$MODEL"; else warn "Choose another installed model in the sidebar."; fi
  else
    say "Model $MODEL is installed."
  fi
fi

# 4. Start the web app
ARGS=(--port "$PORT"); [ "$OPEN" = "no" ] && ARGS+=(--no-browser)
say "Open http://127.0.0.1:$PORT  (Ctrl+C to stop)"
exec "$PY" src/web.py "${ARGS[@]}"
