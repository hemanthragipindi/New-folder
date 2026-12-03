# ==============================================================================
# HEVIKA AI - Signed Android Release Build Using Existing PKCS12 Keystore
# Never generates or overwrites any keystore. Verifies keytool alias + SHA-256
# via masked prompt first, delivers one PKCS12 password transiently to Gradle
# (--no-daemon -PhevikaRequireReleaseSigning=true), verifies via apksigner,
# and clears all transient environment variables in finally.
# ==============================================================================
param (
    [string]$KeystorePath = "",
    [string]$Alias = "",
    [string]$ExpectedCertSha256 = "1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9",
    [string]$PreviousApkPath = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PropsPath = Join-Path $RepoRoot "mobile\android\keystore.properties"
$VerifyScript = Join-Path $RepoRoot "scripts\verify_android_signing.ps1"

if (Test-Path -LiteralPath $PropsPath) {
    foreach ($line in Get-Content -LiteralPath $PropsPath) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
        $parts = $trimmed -split "=", 2
        if ($parts.Count -eq 2) {
            $k = $parts[0].Trim()
            $v = $parts[1].Trim().Replace("\\", "\")
            if ($k -in @("storePassword", "keyPassword")) {
                Write-Error "SECURITY BLOCK: Plaintext password key '$k' found in $PropsPath. Remove it immediately."
                exit 1
            }
            if ($k -eq "storeFile" -and -not $KeystorePath) { $KeystorePath = $v }
            if ($k -eq "keyAlias" -and -not $Alias) { $Alias = $v }
        }
    }
}

if (-not $KeystorePath) { $KeystorePath = "C:\secure-certs\hevika-android-release.p12" }
if (-not $Alias) { $Alias = "hevika_release" }

if (-not (Test-Path -LiteralPath $KeystorePath)) {
    Write-Error "Existing production keystore not found at: $KeystorePath. Aborting without generating a new keystore."
    exit 1
}

$JavaHome = if ($env:JAVA_HOME -and (Test-Path (Join-Path $env:JAVA_HOME "bin\keytool.exe"))) {
    $env:JAVA_HOME
} else {
    "C:\Users\ADMIN\AppData\Local\Programs\Microsoft\jdk-17.0.10.7-hotspot"
}
$Keytool = Join-Path $JavaHome "bin\keytool.exe"
if (-not (Test-Path -LiteralPath $Keytool)) {
    Write-Error "keytool.exe not found at $Keytool."
    exit 1
}

function ConvertFrom-SecureStringPlain {
    param([Parameter(Mandatory = $true)][Security.SecureString]$Sec)
    $bstr = [IntPtr]::Zero
    try {
        $bstr = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($Sec)
        return [Runtime.InteropServices.Marshal]::PtrToStringBSTR($bstr)
    } finally {
        if ($bstr -ne [IntPtr]::Zero) {
            [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($bstr)
        }
    }
}

function Clear-TransientSigningEnvironment {
    Remove-Item Env:\HVK_TMP_SP -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_STORE_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_KEY_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_STORE_FILE -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_KEY_ALIAS -ErrorAction SilentlyContinue
}

$secPass = $null
$storePass = $null

try {
    Clear-TransientSigningEnvironment

    Write-Host "Unlocking existing keystore: $KeystorePath (alias: $Alias)" -ForegroundColor Cyan
    $secPass = Read-Host -Prompt "Enter existing PKCS12 keystore password" -AsSecureString
    $storePass = ConvertFrom-SecureStringPlain -Sec $secPass
    if ([string]::IsNullOrEmpty($storePass)) {
        throw "Empty keystore password supplied."
    }

    # 1. Verify keytool can read the keystore & alias and confirm public SHA-256 fingerprint
    $env:HVK_TMP_SP = $storePass
    $keytoolOut = & $Keytool -list -v -keystore $KeystorePath -alias $Alias -storepass:env HVK_TMP_SP 2>&1 | Out-String
    $ktExit = $LASTEXITCODE
    Remove-Item Env:\HVK_TMP_SP -ErrorAction SilentlyContinue
    if ($ktExit -ne 0) {
        Write-Host $keytoolOut
        throw "keytool failed to verify keystore/alias (exit code $ktExit). Stopping without building."
    }

    if ($ExpectedCertSha256) {
        $normExpected = ($ExpectedCertSha256 -replace ":", "").Trim().ToUpperInvariant()
        if ($keytoolOut -notmatch "SHA256:\s*([0-9A-Fa-f:]+)") {
            throw "Could not extract SHA256 certificate fingerprint from keytool output."
        }
        $actualCertSha = ($Matches[1] -replace ":", "").Trim().ToUpperInvariant()
        if ($actualCertSha -ne $normExpected) {
            throw "Certificate SHA-256 mismatch! Expected $normExpected, got $actualCertSha."
        }
        Write-Host "Keystore verified cleanly (Alias: $Alias | SHA-256: $actualCertSha)" -ForegroundColor Green
    }

    # 2. Deliver same PKCS12 password transiently to Gradle (--no-daemon)
    $env:HEVIKA_UPLOAD_STORE_FILE = $KeystorePath
    $env:HEVIKA_UPLOAD_KEY_ALIAS = $Alias
    $env:HEVIKA_UPLOAD_STORE_PASSWORD = $storePass
    $env:HEVIKA_UPLOAD_KEY_PASSWORD = $storePass

    $androidDir = Join-Path $RepoRoot "mobile\android"
    Push-Location $androidDir
    try {
        & ".\gradlew.bat" assembleRelease --no-daemon -PhevikaRequireReleaseSigning=true --offline
        if ($LASTEXITCODE -ne 0) {
            throw "Gradle release build failed with exit code $LASTEXITCODE."
        }
    } finally {
        Pop-Location
        Clear-TransientSigningEnvironment
    }

    # 3. Verify APK signature & exact production certificate fingerprint using explicit named parameter splatting
    $builtApkPath = Join-Path $androidDir "app\build\outputs\apk\release\app-release.apk"
    $verifyParams = @{
        ApkPath                 = $builtApkPath
        RequireProductionSigned = $true
    }
    if ($ExpectedCertSha256) { $verifyParams["ExpectedCertSha256"] = $ExpectedCertSha256 }
    if ($PreviousApkPath) { $verifyParams["PreviousApkPath"] = $PreviousApkPath }
    & $VerifyScript @verifyParams
    if ($LASTEXITCODE -ne 0) {
        throw "APK signature verification failed with exit code $LASTEXITCODE."
    }
} finally {
    Clear-TransientSigningEnvironment
    $storePass = $null
    if ($null -ne $secPass) { $secPass.Dispose() }
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
