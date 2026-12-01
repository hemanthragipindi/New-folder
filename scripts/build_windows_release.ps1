# ==============================================================================
# HEVIKA AI — End-to-End Windows Release Build & Authenticode Signing Pipeline
# ==============================================================================

param (
    [switch]$AllowUnsigned,
    [switch]$SkipSidecarRebuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir = Join-Path $RepoRoot "frontend"
$TauriDir = Join-Path $FrontendDir "src-tauri"
$SidecarBin = Join-Path $TauriDir "binaries\hevika-backend-x86_64-pc-windows-msvc.exe"
$RootSidecarBin = Join-Path $RepoRoot "binaries\hevika-backend-x86_64-pc-windows-msvc.exe"

$HasCert = [bool](($env:HEVIKA_SIGN_CERT_THUMBPRINT -and $env:HEVIKA_SIGN_CERT_THUMBPRINT.Trim()) -or ($env:HEVIKA_SIGN_PFX_PATH -and $env:HEVIKA_SIGN_PFX_PATH.Trim()))
if (-not $HasCert -and -not $AllowUnsigned) {
    Write-Error "BLOCKED: No Authenticode certificate configured (set HEVIKA_SIGN_CERT_THUMBPRINT or HEVIKA_SIGN_PFX_PATH, or pass -AllowUnsigned for unsigned local staging build)."
    exit 2
}

if (-not $SkipSidecarRebuild) {
    Write-Host "[1/4] Rebuilding Windows Python Sidecar (PyInstaller)..." -ForegroundColor Cyan
    Push-Location $BackendDir
    try {
        & (Join-Path $BackendDir ".venv\Scripts\pyinstaller.exe") --noconfirm --clean hevika-backend.spec
        if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        New-Item -ItemType Directory -Force -Path (Split-Path $SidecarBin) | Out-Null
        New-Item -ItemType Directory -Force -Path (Split-Path $RootSidecarBin) | Out-Null
        Copy-Item -Force (Join-Path $BackendDir "dist\hevika-backend.exe") $SidecarBin
        Copy-Item -Force (Join-Path $BackendDir "dist\hevika-backend.exe") $RootSidecarBin
    } finally {
        Pop-Location
    }
}

$TempSignCfg = $null
if ($HasCert) {
    Write-Host "[2/4] Signing PyInstaller Sidecar before Tauri bundling..." -ForegroundColor Cyan
    & (Join-Path $PSScriptRoot "sign_windows_release.ps1") -TargetPaths @($SidecarBin, $RootSidecarBin)
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

    $TempSignCfg = Join-Path $env:TEMP "hevika_tauri_signing_override.json"
    $SignCmd = "powershell -ExecutionPolicy Bypass -File `"$((Join-Path $PSScriptRoot 'tauri_sign_command.ps1'))`" `"%1`""
    $cfgObj = @{
        bundle = @{
            windows = @{
                signCommand = $SignCmd
            }
        }
    } | ConvertTo-Json -Depth 5
    Set-Content -Path $TempSignCfg -Value $cfgObj -Encoding UTF8
} else {
    Write-Warning "[2/4] Signing skipped (-AllowUnsigned): no trusted Authenticode certificate provisioned."
}

Write-Host "[3/4] Running Tauri 2 Release Build & NSIS Packaging..." -ForegroundColor Cyan
Push-Location $FrontendDir
try {
    if ($TempSignCfg) {
        npx tauri build --config $TempSignCfg
    } else {
        npx tauri build
    }
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
} finally {
    Pop-Location
    if ($TempSignCfg -and (Test-Path $TempSignCfg)) {
        Remove-Item -Force $TempSignCfg -ErrorAction SilentlyContinue
    }
}

Write-Host "[4/4] Verifying Windows Binary Integrity & Authenticode Signatures..." -ForegroundColor Cyan
if ($HasCert) {
    & (Join-Path $PSScriptRoot "verify_windows_signatures.ps1") -RequireSigned
} else {
    & (Join-Path $PSScriptRoot "verify_windows_signatures.ps1")
}
exit $LASTEXITCODE
