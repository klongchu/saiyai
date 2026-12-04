#!/usr/bin/env bash
set -euo pipefail

# Ensure Homebrew & user tools are on PATH when double-clicked from macOS Finder
export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

ROOT="$(cd "$(dirname "$0")" && pwd)"
cd "$ROOT"

echo "======================================================"
echo "  SaiYai by Klongchu -- macOS One-Click Launcher"
echo "======================================================"
echo ""

VENV_PY="$ROOT/backend/.venv/bin/python"

# 1. Check Python & Node.js
if [ ! -x "$VENV_PY" ] && ! command -v python3 >/dev/null 2>&1 && ! command -v uv >/dev/null 2>&1; then
  echo "[!] Python 3.11+ or uv was not found. Install via Homebrew: brew install python uv"
  exit 1
fi

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "[!] Node.js was not found. Install via Homebrew: brew install node"
  exit 1
fi

# 2. Ensure .env exists
if [ ! -f "$ROOT/.env" ]; then
  cp "$ROOT/.env.example" "$ROOT/.env"
  echo "[+] Created default .env (SQLite + Embedded Local Qdrant)"
fi

# 3. Setup Backend venv if missing
if [ ! -x "$VENV_PY" ]; then
  echo "[+] Setting up Backend virtual environment for first run..."
  cd "$ROOT/backend"
  if command -v uv >/dev/null 2>&1; then
    uv venv
    uv pip install --python "$VENV_PY" -e "."
  else
    python3 -m venv .venv
    "$VENV_PY" -m pip install --upgrade pip
    "$VENV_PY" -m pip install -e "."
  fi
  cd "$ROOT"
fi

# 4. Setup Frontend node_modules if missing
if [ ! -d "$ROOT/frontend/node_modules" ]; then
  echo "[+] Installing Frontend packages for first run..."
  cd "$ROOT/frontend"
  npm install
  cd "$ROOT"
fi

# 5. Launch Backend, Frontend & optional F5-TTS-Thai with clean shutdown trap
BACKEND_PID=""
FRONTEND_PID=""
F5_PID=""
HTTPS_PID=""

cleanup() {
  echo ""
  echo "Stopping SaiYai by Klongchu services..."
  [ -n "$HTTPS_PID" ] && kill "$HTTPS_PID" 2>/dev/null || true
  [ -n "$F5_PID" ] && kill "$F5_PID" 2>/dev/null || true
  [ -n "$FRONTEND_PID" ] && kill "$FRONTEND_PID" 2>/dev/null || true
  [ -n "$BACKEND_PID" ] && kill "$BACKEND_PID" 2>/dev/null || true
}
trap cleanup EXIT INT TERM

BACKEND_PORT="${BACKEND_PORT:-8010}"
echo "[+] Starting Backend API (http://0.0.0.0:$BACKEND_PORT)..."
(cd "$ROOT/backend" && "$VENV_PY" -m uvicorn app.main:app --host 0.0.0.0 --port "$BACKEND_PORT") &
BACKEND_PID=$!

echo "[+] Starting Frontend Web UI (http://localhost:3000)..."
(cd "$ROOT/frontend" && BACKEND_PORT="$BACKEND_PORT" npm run dev) &
FRONTEND_PID=$!

APP_MODE="$("$VENV_PY" -c "import sqlite3, os; db='$ROOT/data/klongchu_saiyai.db'; row=sqlite3.connect(db).execute('SELECT app_mode FROM system_runtime_config WHERE id=1').fetchone() if os.path.exists(db) else None; print((row[0] if row else '').strip().lower())" 2>/dev/null || true)"
if [ -z "$APP_MODE" ] && [ -f "$ROOT/.env" ]; then
  APP_MODE="$(grep -E '^APP_MODE=' "$ROOT/.env" | head -n1 | cut -d= -f2 | tr -d '\r' | tr '[:upper:]' '[:lower:]' || true)"
fi
APP_MODE="${APP_MODE:-cloud}"

if [ "$APP_MODE" = "local" ] || [ "$APP_MODE" = "custom" ]; then
  F5_PY="$ROOT/local_models/f5_tts_service/.venv/bin/python"
  if [ -x "$F5_PY" ]; then
    if ! command -v lsof >/dev/null 2>&1 || ! lsof -iTCP:8001 -sTCP:LISTEN >/dev/null 2>&1; then
      echo "[+] Starting F5-TTS-Thai Local Server (http://127.0.0.1:8001)..."
      (
        cd "$ROOT/local_models/f5_tts_service" && \
        PYTHONUTF8=1 PYTORCH_ENABLE_MPS_FALLBACK=1 TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD=1 HF_HUB_DISABLE_XET=1 \
        "$F5_PY" -m uvicorn main:app --host 127.0.0.1 --port 8001
      ) &
      F5_PID=$!
    fi
  fi
else
  echo "[i] Cloud Studio Mode active -- skipping local AI servers."
fi

echo "[+] Preparing LAN HTTPS/WSS Gateway (port 3443 for Camera/Mic on other devices)..."
"$VENV_PY" "$ROOT/scripts/generate_lan_cert.py" || true
if [ -f "$ROOT/data/tls/lan.crt" ]; then
  if ! command -v lsof >/dev/null 2>&1 || ! lsof -iTCP:3443 -sTCP:LISTEN >/dev/null 2>&1; then
    (cd "$ROOT" && node "$ROOT/scripts/lan_https_proxy.mjs") &
    HTTPS_PID=$!
  fi
fi

sleep 4
if command -v open >/dev/null 2>&1; then
  open "http://localhost:3000" >/dev/null 2>&1 || true
fi

echo ""
echo "SaiYai by Klongchu is running!"
echo " - Local Mac (HTTP)          : http://localhost:3000"
echo " - Other Devices (Camera/Mic): https://<YOUR_LAN_IP>:3443"
echo " - Parent Admin (PIN: 2468)  : http://localhost:3000/admin"
echo " - Press Ctrl+C in this window to stop all servers."
echo ""

wait
