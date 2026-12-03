# HEVIKA AI — Physical Android Device Test Plan

**Document Date:** `2026-12-03`  
**Target Application:** HEVIKA AI Companion (`ai.hevika.companion`, `v0.5.0`, `versionCode 1`)  
**Signing Identity:** Permanent Production Certificate (`CN=HEVIKA AI, OU=Mobile Companion, O=HEVIKA, L=Hyderabad, ST=TS, C=IN`), SHA-256: `1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9`  
**Execution Status:** **NOT EXECUTED** (`0` physical Android devices / `0` AVDs attached during local verification)

> [!IMPORTANT]
> **Pre-Test Rebuild Requirement:** The currently signed APK on disk ([`mobile/android/app/build/outputs/apk/release/app-release.apk`](file:///a:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk), `81,564,080` bytes, `SHA-256: 6320B6A67CE0AFCA867D254F19B118CD67712C241C6CFE23D090EF98A6B30268`, built `2026-12-03 10:57:28 UTC`) predates the Option A JavaScript/TypeScript update-policy hardening edits (`update_policy.ts`, `api_client.ts`, `startup.ts`, `App.tsx`, `SettingsScreen.tsx`, `UpdateGateView.tsx`). Before running `PT-13` through `PT-23` on physical hardware, rebuild the production APK interactively with `scripts/build_android_signed.ps1` using the existing keystore `C:\secure-certs\hevika-android-release.p12`.
>
> **Scope Note:** Android remote-control parity remains out of scope and deferred. Never test using debug signing (`CN=Android Debug`, `FAC61745...`).

---

## 1. Device Requirements, USB Debugging Setup & Pre-Test Build Check

### A. Current ADB Status (`2026-12-03`)
- Checked via `C:\Users\ADMIN\AppData\Local\Android\Sdk\platform-tools\adb.exe devices -l` -> **`0` devices connected**.
- **Prerequisite Before Testing `PT-13`–`PT-23`:** Run the interactive signed build script yourself in PowerShell and enter your PKCS12 keystore password at the masked prompt so the APK embeds the Option A bundle fixes (`PRODUCTION_ANDROID_CERT_SHA256`, `current_version_code`):
  ```powershell
  Set-Location "A:\New folder"
  & ".\scripts\build_android_signed.ps1"
  ```

### B. How to Connect Your Android Phone & Enable USB Debugging Safely
1. On your Android phone, open **Settings -> About phone** (or **About device -> Software information**).
2. Tap **Build number** 7 times until **Developer mode has been turned on** appears (enter your device lock PIN if prompted).
3. Go back to **Settings -> System -> Developer options** (or **Additional settings -> Developer options**).
4. Enable **USB debugging** only for active testing; leave **Install via USB** / **Verify apps over USB** enabled.
5. Connect the phone to your PC using a reliable data-capable USB cable.
6. When the phone shows **Allow USB debugging?**, inspect the RSA fingerprint and tap **Allow** *(do not select "Always allow" on untrusted PCs; disable USB debugging when finished testing)*.
7. Confirm visibility on Windows:
   ```powershell
   & "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" devices -l
   ```
8. Verify your built APK before manually installing:
   ```powershell
   & "a:\New folder\scripts\verify_android_signing.ps1" -ApkPath "a:\New folder\mobile\android\app\build\outputs\apk\release\app-release.apk" -RequireProductionSigned -ExpectedCertSha256 "1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9"
   ```
9. Manual install command (only after removing any older Dec 2 `CN=Android Debug` build):
   ```powershell
   & "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe" install "a:\New folder\mobile\android\app\build\outputs\apk\release\app-release.apk"
   ```

---

## 1A. Physical Test Execution Checklist (`PT-01` – `PT-23`)

| Test ID | Scenario | Status | Result / Device Model & Notes |
| :--- | :--- | :--- | :--- |
| `PT-01` | Fresh APK installation (`ai.hevika.companion`, `1CBFBB98...`) | `[ ] PENDING` | |
| `PT-02` | First application launch | `[ ] PENDING` | |
| `PT-03` | Runtime camera & app permissions | `[ ] PENDING` | |
| `PT-04` | Desktop QR pairing (`hevika://pair`) | `[ ] PENDING` | |
| `PT-05` | Six-digit PIN pairing & Stage-6 code rejection | `[ ] PENDING` | |
| `PT-06` | Device authentication (`hvk_dev_` over TLS) | `[ ] PENDING` | |
| `PT-07` | Device synchronization (Chat / Tasks / Workflows) | `[ ] PENDING` | |
| `PT-08` | Pairing revocation from Desktop / Admin Portal | `[ ] PENDING` | |
| `PT-09` | Logout / Unlink Device & Keystore wipe | `[ ] PENDING` | |
| `PT-10` | Network interruption (`Airplane Mode` -> `offline_grace`) | `[ ] PENDING` | |
| `PT-11` | Network recovery & queued sync flush | `[ ] PENDING` | |
| `PT-12` | Backend unavailable (`503` / timeout handling) | `[ ] PENDING` | |
| `PT-13` | Update availability checks (`PRODUCTION_SERVER_URL` + `versionCode`) | `[ ] PENDING` | |
| `PT-14` | Invalid manifest rejection | `[ ] PENDING` | |
| `PT-15` | HTTP URL rejection | `[ ] PENDING` | |
| `PT-16` | Invalid SHA-256 rejection | `[ ] PENDING` | |
| `PT-17` | Wrong certificate (`FAC61745...` / third-party) rejection | `[ ] PENDING` | |
| `PT-18` | Production certificate (`1CBFBB98...`) acceptance | `[ ] PENDING` | |
| `PT-19` | Mandatory update blocking behavior (48h / critical) | `[ ] PENDING` | |
| `PT-20` | User-approved APK installation via browser & `PackageInstaller` | `[ ] PENDING` | |
| `PT-21` | Application reopening after update | `[ ] PENDING` | |
| `PT-22` | Authentication persistence across upgrade | `[ ] PENDING` | |
| `PT-23` | Device pairing persistence across upgrade & reboot | `[ ] PENDING` | |

---

## 2. Physical Device Test Cases (`PT-01` – `PT-23`)

### `PT-01` — Fresh APK Installation
- **Test ID:** `PT-01`
- **Objective:** Verify clean sideload installation of the permanently signed production `.apk` onto physical Android hardware without signature or Play Protect corruption blockers.
- **Preconditions:** No existing `ai.hevika.companion` package installed (uninstall prior debug-signed builds first). USB debugging enabled or APK copied to device Downloads folder.
- **Step-by-Step Instructions:**
  1. Transfer verified `app-release.apk` (`1CBFBB98...`) to phone or run `adb install "a:\New folder\mobile\android\app\build\outputs\apk\release\app-release.apk"`.
  2. Accept OS sideload prompt if installing via Files/PackageInstaller.
  3. Run `adb shell dumpsys package ai.hevika.companion | findstr /I "versionCode versionName signatures"`.
- **Expected Result:** Installation completes cleanly; `versionName=0.5.0`, `versionCode=1`, and APK certificate hash matches `1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9`.
- **Actual Result:** Not executed on hardware yet (`0` attached devices).
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** If a previous Dec 2 debug APK (`FAC61745...`) is still installed, OS `PackageInstaller` will correctly fail with `INSTALL_FAILED_UPDATE_INCOMPATIBLE` until the old debug build is uninstalled.

### `PT-02` — First Application Launch
- **Test ID:** `PT-02`
- **Objective:** Verify cold launch renders UI cleanly without native crashes, Expo errors, or auth bypasses.
- **Preconditions:** `PT-01` completed cleanly. Device has internet access.
- **Step-by-Step Instructions:**
  1. Tap the **HEVIKA AI** launcher icon.
  2. Observe splash transition and initial screen.
  3. Inspect `adb logcat` for fatal exceptions (`AndroidRuntime:E` / `ReactNativeJS:E`).
- **Expected Result:** Splash resolves cleanly into the Desktop Linking screen (`LinkDesktopScreen`); zero crashes, zero standalone email/password login fields, zero demo bypasses, and zero uncaught JS exceptions in `logcat`.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Confirms `SecureStore` initializes cleanly on Android Keystore (`FailClosedSecureStoreAdapter` does not trigger).

### `PT-03` — Permissions
- **Test ID:** `PT-03`
- **Objective:** Verify runtime camera permission request/denial handling and declared manifest permissions match privacy boundaries.
- **Preconditions:** App freshly launched (`PT-02`) on `LinkDesktopScreen`.
- **Step-by-Step Instructions:**
  1. Tap **Scan Desktop QR**.
  2. First deny Android `CAMERA` runtime permission and verify UI behavior.
  3. Tap **Scan Desktop QR** again (or grant in OS App Info) and allow camera access.
- **Expected Result:** Denying camera never crashes the app and keeps manual 6-digit PIN entry usable. Granting camera activates `CameraView` QR scanner cleanly.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Verify Android App Permissions pane shows no unused sensitive microphone permissions unnecessarily requested during linking.

### `PT-04` — Desktop QR Pairing
- **Test ID:** `PT-04`
- **Objective:** Verify end-to-end WhatsApp-style QR pairing between logged-in HEVIKA Desktop (`DevicesPage`) and Android Companion.
- **Preconditions:** HEVIKA Desktop running and logged into an active Cloud user account; Desktop **Devices** page showing live ISO QR code (`hevika://pair?...`). Android camera permission granted (`PT-03`).
- **Step-by-Step Instructions:**
  1. Open HEVIKA Desktop -> **Devices** -> **Pair Mobile Companion**.
  2. Point Android `CameraView` at the Desktop QR code.
  3. Confirm pairing completion on both Desktop and Android screens.
- **Expected Result:** Android validates the `hevika://pair` HTTPS/token payload, completes `/api/v1/pairing/complete`, stores `hvk_dev_` token in hardware `SecureStore`, and transitions directly to `HomeScreen`. Desktop lists the Android device as `active`.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Also test scanning a forged `http://` QR or wrong-host QR if testing tamper resistance (`PT-04b`): must reject cleanly.

### `PT-05` — Six-Digit PIN Pairing
- **Test ID:** `PT-05`
- **Objective:** Verify manual 6-digit pairing PIN linking works cleanly and rejects non-pairing codes (such as `HVK-XXXX-XXXX-XXXX` Stage 6 access codes).
- **Preconditions:** Android Companion unlinked (`LinkDesktopScreen`), Desktop generating an active 6-digit pairing PIN.
- **Step-by-Step Instructions:**
  1. Enter an invalid 6-digit PIN (`000000`) -> observe rejection.
  2. Enter a Stage 6 format string (`HVK-1234-5678-9012`) -> observe client-side validator rejection.
  3. Enter the real 6-digit pairing PIN shown on Desktop and submit.
- **Expected Result:** Invalid PINs fail cleanly without storing credentials; Stage 6 access codes are blocked cleanly; valid 6-digit PIN issues `hvk_dev_` token and transitions to `HomeScreen`.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Verify `adb logcat` contains zero plaintext pairing PINs or `hvk_dev_` bearer tokens.

### `PT-06` — Device Authentication
- **Test ID:** `PT-06`
- **Objective:** Verify paired companion calls `GET /api/v1/pairing/device` and authenticates chat/sync requests exclusively over TLS (`https://hevika-ai.onrender.com`).
- **Preconditions:** Android Companion paired (`PT-04` or `PT-05`).
- **Step-by-Step Instructions:**
  1. Open **Settings** on Android and inspect pairing/server details (`Installed Version`, server host, connection status).
  2. Trigger a manual status refresh / chat query on `ChatScreen`.
  3. Check Render logs / Desktop Devices last-seen timestamp.
- **Expected Result:** All authenticated calls send `Authorization: Bearer hvk_dev_...` exclusively over HTTPS (`https://hevika-ai.onrender.com`) and return `200 OK`. Plain HTTP non-loopback URLs entered in Settings must be rejected (`validatePairingServerUrl`).
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** `network_security_config.xml` also disables user-added MitM CA certificates in release builds.

### `PT-07` — Device Synchronization
- **Test ID:** `PT-07`
- **Objective:** Verify real-time and delta synchronization of conversations, tasks, and workflow states between Desktop/Web and paired Android device under same account owner.
- **Preconditions:** Android Companion paired (`PT-06`) to Account A.
- **Step-by-Step Instructions:**
  1. Create a chat message or task on HEVIKA Desktop (Account A).
  2. Refresh/view **Chat**, **Tasks**, and **Workflows** tabs on Android.
  3. Send a message from Android **Chat** tab and verify appearance on Desktop.
- **Expected Result:** Owner-scoped messages/tasks sync bidirectionally via `/api/v1/sync/*` and `/api/v1/ai/*` without duplicates or cross-account data exposure.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Confirm zero placeholder/seed chat messages (`msg_welcome`) appear on fresh link.

### `PT-08` — Pairing Revocation
- **Test ID:** `PT-08`
- **Objective:** Verify server-side device revocation from Desktop or Admin Portal immediately invalidates the mobile `hvk_dev_` session and returns mobile to `LinkDesktopScreen`.
- **Preconditions:** Android Companion paired and active on `HomeScreen`.
- **Step-by-Step Instructions:**
  1. From HEVIKA Desktop **Devices** (or Admin Portal **Devices** tab), click **Revoke** for the paired Android device.
  2. Bring Android Companion back to foreground or trigger a chat/sync call.
- **Expected Result:** Backend returns `401`/`403`; Android calls `clearCredentials({ reason: 'token_revoked' })`, shows clear revocation notice (`This Android device was revoked... Please link again`), and returns to `LinkDesktopScreen`.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Protected offline mutations remain quarantined per account isolation policy rather than lost silently.

### `PT-09` — Logout
- **Test ID:** `PT-09`
- **Objective:** Verify user-initiated **Unlink Device** cleanly wipes local session credentials without crashing.
- **Preconditions:** Re-pair Android device (`PT-04`/`PT-05`).
- **Step-by-Step Instructions:**
  1. Navigate to **Settings** -> tap **Unlink Device** and confirm.
  2. Force-close and reopen the app.
- **Expected Result:** Active `hvk_dev_` credentials are erased from Android Keystore (`SecureStore`), app transitions immediately to `LinkDesktopScreen`, and reopening remains unlinked.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Re-pair cleanly before starting `PT-10`.

### `PT-10` — Network Interruption
- **Test ID:** `PT-10`
- **Objective:** Verify offline resilience when Wi-Fi/mobile data drops while using the app or queuing actions.
- **Preconditions:** Device paired and active (`PT-06`).
- **Step-by-Step Instructions:**
  1. Enable **Airplane Mode** on Android phone.
  2. Navigate across **Home**, **Chat**, **Tasks**, and **Settings**.
  3. Trigger **Check for Updates** while offline.
- **Expected Result:** App never crashes or freezes; cached state remains viewable; `evaluateAndroidUpdateGate` enters non-blocking `offline_grace` mode with a dismissible offline notice instead of blocking the app.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Must preserve local tasks/queue without corrupting `SecureStore`.

### `PT-11` — Network Recovery
- **Test ID:** `PT-11`
- **Objective:** Verify clean reconnection, queued mutation flush, and update check refresh when connectivity returns.
- **Preconditions:** Continuation of `PT-10` in Airplane Mode with at least one offline state/sync action.
- **Step-by-Step Instructions:**
  1. Disable **Airplane Mode** and wait for Wi-Fi/cellular connectivity.
  2. Resume app to foreground or tap retry/refresh.
- **Expected Result:** `initializeMobileStartup` / foreground listeners reconnect over TLS, flush any queued sync mutations idempotently, clear `offline_grace` banner, and confirm `active` status.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Verify no duplicate messages or duplicate workflow calls occur on reconnect.

### `PT-12` — Backend Unavailable Behavior
- **Test ID:** `PT-12`
- **Objective:** Verify behavior when device has internet access, but backend API returns HTTP `503` / timeout (e.g., transient server maintenance or DNS blackhole).
- **Preconditions:** Paired Android device; test against unreachable/503 staging backend or temporary firewall block to `hevika-ai.onrender.com` while local LAN remains up.
- **Step-by-Step Instructions:**
  1. Block reachability to backend host (or point test build at a mock 503 HTTPS endpoint).
  2. Launch app cold and tap **Check for Updates** in Settings.
- **Expected Result:** App launches smoothly with `offline_grace` non-blocking status; sanitized timeout/503 message appears with zero leaked tokens or stack traces.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Do not weaken TLS pinning or certificate checks when testing timeout behavior.

### `PT-13` — Update Availability Checks
- **Test ID:** `PT-13`
- **Objective:** Verify both automatic (boot / foreground resume) and manual (`Settings -> Check for Updates`) checks call pinned `PRODUCTION_SERVER_URL` (`https://hevika-ai.onrender.com/api/v1/updates/check?platform=android&current_version=0.5.0&current_version_code=1`).
- **Preconditions:** Option A rebuilt production APK installed (`v0.5.0`, `versionCode 1`). Device paired (optionally paired to custom local desktop `serverUrl` to verify pinning override!).
- **Step-by-Step Instructions:**
  1. Inspect **Settings -> Installed Version** (confirm `v0.5.0 (build 1)`).
  2. Tap **Check for Updates** while live manifest equals `0.5.0` / `versionCode 1`.
  3. Capture HTTPS request target or server logs.
- **Expected Result:** Requests hit `https://hevika-ai.onrender.com/api/v1/updates/check` with both `current_version=0.5.0` and `current_version_code=1` (even if paired server URL was customized), reporting `HEVIKA Mobile Up to Date`.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Requires Option A rebuilt APK (`app-release.apk` from pre-Option-A still calls `this.getBaseUrl()` without `current_version_code`).

### `PT-14` — Invalid Manifest Rejection
- **Test ID:** `PT-14`
- **Objective:** Verify mobile app safely degrades to `Open Download Portal` (disabling direct APK download) on malformed policy payloads (`version_code <= 0`, missing `verified`, missing size, or malformed JSON).
- **Preconditions:** Staging HTTPS test endpoint (valid TLS cert) returning corrupted/non-verified update payload for `v0.5.1`.
- **Step-by-Step Instructions:**
  1. Serve valid HTTPS JSON with `latest_version: "0.5.1"`, `verified: false`, `version_code: 0`.
  2. Trigger update check on device and inspect `UpdateGateView`.
- **Expected Result:** `hasVerifiedDirectBinary` is `false`; no direct APK `download_url` link opens; button safely falls back to `Open Download Portal` (`https://ai.hevikafunds.in`) without crashing.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Never modify TLS validation for staging test; use valid HTTPS certificate on staging host.

### `PT-15` — HTTP URL Rejection
- **Test ID:** `PT-15`
- **Objective:** Verify app rejects cleartext `http://` `download_url` and `portal_url` values in update policies.
- **Preconditions:** Staging HTTPS endpoint returning `latest_version: "0.5.1"`, valid hash/cert, but `download_url: "http://example.com/hevika.apk"`.
- **Step-by-Step Instructions:**
  1. Trigger update check on Android device.
  2. Observe `UpdateGateView` CTA action and tap behavior.
- **Expected Result:** `resolveAndroidUpdateAction` rejects `http://` URL, sets `hasVerifiedDirectBinary = false`, and falls back to `https://ai.hevikafunds.in`. No cleartext HTTP request is ever attempted.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Enforced in both JS (`update_policy.ts` / `UpdateGateView.tsx`) and Android OS (`network_security_config.xml`).

### `PT-16` — Invalid SHA-256 Rejection
- **Test ID:** `PT-16`
- **Objective:** Verify app rejects `PENDING_FINAL_BUILD`, empty, or non-64-hex `sha256` checksums even if `signed: true` and HTTPS `download_url` is set.
- **Preconditions:** Staging HTTPS update response with `sha256: "INVALID_HASH"` or `"PENDING_FINAL_BUILD"`.
- **Step-by-Step Instructions:**
  1. Trigger update check.
  2. Observe displayed CTA label and metadata inside `UpdateGateView`.
- **Expected Result:** Direct APK button (`Download Verified APK`) is suppressed; UI falls back safely to `Open Download Portal`.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Matches PortalPage `releasePortal.ts` gating rules.

### `PT-17` — Wrong Certificate Rejection
- **Test ID:** `PT-17`
- **Objective:** Verify both client JS gate AND Android OS `PackageInstaller` reject debug-signed (`FAC61745...`) or third-party-signed APKs.
- **Preconditions:** Staging policy returning `ANDROID_DEBUG_CERT_SHA256` (`FAC61745...`) or mismatched 64-hex thumbprint; plus a secondary debug-signed `0.5.1` `.apk` for OS overwrite test.
- **Step-by-Step Instructions:**
  1. Trigger update check when policy advertises `FAC61745...` or mismatched `AA...AA` cert: confirm client blocks direct APK button.
  2. Separately attempt manual install of a `CN=Android Debug` `0.5.1` `.apk` over installed `1CBFBB98...` `0.5.0` via Android `PackageInstaller`.
- **Expected Result:** App blocks direct APK download CTA on cert mismatch; OS `PackageInstaller` hard-blocks replacing `1CBFBB98...` with any differently signed APK (`App not installed as package conflicts with an existing package`).
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Dual defense-in-depth (manifest gate + OS cryptographic signature continuity).

### `PT-18` — Production Certificate Acceptance
- **Test ID:** `PT-18`
- **Objective:** Verify manifest pinned to `1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9` with valid SHA-256, `size_bytes > 0`, `version_code: 2`, and HTTPS URL unlocks `Download Verified APK`.
- **Preconditions:** Signed `v0.5.1` (`versionCode 2`) APK produced with `C:\secure-certs\hevika-android-release.p12` (`1CBFBB98...`) hosted over HTTPS + staging/prod policy matching exact SHA-256 & `size_bytes`.
- **Step-by-Step Instructions:**
  1. Trigger cold launch or `Settings -> Check for Updates`.
  2. Inspect `UpdateGateView` CTA label and SHA-256 checksum preview.
- **Expected Result:** `evaluateAndroidUpdateGate` resolves `distributionChannel: 'direct_apk'`, `hasVerifiedDirectBinary: true`, and displays **Download Verified APK** pointing to the exact HTTPS URL.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Verifies exact match with hardcoded `PRODUCTION_ANDROID_CERT_SHA256`.

### `PT-19` — Mandatory Update Behavior
- **Test ID:** `PT-19`
- **Objective:** Verify 48-hour grace deadline expiry or `critical_security_update: true` locks app usage with non-dismissible blocking modal until updated.
- **Preconditions:** Installed `v0.5.0` (`versionCode 1`), server returning `latest_version: "0.5.1"`, `mandatory_update: true`, `enforcement_level: "mandatory"`.
- **Step-by-Step Instructions:**
  1. Launch app cold.
  2. Attempt hardware/gesture Back navigation and restarting app.
  3. Confirm local device clock manipulation does not unlock gate when server UTC exceeds `mandatory_after`.
- **Expected Result:** `UpdateGateView` covers full screen (`canDismiss: false`), displays **Installed Version v0.5.0 (build 1)**, **Required Version v0.5.1**, UTC deadline, and SHA-256 checksum, preventing access to `HomeScreen`/`ChatScreen` until updated.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Also verify dismissal on `optional` (0–24h) and non-dismissible re-surface at `reminder` (24–48h).

### `PT-20` — User-Approved APK Installation
- **Test ID:** `PT-20`
- **Objective:** Verify full website/browser-to-PackageInstaller upgrade flow for a user tapping **Download Verified APK** (or downloading from `https://ai.hevikafunds.in`).
- **Preconditions:** `PT-18`/`PT-19` active; signed `v0.5.1` (`versionCode 2`, cert `1CBFBB98...`) hosted cleanly over HTTPS.
- **Step-by-Step Instructions:**
  1. Tap **Download Verified APK** inside `UpdateGateView` (or open portal URL in Android Chrome).
  2. Complete browser HTTPS download.
  3. Open downloaded `.apk` and grant browser "Install unknown apps" permission if prompted.
  4. Approve Android OS **Update** confirmation dialog.
- **Expected Result:** Chrome downloads intact `.apk`; Android `PackageInstaller` recognizes existing package `ai.hevika.companion` + matching cert `1CBFBB98...` and completes in-place upgrade without asking to uninstall existing data.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Confirms website-only distribution works smoothly without Play Store (`REQUEST_INSTALL_PACKAGES` not required in app manifest).

### `PT-21` — Application Reopening After Update
- **Test ID:** `PT-21`
- **Objective:** Verify updated binary launches cleanly and `/updates/check` clears the mandatory gate cleanly.
- **Preconditions:** Upgrade in `PT-20` succeeded (`v0.5.1`, `versionCode 2`).
- **Step-by-Step Instructions:**
  1. Tap **Open** on PackageInstaller completion sheet.
  2. Observe cold startup and open **Settings**.
- **Expected Result:** App boots directly into `HomeScreen`; `Settings` displays `v0.5.1 (build 2)`; **Check for Updates** reports `Up to Date`; mandatory gate is gone.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Check `adb logcat` for any native migration or Hermes errors post-upgrade.

### `PT-22` — Authentication Persistence
- **Test ID:** `PT-22`
- **Objective:** Verify Android Keystore / `SecureStore` `hvk_dev_` bearer token survives in-place APK upgrade (`PT-20`) without requiring re-login or re-linking.
- **Preconditions:** Device was paired in `PT-04`/`PT-05` prior to upgrade in `PT-20`.
- **Step-by-Step Instructions:**
  1. After reopening (`PT-21`), send a message in **Chat** and inspect **Workflows** / **Tasks**.
  2. Check Backend Render logs to verify existing `device_id` and token authenticated cleanly.
- **Expected Result:** User stays authenticated seamlessly using the preserved `hvk_dev_` credential from Android Keystore.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Validates permanent keystore continuity guarantees across future updates.

### `PT-23` — Device Pairing Persistence
- **Test ID:** `PT-23`
- **Objective:** Verify pairing metadata (`deviceId`, `deviceName`, `serverUrl`, offline sync cursor) persists cleanly across upgrade (`PT-20`) and cold device reboot.
- **Preconditions:** Completed `PT-21` and `PT-22`.
- **Step-by-Step Instructions:**
  1. Reboot the physical Android phone completely.
  2. Reopen **HEVIKA AI**, open **Settings**, and verify paired device state.
  3. Inspect HEVIKA Desktop **Devices** tab to verify the same `device_id` remains active without duplicate device entries.
- **Expected Result:** Pairing state remains intact across app update and device reboot; Desktop shows the single paired device active with updated last-seen time.
- **Actual Result:** Not executed on hardware yet.
- **Pass/Fail Status:** `PENDING PHYSICAL DEVICE`
- **Notes:** Final end-to-end sign-off gate before tagging and promoting public release.
