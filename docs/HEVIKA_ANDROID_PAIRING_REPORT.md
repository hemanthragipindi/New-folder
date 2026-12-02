# HEVIKA AI — WhatsApp-Style Desktop & Android Pairing Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Desktop QR Ceremony, PIN Fallback & Revocation Lifecycle  
**Files:** [`DevicesPage.tsx`](file:///A:/New%20folder/frontend/src/pages/DevicesPage.tsx), [`api.ts`](file:///A:/New%20folder/frontend/src/services/api.ts), [`LinkDesktopScreen.tsx`](file:///A:/New%20folder/mobile/src/screens/LinkDesktopScreen.tsx), [`device_pairing_service.py`](file:///A:/New%20folder/backend/app/services/device_pairing_service.py), [`cross_device.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/cross_device.py)

---

## 1. End-to-End Pairing Ceremony

1. **Desktop Start (`POST /api/v1/pairing/start`)**:
   - Authenticated Desktop user initiates a 5-minute (`SESSION_TTL_SECONDS`) pairing ceremony bound to their `owner_id`.
   - Backend generates a 6-digit `session_code`, a 256-bit `qr_token`, and constructs `hevika://pair?session=...&code=...&token=...&server=...&fp=...`.
   - [`DevicesPage.tsx`](file:///A:/New%20folder/frontend/src/pages/DevicesPage.tsx) renders a real scannable ISO/IEC 18004 QR code inline via `QRCode.create(payload, { errorCorrectionLevel: 'M' })` SVG modules (replacing the non-scannable dot matrix mockup) alongside the manual 6-digit PIN and a **Cancel Request** button (`POST /api/v1/pairing/cancel/{session_id}`).
   - `ApiService.getPairingHeaders()` in [`api.ts`](file:///A:/New%20folder/frontend/src/services/api.ts) attaches the Cloud Bearer token cleanly when targeting Cloud (`this.baseUrl === this.cloudUrl`), avoiding SQLite/Neon session mismatches against local loopback.

2. **Mobile Initiation (`POST /api/v1/pairing/request`, rate limit 5/60s)**:
   - User either scans the Desktop QR (`qr_token` verified against session) or enters the 6-digit linking code (`qr_token="MANUAL"` fallback) or opens a validated `hevika://pair?...` deep link.
   - `parseAndValidatePairingPayload` and `validateManualLinkingCode` reject malformed payloads, non-HTTPS LAN servers, and Stage-6 subscription codes (`HVK-XXXX-XXXX-XXXX`), surfacing explicit actionable feedback.
   - Session enters `'awaiting_approval'` and displays a live pending status banner while polling `GET /api/v1/pairing/check/{session_id}` every 2 seconds.

3. **Desktop Approval / Rejection / Cancellation (`POST /api/v1/pairing/approve` / `/pairing/cancel/{session_id}`)**:
   - Desktop polls `GET /api/v1/pairing/pending` scoped strictly to its own `owner_id` requests.
   - On approval, backend creates an `active` record in `paired_devices` bound to `owner_id`, hashes the generated `hvk_dev_` token with SHA-256, and stores the raw token ephemerally for single-use retrieval on the next `/pairing/check/{session_id}` poll (where [`DevicePairingService.check_pairing_status`](file:///A:/New%20folder/backend/app/services/device_pairing_service.py) purges `auth_token` immediately after delivery and marks the session `completed`).

4. **Revocation (`DELETE /api/v1/pairing/devices/{device_id}`) & Self-Inspection (`GET /api/v1/pairing/device`)**:
   - Desktop revocation immediately marks the device `revoked` in DB.
   - Android verifies device status at startup (`initializeMobileStartup`), app foreground resume (`App.tsx`), manual sync (`SyncEngine.syncNow()`), and Settings inspection (`SettingsScreen.tsx`) via `GET /api/v1/pairing/device`. Receiving HTTP `401`/`403` wipes credentials and returns the app cleanly to `LinkDesktopScreen`.

---

## 2. Automated Verification Coverage

- `test_stage7_desktop_android_linking.py`: Verified Desktop-owned pairing start, QR challenge submit, cross-owner pending/approve/revoke blocking (`403`/`404`), approval & `hvk_dev_` issuance, `/pairing/device` self-inspection, `/pairing/start` blocking (`403`) for device tokens, `/ai/conversations` access via `hvk_dev_`, session cancellation (`/pairing/cancel`), manual 6-digit PIN linking (`qr_token="MANUAL"`), and instant revocation blocking across `/pairing/device` and `/sync/pull`.
- `frontend/tests`: Vite build (`tsc -b && vite build`) compiled `DevicesPage-BmGzWZJZ.js` (`40.97 kB`) with synchronous ISO QR SVG generation and 19/19 frontend tests passing.
