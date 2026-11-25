# Launch HEVIKA AI Frontend (PowerShell)
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Starting HEVIKA AI React Frontend...  " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

Set-Location -Path "$PSScriptRoot\..\frontend"

if (-not (Test-Path "node_modules")) {
    Write-Host "[!] node_modules not found. Installing..." -ForegroundColor Yellow
    npm install
}

Write-Host "[*] Launching Vite development server..." -ForegroundColor Green
npm run dev
