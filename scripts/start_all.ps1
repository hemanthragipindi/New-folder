# Launch both Backend and Frontend in separate PowerShell processes
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " Launching HEVIKA AI Desktop System...    " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$backendScript = "$PSScriptRoot\start_backend.ps1"
$frontendScript = "$PSScriptRoot\start_frontend.ps1"

Write-Host "[*] Spawning Backend process..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-File", "`"$backendScript`""

Start-Sleep -Seconds 2

Write-Host "[*] Spawning Frontend process..." -ForegroundColor Green
Start-Process powershell -ArgumentList "-NoExit", "-File", "`"$frontendScript`""

Write-Host "[+] Both processes spawned successfully!" -ForegroundColor Cyan
Write-Host "    - Backend:  http://127.0.0.1:8000" -ForegroundColor White
Write-Host "    - API Docs: http://127.0.0.1:8000/docs" -ForegroundColor White
Write-Host "    - Frontend: http://127.0.0.1:5173" -ForegroundColor White
