@echo off
title HEVIKA AI Frontend
echo ========================================
echo  Starting HEVIKA AI React Frontend...  
echo ========================================

cd /d "%~dp0..\frontend"

if not exist "node_modules" (
    echo [!] node_modules not found. Running npm install...
    call npm install
)

echo [*] Launching Vite development server...
call npm run dev
