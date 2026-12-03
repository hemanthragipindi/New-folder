# ==============================================================================
# HEVIKA AI - Interactive Local Android Production Keystore Provisioning (PKCS12)
# Generates C:\secure-certs\hevika-android-release.p12 using a hidden masked
# prompt (PKCS12 enforces one password for both store and key entry), writes ONLY
# non-secret metadata to mobile/android/keystore.properties, and delivers the
# password strictly via temporary process env vars with guaranteed cleanup.
# ==============================================================================
param (
    [string]$KeystorePath = "C:\secure-certs\hevika-android-release.p12",
    [string]$Alias = "hevika_release",
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$PropsPath = Join-Path $RepoRoot "mobile\android\keystore.properties"
$VerifyScript = Join-Path $RepoRoot "scripts\verify_android_signing.ps1"

if (Test-Path -LiteralPath $KeystorePath) {
    Write-Error "REFUSED: Production keystore already exists at $KeystorePath. Will NEVER overwrite an existing signing identity."
    exit 1
}

$JavaHome = if ($env:JAVA_HOME -and (Test-Path (Join-Path $env:JAVA_HOME "bin\keytool.exe"))) {
    $env:JAVA_HOME
} else {
    "C:\Users\ADMIN\AppData\Local\Programs\Microsoft\jdk-17.0.10.7-hotspot"
}
$Keytool = Join-Path $JavaHome "bin\keytool.exe"
if (-not (Test-Path -LiteralPath $Keytool)) {
    Write-Error "keytool.exe not found at $Keytool. Install JDK 17 or set JAVA_HOME."
    exit 1
}

function ConvertFrom-SecureStringPlain {
    param(
        [Parameter(Mandatory = $true)]
        [Security.SecureString]$Sec
    )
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

function Read-ConfirmedPassword {
    param(
        [Parameter(Mandatory = $true)]
        [string]$Label
    )
    $s1 = $null
    $s2 = $null
    $p1 = $null
    $p2 = $null
    try {
        $s1 = Read-Host -Prompt $Label -AsSecureString
        $s2 = Read-Host -Prompt "Confirm $Label" -AsSecureString
        $p1 = ConvertFrom-SecureStringPlain -Sec $s1
        $p2 = ConvertFrom-SecureStringPlain -Sec $s2
        if ([string]::IsNullOrEmpty($p1) -or $p1.Length -lt 12) {
            throw "$Label must be at least 12 characters."
        }
        if ($p1 -cne $p2) {
            throw "$Label entries did not match."
        }
        $result = $p1
        $p1 = $null
        return $result
    } catch {
        $p1 = $null
        throw
    } finally {
        $p2 = $null
        if ($null -ne $s1) { $s1.Dispose() }
        if ($null -ne $s2) { $s2.Dispose() }
    }
}

function Clear-TransientSigningEnvironment {
    Remove-Item Env:\HVK_TMP_SP -ErrorAction SilentlyContinue
    Remove-Item Env:\HVK_TMP_KP -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_STORE_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_KEY_PASSWORD -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_STORE_FILE -ErrorAction SilentlyContinue
    Remove-Item Env:\HEVIKA_UPLOAD_KEY_ALIAS -ErrorAction SilentlyContinue
}

Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "  HEVIKA AI - Permanent Android PKCS12 Keystore Setup" -ForegroundColor Cyan
Write-Host "  Package ID: ai.hevika.companion | Validity: 10,000 days" -ForegroundColor Cyan
Write-Host "============================================================" -ForegroundColor Cyan
Write-Host "Enter one strong PKCS12 password (>=12 chars; used for both store and key)." -ForegroundColor Yellow

$storePass = $null

try {
    Clear-TransientSigningEnvironment

    $storePass = Read-ConfirmedPassword -Label "PKCS12 Keystore Password"

    $certDir = Split-Path -Parent $KeystorePath
    if (-not (Test-Path -LiteralPath $certDir)) {
        New-Item -ItemType Directory -Force -Path $certDir | Out-Null
    }

    # PKCS12 uses one password for both keystore and key entry (do not supply distinct -keypass).
    $env:HVK_TMP_SP = $storePass

    & $Keytool -genkeypair `
        -keystore $KeystorePath `
        -storetype PKCS12 `
        -alias $Alias `
        -keyalg RSA `
        -keysize 4096 `
        -sigalg SHA256withRSA `
        -validity 10000 `
        -storepass:env HVK_TMP_SP `
        -keypass:env HVK_TMP_SP `
        -dname "CN=HEVIKA AI, OU=Mobile Companion, O=HEVIKA, L=Hyderabad, ST=TS, C=IN"

    if ($LASTEXITCODE -ne 0) {
        throw "keytool -genkeypair exited with code $LASTEXITCODE"
    }

    # Restrict filesystem ACL strictly to current user + Administrators
    $currentUser = [Security.Principal.WindowsIdentity]::GetCurrent().Name
    & icacls $certDir /inheritance:r /grant:r "${currentUser}:(OI)(CI)F" "BUILTIN\Administrators:(OI)(CI)F" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "icacls failed on directory $certDir" }
    & icacls $KeystorePath /inheritance:r /grant:r "${currentUser}:F" "BUILTIN\Administrators:F" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "icacls failed on keystore $KeystorePath" }

    # Persist ONLY non-secret metadata in mobile/android/keystore.properties (never passwords)
    $escapedPath = $KeystorePath.Replace("\", "\\")
    @(
        "# Non-secret Android production keystore metadata (gitignored)."
        "# NEVER store storePassword or keyPassword in this file."
        "# PKCS12 password is supplied transiently via HEVIKA_UPLOAD_STORE_PASSWORD."
        "storeFile=$escapedPath"
        "keyAlias=$Alias"
    ) | Set-Content -Path $PropsPath -Encoding UTF8
    & icacls $PropsPath /inheritance:r /grant:r "${currentUser}:F" "BUILTIN\Administrators:F" | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "icacls failed on $PropsPath" }

    Write-Host "`n--- Public Certificate Fingerprint (Safe to Record) ---" -ForegroundColor Green
    & $Keytool -list -v -keystore $KeystorePath -alias $Alias -storepass:env HVK_TMP_SP |
        Select-String -Pattern "Alias name:|Creation date:|Valid from:|Owner:|Issuer:|SHA256:"
    if ($LASTEXITCODE -ne 0) {
        throw "keytool -list verification exited with code $LASTEXITCODE"
    }

    # Clear keytool env var immediately before Gradle phase
    Remove-Item Env:\HVK_TMP_SP -ErrorAction SilentlyContinue

    if (-not $SkipBuild) {
        Write-Host "`nBuilding signed release APK (--no-daemon -PhevikaRequireReleaseSigning=true)..." -ForegroundColor Cyan
        $env:HEVIKA_UPLOAD_STORE_FILE = $KeystorePath
        $env:HEVIKA_UPLOAD_KEY_ALIAS = $Alias
        $env:HEVIKA_UPLOAD_STORE_PASSWORD = $storePass
        $env:HEVIKA_UPLOAD_KEY_PASSWORD = $storePass

        $androidDir = Join-Path $RepoRoot "mobile\android"
        Push-Location $androidDir
        try {
            & ".\gradlew.bat" assembleRelease --no-daemon -PhevikaRequireReleaseSigning=true --offline
            if ($LASTEXITCODE -ne 0) { throw "Gradle build failed with exit code $LASTEXITCODE." }
        } finally {
            Pop-Location
            Remove-Item Env:\HEVIKA_UPLOAD_STORE_PASSWORD -ErrorAction SilentlyContinue
            Remove-Item Env:\HEVIKA_UPLOAD_KEY_PASSWORD -ErrorAction SilentlyContinue
            Remove-Item Env:\HEVIKA_UPLOAD_STORE_FILE -ErrorAction SilentlyContinue
            Remove-Item Env:\HEVIKA_UPLOAD_KEY_ALIAS -ErrorAction SilentlyContinue
        }

        & $VerifyScript -RequireProductionSigned
        if ($LASTEXITCODE -ne 0) { throw "Production signature verification failed with exit code $LASTEXITCODE." }
    }
} finally {
    Clear-TransientSigningEnvironment
    $storePass = $null
    [GC]::Collect()
    [GC]::WaitForPendingFinalizers()
}
