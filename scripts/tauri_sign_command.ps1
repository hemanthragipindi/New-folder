# Tauri 2 custom signCommand wrapper: powershell -ExecutionPolicy Bypass -File scripts/tauri_sign_command.ps1 "%1"
param (
    [Parameter(Mandatory = $true)]
    [string]$BinaryPath
)

$ErrorActionPreference = "Stop"
& (Join-Path $PSScriptRoot "sign_windows_release.ps1") -TargetPaths @($BinaryPath)
exit $LASTEXITCODE
