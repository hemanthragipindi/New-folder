@echo off
title Launch HEVIKA AI System
echo ==========================================
echo  Launching HEVIKA AI Desktop System...    
echo ==========================================

start "HEVIKA Backend" cmd /k "%~dp0start_backend.bat"
timeout /t 2 /nobreak >nul
start "HEVIKA Frontend" cmd /k "%~dp0start_frontend.bat"

echo.
echo [+] Services launched:
echo     - Backend:  http://127.0.0.1:8000
echo     - Frontend: http://127.0.0.1:5173
