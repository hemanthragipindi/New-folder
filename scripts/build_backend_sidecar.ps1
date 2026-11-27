# PowerShell script to package the HEVIKA FastAPI backend into a standalone Windows sidecar executable

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " HEVIKA AI - Packaging Backend Sidecar   " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Resolve-Path "$ScriptDir\.."
$BackendDir = "$ProjectRoot\backend"
$PythonExe = "$BackendDir\.venv\Scripts\python.exe"

if (-not (Test-Path $PythonExe)) {
    Write-Error "Python virtual environment not found at $PythonExe. Please run setup first."
    exit 1
}

# Ensure PyInstaller is installed in the virtualenv
Write-Host "[1/3] Verifying PyInstaller availability..." -ForegroundColor Yellow
& $PythonExe -m pip install pyinstaller --quiet

# Execute PyInstaller build with spec file
Write-Host "[2/3] Compiling standalone executable via PyInstaller..." -ForegroundColor Yellow
Set-Location $BackendDir
& "$BackendDir\.venv\Scripts\pyinstaller.exe" --noconfirm --clean "hevika-backend.spec"

# Copy binary to Tauri binaries directory if destination exists
$SidecarTargetDir = "$ProjectRoot\frontend\src-tauri\binaries"
if (-not (Test-Path $SidecarTargetDir)) {
    New-Item -ItemType Directory -Path $SidecarTargetDir -Force | Out-Null
}

$BuiltExe = "$BackendDir\dist\hevika-backend.exe"
if (Test-Path $BuiltExe) {
    Copy-Item -Path $BuiltExe -Destination "$SidecarTargetDir\hevika-backend-x86_64-pc-windows-msvc.exe" -Force
    Write-Host "[3/3] Backend sidecar successfully compiled and deployed to Tauri binaries!" -ForegroundColor Green
    Write-Host "Binary: $SidecarTargetDir\hevika-backend-x86_64-pc-windows-msvc.exe" -ForegroundColor Green
} else {
    Write-Host "[Warning] PyInstaller build completed, check $BackendDir\dist for output." -ForegroundColor Yellow
}

Set-Location $ProjectRoot
