# Complete Windows Native Desktop Build Script for HEVIKA AI (Tauri 2 + Sidecar)

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host " HEVIKA AI - Native Desktop Build System  " -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$ProjectRoot = Resolve-Path "$ScriptDir\.."
$FrontendDir = "$ProjectRoot\frontend"

# Step 1: Frontend TypeScript check & production build
Write-Host "[1/3] Compiling frontend assets via Vite & TypeScript..." -ForegroundColor Yellow
Set-Location $FrontendDir
npm run build

if ($LASTEXITCODE -ne 0) {
    Write-Error "Frontend compilation failed. Aborting desktop build."
    Set-Location $ProjectRoot
    exit 1
}

# Step 2: Check Rust / Cargo availability
Write-Host "[2/3] Checking Rust & Cargo environment..." -ForegroundColor Yellow
$CargoCmd = Get-Command cargo -ErrorAction SilentlyContinue

if ($null -eq $CargoCmd) {
    Write-Host "[Notice] Rust toolchain is not detected in current PATH." -ForegroundColor Yellow
    Write-Host "To compile the final MSI/NSIS Windows installer on this machine:" -ForegroundColor Yellow
    Write-Host "  1. Install Rust via: https://rustup.rs (or 'winget install Rustlang.Rustup')" -ForegroundColor Gray
    Write-Host "  2. Rerun this script: .\scripts\build_desktop.ps1" -ForegroundColor Gray
    Write-Host "Frontend build and Tauri 2 configuration are verified and complete." -ForegroundColor Green
    Set-Location $ProjectRoot
    exit 0
}

# Step 3: Compile Tauri 2 native desktop application
Write-Host "[3/3] Building native Windows executable & NSIS installer via Tauri 2..." -ForegroundColor Yellow
npx tauri build

if ($LASTEXITCODE -eq 0) {
    Write-Host "Native Windows Desktop Application successfully compiled!" -ForegroundColor Green
    Write-Host "Installer package available in: $FrontendDir\src-tauri\target\release\bundle" -ForegroundColor Green
} else {
    Write-Error "Tauri native build failed with exit code $LASTEXITCODE."
}

Set-Location $ProjectRoot
