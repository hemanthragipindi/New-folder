# HEVIKA AI — Release Infrastructure Gap Analysis & Roadmap

**Audit & Hardening Date:** `2026-12-03`  
**Audit Goal:** Implement **Option A External Asset Release Hardening** and document remaining **Option B** self-service pipeline gaps around the production-signed Android APK (`ai.hevika.companion` `0.5.0`, `versionCode 1`, file `SHA-256: 6320B6A6...`, cert `1CBFBB98...`).

---

## 1. End-to-End Architecture Summary (Post Option A Hardening)

```text
[Production Android APK (81.5 MB, Signed 1CBFBB98...)]
        |
        +--> Local Verified Build: mobile/android/app/build/outputs/apk/release/app-release.apk
        |    (Live /releases.json & backend still point to untouched external links pending approval)
        |
        v
[OPTION A HARDENED (COMPLETE)]
  1. Stage 6 RBAC (hvk_adm_ + settings:manage) & admin_audit_logs on /api/v1/updates/admin/* -- COMPLETE
  2. Strict Metadata Validation (HTTPS, 64-hex SHA-256, size_bytes > 0, version_code, 1CBFBB98...) -- COMPLETE
  3. Mobile Update Pinning (1CBFBB98... across all callers, versionCode check, PRODUCTION_SERVER_URL) -- COMPLETE
  4. Website Download Portal Hardening (dynamic badge, thumbprint display, gated download) -- COMPLETE

[OPTION B REMAINING (FUTURE SELF-SERVICE HOSTING/LIFECYCLE)]
  1. Durable Binary Storage (R2 / S3 / Verified Release Asset Upload Host) -- NOT IMPLEMENTED
  2. Multi-Version release_versions History & Draft/Approval Lifecycle -- NOT IMPLEMENTED
  3. Server-Side APK Hash & Cert Fingerprint Extraction on Upload -- NOT IMPLEMENTED
  4. Admin Portal "Releases" Tab (Upload -> Approve -> Publish -> Rollback) -- NOT IMPLEMENTED
  5. Physical Android Device E2E Upgrade Verification (adb devices = 0) -- NOT TESTED
```

---

## 2. Consolidated Gap Matrix

| ID | Category | Finding / Gap | Severity | Classification | Exact Location |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `GAP-REL-01` | Storage / Delivery | No durable object storage (R2/S3) or backend/static APK upload hosting; Render `hevika-ai` container filesystem is ephemeral. | **Critical** | `Requires external release hosting` *(Option B)* | `render.yaml`, `backend/app/` |
| `GAP-REL-02` | Database / Lifecycle | `release_policies` stores only 1 row per platform (`platform TEXT PRIMARY KEY`); `version_code` added locally (`SQLite`/`Postgres`), while multi-version history & `draft`/`approved` rollback workflow remain Option B. | **High** | `Requires explicit publishing approval` / `NOT IMPLEMENTED` *(Option B)* | `backend/app/db/database.py`, `update_policy_service.py` |
| `GAP-REL-03` | Auth & Audit Split | `/api/v1/updates/admin/*` migrated to Stage 6 `hvk_adm_` RBAC (`require_permission("settings:manage")` in `admin_auth.py`), legacy `X-Admin-Secret` / `hevika_usr_` bypasses removed, and all mutations/rejections recorded in `admin_audit_logs`. | **High** | `Completed locally` *(Deploy pending)* | `backend/app/core/admin_auth.py`, `backend/app/api/v1/endpoints/updates.py`, `admin.py` |
| `GAP-REL-04` | Mobile Cert Pinning Callsite | `PRODUCTION_ANDROID_CERT_SHA256` (`1CBFBB98...`) exported and wired into every caller (`App.tsx`, `SettingsScreen.tsx`, `update_policy.ts` defaults) with fail-closed 64-hex cert, SHA-256, `version_code >= 1`, and positive size checks. *(Interactive APK rebuild needed to bundle Option A JS.)* | **High** | `Completed locally` | `mobile/src/services/update_policy.ts`, `mobile/App.tsx`, `mobile/src/screens/SettingsScreen.tsx` |
| `GAP-REL-05` | Admin Portal UI | Admin Portal has Update Threshold Settings only (`settings:manage`); lacks full UI to upload APKs, inspect SHA-256/cert, approve drafts, or roll back releases. | **High** | `NOT IMPLEMENTED` *(Option B)* | `frontend/src/pages/AdminPortalPage.tsx`, `frontend/src/services/adminApi.ts` |
| `GAP-REL-06` | Server Payload Validation | `AdminPublishReleaseRequest` & `publish_release` validate `https://`, numeric `version`, 64-hex `sha256`, `size_bytes > 0`, 64-hex `signature_thumbprint`, `version_code >= 1`, downgrade guard, and reject `signed=False` / debug cert `FAC61745...` / non-pinned cert for Android direct releases. | **Medium–High** | `Completed locally` | `backend/app/api/v1/endpoints/updates.py`, `backend/app/services/update_policy_service.py` |
| `GAP-REL-07` | Android Version & URL Source | `getInstalledAndroidVersionInfo()` resolves runtime/`app.json` version + `versionCode`, `evaluateAndroidUpdateGate` compares `version_code`, and `checkForUpdates()` pins strictly to `PRODUCTION_SERVER_URL` (`https://hevika-ai.onrender.com`) with `requireTls=true`. | **Medium** | `Completed locally` | `mobile/src/services/update_policy.ts`, `mobile/src/services/api_client.ts`, `mobile/src/services/startup.ts` |
| `GAP-REL-08` | Website Card Trust UI | `PortalPage.tsx` & `releasePortal.ts` show `version_code`, dynamic `Production Signed APK`/`Signature Pending` badge, and copyable `signature_thumbprint`, and gate download on `verified`, numeric version, `version_code >= 1`, HTTPS, size, SHA-256, & production Android cert. | **Low** | `Completed locally` *(Live frontend rebuild/deploy pending)* | `frontend/src/pages/PortalPage.tsx`, `frontend/src/utils/releasePortal.ts` |
| `GAP-REL-09` | Physical Device E2E | Browser download + Android `PackageInstaller` same-key upgrade & full 23-case checklist untouched on physical phone (`0` ADB devices/`0` AVDs). Plan written in `HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md`. | **Medium** | `Requires physical device testing` | Physical Android device + `adb` |

