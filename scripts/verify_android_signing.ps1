# ==============================================================================
# HEVIKA AI — Android Website APK Signature, Identity & Upgrade Compatibility Verifier
# ==============================================================================
param (
    [string]$ApkPath = "",
    [string]$PreviousApkPath = "",
    [string]$ExpectedCertSha256 = "",
    [switch]$RequireProductionSigned
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
if (-not $ApkPath) {
    $ApkPath = Join-Path $RepoRoot "mobile\android\app\build\outputs\apk\release\app-release.apk"
}
if (-not (Test-Path -LiteralPath $ApkPath)) {
    Write-Error "APK not found at: $ApkPath"
    exit 1
}

$SdkDir = if ($env:ANDROID_HOME) { $env:ANDROID_HOME } else { Join-Path $env:LOCALAPPDATA "Android\Sdk" }
$BuildToolsRoot = Join-Path $SdkDir "build-tools"
$LatestBuildTools = Get-ChildItem $BuildToolsRoot -Directory -ErrorAction SilentlyContinue |
    Sort-Object Name -Descending |
    Select-Object -First 1 -ExpandProperty FullName
if (-not $LatestBuildTools) {
    Write-Error "Android SDK build-tools not found under: $BuildToolsRoot"
    exit 1
}

$ApkSigner = Join-Path $LatestBuildTools "apksigner.bat"
$Aapt2 = Join-Path $LatestBuildTools "aapt2.exe"

function Get-ApkSignatureInfo([string]$Path) {
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = "Continue"
    $verifyOut = & $ApkSigner verify --verbose --print-certs $Path 2>&1 | Out-String
    $verifyCode = $LASTEXITCODE
    $badgingOut = & $Aapt2 dump badging $Path 2>&1 | Out-String
    $ErrorActionPreference = $prevEap

    $dn = ""
    $certSha256 = ""
    if ($verifyOut -match "Signer #1 certificate DN:\s*(.+)") { $dn = $Matches[1].Trim() }
    if ($verifyOut -match "Signer #1 certificate SHA-256 digest:\s*([0-9a-fA-F:]+)") {
        $certSha256 = ($Matches[1] -replace ":", "").ToUpperInvariant()
    }

    $pkg = ""
    $verCode = ""
    $verName = ""
    if ($badgingOut -match "package:\s+name='([^']+)'\s+versionCode='([^']+)'\s+versionName='([^']+)'") {
        $pkg = $Matches[1]
        $verCode = $Matches[2]
        $verName = $Matches[3]
    }

    return [PSCustomObject]@{
        Path = $Path
        Bytes = (Get-Item -LiteralPath $Path).Length
        FileSha256 = (Get-FileHash -Algorithm SHA256 -LiteralPath $Path).Hash.ToUpperInvariant()
        PackageId = $pkg
        VersionCode = $verCode
        VersionName = $verName
        VerifyExitCode = $verifyCode
        SignerDn = $dn
        CertSha256 = $certSha256
        IsDebugCert = ($dn -match "CN=Android Debug" -or $certSha256 -eq "FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C")
        RawOutput = $verifyOut.Trim()
    }
}

$info = Get-ApkSignatureInfo $ApkPath
Write-Output "------------------------------------------------------------"
Write-Output "Artifact      : HEVIKA Android APK"
Write-Output "Path          : $($info.Path)"
Write-Output "Package ID    : $($info.PackageId)"
Write-Output "Version       : $($info.VersionName) (versionCode $($info.VersionCode))"
Write-Output "Bytes         : $($info.Bytes)"
Write-Output "File SHA-256  : $($info.FileSha256)"
Write-Output "apksigner     : $(if ($info.VerifyExitCode -eq 0) { 'PASS' } else { 'FAIL' })"
Write-Output "Signer DN     : $($info.SignerDn)"
Write-Output "Cert SHA-256  : $($info.CertSha256)"
Write-Output "Debug Signed  : $($info.IsDebugCert)"

if ($info.VerifyExitCode -ne 0) {
    Write-Error "apksigner verification failed for $($info.Path)."
    exit 1
}
if ($info.PackageId -ne "ai.hevika.companion") {
    Write-Error "Package identity mismatch: expected 'ai.hevika.companion', found '$($info.PackageId)'."
    exit 1
}

if ($ExpectedCertSha256) {
    $normExpected = ($ExpectedCertSha256 -replace ":", "").Trim().ToUpperInvariant()
    if ($info.CertSha256 -ne $normExpected) {
        Write-Error "Certificate fingerprint mismatch: expected $normExpected, got $($info.CertSha256)."
        exit 3
    }
    Write-Output "Pinned Cert   : MATCH ($normExpected)"
}

if ($PreviousApkPath) {
    if (-not (Test-Path -LiteralPath $PreviousApkPath)) {
        Write-Error "Previous APK not found: $PreviousApkPath"
        exit 1
    }
    $prev = Get-ApkSignatureInfo $PreviousApkPath
    $sameIdentity = ($prev.PackageId -eq $info.PackageId) -and ($prev.CertSha256 -eq $info.CertSha256)
    Write-Output "Upgrade Check : Package match=$($prev.PackageId -eq $info.PackageId), Same Cert=$($prev.CertSha256 -eq $info.CertSha256)"
    if (-not $sameIdentity) {
        Write-Error "Incompatible APK upgrade: signing certificate or package ID differs from previous APK ($($prev.CertSha256) vs $($info.CertSha256))."
        exit 4
    }
}

if ($RequireProductionSigned -and $info.IsDebugCert) {
    Write-Error "BLOCKED: APK is signed with CN=Android Debug ($($info.CertSha256)). Production distribution requires a dedicated release keystore."
    exit 2
}
