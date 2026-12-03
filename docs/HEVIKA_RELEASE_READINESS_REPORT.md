# HEVIKA AI — Master Release Readiness Report

**Report Date:** `2026-12-03`  
**Repository Commit (`HEAD`):** `e76fc3e`  
**Scope:** Local Build Preparation & Verification (No GitHub Release Upload, Git Push, Render Deploy, or Production DB Mutation)

---

## 1. Executive Release Verdict

| Target | Build Status | Automated Tests | Production Signing | Overall Release Readiness |
| :--- | :--- | :--- | :--- | :--- |
| **Windows Desktop (`0.4.0`)** | **Built (`HEVIKA AI_0.4.0_x64-setup.exe`)** | Frontend `21/21`, Rust `9/9`, Process `8/8`, Sidecar & Desktop Job Object runtime verified | **BLOCKED (`NotSigned`, `H-026`)** — No trusted Authenticode cert/PFX configured | **Code & Build Ready / Blocked on Authenticode Signing (`H-026`)** |
| **Android Companion (`0.5.0`)** | **Built (`app-release.apk`)** | Mobile `39/39`, `tsc --noEmit` `exit 0`, Gradle `assembleRelease` `exit 0` (`573` modules) | **BLOCKED (`CN=Android Debug`, `H-027`)** — No upload/release keystore provisioned | **Code & Build Ready / Blocked on Release Keystore (`H-027`) & Physical ADB Hardware Check (`H-028`)** |
| **Cloud Backend & Admin Portal (`0.4.0`)** | **Verified Locally** | Targeted `57/57` passed; Full local pytest `268 passed / 16 pre-existing` | N/A (HTTPS via Render/Cloudflare) | **Pending Controlled Render Manual Deploy (`autoDeploy: false`) + Render Frontend `/* -> /index.html` Rewrite Rule** |

**Overall Verdict:** Both local application binaries have been cleanly rebuilt from the latest repository source (`e76fc3e`) and pass all automated compatibility, security, lifecycle, and startup checks, **but they are NOT ready for public production release publication** until:
1. **Android (`H-027`)** is signed with a dedicated, user-provisioned release/upload keystore (replacing `signingConfigs.debug` / `CN=Android Debug`).
2. **Windows (`H-026`)** is Authenticode-signed (`hevika-backend`, `hevika-desktop.exe`, and `HEVIKA AI_0.4.0_x64-setup.exe`) if SmartScreen trust and native updater eligibility (`updater_eligible: true`) are required.

---

## 2. Exact Local Release Artifact Checksums (Staged — Not Published)

| Platform | Filename | Exact Local Path | Size (Bytes) | Built Timestamp (IST) | SHA-256 Digest | Signature |
| :--- | :--- | :--- | ---: | :--- | :--- | :--- |
| **Windows Installer** | `HEVIKA AI_0.4.0_x64-setup.exe` | `A:\New folder\frontend\src-tauri\target\release\bundle\nsis\HEVIKA AI_0.4.0_x64-setup.exe` | `181,324,026` | `2026-12-03 14:36:08` | `D55B1E9E8510F40E7007EDB63E82BF8C22419906CDB4A7C4492CB9D0579CA9AF` | `NotSigned` (`Authenticode` missing) |
| **Windows App EXE** | `hevika-desktop.exe` | `A:\New folder\frontend\src-tauri\target\release\hevika-desktop.exe` | `13,268,992` | `2026-12-03 14:36:08` | `76DF0D50F8E317AC3FDFF6E4172C9DF1598FF4CA58A558A89F78F32C726BE6D2` | `NotSigned` (`Authenticode` missing) |
| **Windows Sidecar** | `hevika-backend-x86_64-pc-windows-msvc.exe` | `A:\New folder\frontend\src-tauri\binaries\hevika-backend-x86_64-pc-windows-msvc.exe` | `178,618,503` | `2026-12-03 14:18:08` | `CB2D398BE79FAAAA9C1B6EFCBC19F5069C4E0B93D1AA6E450C8BCBD0754FE993` | `NotSigned` (`Authenticode` missing) |
| **Android APK** | `app-release.apk` | `A:\New folder\mobile\android\app\build\outputs\apk\release\app-release.apk` | `81,559,756` | `2026-12-03 14:49:13` | `D797007593EC903E6EE75A607C1BA67075BFC2DB739DFF8C2CA758F9EDB8F6A0` | `apksigner` v2 verified (`CN=Android Debug` `fac61745...`) |

---

## 3. Staged Manifest Update Values (For Reference After Signing & Explicit Approval)

Do **not** apply these to [`frontend/public/releases.json`](file:///a:/New%20folder/frontend/public/releases.json) or [`backend/app/core/release_manifest.json`](file:///a:/New%20folder/backend/app/core/release_manifest.json) until the Android APK is re-signed with a real production upload keystore (and Windows binaries are signed if desired) and the GitHub Release upload is approved:

- **Windows (`version: "0.4.0"`):** `size_bytes: 181324026`, `sha256: "D55B1E9E8510F40E7007EDB63E82BF8C22419906CDB4A7C4492CB9D0579CA9AF"` *(unless re-signed, which changes bytes & hash and sets `signed: true`, `updater_eligible: true`, `signature_thumbprint: "<thumbprint>"`)*.
- **Android (`version: "0.5.0"`):** Must be re-built/signed with a production upload keystore first; current debug-signed SHA-256 (`D797007593EC...`) is strictly for local staging/verification only and **must not** be published in `releases.json`.

---

## 4. Remaining Blockers Before Publication

1. **Android Production Signing (`H-027`):** Provision release/upload keystore outside Git, configure `signingConfigs.release` in [`mobile/android/app/build.gradle`](file:///a:/New%20folder/mobile/android/app/build.gradle), rebuild signed APK/AAB, and verify with `apksigner verify --print-certs` (must NOT be `CN=Android Debug`).
2. **Windows Authenticode Certificate (`H-026`):** Provision trusted OV/EV/Trusted Signing certificate via `HEVIKA_SIGN_CERT_THUMBPRINT` or `HEVIKA_SIGN_PFX_PATH` and run `scripts/build_windows_release.ps1` without `-AllowUnsigned`.
3. **Physical Hardware Checks (`H-028` & Desktop Interactive GUI):**
   - Attach physical Android phone (`adb devices -l`) to verify camera QR scan, Android Keystore persistence across reboot, background/foreground sync, and live revocation on `https://hevika-ai.onrender.com`.
   - Test NSIS setup wizard, interactive system tray, `Alt+Space` hotkey outside sandbox, and live voice recording on a real Windows desktop session.
4. **Live Render Operational Items (External — Untouched):**
   - Add `/* -> /index.html` (`Rewrite`) in Render Dashboard (`hevika-frontend` -> **Redirects/Rewrites**) so `https://ai.hevikafunds.in/admin` serves the SPA directly (`/#/admin` already works).
   - Confirm `hevika-backend` on Render has deployed `e76fc3e` with `ADMIN_EMAIL`, `ADMIN_PASSWORD`, and `ACCESS_CODE_PEPPER` configured.
