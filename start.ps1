$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "======================================================" -ForegroundColor Yellow
Write-Host "  SaiYai by Klongchu -- One-Click Launcher" -ForegroundColor Yellow
Write-Host "======================================================" -ForegroundColor Yellow
Write-Host ""

# 1. Check Python / venv / uv & Node.js
$VenvPython = "$Root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython) -and -not (Get-Command python -ErrorAction SilentlyContinue) -and -not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[!] Python or uv was not found. Please install Python 3.11+ from https://www.python.org/downloads/" -ForegroundColor Red
    exit 1
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host "[!] Node.js was not found. Please install Node.js LTS from https://nodejs.org/" -ForegroundColor Red
    exit 1
}

# 2. Ensure .env exists
if (-not (Test-Path "$Root\.env")) {
    Copy-Item "$Root\.env.example" "$Root\.env"
    Write-Host "[+] Created default .env (SQLite + Embedded Local Qdrant)" -ForegroundColor Green
}

# 3. Setup Backend venv if missing
if (-not (Test-Path $VenvPython)) {
    Write-Host "[+] Setting up Backend virtual environment for first run..." -ForegroundColor Cyan
    Set-Location "$Root\backend"
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv venv
        uv pip install --python $VenvPython -e "."
    } else {
        python -m venv .venv
        & $VenvPython -m pip install --upgrade pip
        & $VenvPython -m pip install -e "."
    }
    Set-Location $Root
}

# 4. Setup Frontend node_modules if missing
if (-not (Test-Path "$Root\frontend\node_modules")) {
    Write-Host "[+] Installing Frontend packages for first run..." -ForegroundColor Cyan
    Set-Location "$Root\frontend"
    npm install
    Set-Location $Root
}

# 5. Launch Backend & Frontend in separate terminal windows
$BackendPort = if ($env:BACKEND_PORT) { $env:BACKEND_PORT } else { "8010" }
Write-Host "[+] Starting Backend API (http://localhost:$BackendPort)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; `$env:OPENBLAS_NUM_THREADS='1'; `$env:OMP_NUM_THREADS='1'; & '$VenvPython' -m uvicorn app.main:app --host 0.0.0.0 --port $BackendPort"

Write-Host "[+] Starting Frontend Web UI (http://localhost:3000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; `$env:BACKEND_PORT='$BackendPort'; npm run dev"

$AppMode = ""
try {
    $AppMode = (& $VenvPython -c "import sqlite3, os; db='data/klongchu_saiyai.db'; row=sqlite3.connect(db).execute('SELECT app_mode FROM system_runtime_config WHERE id=1').fetchone() if os.path.exists(db) else None; print((row[0] if row else os.getenv('APP_MODE', 'cloud')).strip().lower())" 2>$null)
} catch {
    $AppMode = ""
}
if (-not $AppMode -and (Test-Path "$Root\.env")) {
    $EnvModeLine = Select-String -Path "$Root\.env" -Pattern "^APP_MODE=" | Select-Object -First 1
    if ($EnvModeLine) { $AppMode = ($EnvModeLine.Line -replace "^APP_MODE=", "").Trim().ToLower() }
}
if (-not $AppMode) { $AppMode = "cloud" }

if ($AppMode -eq "local" -or $AppMode -eq "custom") {
    $F5Python = "$Root\local_models\f5_tts_service\.venv\Scripts\python.exe"
    if (Test-Path $F5Python) {
        $Port8001Busy = Get-NetTCPConnection -LocalPort 8001 -State Listen -ErrorAction SilentlyContinue
        if (-not $Port8001Busy) {
            Write-Host "[+] Starting F5-TTS-Thai Local GPU Server (http://127.0.0.1:8001)..." -ForegroundColor Green
            Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\local_models\f5_tts_service'; `$env:PYTHONUTF8='1'; `$env:TORCH_FORCE_NO_WEIGHTS_ONLY_LOAD='1'; `$env:HF_HUB_DISABLE_XET='1'; & '$F5Python' -m uvicorn main:app --host 127.0.0.1 --port 8001"
        }
        $Port8002Busy = Get-NetTCPConnection -LocalPort 8002 -State Listen -ErrorAction SilentlyContinue
        if (-not $Port8002Busy) {
            Write-Host "[+] Starting Local Avatar Service (http://127.0.0.1:8002)..." -ForegroundColor Green
            Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\local_models\avatar_service'; `$env:MEDIA_STORAGE_DIR='$Root\data\media'; & '$F5Python' -m uvicorn main:app --host 127.0.0.1 --port 8002"
        }
    }

    $OllamaExe = "$Root\data\ollama_bin\ollama.exe"
    if (Test-Path $OllamaExe) {
        $Port11434Busy = Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue
        if (-not $Port11434Busy) {
            Write-Host "[+] Starting Local Ollama Server (http://127.0.0.1:11434)..." -ForegroundColor Green
            Start-Process powershell -ArgumentList "-NoExit", "-Command", "`$env:OLLAMA_HOST='127.0.0.1:11434'; `$env:OLLAMA_MODELS='$Root\data\ollama_models'; & '$OllamaExe' serve"
        }
    }
} else {
    Write-Host "[i] Cloud Studio Mode active -- skipping local GPU servers (8001/8002/11434)." -ForegroundColor Cyan
}

Write-Host "[+] Preparing LAN HTTPS/WSS Gateway (port 3443 for Camera/Mic on other devices)..." -ForegroundColor Cyan
& $VenvPython "$Root\scripts\generate_lan_cert.py"
$Port3443Busy = Get-NetTCPConnection -LocalPort 3443 -State Listen -ErrorAction SilentlyContinue
if (-not $Port3443Busy) {
    Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root'; node '$Root\scripts\lan_https_proxy.mjs'"
}

Start-Sleep -Seconds 4
Start-Process "http://localhost:3000"

Write-Host ""
Write-Host "SaiYai by Klongchu is running!" -ForegroundColor Yellow
Write-Host " - Local PC (HTTP)           : http://localhost:3000"
Write-Host " - Other Devices (Camera/Mic): https://<YOUR_LAN_IP>:3443"
Write-Host " - Parent Admin (PIN: 2468)  : http://localhost:3000/admin"
Write-Host ""
