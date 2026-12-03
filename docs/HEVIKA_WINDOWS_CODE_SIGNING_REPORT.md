# HEVIKA AI — Website-Only Windows Authenticode Code Signing Report

**Audit & Verification Date:** `2026-12-03`  
**Repository Commit (`HEAD`):** `e76fc3e`  
**Distribution Channel:** `https://ai.hevikafunds.in/` (Website Direct Distribution — NSIS `.exe`)  
**Issue ID:** `H-026`  
**Signing Status:** **`BLOCKED` — No Trusted CA Code-Signing Certificate Provisioned**

---

## 1. Phase 1 Credential & Toolchain Audit

| Component | Audit Result | Observed Detail |
| :--- | :--- | :--- |
| **`Cert:\CurrentUser\My`** | Empty (`0` certs) | No Authenticode (`1.3.6.1.5.5.7.3.3`) code-signing certificate with private key found. |
| **`Cert:\LocalMachine\My`** | Empty (`0` certs) | No machine-store code-signing certificate found. |
| **Environment Provisioning** | Unset | `HEVIKA_SIGN_CERT_THUMBPRINT` and `HEVIKA_SIGN_PFX_PATH` are unset/empty. |
| **Windows SDK `signtool.exe`** | Installed | `C:\Program Files (x86)\Windows Kits\10\bin\10.0.26100.0\x64\signtool.exe`. |
| **Signing Automation** | Prepared (`SIGN_CHECK_EXIT=2`) | [`scripts/sign_windows_release.ps1`](file:///a:/New%20folder/scripts/sign_windows_release.ps1), [`scripts/tauri_sign_command.ps1`](file:///a:/New%20folder/scripts/tauri_sign_command.ps1), [`scripts/build_windows_release.ps1`](file:///a:/New%20folder/scripts/build_windows_release.ps1), [`scripts/verify_windows_signatures.ps1`](file:///a:/New%20folder/scripts/verify_windows_signatures.ps1) are configured for SHA-256 (`/fd SHA256`) + RFC 3161 DigiCert timestamping (`/tr http://timestamp.digicert.com /td SHA256`) and reject self-signed certs (`Auth.Status != Valid`). |
| **Tauri Native Updater (`updater.rs`)** | Enforced | Release builds enforce `effective_require_signature == true`, SHA-256 verification, HTTPS domain allowlist, downgrade protection, `Get-AuthenticodeSignature Status == Valid`, and `signature_thumbprint` pinning. |

---

## 2. Phase 7 Verification Output (`scripts/verify_windows_signatures.ps1 -RequireSigned`)

Executed against the rebuilt `2026-12-03` local binaries (`WIN_VERIFY_SIGNED_EXIT=1`, `SIGN_CHECK_EXIT=2`):

| Artifact | Path | Bytes | SHA-256 | Authenticode / SignTool |
| :--- | :--- | ---: | :--- | :--- |
| **PyInstaller Sidecar** | `A:\New folder\frontend\src-tauri\binaries\hevika-backend-x86_64-pc-windows-msvc.exe` | `178,618,503` | `CB2D398BE79FAAAA9C1B6EFCBC19F5069C4E0B93D1AA6E450C8BCBD0754FE993` | `NotSigned` / `SignTool FAIL (exit 1)` |
| **Desktop App EXE** | `A:\New folder\frontend\src-tauri\target\release\hevika-desktop.exe` | `13,268,992` | `76DF0D50F8E317AC3FDFF6E4172C9DF1598FF4CA58A558A89F78F32C726BE6D2` | `NotSigned` / `SignTool FAIL (exit 1)` |
| **Windows NSIS Installer** | `A:\New folder\frontend\src-tauri\target\release\bundle\nsis\HEVIKA AI_0.4.0_x64-setup.exe` | `181,324,026` | `D55B1E9E8510F40E7007EDB63E82BF8C22419906CDB4A7C4492CB9D0579CA9AF` | `NotSigned` / `SignTool FAIL (exit 1)` |

Per Phase 2 security rules, **no self-signed certificate was generated** and **no automatic certificate purchase was performed**.

---

## 3. Provisioning Requirements Before Website Publication

1. Provision a publicly trusted **OV**, **EV**, or **Microsoft Azure Trusted Signing** Authenticode code-signing certificate with Extended Key Usage **Code Signing (`1.3.6.1.5.5.7.3.3`)**.
2. Supply credentials via hardware token / certificate store (`HEVIKA_SIGN_CERT_THUMBPRINT`) or encrypted PFX outside Git (`HEVIKA_SIGN_PFX_PATH` + `HEVIKA_SIGN_PFX_PASSWORD`).
3. Rebuild and sign all 3 Windows deliverables in dependency order via `scripts/build_windows_release.ps1` (without `-AllowUnsigned`), then confirm `scripts/verify_windows_signatures.ps1 -RequireSigned` returns `Valid` + RFC 3161 timestamp before recording the signer thumbprint in `releases.json` / `release_manifest.json`.