---

## 3. Safe Recommended Implementation Roadmap

### Option A — Immediate Controlled Integration (Minimal Change, External Release Asset Hosting)
1. **Pin production Android cert fingerprint (`1CBFBB98...`)** in `mobile/App.tsx` + `SettingsScreen.tsx` (`update_policy.ts`) and read native `versionCode`.
2. **Host the signed APK on verified HTTPS release storage** (GitHub Release or R2/S3), unify `/updates/admin/*` with `hvk_adm_` RBAC + strict 64-hex `sha256`/`signature_thumbprint` validation + `admin_audit_logs`, and add Admin Portal release publish/withdraw controls.
3. Update `release_policies`, `backend/app/core/release_manifest.json`, and `frontend/public/releases.json` with exact APK size (`81,564,080`), SHA-256 (`6320B6A6...`), and `signature_thumbprint` (`1CBFBB98...`) only upon explicit publication approval.

### Option B — Full Self-Service Website Release Management (Target Architecture)
1. **Phase 1 (DB + Auth Unification):** Add `release_versions` + `release_audit` tables supporting `draft -> approved -> published -> deprecated | withdrawn`, monotonic `version_code`, and migrate `/updates/admin/*` under `AdminService` RBAC + `admin_audit_logs`.
2. **Phase 2 (Durable APK Storage + Server Verification):** Provision Cloudflare R2 / S3 presigned upload + server-side download/stream verification computing SHA-256 and extracting APK signer certificate SHA-256 (blocking `FAC61745...` debug certs or wrong cert identities before `approved` state is allowed).
3. **Phase 3 (Admin Portal & Website Sync):** Add an Admin Portal **Releases** tab (upload/register, inspect SHA-256 & cert fingerprint, approve, publish, deprecate/rollback) and update `PortalPage.tsx` to render dynamic `signed` status + public `signature_thumbprint`.
4. **Phase 4 (Mobile Client Pinning + Physical Device Verification):** Pin `1CBFBB98...` in `App.tsx` / `SettingsScreen.tsx`, read native `versionCode`, point `checkForUpdates` to `PRODUCTION_SERVER_URL`, and validate same-key `adb install -r` upgrades on real Android hardware.

---

## 4. Exact Files Requiring Modification in Future Implementation

- **Backend:** [`backend/app/db/database.py`](file:///a:/New%20folder/backend/app/db/database.py), [`backend/app/services/update_policy_service.py`](file:///a:/New%20folder/backend/app/services/update_policy_service.py), [`backend/app/api/v1/endpoints/updates.py`](file:///a:/New%20folder/backend/app/api/v1/endpoints/updates.py), [`backend/app/api/v1/endpoints/admin.py`](file:///a:/New%20folder/backend/app/api/v1/endpoints/admin.py), [`backend/app/models/admin.py`](file:///a:/New%20folder/backend/app/models/admin.py), [`backend/app/config.py`](file:///a:/New%20folder/backend/app/config.py)
- **Web Portal & Admin UI:** [`frontend/src/pages/PortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/PortalPage.tsx), [`frontend/src/pages/AdminPortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/AdminPortalPage.tsx), [`frontend/src/services/adminApi.ts`](file:///a:/New%20folder/frontend/src/services/adminApi.ts), *(and on approved release publication: [`frontend/public/releases.json`](file:///a:/New%20folder/frontend/public/releases.json) + [`backend/app/core/release_manifest.json`](file:///a:/New%20folder/backend/app/core/release_manifest.json))*
- **Android Companion:** [`mobile/App.tsx`](file:///a:/New%20folder/mobile/App.tsx), [`mobile/src/screens/SettingsScreen.tsx`](file:///a:/New%20folder/mobile/src/screens/SettingsScreen.tsx), [`mobile/src/services/update_policy.ts`](file:///a:/New%20folder/mobile/src/services/update_policy.ts), [`mobile/src/services/api_client.ts`](file:///a:/New%20folder/mobile/src/services/api_client.ts)
- **Tests:** [`backend/tests/test_mandatory_update_enforcement.py`](file:///a:/New%20folder/backend/tests/test_mandatory_update_enforcement.py), [`frontend/tests/stage6_admin.test.ts`](file:///a:/New%20folder/frontend/tests/stage6_admin.test.ts), [`mobile/tests/test_android_update_policy.test.ts`](file:///a:/New%20folder/mobile/tests/test_android_update_policy.test.ts)
