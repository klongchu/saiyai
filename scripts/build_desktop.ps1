$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
$BackendDir = "$Root\backend"
$FrontendDir = "$Root\frontend"
$VenvPython = "$BackendDir\.venv\Scripts\python.exe"
$TargetTriple = "x86_64-pc-windows-msvc"
$BinDir = "$FrontendDir\src-tauri\binaries"
$SidecarOut = "$BinDir\klongchu-backend-$TargetTriple.exe"

Write-Host "======================================================" -ForegroundColor Yellow
Write-Host "  สายใย (SaiYai) by Klongchu — Desktop (.exe) Tauri v2 Builder" -ForegroundColor Yellow
Write-Host "======================================================" -ForegroundColor Yellow

# 1. Ensure Backend venv & PyInstaller
if (-not (Test-Path $VenvPython)) {
    throw "Backend venv not found at $VenvPython. Run start.ps1 or uv venv first."
}
$hasPyInstaller = & $VenvPython -c "import importlib.util; print('1' if importlib.util.find_spec('PyInstaller') else '0')"
if ($hasPyInstaller.Trim() -ne "1") {
    Write-Host "[1/4] Installing PyInstaller into backend\.venv..." -ForegroundColor Cyan
    if (Get-Command uv -ErrorAction SilentlyContinue) {
        uv pip install --python $VenvPython pyinstaller
    } else {
        & $VenvPython -m pip install pyinstaller
    }
}

# 2. Build Python FastAPI Sidecar .exe
Write-Host "[2/4] Building FastAPI Sidecar ($SidecarOut)..." -ForegroundColor Cyan
New-Item -ItemType Directory -Force -Path $BinDir | Out-Null
Set-Location $BackendDir
& $VenvPython -m PyInstaller `
    --noconfirm `
    --onefile `
    --name "klongchu-backend-$TargetTriple" `
    --distpath $BinDir `
    --workpath "$BackendDir\build\pyinstaller" `
    --specpath "$BackendDir\build" `
    --add-data "$Root\data\sample_family_memories.md;data" `
    --collect-all "app" `
    --collect-all "uvicorn" `
    --collect-all "fastapi" `
    --collect-all "qdrant_client" `
    --collect-all "aiosqlite" `
    --collect-all "google.genai" `
    --hidden-import "sqlalchemy.dialects.sqlite" `
    --hidden-import "sqlalchemy.dialects.sqlite.aiosqlite" `
    "$BackendDir\sidecar_entry.py"

if ($LASTEXITCODE -ne 0) { throw "PyInstaller sidecar build failed." }

# 3. Install frontend deps & build Tauri v2 desktop app (Static Next.js + Rust Shell + NSIS)
Write-Host "[3/4] Installing Frontend / Tauri packages..." -ForegroundColor Cyan
Set-Location $FrontendDir
npm install
if ($LASTEXITCODE -ne 0) { throw "npm install failed." }

Write-Host "[4/4] Building Tauri v2 Desktop (.exe + NSIS Installer)..." -ForegroundColor Cyan
$env:RUSTUP_TOOLCHAIN = "stable-x86_64-pc-windows-msvc"
$env:CARGO_BUILD_JOBS = "1"
npm run tauri:build
if ($LASTEXITCODE -ne 0) { throw "Tauri build failed." }

Write-Host ""
Write-Host "Desktop Build Complete! Look in:" -ForegroundColor Green
Write-Host "  - Portable app : $FrontendDir\src-tauri\target\release\klongchu-saiyai-desktop.exe"
Write-Host "  - Installer    : $FrontendDir\src-tauri\target\release\bundle\nsis\"
