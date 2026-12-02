# HEVIKA AI — Android Authentication & Security Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Android Companion Auth Architecture & Security  
**Workspace:** `mobile/`, `backend/`, `frontend/`

---

## 1. Companion Authentication Model Enforcement

HEVIKA Windows Desktop (or the authenticated Desktop web portal session) owns account authentication and device governance. The Android Companion authenticates solely as a linked device using a high-entropy single-purpose `hvk_dev_` Bearer token provisioned after Desktop user approval:

1. **Removed Standalone Account Flows**:
   - Deleted [`AuthLoginScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/AuthLoginScreen.tsx).
   - Removed `authRegister`, `authLogin`, and `authLogout` methods from [`api_client.ts`](file:///A:/New%20folder/mobile/src/services/api_client.ts).
   - Removed the email/password Cloud Account login/registration card from [`SettingsScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/SettingsScreen.tsx).
   - Legacy `hevika_cloud_user_token` and `hevika_cloud_user_profile` SecureStore keys are actively deleted during [`StorageService.loadStoredCredentials()`](file:///A:/New%20folder/mobile/src/services/storage.ts), and `initializeMobileStartup()` refuses to grant access from legacy cloud tokens (`Legacy stored cloudAccount alone cannot bypass Desktop linking` verified in [`test_android_startup_resilience.test.ts`](file:///A:/New%20folder/mobile/tests/test_android_startup_resilience.test.ts)).
   - Removed `"Continue Offline"` / `"Open Offline Mode"` unauthenticated bypass buttons in `App.tsx`.

2. **Hardware-Backed Keystore Storage & Manifest Hygiene**:
   - Production runtime uses `ExpoSecureStoreAdapter` (`WHEN_UNLOCKED`, refusing `InMemorySecureStoreAdapter` fallback in `production` mode).
   - Removed unused `android.permission.RECORD_AUDIO` from [`app.json`](file:///A:/New%20folder/mobile/app.json) and [`AndroidManifest.xml`](file:///A:/New%20folder/mobile/android/app/src/main/AndroidManifest.xml). Retained `INTERNET`, `ACCESS_NETWORK_STATE`, `CAMERA`, and `VIBRATE`.
   - `android:allowBackup="false"` and [`network_security_config.xml`](file:///A:/New%20folder/mobile/android/app/src/main/res/xml/network_security_config.xml) (`cleartextTrafficPermitted="false"` with explicit debug-only/loopback exemptions for `localhost`, `127.0.0.1`, and `10.0.2.2`) remain enforced.

---

## 2. Backend Authorization & Cross-Tenant Isolation (`backend/`)

| Control | Implementation |
| :--- | :--- |
| Pairing session owner binding | Added `owner_id` column (Postgres + SQLite migrations in `database.py`) to `pairing_sessions`. |
| Desktop actor enforcement | `resolve_desktop_pairing_actor` in `cross_device.py` accepts `hevika_usr_` desktop sessions or local loopback `'primary_user'` (in local mode only) and returns `403` to `hvk_dev_` companion tokens on `/pairing/start`, `/pairing/pending`, `/pairing/approve`, `/pairing/cancel/{session_id}`, `/pairing/devices`, and `DELETE /pairing/devices/{device_id}`. |
| Cross-account denial | `DevicePairingService.get_pending_requests`, `decide_pairing`, `cancel_pairing_session`, `list_paired_devices`, and `revoke_device` filter and validate strictly against `owner_id`. Cross-owner approval and revocation attempts return `403` / `404`. |
| Paired device companion API scope | `inspect_auth_header` & `resolve_local_or_authenticated_user` in `auth.py` resolve valid `hvk_dev_` Bearer tokens to their paired `owner_id` across companion endpoints (`/ai/chat`, `/ai/conversations`, `/sync/*`, `/pairing/device`), while `require_authenticated_user` continues requiring `hevika_usr_`. |
| Secret & error redaction | `MobileApiClient.sanitizeErrorMessage()` scrubs `Bearer ...`, `hvk_dev_...`, `hevika_usr_...`, `token_...`, `qr_token=...`, `token=...`, and `PIN`/`code` 4–8 digit secrets (`\b(?:PIN\|code)(?:\s+\|[=:]\s*)\d{4,8}\b`). |
| Transport security (`HVK-NET-002`) | Plain `http://` LAN/external URLs are rejected in both `validatePairingServerUrl()` and `MobileApiClient.validateTransport()`, permitting `https://` everywhere and `http://` strictly on `127.0.0.1`, `localhost`, and `10.0.2.2`. |

---

## 3. Verification Evidence

- Backend Stage 7 + Cross-Device + Security pytest: `45 passed` (`test_stage7_desktop_android_linking.py`, `test_phase9_cross_device_and_sync.py`, `test_phase10_module7_cross_device_security.py`, `test_stage6_admin_and_access_codes.py`, `test_stage4_security.py`, `test_stage5_realtime_voice_controls.py`, `test_mandatory_update_enforcement.py`).
- Mobile security & Stage 7 suites (`npm --prefix mobile test`): `39 passed, 0 failed`.
