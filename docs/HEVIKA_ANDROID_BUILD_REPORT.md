# HEVIKA AI — Android Companion Build & Verification Report

**Build Date:** `2026-12-03`  
**Repository Commit (`HEAD`):** `e76fc3e`  
**App Package / Version:** `ai.hevika.companion` (`versionName: "0.5.0"`, `versionCode: 1`)  
**Publication Status:** **Local Build Prepared Only — NOT Production-Signed / NOT Published**

---

## 1. Architecture & Stage 7 Scope Preserved

- **Stack:** React Native (`0.76.7`) + Expo (`~52.0.0`) + TypeScript (`5.9.3`) + `expo-camera` (`~16.0.18`) + `expo-secure-store` (`~14.0.0`, Android Keystore-backed).
- **Device-Linking Only Posture Verified (`mobile/src/`):**
  - Static source grep (`authRegister|registration_code|access_code|register`) confirmed zero standalone email/password registration, zero account creation endpoints, and zero Windows registration access-code requirements in `mobile/src/` (only `access_code_mismatch` in `mobile/src/utils/pairing.ts` rejecting accidental `HVK-...` subscription/registration codes entered into the 6-digit linking field).
  - WhatsApp-style **Link to Desktop** flows (`LinkDesktopScreen.tsx`): camera QR scanner (`hevika://pair?...` / `ai.hevika.companion://pair?...`) and 6-digit manual linking code (`validateManualLinkingCode`), strict HTTPS / loopback-only transport (`HVK-NET-002`), certificate fingerprint verification, `hvk_dev_` token persistence, revocation auto-wipe (`401`/`403` on `/api/v1/pairing/device`), and offline delta sync queue.

---

## 2. Build Output & APK Metadata (`Gradle assembleRelease`)

Built cleanly from the latest `e76fc3e` mobile sources via `mobile/android/gradlew.bat assembleRelease --offline`:
- **Result:** `BUILD SUCCESSFUL in 7m 20s` (`331 actionable tasks: 32 executed, 299 up-to-date`), Metro bundled `573` modules cleanly.
- *(Note: Legacy `mobile/scripts/build_android_apk.ps1` / `mobile/build/outputs/apk/release/hevika-ai-companion-v0.5.0-release.apk` (`60,679,903` bytes, `12/2/2026 2:49 AM`) was intentionally NOT invoked because it builds a minimal shell using an ephemeral hardcoded keystore rather than the full React Native / Expo Gradle build.)*

### Compiled APK Details (`aapt2 dump badging` & SHA-256)

| Property | Observed Value |
| :--- | :--- |
| **Output Path** | [`A:\New folder\mobile\android\app\build\outputs\apk\release\app-release.apk`](file:///a:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk) |
| **File Size** | `81,559,756` bytes (~`77.78 MiB`) |
| **Modified Timestamp** | `2026-12-03 14:49:13` IST |
| **SHA-256 Hash** | `D797007593EC903E6EE75A607C1BA67075BFC2DB739DFF8C2CA758F9EDB8F6A0` |
| **Package ID** | `ai.hevika.companion` |
| **Version** | `versionName='0.5.0'`, `versionCode='1'` |
| **SDK Levels** | `minSdkVersion: '24'`, `targetSdkVersion: '34'`, `compileSdkVersion: '35'` |
| **Native ABIs** | `'arm64-v8a'`, `'armeabi-v7a'`, `'x86'`, `'x86_64'` |
| **Expo Native Modules** | `expo-asset (11.0.5)`, `expo-camera (16.0.18)`, `expo-constants (17.0.8)`, `expo-modules-core (2.2.3)`, `expo-secure-store (14.0.1)` |

### Merged Permissions (`aapt2 dump permissions`)

- `android.permission.ACCESS_NETWORK_STATE`
- `android.permission.CAMERA`
- `android.permission.INTERNET`
- `android.permission.VIBRATE`
- `android.permission.RECORD_AUDIO` *(transitive permission pulled in from `expo-camera`'s AAR manifest even though removed from `app.json` and `mobile/android/app/src/main/AndroidManifest.xml`)*
- `android.permission.USE_BIOMETRIC`
- `android.permission.USE_FINGERPRINT`
- `ai.hevika.companion.DYNAMIC_RECEIVER_NOT_EXPORTED_PERMISSION`

---

## 3. Signing Verification (`apksigner verify --verbose --print-certs`)

```text
Verifies
Verified using v1 scheme (JAR signing): false
Verified using v2 scheme (APK Signature Scheme v2): true
Verified using v3 scheme (APK Signature Scheme v3): false
Number of signers: 1
Signer #1 certificate DN: CN=Android Debug, OU=Android, O=Unknown, L=Unknown, ST=Unknown, C=US
Signer #1 certificate SHA-256 digest: fac61745dc0903786fb9ede62a962b399f7348f0bb6f899b8332667591033b9c
Signer #1 key algorithm: RSA (2048 bits)
```

> [!CAUTION]
> **Production Signing Blocker (`H-027`):** `mobile/android/app/build.gradle` (`release` buildType) still uses `signingConfigs.debug` (`CN=Android Debug`), and no upload/release keystore (`HEVIKA_UPLOAD_STORE_FILE`, `.jks`, or `.keystore`) is present on the host. Per project security rules, no production keystore was generated or replaced. **This APK is NOT signed with a production release key and MUST NOT be published to end users or Google Play until signed with a dedicated upload keystore.**

---

## 4. Test & Toolchain Results

| Check | Result | Coverage |
| :--- | :--- | :--- |
| Mobile Unit & Security Suite (`npm --prefix mobile test`) | **39 / 39 Passed** (`0` failed) | `test_android_security.test.ts` (18/18), `test_android_startup_resilience.test.ts` (6/6), `test_android_update_policy.test.ts` (4/4), `test_stage5_integration.test.ts` (4/4), `test_stage7_android_linking.test.ts` (7/7). |
| Mobile TypeScript Check (`npm --prefix mobile run check`) | **Passed (`exit 0`)** | Zero errors across all Stage 7 screens, services, types, and utils. |
| Android Gradle Release Build (`gradlew.bat assembleRelease --offline`) | **Passed (`exit 0`)** | Compiled latest JS + native Kotlin/Expo modules into `app-release.apk`. |
| ADB / Physical Device / Emulator Check (`scripts/check_android_env.ps1`) | **0 Devices / 0 AVDs** | `adb devices -l` returned empty list and no AVDs exist on host; physical device camera scanning, Android Keystore hardware attestation, and live network sync remain pending physical hardware. |
