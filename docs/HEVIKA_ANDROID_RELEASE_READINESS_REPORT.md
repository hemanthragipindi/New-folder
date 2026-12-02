# HEVIKA AI — Android Release Readiness & Signing Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — APK Build, Signing Posture & Store Readiness (`H-027`)  
**Artifact Inspected:** [`app-release.apk`](file:///A:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk)

---

## 1. Stage 7 Compiled Release APK Inspection

Built cleanly on `2026-12-03` via `mobile/android/gradlew.bat assembleRelease`:

| Property | Observed Value |
| :--- | :--- |
| Output Path | `mobile/android/app/build/outputs/apk/release/app-release.apk` |
| File Size | `81,559,472` bytes (~`77.78 MB`) |
| SHA-256 Digest | `8D649EE68BB6B6B74B6EAEF03E8C7098901AFBC527E70F12BE61D79D4FCA27E9` |
| Package ID | `ai.hevika.companion` |
| Version | `versionCode='1'`, `versionName='0.5.0'` (preserved unchanged per Stage 7 rule) |
| SDK Levels | `minSdkVersion='24'`, `targetSdkVersion='34'`, `compileSdkVersion='35'` |
| Bundled Expo Modules | `expo-asset (11.0.5)`, `expo-camera (16.0.18)`, `expo-constants (17.0.8)`, `expo-modules-core (2.2.3)`, `expo-secure-store (14.0.1)` |
| JS Bundle | `573 modules` bundled cleanly via Metro (`createBundleReleaseJsAndAssets`) |

---

## 2. Merged Permissions & Manifest Hardening

Verified via `aapt2 dump permissions`:
- **Present**: `ACCESS_NETWORK_STATE`, `CAMERA`, `INTERNET`, `VIBRATE`, `USE_BIOMETRIC`, `USE_FINGERPRINT`, `ai.hevika.companion.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`, plus transitive `RECORD_AUDIO` pulled in by `expo-camera`'s AAR manifest.
- **Removed from merged APK**: `READ_EXTERNAL_STORAGE`, `WRITE_EXTERNAL_STORAGE`, `SYSTEM_ALERT_WINDOW` (which existed in the prior 60.6 MB APK).
- Source `app.json` and `mobile/android/app/src/main/AndroidManifest.xml` explicitly dropped `RECORD_AUDIO`; because `expo-camera`'s library AAR declares `RECORD_AUDIO` for video capture (unused by HEVIKA's QR-only `CameraView`), `tools:node="remove"` or Play Console policy declaration can be reviewed in Stage 10/12 if Google Play flags microphone permission.

---

## 3. Signing Posture (`H-027` Status)

Verified via `apksigner verify --print-certs`:
- `Signer #1 certificate DN`: `CN=Android Debug, OU=Android, O=Unknown, L=Unknown, ST=Unknown, C=US`
- `Signer #1 certificate SHA-256 digest`: `fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c`
- **Status (`H-027`)**: `build.gradle` line 112 `release` buildType still references `signingConfigs.debug`. In strict compliance with Stage 7 rules (*"Do not generate or replace production signing keys"*), no production upload keystore was created.

### Required Pre-Play-Store / Stage 10 Signing Steps (User/Release Owner Owned)
1. Generate a secure upload keystore outside Git (`keytool -genkeypair -v -keystore hevika-upload.jks ...`).
2. Supply `HEVIKA_UPLOAD_STORE_FILE`, `HEVIKA_UPLOAD_STORE_PASSWORD`, `HEVIKA_UPLOAD_KEY_ALIAS`, `HEVIKA_UPLOAD_KEY_PASSWORD` via CI secrets / gitignored `gradle.properties`.
3. Configure `signingConfigs.release` in [`build.gradle`](file:///A:/New%20folder/mobile/android/app/build/gradle) + build AAB (`.\gradlew bundleRelease`).
4. Update `backend/app/core/release_manifest.json` `sha256` and `signature_thumbprint` alongside Stage 8/12 Render deployment so `/api/v1/pairing/device`, `/api/v1/pairing/cancel/{session_id}`, and the updated APK hash match live Cloud.
