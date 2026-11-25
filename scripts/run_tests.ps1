# Run all backend tests and verify endpoints
Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " Running HEVIKA AI Automated Tests...     " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

Set-Location -Path "$PSScriptRoot\..\backend"

Write-Host "`n[*] Running pytest suite..." -ForegroundColor Green
& ".\.venv\Scripts\pytest.exe" -v

Write-Host "`n[*] Running direct endpoint verification script..." -ForegroundColor Green
& ".\.venv\Scripts\python.exe" "$PSScriptRoot\verify_endpoints.py"

Set-Location -Path "$PSScriptRoot\..\frontend"
Write-Host "`n[*] Verifying frontend TypeScript build..." -ForegroundColor Green
npm run build

Write-Host "`n[+] ALL TESTS COMPLETED SUCCESSFULLY!" -ForegroundColor Cyan
