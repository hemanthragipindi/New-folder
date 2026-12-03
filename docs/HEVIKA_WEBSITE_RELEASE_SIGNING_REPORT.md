# HEVIKA AI — Website Release & Hybrid Update Signing Compatibility Report

**Target Distribution Portal:** [`https://ai.hevikafunds.in/`](https://ai.hevikafunds.in/)  
**Date:** `2026-12-03`  
**Repository Commit (`HEAD`):** `e76fc3e`

---

## 1. Website Release Assets vs. Staged Local Builds

| Platform | Live `v1.0.0` Asset (Untouched on Website & GitHub) | Local Rebuilt `e76fc3e` Build (Staged Only) | Production Release Status |
| :--- | :--- | :--- | :--- |
| **Windows Installer (`0.4.0`)** | `HEVIKA.AI_0.4.0_x64-setup.exe` (`181,941,157` bytes, `SHA-256: 251C4D2B...`, `NotSigned`) | [`HEVIKA AI_0.4.0_x64-setup.exe`](file:///a:/New%20folder/frontend/src-tauri/target/release/bundle/nsis/HEVIKA%20AI_0.4.0_x64-setup.exe) (`181,324,026` bytes, `SHA-256: D55B1E9E...`, `NotSigned`) | **Blocked (`H-026`)** — Not Authenticode signed |
| **Android APK (`0.5.0`)** | `hevika-ai-companion-v0.5.0-release.apk` (`60,679,903` bytes, `SHA-256: 3ADAC09B...`, `CN=Android Debug`) | [`app-release.apk`](file:///a:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk) (`81,559,756` bytes, `SHA-256: D7970075...`, `CN=Android Debug`) | **Blocked (`H-027`)** — Debug keystore only |

- [`frontend/public/releases.json`](file:///a:/New%20folder/frontend/public/releases.json) and [`backend/app/core/release_manifest.json`](file:///a:/New%20folder/backend/app/core/release_manifest.json) remain untouched so they stay 100% consistent with the live `v1.0.0` GitHub Release assets (`distribution_channel: "direct"`, `play_store_url: null`).

---

## 2. Phase 5 Hybrid Update Signing Protections Verified

| Platform | Control Implemented & Verified | Enforcement Result |
| :--- | :--- | :--- |
| **Windows (`updater.rs`)** | `enforce_artifact_integrity` checks exact 64-hex SHA-256 **plus** `effective_require_signature` (`true` in release builds, requiring `Get-AuthenticodeSignature Status == Valid`) **plus** `validate_signer_thumbprint` **plus** `is_newer_version` & HTTPS allowlist. | Unsigned or untrusted-chain installers are rejected automatically even if SHA-256 matches (`cargo test --lib`: `9/9` passed). |
| **Android (`update_policy.ts`)** | `resolveAndroidUpdateAction` requires `verified && signed`, blocks `ANDROID_DEBUG_CERT_SHA256` (`FAC61745...`), and validates pinned `signature_thumbprint` (`normalizeSigningThumbprint`). | Unsigned, debug-signed, or mismatched-cert APKs cannot trigger direct APK update (`npm --prefix mobile test`: `40/40` passed). |
| **Backend (`update_policy_service.py`)** | `is_release_updater_eligible` enforces `signed == True` for Windows and forbids `ANDROID_DEBUG_CERT_SHA256` for Android; `evaluate_update` downgrades `mandatory` -> `reminder` if non-production-signed. | Verified by `test_mandatory_update_enforcement.py` (`6/6` passed). |
| **Upgrade Identity Gate (`verify_android_signing.ps1`)** | Compares `-PreviousApkPath` vs `-ApkPath` package ID (`ai.hevika.companion`) and public signing certificate SHA-256 (`-RequireProductionSigned` fails on `CN=Android Debug`). | Tested against prior `v0.5.0` APK (`ANDROID_SAMEKEY_CHECK_EXIT=0` for matching cert; `APK_PROD_GATE_EXIT=1` blocking debug key). |

---

## 3. Approval Gates Required Before Publication

1. **Android Keystore Generation Approval:** Approve creating `hevika-android-release.p12` outside Git, configuring `keystore.properties` / CI secrets, and building the first permanently signed APK (`-PhevikaRequireReleaseSigning=true`).
2. **Windows Authenticode Certificate Provisioning:** Provide a trusted OV/EV/Azure Trusted Signing certificate via `HEVIKA_SIGN_CERT_THUMBPRINT` or `HEVIKA_SIGN_PFX_PATH` and run `scripts/build_windows_release.ps1` without `-AllowUnsigned`.
3. **Production Deployment & Website Link Update Approval:** Approve Render backend deploy, frontend `/* -> /index.html` rewrite, GitHub Release upload, and `releases.json` / `release_manifest.json` sync after both signed binaries pass verification.
