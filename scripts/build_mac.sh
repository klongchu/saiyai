#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.cargo/bin:$HOME/.local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BACKEND_DIR="$ROOT/backend"
FRONTEND_DIR="$ROOT/frontend"
VENV_PY="$BACKEND_DIR/.venv/bin/python"

ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then
  TARGET_TRIPLE="aarch64-apple-darwin"
elif [ "$ARCH" = "x86_64" ]; then
  TARGET_TRIPLE="x86_64-apple-darwin"
else
  echo "[!] Unsupported macOS architecture: $ARCH"
  exit 1
fi

BIN_DIR="$FRONTEND_DIR/src-tauri/binaries"
SIDECAR_OUT="$BIN_DIR/klongchu-backend-$TARGET_TRIPLE"

echo "======================================================"
echo "  SaiYai by Klongchu -- macOS (.app / .dmg) Builder"
echo "  Target: $TARGET_TRIPLE"
echo "======================================================"

# Override Windows rust-toolchain.toml so Cargo uses native macOS Rust
export RUSTUP_TOOLCHAIN="stable"

if ! command -v cargo >/dev/null 2>&1; then
  echo "[!] Rust/Cargo not found. Install from https://rustup.rs/ first."
  exit 1
fi

if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
  echo "[!] Node.js/npm not found. Install via Homebrew: brew install node"
  exit 1
fi

# 1. Ensure Backend venv & PyInstaller
if [ ! -x "$VENV_PY" ]; then
  echo "[1/4] Creating Backend virtual environment..."
  cd "$BACKEND_DIR"
  if command -v uv >/dev/null 2>&1; then
    uv venv
    uv pip install --python "$VENV_PY" -e "."
  else
    python3 -m venv .venv
    "$VENV_PY" -m pip install --upgrade pip
    "$VENV_PY" -m pip install -e "."
  fi
fi

HAS_PYINSTALLER="$("$VENV_PY" -c "import importlib.util; print('1' if importlib.util.find_spec('PyInstaller') else '0')")"
if [ "$HAS_PYINSTALLER" != "1" ]; then
  echo "[1/4] Installing PyInstaller into backend/.venv..."
  if command -v uv >/dev/null 2>&1; then
    uv pip install --python "$VENV_PY" pyinstaller
  else
    "$VENV_PY" -m pip install pyinstaller
  fi
fi

# 2. Build Python FastAPI Sidecar binary for macOS
echo "[2/4] Building FastAPI Sidecar ($SIDECAR_OUT)..."
mkdir -p "$BIN_DIR"
cd "$BACKEND_DIR"
"$VENV_PY" -m PyInstaller \
  --noconfirm \
  --onefile \
  --name "klongchu-backend-$TARGET_TRIPLE" \
  --distpath "$BIN_DIR" \
  --workpath "$BACKEND_DIR/build/pyinstaller" \
  --specpath "$BACKEND_DIR/build" \
  --add-data "$ROOT/data/sample_family_memories.md:data" \
  --collect-all "app" \
  --collect-all "uvicorn" \
  --collect-all "fastapi" \
  --collect-all "qdrant_client" \
  --collect-all "aiosqlite" \
  --collect-all "google.genai" \
  --hidden-import "sqlalchemy.dialects.sqlite" \
  --hidden-import "sqlalchemy.dialects.sqlite.aiosqlite" \
  "$BACKEND_DIR/sidecar_entry.py"

chmod +x "$SIDECAR_OUT"

# 3. Install frontend deps & build Tauri v2 macOS App + DMG
echo "[3/4] Installing Frontend / Tauri packages..."
cd "$FRONTEND_DIR"
npm install

echo "[4/4] Building Tauri v2 macOS App (.app & .dmg)..."
npx tauri build --bundles dmg,app

echo ""
echo "macOS Build Complete! Look in:"
echo "  - App Bundle : $FRONTEND_DIR/src-tauri/target/release/bundle/macos/"
echo "  - Installer  : $FRONTEND_DIR/src-tauri/target/release/bundle/dmg/"
