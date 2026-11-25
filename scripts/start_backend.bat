@echo off
title HEVIKA AI Backend
echo ========================================
echo  Starting HEVIKA AI FastAPI Backend... 
echo ========================================

cd /d "%~dp0..\backend"

if not exist ".venv\Scripts\python.exe" (
    echo [!] Virtual environment not found. Please run scripts\start_backend.ps1 first.
    pause
    exit /b 1
)

echo [*] Launching Uvicorn on http://127.0.0.1:8000...
".venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000 --reload
