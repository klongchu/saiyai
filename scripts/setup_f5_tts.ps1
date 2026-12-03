$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$ServiceDir = Join-Path $Root "local_models\f5_tts_service"
$VenvDir = Join-Path $ServiceDir ".venv"
$VenvPython = Join-Path $VenvDir "Scripts\python.exe"
$CacheBase = Join-Path $Root "data\cache"

$env:UV_CACHE_DIR = Join-Path $CacheBase "uv"
$env:HF_HUB_DISABLE_XET = "1"
$env:HF_HOME = Join-Path $Root "data\hf_cache"
$env:TORCH_HOME = Join-Path $Root "data\torch_cache"
$env:TEMP = Join-Path $CacheBase "tmp"
$env:TMP = Join-Path $CacheBase "tmp"
New-Item -ItemType Directory -Force -Path $env:UV_CACHE_DIR, $env:HF_HOME, $env:TORCH_HOME, $env:TEMP | Out-Null

Write-Host "======================================================" -ForegroundColor Yellow
Write-Host "  SaiYai F5-TTS-Thai Local GPU Installer" -ForegroundColor Yellow
Write-Host "======================================================" -ForegroundColor Yellow
Write-Host ""

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[!] uv was not found. Please install uv first: https://docs.astral.sh/uv/" -ForegroundColor Red
    exit 1
}

Set-Location $ServiceDir

if (-not (Test-Path $VenvPython)) {
    Write-Host "[+] Creating Python 3.11 virtual environment for F5-TTS-Thai..." -ForegroundColor Cyan
    uv venv --python 3.11 .venv
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

$HasGpu = $false
if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    nvidia-smi --query-gpu=name --format=csv,noheader | Out-Null
    if ($LASTEXITCODE -eq 0) {
        $HasGpu = $true
    }
}

if ($HasGpu) {
    Write-Host "[+] NVIDIA GPU detected. Installing PyTorch 2.5.1 + CUDA 12.4..." -ForegroundColor Green
    uv pip install --python $VenvPython "torch==2.5.1" "torchaudio==2.5.1" --index-url https://download.pytorch.org/whl/cu124
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} else {
    Write-Host "[!] NVIDIA GPU not detected. Installing CPU PyTorch 2.5.1..." -ForegroundColor Yellow
    uv pip install --python $VenvPython "torch==2.5.1" "torchaudio==2.5.1"
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "[+] Installing F5-TTS-Thai and FastAPI runtime dependencies..." -ForegroundColor Cyan
uv pip install --python $VenvPython -r requirements.txt
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[+] Enforcing numpy==1.26.4 compatibility..." -ForegroundColor Cyan
uv pip install --python $VenvPython "numpy==1.26.4"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host ""
Write-Host "F5-TTS-Thai setup completed! Verifying PyTorch + f5_tts_th..." -ForegroundColor Green
$env:PYTHONUTF8 = "1"
$env:TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD = "1"
& $VenvPython -c "import torch, f5_tts_th; print('torch:', torch.__version__, 'cuda:', torch.cuda.is_available())"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
