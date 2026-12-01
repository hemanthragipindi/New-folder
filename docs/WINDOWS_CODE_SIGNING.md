# Windows Authenticode Code Signing Guide (HEVIKA AI Desktop)

## Why Code Signing Is Required

Windows Defender SmartScreen flags unsigned NSIS installers (`NotSigned`) as **"Unknown publisher"**. Signing every distributable Windows executable with a publicly trusted **OV (Organization Validation)** or **EV (Extended Validation)** code-signing certificate establishes cryptographic publisher identity and integrity verification for Windows and HEVIKA's native updater (`updater.rs`).

## Supported Binaries

All three Windows binaries must be signed in dependency order:
1. `frontend/src-tauri/binaries/hevika-backend-x86_64-pc-windows-msvc.exe` (and `binaries/hevika-backend-x86_64-pc-windows-msvc.exe`) — PyInstaller sidecar **before** Tauri bundling
2. `frontend/src-tauri/target/release/hevika-desktop.exe` — Main Tauri 2 desktop binary
3. `frontend/src-tauri/target/release/bundle/nsis/HEVIKA AI_0.4.0_x64-setup.exe` — Final NSIS installer

Every signature uses:
- File digest algorithm: **SHA-256** (`/fd SHA256`)
- Timestamp protocol: **RFC 3161** (`/tr http://timestamp.digicert.com /td SHA256`, configurable via `HEVIKA_TIMESTAMP_URL`)

## Certificate Provisioning Options

> **Never commit `.pfx`, `.p12`, `.key`, `.pem`, `.snk`, `.spc`, or passwords to Git.** All certificate files and extensions are excluded in `.gitignore`.

### Option A — Certificate Store / Hardware Token / Azure Trusted Signing / KeyLocker (Recommended)
1. Provision an OV/EV code-signing certificate from a publicly trusted CA (DigiCert, Sectigo, GlobalSign, SSL.com, or Microsoft Azure Trusted Signing).
2. Install the certificate or attach the USB hardware token / HSM client.
3. Export only the environment variable for the signing session:
   ```powershell
   $env:HEVIKA_SIGN_CERT_THUMBPRINT = "<40-HEX-THUMBPRINT>"
   # Optional if stored in LocalMachine\My:
   $env:HEVIKA_SIGN_MACHINE_STORE = "1"
   ```

### Option B — Encrypted PFX File (Outside Git)
```powershell
$env:HEVIKA_SIGN_PFX_PATH = "C:\secure-certs\hevika-codesign.pfx"
$env:HEVIKA_SIGN_PFX_PASSWORD = Read-Host -Prompt "PFX Password" -AsSecureString | ...
```

## Build, Sign, and Verify Commands

Run the integrated release build + signing pipeline:
```powershell
powershell -ExecutionPolicy Bypass -File scripts/build_windows_release.ps1
```

Or sign and verify already-built executables directly:
```powershell
powershell -ExecutionPolicy Bypass -File scripts/sign_windows_release.ps1
powershell -ExecutionPolicy Bypass -File scripts/verify_windows_signatures.ps1 -RequireSigned
```

## Native Updater Security (`updater.rs`)

HEVIKA's native Tauri updater enforces:
- HTTPS-only installer downloads
- Version downgrade rejection
- SHA-256 verification before and immediately before execution
- Mandatory Authenticode `Status == Valid` validation in release builds (`effective_require_signature`)
- Optional certificate thumbprint pinning (`signature_thumbprint`)

Unsigned binaries are automatically rejected by release updater builds.

## Microsoft SmartScreen Reputation Limitation

Establishing a valid OV or EV Authenticode signature fixes **"Unknown publisher"** and verifies cryptographic integrity immediately, **but does not guarantee that Microsoft SmartScreen warnings disappear instantaneously on day one**:
- Standard **OV** certificates build SmartScreen trust gradually based on download volume and clean telemetry.
- **EV** certificates and Microsoft **Azure Trusted Signing** historically accelerate reputation establishment, but Microsoft does not publicly guarantee zero SmartScreen prompts for brand-new binaries.
