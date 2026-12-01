# ==============================================================================
# HEVIKA AI — Windows Authenticode & SHA-256 Verification Script
# ==============================================================================

param (
    [switch]$RequireSigned
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot

$KitsRoot = "C:\Program Files (x86)\Windows Kits\10\bin"
$SignTool = Get-ChildItem $KitsRoot -Recurse -Filter "signtool.exe" -ErrorAction SilentlyContinue |
    Where-Object { $_.FullName -match "\\x64\\signtool\.exe$" } |
    Sort-Object FullName -Descending |
    Select-Object -First 1 -ExpandProperty FullName

$Targets = @(
    @{ Label = "PyInstaller Sidecar (Tauri)"; Path = (Join-Path $RepoRoot "frontend\src-tauri\binaries\hevika-backend-x86_64-pc-windows-msvc.exe") },
    @{ Label = "Desktop Release Binary";     Path = (Join-Path $RepoRoot "frontend\src-tauri\target\release\hevika-desktop.exe") },
    @{ Label = "Windows NSIS Installer";     Path = (Join-Path $RepoRoot "frontend\src-tauri\target\release\bundle\nsis\HEVIKA AI_0.4.0_x64-setup.exe") }
)

$allSigned = $true
foreach ($t in $Targets) {
    if (-not (Test-Path $t.Path)) {
        Write-Warning "MISSING: $($t.Label) at $($t.Path)"
        $allSigned = $false
        continue
    }

    $item = Get-Item $t.Path
    $sha256 = (Get-FileHash -Algorithm SHA256 $t.Path).Hash
    $auth = Get-AuthenticodeSignature -LiteralPath $t.Path
    $sigToolStatus = "N/A"
    if ($SignTool) {
        $prevEap = $ErrorActionPreference
        $ErrorActionPreference = "Continue"
        & $SignTool verify /pa /v $t.Path 2>&1 | Out-Null
        $signToolExit = $LASTEXITCODE
        $ErrorActionPreference = $prevEap
        $sigToolStatus = if ($signToolExit -eq 0) { "PASS (exit 0)" } else { "FAIL (exit $signToolExit)" }
    }

    if ($auth.Status -ne "Valid") {
        $allSigned = $false
    }

    Write-Output "------------------------------------------------------------"
    Write-Output "Artifact    : $($t.Label)"
    Write-Output "Path        : $($t.Path)"
    Write-Output "Bytes       : $($item.Length)"
    Write-Output "Modified    : $($item.LastWriteTime.ToString('o'))"
    Write-Output "SHA-256     : $sha256"
    Write-Output "Authenticode: $($auth.Status)"
    Write-Output "SignTool    : $sigToolStatus"
    Write-Output "Subject     : $(if ($auth.SignerCertificate) { $auth.SignerCertificate.Subject } else { 'None' })"
    Write-Output "Thumbprint  : $(if ($auth.SignerCertificate) { $auth.SignerCertificate.Thumbprint } else { 'None' })"
    Write-Output "Timestamp   : $(if ($auth.TimeStamperCertificate) { $auth.TimeStamperCertificate.Subject } else { 'None' })"
}

if ($RequireSigned -and -not $allSigned) {
    Write-Error "Verification failed: one or more distributable Windows binaries are not validly Authenticode signed."
    exit 1
}
