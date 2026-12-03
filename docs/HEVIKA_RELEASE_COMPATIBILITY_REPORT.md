# HEVIKA AI — Release Compatibility & Integration Report

**Verification Date:** `2026-12-03`  
**Repository Commit (`HEAD`):** `e76fc3e`  
**Covered Clients & Backend:** Windows Desktop (`0.4.0`), Web Portal (`0.1.0`), Android Companion (`0.5.0`), FastAPI Backend (`0.4.0`)

---

## 1. API Contract Alignment Matrix

| Domain | Endpoints Verified | Windows Desktop / Web Status | Android Companion Status | Backend Enforcement Verified |
| :--- | :--- | :--- | :--- | :--- |
| **Account Registration (`H-035`)** | `POST /api/v1/auth/register` | [`CloudAccountPanel.tsx`](file:///a:/New%20folder/frontend/src/components/CloudAccountPanel.tsx) (`mode === 'register'`) requires admin registration code (`access_code`) via [`apiService.authRegister`](file:///a:/New%20folder/frontend/src/services/api.ts). | **Excluded by design:** No email/password registration and no registration access-code usage (`mobile/src/` grep clean). | Rejects missing (`400`), invalid (`403`), non-`registration` purpose (`403`), revoked (`403`), expired (`400`), already-redeemed (`409`), and concurrent single-use races atomically. |
| **Ordinary Login** | `POST /api/v1/auth/login`, `/auth/me`, `/auth/logout`, `/auth/devices` | Signs in using email + password only; omits `access_code`; unaffected by generating/revoking registration codes. | Not used on Android (uses Desktop-linked `hvk_dev_` tokens). | Authenticated via `hevika_usr_` Bearer session; tenant-isolated devices. |
| **Admin Portal & Access Codes** | `/api/v1/admin/auth/*`, `/api/v1/admin/access-codes`, `/api/v1/admin/users`, `/api/v1/admin/devices` | [`AdminPortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/AdminPortalPage.tsx) & [`adminApi.ts`](file:///a:/New%20folder/frontend/src/services/adminApi.ts) support `registration` vs. `subscription` purpose separation, expiry, max uses, revoke, regenerate, and CSV export. | **Isolated:** Admin endpoints block non-admin & `hvk_dev_` device tokens (`401`/`403`). | Env-synced admin credentials (`ADMIN_EMAIL`/`ADMIN_PASSWORD`), `hvk_adm_` session isolation, 4-role RBAC, HMAC-SHA256 hashed codes (`ACCESS_CODE_PEPPER`), secret-scrubbed logs. |
| **Subscription Entitlements** | `POST /api/v1/access-codes/redeem`, `GET /api/v1/entitlements/me` | Authenticated Windows/Web users redeem `subscription`-purpose codes in `CloudAccountPanel.tsx`. | **Isolated:** Manual PIN validator explicitly rejects `HVK-...` codes on Android linking UI. | Rejects `registration`-purpose codes (`400`); transactional `max_uses` + expiry + tenant-scoped `user_entitlements`. |
| **Desktop -> Android Pairing** | `/api/v1/pairing/start`, `/pending`, `/approve`, `/cancel/{session_id}`, `/request`, `/check/{session_id}`, `/device`, `/devices/{device_id}` | [`DevicesPage.tsx`](file:///a:/New%20folder/frontend/src/pages/DevicesPage.tsx) generates ISO 18004 SVG QR (`hevika://pair?...`), 6-digit PIN, approval, cancel, and instant device revocation. | [`LinkDesktopScreen.tsx`](file:///a:/New%20folder/mobile/src/screens/LinkDesktopScreen.tsx) & [`api_client.ts`](file:///a:/New%20folder/mobile/src/services/api_client.ts) support QR camera scan, 6-digit PIN linking, polling, `/pairing/device` check, and automatic wipe on `401`/`403` revocation. | `owner_id`-scoped pairing sessions, cross-owner `403`/`404` isolation, single-use `qr_token` purge, IP rate limits (`5/60s`), zero plaintext PIN/token logging. |
| **Cross-Device Sync & Offline Recovery** | `GET /api/v1/sync/pull`, `POST /api/v1/sync/push`, `GET /api/v1/sync/status`, `/workflows/*` | Displays Desktop node status & paired devices; enforces `hevika_usr_` or loopback actor checks. | [`SyncEngine`](file:///a:/New%20folder/mobile/src/services/sync_engine.ts) & [`StorageService`](file:///a:/New%20folder/mobile/src/services/storage.ts) persist offline queue with idempotency keys, preserve failed items, and quarantine cross-account items. | Active `hvk_dev_` token required (`401`/`403` on revoked); replay idempotency; LWW conflict resolution; LAN plain-HTTP Bearer tokens rejected (`403`, `HVK-NET-002`). |

---

## 2. Automated Integration Test Matrix (Executed `2026-12-03`)

| Suite | Scope | Result |
| :--- | :--- | :--- |
| Targeted Backend Compatibility Suite (`pytest`) | `test_registration_access_codes.py`, `test_stage6_admin_and_access_codes.py`, `test_stage7_desktop_android_linking.py`, `test_phase9_cross_device_and_sync.py`, `test_phase10_module7_cross_device_security.py`, `test_stage4_security.py`, `test_stage5_realtime_voice_controls.py`, `test_mandatory_update_enforcement.py`, `test_cloud_ecosystem_v2.py`, `test_stage3_lifecycle.py` | **57 / 57 Passed** (`0` failed) |
| Full Local Backend Suite (`pytest backend/tests -q` excluding live-cloud/Linux-sim/standalone-process script) | Regression across all unit, security, DB, voice, workflow, sync, admin, and update policy modules | **268 Passed, 16 Pre-existing Failed** *(9 plain-HTTP `192.168.1.50` Bearer tests blocked intentionally by `HVK-NET-002`; 7 `test_runtime_manager.py` tests requiring live Ollama on `:11434`)* |
| Real Windows Process Ownership (`test_real_process_ownership.py`) | Real Win32 process image/cmdline validation | **8 / 8 Passed** (`0` failed) |
| Frontend Unit & Build (`npm --prefix frontend test` + `run build`) | Registration/login/admin/update/XSS/CSP + Vite bundle | **21 / 21 Passed**, Vite **exit 0** (`1700` modules) |
| Rust Tauri Library (`cargo test --lib`) | Job Object, sidecar pid/shutdown token, updater, status truth | **9 / 9 Passed** (`0` failed) |
| Mobile Unit, Security & Typecheck (`npm --prefix mobile test` + `run check`) | Security, startup offline resilience, update policy, Stage 5 sync, Stage 7 linking + `tsc` | **39 / 39 Passed**, `tsc --noEmit` **exit 0** |
| Rebuilt Sidecar Smoke Verification (`hevika-backend.exe`) | Cold startup on `:18923`, `/health`, `/info`, `/auth/register` code rejection, `/pairing/*`, `/_internal/shutdown`, log redaction | **Passed (`exit 0`)** |
| Compiled Desktop Verification (`hevika-desktop.exe`) | Sidecar spawn on `:8000`, Job Object attachment, single-process desktop kill cleanup | **Passed (`0` leftover processes)** |

---

## 3. Website & Release Manifest Sync Check (Read-Only Observation)

- **Live Website (`https://ai.hevikafunds.in/`) Verified via Chrome DevTools (`127.0.0.1:9222`):**
  - `https://ai.hevikafunds.in/#/admin` returned HTTP `200`, rendered **HEVIKA Admin Portal** cleanly with **0 JS console errors**, and verified `GET https://hevika-ai.onrender.com/api/v1/admin/bootstrap/status -> 200 {"success":true,"initialized":true}`.
  - `https://ai.hevikafunds.in/admin` returned HTTP `404` (`Not Found`, `rndr-id`) because Render Static Site `hevika-frontend` Dashboard **Redirects/Rewrites** does not yet have a `/* -> /index.html` (`Rewrite`) rule.
  - Both [`frontend/public/releases.json`](file:///a:/New%20folder/frontend/public/releases.json) and [`backend/app/core/release_manifest.json`](file:///a:/New%20folder/backend/app/core/release_manifest.json) currently point to the existing **Dec 2 `v1.0.0` GitHub Release assets**:
    - Windows: `HEVIKA.AI_0.4.0_x64-setup.exe` (`181,941,157` bytes, `SHA-256: 251C4D2B1D7151F574DD1B4C5BB4861F7AE57DB334A2505A4C5129DF4C266870`)
    - Android: `hevika-ai-companion-v0.5.0-release.apk` (`60,679,903` bytes, `SHA-256: 3ADAC09B9A6F85AB4C19E6A0FD40997BF161BFF144CC832B3E4C14A3E9A79EB6`)
- **Action Preserved (Per Scope Boundary):** Live website download links, `releases.json`, and `release_manifest.json` were intentionally **not** overwritten so they continue matching the live GitHub `v1.0.0` assets until signing blockers (`H-026`, `H-027`) are resolved and release publication is explicitly approved.
