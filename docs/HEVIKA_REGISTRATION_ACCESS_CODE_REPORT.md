# HEVIKA AI — Mandatory Admin Access Code for Windows Desktop Registration

**Milestone:** V2 Stabilization & Production Completion  
**Feature Scope:** Mandatory Admin-Issued Access Code Enforcement for New Windows Desktop / Web Account Registration (`H-035`)  
**Status:** Implemented & Verified Locally (No Production Deployment Executed)

---

## 1. Objective & Audit Summary

Audit of [`auth.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/auth.py), [`auth_service.py`](file:///A:/New%20folder/backend/app/services/auth_service.py), [`CloudAccountPanel.tsx`](file:///A:/New%20folder/frontend/src/components/CloudAccountPanel.tsx), and Stage 6 [`access_code_service.py`](file:///A:/New%20folder/backend/app/services/access_code_service.py) revealed two gaps:

1. `POST /api/v1/auth/register` and `CloudAccountPanel.tsx` allowed open self-registration without an administrator-issued invite/registration code.
2. Stage 6 `access_codes` stored tier/feature upgrade codes (`HVK-XXXX-XXXX-XXXX`) without separating **new account registration authorization** from **post-login subscription upgrades**, creating risk that subscription redemption codes could be confused with onboarding access codes.

We preserved the Stage 6 cryptographic HMAC-SHA256 architecture (`HVK-XXXX-XXXX-XXXX`, 60-bit CSPRNG, Crockford-like unambiguous charset, prefix-only masked storage) and extended it cleanly with explicit **`purpose` separation (`registration` vs. `subscription`)** and **single-transaction atomic user creation + code redemption**.

---

## 2. Registration & Login Flows

### A. New Account Registration (`POST /api/v1/auth/register`)
1. [`CloudAccountPanel.tsx`](file:///A:/New%20folder/frontend/src/components/CloudAccountPanel.tsx) (shared across Windows Desktop `DevicesPage.tsx` and Web `PortalPage.tsx`) prompts for a mandatory **Registration Access Code** (`HVK-XXXX-XXXX-XXXX`) exclusively when `mode === 'register'` and forwards it via [`apiService.authRegister`](file:///A:/New%20folder/frontend/src/services/api.ts).
2. [`RegisterRequest`](file:///A:/New%20folder/backend/app/api/v1/endpoints/auth.py) accepts `access_code` (or `registration_code` alias) and passes it with client IP to `AuthService.register_user_with_status(...)`.
3. Inside a serialized transaction (`begin_immediate_transaction(conn)` in [`AuthService.register_user_with_status`](file:///A:/New%20folder/backend/app/services/auth_service.py)):
   - Validates input bounds and checks duplicate email **before** claiming any access code slot (preventing failed duplicate-email signups from burning valid single-use codes).
   - Calls `AccessCodeService.validate_and_claim_registration_code_tx(...)` which hashes the normalized code via HMAC-SHA256 (`ACCESS_CODE_PEPPER`) and checks:
     - Code exists (`403 Invalid or unavailable registration access code.`)
     - `purpose == 'registration'` (`403 This access code is not authorized for new account registration.`)
     - `revoked_at IS NULL` (`403 This registration access code has been revoked.`)
     - `expires_at IS NULL OR expires_at > now` (`400 This registration access code has expired.`)
     - `uses_count < max_uses` (`409 This registration access code has already been redeemed.`)
   - Atomically increments `uses_count` via conditional row-predicated SQL:
     ```sql
     UPDATE access_codes
     SET uses_count = uses_count + 1, updated_at = ?
     WHERE id = ? AND purpose = 'registration' AND revoked_at IS NULL
       AND uses_count < max_uses AND (expires_at IS NULL OR expires_at > ?)
     ```
     verifying `rowcount == 1`.
   - Inserts `users`, `registered_devices`, and `user_sessions`.
   - Finalizes redemption via `AccessCodeService.finalize_registration_redemption_tx(...)` recording `access_code_redemptions` (with the newly inserted `user_id`), optional `user_entitlements` (only if a non-standard tier was attached), and a masked `registration_code_redeemed` event in `admin_audit_logs`.
   - Commits atomically; any failure rolls back both the user insert and the `uses_count` increment.

### B. Normal Existing-User Login (`POST /api/v1/auth/login`)
- Completely unchanged: existing users log in with email + password only (`CloudAccountPanel.tsx` `mode === 'login'`, `apiService.authLogin`).
- No access code is requested or validated during login.
- Generating, expiring, or revoking unused registration codes does **not** affect existing users or active sessions.

### C. Purpose Isolation Boundaries
- **Registration Codes (`purpose = 'registration'`)**: Authorized only on `POST /api/v1/auth/register`; explicitly rejected on `POST /api/v1/access-codes/redeem` (`400`).
- **Subscription Codes (`purpose = 'subscription'`)**: Authorized only on authenticated `POST /api/v1/access-codes/redeem`; explicitly rejected on `POST /api/v1/auth/register` (`403`).
- **Android Companion Pairing & Auth**: Completely unaffected (`/api/v1/pairing/*`, 6-digit temporary PINs, `hevika://pair?...` QR payloads, `hvk_dev_` tokens). Mobile does not possess email/password registration.

---

## 3. Admin Portal Enhancements ([`AdminPortalPage.tsx`](file:///A:/New%20folder/frontend/src/pages/AdminPortalPage.tsx), [`admin.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/admin.py))

- Added **Code Purpose** selector (`Registration (New Account Signup)` vs. `Subscription / Tier Upgrade`) in Admin Portal **Access Codes** generator (defaulting registration codes to `max_uses=1`, `tier='standard'`, customizable batch count, expiry hours, and description).
- Added purpose badge column, purpose filter (`All Purposes` / `Registration` / `Subscription`), CSV `purpose` export column, redemption history modal, revoke action (`codes:revoke`), and atomic revoke-and-replace regeneration (`codes:create`, preserving `purpose`).
- RBAC remains strictly enforced server-side (`super_admin` and `admin` may generate/regenerate/revoke; `support` and `viewer` are read-only on codes; `hevika_usr_` ordinary tokens and unauthenticated requests receive `401`/`403`).

---

## 4. Database Migrations ([`database.py`](file:///A:/New%20folder/backend/app/db/database.py))

| Target | Migration Added | Backfill / Compatibility |
| :--- | :--- | :--- |
| PostgreSQL `_init_postgres_db` | `ALTER TABLE access_codes ADD COLUMN IF NOT EXISTS purpose TEXT NOT NULL DEFAULT 'subscription';` | Safe idempotent DDL; existing Stage 6 codes retain `'subscription'` default |
| SQLite `_init_sqlite_db` | `ALTER TABLE access_codes ADD COLUMN purpose TEXT NOT NULL DEFAULT 'subscription';` + `idx_access_codes_purpose` | Existing Stage 6 SQLite DBs seamlessly retain existing codes as `'subscription'` |

---

## 5. Verification Results (Freshly Executed After Final Code Edit)

| Check | Outcome | Observed Coverage |
| :--- | :--- | :--- |
| [`test_registration_access_codes.py`](file:///A:/New%20folder/backend/tests/test_registration_access_codes.py) | **4 / 4 Passed** | Covers all 11 scenarios: (1) missing code rejected `400`, (2) invalid code rejected `403`, (3) expired rejected `400`, (4) revoked rejected `403`, (5) already redeemed rejected `409`, (6) valid normalized code succeeds `201` with HMAC-SHA256-only DB storage, (7) 6-thread concurrent single-use race allows strictly `1` account, (8–9) login works without code even after revocations/rotations, (10) unauth/ordinary/`viewer` blocked from creating/revoking codes, (11) purpose separation + Android pairing unaffected + log redaction |
| Targeted Backend Batch (`pytest`) | **39 / 39 Passed** | `test_registration_access_codes.py` + `test_cloud_ecosystem_v2.py` + `test_stage4_security.py` + `test_stage5_realtime_voice_controls.py` + `test_stage6_admin_and_access_codes.py` + `test_stage7_desktop_android_linking.py` + `test_mandatory_update_enforcement.py` |
| Frontend Tests & Build (`npm --prefix frontend test` + `run build`) | **21 / 21 Passed**, Vite `exit 0` | Includes [`registration_access_code.test.ts`](file:///A:/New%20folder/frontend/tests/registration_access_code.test.ts); Vite built 1,700 modules (`AdminPortalPage` `49.26 kB`) |
| Mobile Suite & TypeScript (`npm --prefix mobile test` + `run check`) | **39 / 39 Passed**, `tsc` `exit 0` | Android companion linking, security, startup resilience, and Stage 7 checks remain 100% green |
| Tauri Rust `cargo test --lib` | **Not Executed (Toolchain Environment)** | Build script fails with `vswhom-sys`: `cl.exe` / MSVC Build Tools not present in shell PATH (`MSVC_BUILD_TOOLS_NOT_FOUND`); no Rust files (`frontend/src-tauri/`) were modified |

---

## 6. Outstanding Items / Deployment Note
- All changes are local in the repository and verified against SQLite (`TestClient` / `httpx` ASGI).
- Live Render (`https://hevika-ai.onrender.com`) and production Neon PostgreSQL remain untouched; when deploying Stage 8+, `init_db()` on startup will automatically apply `ALTER TABLE access_codes ADD COLUMN IF NOT EXISTS purpose ...`.
- Rust `cargo test --lib` requires an MSVC C++ Build Tools shell on the runner host (`cl.exe`).
