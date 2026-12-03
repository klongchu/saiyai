$ErrorActionPreference = "Stop"
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $Root

Write-Host "======================================================" -ForegroundColor Yellow
Write-Host "  สายใย (SaiYai) by Klongchu — One-Click Launcher" -ForegroundColor Yellow
Write-Host "======================================================" -ForegroundColor Yellow
Write-Host ""

# 1. Check Python / venv / uv & Node.js
$VenvPython = "$Root\backend\.venv\Scripts\python.exe"
if (-not (Test-Path $VenvPython) -and -not (Get-Command python -ErrorAction SilentlyContinue) -and -not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "[!] ไม่พบ Python หรือ uv ในเครื่อง กรุณาติดตั้ง Python 3.11+ จาก https://www.python.org/downloads/" -ForegroundColor Red
    exit 1
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Host "[!] ไม่พบ Node.js ในเครื่อง กรุณาติดตั้ง Node.js LTS จาก https://nodejs.org/" -ForegroundColor Red
    exit 1
}

# 2. Ensure .env exists
if (-not (Test-Path "$Root\.env")) {
    Copy-Item "$Root\.env.example" "$Root\.env"
    Write-Host "[+] สร้างไฟล์ .env เริ่มต้นให้เรียบร้อยแล้ว (SQLite + Local Qdrant)" -ForegroundColor Green
}

# 3. Setup Backend venv if missing
if (-not (Test-Path $VenvPython)) {
    Write-Host "[+] กำลังเตรียมระบบหลังบ้าน (Backend) ครั้งแรก อาจใช้เวลาสักครู่..." -ForegroundColor Cyan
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
    Write-Host "[+] กำลังติดตั้งแพ็กเกจหน้าเว็บ (Frontend) ครั้งแรก..." -ForegroundColor Cyan
    Set-Location "$Root\frontend"
    npm install
    Set-Location $Root
}

# 5. Launch Backend & Frontend in separate terminal windows
Write-Host "[+] กำลังเปิดระบบหลังบ้าน (http://localhost:8000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\backend'; & '$VenvPython' -m uvicorn app.main:app --host 127.0.0.1 --port 8000"

Write-Host "[+] กำลังเปิดหน้าเว็บแอป (http://localhost:3000)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$Root\frontend'; npm run dev"

Start-Sleep -Seconds 4
Start-Process "http://localhost:3000"

Write-Host ""
Write-Host "เปิดระบบเรียบร้อยแล้ว!" -ForegroundColor Yellow
Write-Host " - หน้าใช้งานของลูก : http://localhost:3000"
Write-Host " - หน้าตั้งค่า (Admin PIN: 2468) : http://localhost:3000/admin"
Write-Host ""
