# ==============================================================================
# HEVIKA AI — Windows Authenticode Code Signing Script
# Signs sidecar, main desktop binary, and NSIS installer with SHA-256 + RFC3161
# ==============================================================================

param (
    [string[]]$TargetPaths = @(),
    [string]$TimestampUrl = $(if ($env:HEVIKA_TIMESTAMP_URL) { $env:HEVIKA_TIMESTAMP_URL } else { "http://timestamp.digicert.com" }),
    [string]$Description = "HEVIKA AI Desktop Assistant",
    [string]$DescriptionUrl = "https://ai.hevikafunds.in",
    [switch]$CheckOnly
)

$ErrorActionPreference = "Stop"

function Resolve-SignTool {
    if ($env:HEVIKA_SIGNTOOL_PATH -and (Test-Path $env:HEVIKA_SIGNTOOL_PATH)) {
        return $env:HEVIKA_SIGNTOOL_PATH
    }
    $kitsRoot = "C:\Program Files (x86)\Windows Kits\10\bin"
    if (Test-Path $kitsRoot) {
        $found = Get-ChildItem $kitsRoot -Recurse -Filter "signtool.exe" -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -match "\\x64\\signtool\.exe$" } |
            Sort-Object FullName -Descending |
            Select-Object -First 1 -ExpandProperty FullName
        if ($found) { return $found }
    }
    $cmd = Get-Command signtool.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source
    return $cmd
}

$SignTool = Resolve-SignTool
if (-not $SignTool) {
    Write-Error "BLOCKED: signtool.exe not found. Install Windows 10/11 SDK."
    exit 1
}

$UseThumbprint = [bool]($env:HEVIKA_SIGN_CERT_THUMBPRINT -and $env:HEVIKA_SIGN_CERT_THUMBPRINT.Trim())
$UsePfx = [bool]($env:HEVIKA_SIGN_PFX_PATH -and $env:HEVIKA_SIGN_PFX_PATH.Trim())

if (-not $UseThumbprint -and -not $UsePfx) {
    Write-Warning "BLOCKED: No trusted Authenticode code-signing certificate is provisioned."
    Write-Host "Provision an OV or EV certificate and set either:" -ForegroundColor Yellow
    Write-Host "  - HEVIKA_SIGN_CERT_THUMBPRINT (Certificate Store / Hardware Token / Azure Trusted Signing)" -ForegroundColor Gray
    Write-Host "  - HEVIKA_SIGN_PFX_PATH + HEVIKA_SIGN_PFX_PASSWORD (Encrypted PFX outside Git)" -ForegroundColor Gray
    exit 2
}

if ($UsePfx -and -not (Test-Path $env:HEVIKA_SIGN_PFX_PATH)) {
    Write-Error "BLOCKED: HEVIKA_SIGN_PFX_PATH does not exist: $($env:HEVIKA_SIGN_PFX_PATH)"
    exit 2
}

if ($CheckOnly) {
    Write-Host "SignTool: $SignTool" -ForegroundColor Green
    if ($UseThumbprint) {
        Write-Host "Certificate mode: Store/Token Thumbprint ($($env:HEVIKA_SIGN_CERT_THUMBPRINT.Substring(0, [Math]::Min(8, $env:HEVIKA_SIGN_CERT_THUMBPRINT.Length)))...)" -ForegroundColor Green
    } else {
        Write-Host "Certificate mode: PFX file ($($env:HEVIKA_SIGN_PFX_PATH))" -ForegroundColor Green
    }
    exit 0
}

$RepoRoot = Split-Path -Parent $PSScriptRoot
if ($TargetPaths.Count -eq 0) {
    $TargetPaths = @(
        (Join-Path $RepoRoot "frontend\src-tauri\binaries\hevika-backend-x86_64-pc-windows-msvc.exe"),
        (Join-Path $RepoRoot "binaries\hevika-backend-x86_64-pc-windows-msvc.exe"),
        (Join-Path $RepoRoot "frontend\src-tauri\target\release\hevika-desktop.exe"),
        (Join-Path $RepoRoot "frontend\src-tauri\target\release\bundle\nsis\HEVIKA AI_0.4.0_x64-setup.exe")
    )
}

foreach ($file in $TargetPaths) {
    if (-not (Test-Path $file)) {
        Write-Error "Target binary not found for signing: $file"
        exit 1
    }

    Write-Host "[SIGN] $file" -ForegroundColor Cyan
    $args = @("sign", "/fd", "SHA256", "/tr", $TimestampUrl, "/td", "SHA256", "/d", $Description, "/du", $DescriptionUrl)
    if ($UseThumbprint) {
        $args += @("/sha1", $env:HEVIKA_SIGN_CERT_THUMBPRINT.Trim())
        if ($env:HEVIKA_SIGN_MACHINE_STORE -eq "1") {
            $args += "/sm"
        }
    } else {
        $args += @("/f", $env:HEVIKA_SIGN_PFX_PATH.Trim())
        if ($env:HEVIKA_SIGN_PFX_PASSWORD) {
            $args += @("/p", $env:HEVIKA_SIGN_PFX_PASSWORD)
        }
    }
    $args += $file

    & $SignTool @args
    if ($LASTEXITCODE -ne 0) {
        Write-Error "SignTool failed for $file (exit code $LASTEXITCODE)."
        exit $LASTEXITCODE
    }

    $auth = Get-AuthenticodeSignature -LiteralPath $file
    if ($auth.Status -ne "Valid") {
        Write-Error "Signature verification failed for $file. Status=$($auth.Status) ($($auth.StatusMessage)). Self-signed or untrusted certs are rejected."
        exit 3
    }
    Write-Host "  -> Verified Authenticode Valid | Signer=$($auth.SignerCertificate.Subject) | Thumbprint=$($auth.SignerCertificate.Thumbprint)" -ForegroundColor Green
}
