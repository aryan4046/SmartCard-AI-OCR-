# SmartCard AI — One-Command Local Launcher (Windows PowerShell)
$root = Split-Path -Parent $MyInvocation.MyCommand.Path

Write-Host "Starting SmartCard AI Backend (FastAPI on http://127.0.0.1:8000)..." -ForegroundColor Cyan
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\backend'; python -m uvicorn app.main:app --reload --port 8000"

Write-Host "Starting SmartCard AI Frontend (Vite on http://localhost:5173)..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-Command", "cd '$root\frontend'; npm run dev"

Write-Host ""
Write-Host "SmartCard AI is launching!" -ForegroundColor Yellow
Write-Host "  Desktop (HTTPS): https://localhost:5173"
Write-Host "  Mobile  (HTTPS): https://<YOUR_PC_IP>:5173  (Required for live auto-verify camera!)"
Write-Host "  Backend API:     http://127.0.0.1:8000/docs"
