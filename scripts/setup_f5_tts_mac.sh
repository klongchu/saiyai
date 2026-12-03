#!/usr/bin/env bash
set -euo pipefail

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/.local/bin:$PATH"

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SERVICE_DIR="$ROOT/local_models/f5_tts_service"
VENV_PY="$SERVICE_DIR/.venv/bin/python"
CACHE_BASE="$ROOT/data/cache"

export UV_CACHE_DIR="$CACHE_BASE/uv"
export HF_HUB_DISABLE_XET="1"
export HF_HOME="$ROOT/data/hf_cache"
export TORCH_HOME="$ROOT/data/torch_cache"
export PYTHONUTF8="1"
export PYTORCH_ENABLE_MPS_FALLBACK="1"
export TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD="1"

mkdir -p "$UV_CACHE_DIR" "$HF_HOME" "$TORCH_HOME"

echo "======================================================"
echo "  SaiYai F5-TTS-Thai macOS Installer (Apple Silicon / Intel)"
echo "======================================================"
echo ""

if ! command -v uv >/dev/null 2>&1; then
  echo "[!] uv was not found. Install via Homebrew: brew install uv"
  exit 1
fi

if ! command -v ffmpeg >/dev/null 2>&1; then
  echo "[!] ffmpeg was not found. Install via Homebrew: brew install ffmpeg"
  exit 1
fi

cd "$SERVICE_DIR"

if [ ! -x "$VENV_PY" ]; then
  echo "[+] Creating Python 3.11 virtual environment for F5-TTS-Thai..."
  uv venv --python 3.11 .venv
fi

ARCH="$(uname -m)"
if [ "$ARCH" = "arm64" ]; then
  echo "[+] Apple Silicon ($ARCH) detected. Installing PyTorch 2.5.1 (MPS GPU support)..."
  uv pip install --python "$VENV_PY" "torch==2.5.1" "torchaudio==2.5.1"
elif [ "$ARCH" = "x86_64" ]; then
  echo "[+] Intel Mac ($ARCH) detected. Installing PyTorch 2.2.2..."
  uv pip install --python "$VENV_PY" "torch==2.2.2" "torchaudio==2.2.2"
else
  echo "[!] Unsupported macOS architecture: $ARCH"
  exit 1
fi

echo "[+] Installing F5-TTS-Thai and FastAPI runtime dependencies..."
uv pip install --python "$VENV_PY" -r requirements.txt

echo "[+] Enforcing numpy==1.26.4 and transformers<5 compatibility..."
uv pip install --python "$VENV_PY" "numpy==1.26.4" "transformers>=4.44.0,<5.0.0"

echo ""
echo "F5-TTS-Thai macOS setup completed! Verifying PyTorch + f5_tts_th..."
"$VENV_PY" -c "import torch, f5_tts_th; mps = hasattr(torch.backends, 'mps') and torch.backends.mps.is_available(); print('torch:', torch.__version__, 'mps:', mps)"
