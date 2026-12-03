# HEVIKA AI — Android Application Update Mechanism Audit

**Audit Date:** `2026-12-03`  
**Audited Codebase:** [`mobile/App.tsx`](file:///a:/New%20folder/mobile/App.tsx), [`mobile/src/services/startup.ts`](file:///a:/New%20folder/mobile/src/services/startup.ts), [`mobile/src/services/api_client.ts`](file:///a:/New%20folder/mobile/src/services/api_client.ts), [`mobile/src/services/update_policy.ts`](file:///a:/New%20folder/mobile/src/services/update_policy.ts), [`mobile/src/components/UpdateGateView.tsx`](file:///a:/New%20folder/mobile/src/components/UpdateGateView.tsx), [`mobile/src/screens/SettingsScreen.tsx`](file:///a:/New%20folder/mobile/src/screens/SettingsScreen.tsx), [`mobile/android/app/src/main/AndroidManifest.xml`](file:///a:/New%20folder/mobile/android/app/src/main/AndroidManifest.xml), [`network_security_config.xml`](file:///a:/New%20folder/mobile/android/app/src/main/res/xml/network_security_config.xml)

---

## 1. Existing End-to-End Android Update Flow

1. **Triggers:** Cold boot (`initializeMobileStartup` in `startup.ts`), foreground resume (`AppState 'active'` in `App.tsx`), 15-minute foreground interval (`App.tsx`), and manual button (`SettingsScreen.tsx`).
2. **API Request:** `mobileApi.checkForUpdates(installedVersionInfo.version, installedVersionInfo.versionCode)` (`api_client.ts`) now pins strictly to `${PRODUCTION_SERVER_URL}/api/v1/updates/check?platform=android&current_version=...&current_version_code=...` with `requireTls = true`, preventing desktop LAN server overrides from diverting update policy checks.
3. **Evaluation:** `evaluateAndroidUpdateGate(...)` (`update_policy.ts`) evaluates `withdrawn`, semantic version + `version_code` comparison (`compareAndroidVersions` + same-version build increment check), `mandatory_update` / `48h` grace / `critical_security_update` using server UTC timestamps, and enforces `PRODUCTION_ANDROID_CERT_SHA256` (`1CBFBB98...`) across all callers (`App.tsx`, `SettingsScreen.tsx`, and default parameters in `update_policy.ts`).
4. **Notification & UI:** `App.tsx` renders `<UpdateGateView />` (`UpdateGateView.tsx`) showing version + build number, and `SettingsScreen.tsx` surfaces direct HTTPS update link action on manual check.
5. **User Download & Install:** Tapping **Update Now** / **Download Verified APK** executes `Linking.openURL(url)`, delegating download to the external system browser and manual installation to Android's `PackageInstaller` (which enforces OS certificate continuity against `1CBFBB98...`).

---

## 2. Detailed Audit Findings & Classifications

| Audit Criterion | Classification | Existing Code Evidence | Findings, Security Gaps & Severity |
| :--- | :--- | :--- | :--- |
| **Current version detection** | **PASS** *(Hardened Option A)* | `getInstalledAndroidVersionInfo()` (`update_policy.ts`), `app.json` (`0.5.0`, `versionCode 1`) | Resolves installed `version` + `versionCode` reliably via runtime manifest/`app.json` + static build fallback without hardcoded-only callsite drift. |
| **Version & `versionCode` comparison** | **PASS** *(Hardened Option A)* | `compareAndroidVersions` + `evaluateAndroidUpdateGate` (`update_policy.ts`) | Compares semantic versions and detects higher remote `version_code` even when semantic version string matches, while preventing downgrades. |
| **Update availability checks & "no update"** | **PASS** | `startup.ts`, `App.tsx`, `evaluateAndroidUpdateGate` | Handles `up_to_date` silently (Settings manual button displays clear alert + build) and recovers gracefully (`offline_grace`) when offline or unreachable. |
| **Update endpoint host targeting** | **PASS** *(Hardened Option A)* | `mobileApi.checkForUpdates` (`api_client.ts`) | Always targets `PRODUCTION_SERVER_URL` (`https://hevika-ai.onrender.com`) with `requireTls = true`, ignoring any custom desktop pairing `serverUrl`. |
| **HTTPS-only & transport security** | **PASS** | `MobileApiClient.validateTransport`, `network_security_config.xml`, `UpdateGateView.tsx`, `resolveAndroidUpdateAction` | Enforces TLS (`cleartextTrafficPermitted="false"`, rejects user MitM CAs, blocks `http://` external APK URLs, falls back to HTTPS portal if non-HTTPS). |
| **Production cert fingerprint verification** | **PASS** *(Hardened Option A)* | `PRODUCTION_ANDROID_CERT_SHA256` (`update_policy.ts`), `App.tsx`, `SettingsScreen.tsx` | Fails closed unless `signed === true`, 64-hex `sha256` & `size_bytes > 0` are valid, debug cert `FAC61745...` is rejected, and `signature_thumbprint` matches pinned `1CBFBB98...`; passed from every caller. |
| **APK download URL & SHA-256 verification** | **PARTIAL** | `UpdateGateView.tsx:L38-52, L128-133` | UI displays `policy.sha256` in blocking modal and opens HTTPS link via `Linking.openURL`. App does **NOT** download the APK or verify downloaded bytes SHA-256 / `PackageManager` cert fingerprint prior to handoff (**Medium** — relies on Android OS browser + `PackageInstaller` OS signature check). |
| **Download interruption & retry handling** | **NOT IMPLEMENTED** *(Browser Delegated)* | `UpdateGateView.tsx` `onRetryCheck` (`L28-36`) | `UpdateGateView` retries metadata check (`/updates/check`), not APK file download resume/retry (handled externally by Chrome/DownloadManager). |
| **User notification UX** | **PASS** *(Hardened Option A)* | `UpdateGateView.tsx`, `SettingsScreen.tsx` | Optional/reminder/mandatory/offline banners work cleanly; `SettingsScreen` now includes a direct HTTPS action button (`Open Update`) when available. |
| **Manual installation workflow & OS installer compatibility** | **PARTIAL / NOT TESTED** | `AndroidManifest.xml`, `Package` `ai.hevika.companion`, `Cert 1CBFBB98...` | Opens HTTPS download link via external browser (`<queries><intent>...https...`). Android OS `PackageInstaller` rejects wrong-cert upgrades (and enforces 1-time uninstall if migrating from old `CN=Android Debug` `v1.0.0`); `REQUEST_INSTALL_PACKAGES` is intentionally unnecessary with browser handoff, **but physical device installation flow is `NOT TESTED` on real hardware**. |
| **Behavior on invalid/mismatched-cert policy** | **PASS** *(in unit tests)* | `update_policy.ts:L120-143` | Rejects `!signed`, `ANDROID_DEBUG_CERT_SHA256`, and mismatched thumbprints, degrading safely to `Open Download Portal` without direct APK shortcut. |

---

## 3. Tests Executed & Observed Results

| Check | Outcome | Observed Evidence |
| :--- | :--- | :--- |
| `npm --prefix mobile test` | **42 / 42 Passed** | `test_android_update_policy.test.ts` (7/7 including debug/unsigned/missing-cert/0-byte rejection, `version_code`, and `PRODUCTION_SERVER_URL` pinning), `test_android_security.test.ts` (18/18), `test_android_startup_resilience.test.ts` (6/6), `test_stage5_integration.test.ts` (4/4), `test_stage7_android_linking.test.ts` (7/7). |
| `npm --prefix mobile run check` (`tsc --noEmit`) | **Passed (`exit 0`)** | Full TypeScript verification clean. |
| `verify_android_signing.ps1` on production APK | **Passed (`exit 0`)** | `81,564,080` bytes, `ai.hevika.companion`, `0.5.0` (`versionCode 1`), file `SHA-256: 6320B6A6...`, cert `1CBFBB98...`, `v2`+`v3` verified, `Debug Signed: False`. |
| Physical Android device update & `PackageInstaller` upgrade | **NOT TESTED** | `0` ADB devices / `0` AVDs attached to host. |

---

## 4. Remaining Physical Device & Rebuild Steps
1. **Completed Locally (Option A):** `PRODUCTION_ANDROID_CERT_SHA256` (`1CBFBB98...`) exported and wired into every caller (`App.tsx`, `SettingsScreen.tsx`, `update_policy.ts`), `versionCode` resolution/comparison/validation (`version_code >= 1`) active, `checkForUpdates()` pinned to `PRODUCTION_SERVER_URL`, and `SettingsScreen.tsx` alerts include direct HTTPS open actions.
2. **Requires Interactive Rebuild:** Because `app-release.apk` (`2026-12-03 10:57:28 UTC`, `6320B6A6...`) was compiled prior to Option A TypeScript edits, interactively run `scripts/build_android_signed.ps1` with `C:\secure-certs\hevika-android-release.p12` so the bundled Hermes JS contains Option A update verification before physical-device testing or public distribution.
3. **Requires Physical Device Testing:** Execute `PT-01` through `PT-23` in [`HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md`](file:///a:/New%20folder/docs/HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md) on real Android hardware (`adb` currently `0` attached devices).
