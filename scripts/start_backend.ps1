# Launch HEVIKA AI Backend (PowerShell)
Write-Host "========================================" -ForegroundColor Cyan
Write-Host " Starting HEVIKA AI FastAPI Backend... " -ForegroundColor Cyan
Write-Host "========================================" -ForegroundColor Cyan

Set-Location -Path "$PSScriptRoot\..\backend"

if (-not (Test-Path ".venv\Scripts\activate.ps1")) {
    Write-Host "[!] Virtual environment not found in backend\.venv. Creating..." -ForegroundColor Yellow
    uv venv --python 3.13 .venv
    uv pip install -r requirements.txt
}

Write-Host "[*] Activating virtual environment..." -ForegroundColor Green
& ".\.venv\Scripts\activate.ps1"

Write-Host "[*] Launching Uvicorn on http://127.0.0.1:8000..." -ForegroundColor Green
& ".\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000 --reload
