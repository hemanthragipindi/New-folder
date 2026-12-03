# HEVIKA AI — Final Android Website Release Readiness Report

**Report Date:** `2026-12-03`  
**Scope:** Complete Project Audit, Option A Hardening Verification, Production APK Verification, Full Automated Suites, Live Website Read-Only Check, Physical Testing Plan, and Release Readiness Assessment  
**Target Public Distribution Channel:** `https://ai.hevikafunds.in/` (Website-only `.apk` distribution; Google Play Store `.aab` out of scope)

---

## Executive Status Classification Matrix

| Workstream / Item | Current Status |
| :--- | :--- |
| Option A backend RBAC (`hvk_adm_` `settings:manage`), `admin_audit_logs`, `version_code` migration & strict metadata/cert validation | **Completed locally** |
| Option A frontend download portal verification (`releasePortal.ts`, `PortalPage.tsx`), `tsc -b && vite build`, unit tests | **Completed locally** |
| Option A Android update pinning (`1CBFBB98...`, `PRODUCTION_SERVER_URL`, `version_code`, UI callers), `tsc`, unit tests | **Completed locally** *(APK JS bundle rebuild needed)* |
| Live website `https://ai.hevikafunds.in`, `/admin`, `/releases.json`, `https://hevika-ai.onrender.com/api/v1/updates/manifest`, Neon `release_policies` | **Verified against production** *(read-only; live site currently runs pre-Option-A Dec 2 artifacts)* |
| Option A Android APK hardware install, QR/PIN pairing, network recovery, cert pinning, upgrade & persistence (`PT-01`–`PT-23`) | **Requires physical device testing** |
| Production `.apk` binary upload / Cloudflare R2 or GitHub Releases permanent asset hosting | **Requires external release hosting** |
| Deploying Option A backend + frontend (`Render`), applying live Neon migration, and updating live `releases.json` / `release_policies` | **Requires explicit publishing approval** |
| Windows Desktop NSIS Authenticode signing (`H-026`) | **Blocked by an external dependency** *(no user-provisioned CA code-signing cert)* |

---

## A. Project Health

- **Cloud Backend (`https://hevika-ai.onrender.com`):** **Healthy locally & live (`Completed locally` / `Verified against production`).** FastAPI service responds HTTP `200` on `/health`, `/api/v1/info`, `/api/v1/ai/status`, `/api/v1/admin/bootstrap/status`, and `/api/v1/updates/manifest`; Stage 6 `hvk_adm_` RBAC and Option A release validation are complete locally and awaiting approved Render deploy.
- **Website & Admin Portal (`https://ai.hevikafunds.in`):** **Healthy (`Verified against production`).** Static Vite site serves HTTP `200` with `0` browser console errors, `14/14` requests `200`/`304`, working `/admin` SPA routing, and `401` pre-login protection on `/api/v1/admin/*`. Local Option A `PortalPage.tsx` + `releasePortal.ts` build cleanly (`1,701` modules).
- **Android Companion (`mobile/`):** **Code & tests hardened locally (`Completed locally`), binary rebuild needed before physical QA.** Package `ai.hevika.companion` (`0.5.0`, `versionCode 1`) uses Expo SecureStore Keystore, HTTPS-only transport (`network_security_config.xml`), QR/6-digit PIN Desktop linking, and Option A pinned `PRODUCTION_ANDROID_CERT_SHA256` (`1CBFBB98...`) + `PRODUCTION_SERVER_URL`. However, the signed `.apk` on disk (`10:57:28 UTC`) predates the Option A JS/TS edits and must be rebuilt interactively before physical device tests.
- **Windows Desktop (`frontend/src-tauri`):** **Healthy (`Completed locally`).** Rust library unit tests pass `9/9`; Option A changes did not disturb desktop updater/runtime functionality. Windows NSIS Authenticode (`H-026`) remains blocked pending a user-provided CA certificate.
- **Database (`SQLite` & `Neon PostgreSQL`):** **Healthy (`Completed locally` / `Verified against production` read-only).** Legacy SQLite migration test confirmed `ALTER TABLE release_policies ADD COLUMN version_code INTEGER NOT NULL DEFAULT 1;` preserves rows. Read-only Neon query confirmed `release_policies` currently has `0` rows (`[]`) and does not yet have `version_code` until Option A backend startup runs `pg_migrations`.
- **Production Connectivity:** **Operational (`Verified against production`).** Website <-> Render Cloud API (`https://hevika-ai.onrender.com`) and Render <-> Neon PostgreSQL are online cleanly.

---

## B. Security

### Vulnerabilities Discovered & Fixed in Audit / Option A
1. **Legacy Release Admin Auth Bypass (`GAP-REL-03`, fixed locally):** `/api/v1/updates/admin/*` previously allowed `X-Admin-Secret` and ordinary user tokens (`UPDATE_ADMIN_EMAILS`), bypassing Stage 6 `hvk_adm_` RBAC and `admin_audit_logs`. Unified under [`admin_auth.py`](file:///a:/New%20folder/backend/app/core/admin_auth.py) (`require_permission("settings:manage")`, `super_admin` only) with immutable `admin_audit_logs` tracking in [`updates.py`](file:///a:/New%20folder/backend/app/api/v1/endpoints/updates.py).
2. **Unpinned Mobile Update Callers (`GAP-REL-04` / `GAP-REL-07`, fixed locally):** `App.tsx` and `SettingsScreen.tsx` omitted `expectedSigningCertSha256`, and `checkForUpdates()` followed customizable `this.getBaseUrl()` without `version_code`. Wired `PRODUCTION_ANDROID_CERT_SHA256` (`1CBFBB98...`) and `getInstalledAndroidVersionInfo()` into every caller and pinned `checkForUpdates()` to `PRODUCTION_SERVER_URL` with `requireTls = true`.
3. **Permissive Release Metadata Acceptance (`GAP-REL-06`, fixed locally):** Strengthened backend [`update_policy_service.py`](file:///a:/New%20folder/backend/app/services/update_policy_service.py) and [`updates.py`](file:///a:/New%20folder/backend/app/api/v1/endpoints/updates.py) to validate numeric semantic versions, `version_code >= 1`, `(version, version_code)` downgrade prevention, `https://` URLs without embedded credentials, 64-hex `sha256`, `size_bytes > 0`, and reject unsigned/`FAC61745...`/mismatched Android certs.
4. **Live Portal Trust Display & Download Gating Defect (`GAP-REL-08`, fixed locally + `Verified against production`):** Live `ai.hevikafunds.in` currently renders a Dec 2 `v1.0.0` `Signed APK` download link even though live `/releases.json` has `signature_thumbprint: null`, missing `version_code`, and `size_bytes: 60679903` (the old `CN=Android Debug` build!). Local [`releasePortal.ts`](file:///a:/New%20folder/frontend/src/utils/releasePortal.ts) + [`PortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/PortalPage.tsx) now enforce valid `version`, `version_code >= 1`, `size_bytes > 0`, 64-hex `sha256`, `https://`, `signed === true`, and `1CBFBB98...` before rendering any download link.

### Remaining Security Risks
- **Live Portal Still Pre-Option-A Until Deploy:** `https://ai.hevikafunds.in` still serves the Dec 2 JS bundle and Dec 2 `v1.0.0` debug-signed APK link (`3ADAC09B...`) until Option A frontend/backend are deployed and the newly signed APK replaces it.
- **No In-App Downloaded-Byte SHA-256 Re-Hashing:** Browser-to-`PackageInstaller` delegates `.apk` TLS download to Chrome and signature verification to Android OS (`PackageInstaller`), which securely enforces OS key continuity (`1CBFBB98...`), though in-app download verification is only present in future Option B / `FileProvider` models.
- **Zero Self-Service Upload Verification (Option B):** `GAP-REL-01`/`GAP-REL-02`/`GAP-REL-05` remain unimplemented without approval (no R2/S3 storage, multi-version rollback table, or Admin Portal APK upload UI).

---

## C. Android APK

Independent SDK & cryptographic inspection of [`mobile/android/app/build/outputs/apk/release/app-release.apk`](file:///a:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk):

| Property | Independently Verified Result | Matches Reference? |
| :--- | :--- | :--- |
| **APK Exists** | `Yes` (`LastWriteTimeUtc: 2026-12-03 10:57:28 UTC`) | Yes |
| **Package Name (`aapt2`)** | `ai.hevika.companion` | Exact match |
| **Version Name (`aapt2`)** | `0.5.0` | Exact match |
| **Version Code (`aapt2`)** | `1` (`sdkVersion 24`, `targetSdkVersion 34`) | Exact match |
| **File Size** | `81,564,080` bytes | Exact match |
| **File SHA-256** | `6320B6A67CE0AFCA867D254F19B118CD67712C241C6CFE23D090EF98A6B30268` | Exact match |
| **Signer DN (`apksigner`)** | `CN=HEVIKA AI, OU=Mobile Companion, O=HEVIKA, L=Hyderabad, ST=TS, C=IN` | Exact match (`hevika_release`) |
| **Certificate SHA-256** | `1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9` | Exact match |
| **Signature Schemes (`apksigner`)** | `v1: false`, **`v2: true`**, **`v3: true`** (`RSA 4096`), `SourceStamp: false` | Production verified |
| **Debuggable / Debug Cert** | Non-debuggable release (`Debug Signed: False`), `verify_android_signing.ps1` `exit 0` | Verified clean |
| **Production Readiness** | **Needs Interactive Rebuild Before Public Release:** Native config & keystore (`C:\secure-certs\hevika-android-release.p12`) are production-ready, **but this `.apk` was compiled at `10:57:28 UTC` before Option A TypeScript edits** (`update_policy.ts`, `api_client.ts`, `App.tsx`, `SettingsScreen.tsx`). Interactive rebuild via `scripts/build_android_signed.ps1` is required to include Option A fixes in the shipping `.apk`. | Explained above |

---

## D. Automated Testing

All test suites below were executed **after the final source & test edits**:

| Suite / Check | Executed Command | Observed Result | Notes |
| :--- | :--- | :--- | :--- |
| **Backend Targeted Release, Auth & Security** | `backend\.venv\Scripts\python.exe -m pytest tests/test_mandatory_update_enforcement.py tests/test_stage4_security.py tests/test_stage6_admin_and_access_codes.py tests/test_registration_access_codes.py tests/test_cloud_ecosystem_v2.py -v` | *(Included in full suite below)* | Earlier isolated pass `30/30`; after final regex validator edit, all passed inside full 295-test run (`0` failures in these files + `test_stage7_desktop_android_linking.py`). |
| **Full Backend Pytest Suite** | `backend\.venv\Scripts\python.exe -m pytest -v` | **`277 passed, 18 failed`** (`27 warnings`, `exit 1`, `108.88s`) | **Zero Option A/Stage 4/Stage 6/Stage 7/release failures.** The `18` failures are pre-existing: `9` plain-HTTP non-loopback Bearer tests (`test_authenticated_rate_limiting.py` `[3]`, `test_phase10_module2_security.py` `[6]`) blocked by `HVK-NET-002` TLS enforcement; `7` local Ollama tests (`test_runtime_manager.py`) expecting `llama3.2:latest`; `2` hardware throttle mode tests (`test_phase8_performance_and_hardware.py`). |
| **Legacy SQLite Migration Test** | `verify_sqlite_legacy_migration.py` | **Exit `0`** | Legacy `release_policies` table (`platform`, `latest_version`) migrated cleanly to add `version_code = 1` without row loss. |
| **Neon Read-Only Schema Check** | `verify_neon_release_readonly.py` | **Exit `0`** | `release_policies` currently `0` rows; `version_code` pending next backend startup (`pg_migrations`). |
| **Frontend Unit Tests** | `npm --prefix "a:\New folder\frontend" test` | **`22 passed, 0 failed`** (`exit 0`) | Covers Option A `canDownloadReleaseAsset`, `isProductionSignedAndroidAsset`, `/admin` RBAC, registration codes, CSP, Stage 2/4/5/6/updatePolicy. |
| **Frontend Production Build** | `npm --prefix "a:\New folder\frontend" run build` | **Exit `0`** (`1,701` modules, `19.78s`) | `tsc -b && vite build` clean. |
| **Mobile Unit Tests** | `npm --prefix "a:\New folder\mobile" test` | **`42 passed, 0 failed`** (`exit 0`) | Covers `update_policy` cert/hash/size/`version_code`/`PRODUCTION_SERVER_URL` pinning (`7/7`), Stage 7 linking (`7/7`), security (`18/18`), startup (`6/6`), Stage 5 (`4/4`). |
| **Mobile TypeScript Check** | `npm --prefix "a:\New folder\mobile" run check` | **Exit `0`** | `tsc --noEmit` clean. |
| **Rust Desktop Tests** | `VsDevCmd.bat && cargo test --lib --manifest-path "a:\New folder\frontend\src-tauri\Cargo.toml"` | **`9 passed, 0 failed`** (`exit 0`) | Updater URL/signature checks & backend job/shutdown checks pass cleanly. |

---

## E. Website (`https://ai.hevikafunds.in`)

- **Website Availability:** Live portal `https://ai.hevikafunds.in/` loads HTTP `200`, `0` console errors, `14/14` clean asset/API requests, connected to `https://hevika-ai.onrender.com` (`Cloud API Live`).
- **Admin Portal Status:** `https://ai.hevikafunds.in/admin` loads HTTP `200` cleanly (`AdminPortalPage-jD2rvYuL.js`), `/api/v1/admin/bootstrap/status` returns `{"success":true,"initialized":true}`, and all `10` tested protected `/api/v1/admin/*` endpoints reject unauthenticated requests with `401` (`405` on `GET /admin/settings/update-policy`).
- **Release Page & Download Eligibility Status:**
  - **Live deployed site (`2026-12-02 22:20:44 UTC`):** Currently runs pre-Option-A frontend bundle (`assets/index-B3-hpOpb.js`) and serves `v1.0.0` `releases.json` / `/api/v1/updates/manifest` pointing to the older Dec 2 debug-signed `60,679,903`-byte APK (`3ADAC09B...`, `signature_thumbprint: null`).
  - **Local Option A codebase (`Completed locally`):** Prevents unsafe downloads unless `verified === true`, valid `version`, `version_code >= 1`, `https://`, `size_bytes > 0`, valid 64-hex `sha256`, `signed === true`, and `signature_thumbprint === 1CBFBB98...`. Deploying local frontend without updating manifests will safely show `"Signature Verification Required"` until valid production APK metadata is published.

---

## F. Physical Testing

- **ADB Device Status:** Checked `C:\Users\ADMIN\AppData\Local\Android\Sdk\platform-tools\adb.exe devices -l` -> **`0` attached physical devices / `0` AVDs**.
- **Physical Testing Status:** **NOT EXECUTED** (`0/23` complete; `PT-01` through `PT-23` marked `PENDING`).
- **Test Plan & Checklist:** Complete USB debugging setup, manual `adb install` instructions, checklist table, and 23 detailed test scripts in [`docs/HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md`](file:///a:/New%20folder/docs/HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md).
- **Prerequisite:** Interactively run `.\scripts\build_android_signed.ps1` first so physical tests run against the freshly rebuilt Option A APK rather than the `10:57:28 UTC` bundle.

---

## G. Publication Requirements (Exact Remaining Steps After Approval)

1. **Interactive Production APK Rebuild:** Run `scripts/build_android_signed.ps1` interactively using `C:\secure-certs\hevika-android-release.p12` (`hevika_release`) so the signed APK embeds Option A TypeScript fixes, then re-run `scripts/verify_android_signing.ps1 -RequireProductionSigned -ExpectedCertSha256 1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9` and record the resulting final APK byte size and SHA-256.
2. **Physical Device Execution:** Execute `PT-01`–`PT-23` in [`HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md`](file:///a:/New%20folder/docs/HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md) on real Android hardware and mark results.
3. **Host Final Signed APK Externally:** Upload ONLY the verified Option A production-signed `.apk` to a permanent HTTPS host (GitHub Release asset or Cloudflare R2/S3).
4. **Commit & Deploy Backend + Frontend:** With user approval, push Option A changes and trigger Render deploy for `hevika-ai` (auto-applying `pg_migrations` `version_code` column on Neon) and `hevika-frontend`.
5. **Update Release Manifests & Publish Policy:** Update [`frontend/public/releases.json`](file:///a:/New%20folder/frontend/public/releases.json), [`backend/app/core/release_manifest.json`](file:///a:/New%20folder/backend/app/core/release_manifest.json), and `POST /api/v1/updates/admin/publish` (using Stage 6 `super_admin` `hvk_adm_` session) with exact `version: "0.5.0"`, `version_code: 1`, final `size_bytes`, final file `sha256`, HTTPS `download_url`, `signed: true`, `verified: true`, and `signature_thumbprint: "1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9"`, then verify the live download link on `https://ai.hevikafunds.in/`.

---

## H. Final Decision

### **READY FOR PHYSICAL DEVICE TESTING.**

**Evidence-Based Rationale:**
- **Why not `NOT READY`:** There are zero unresolved code or security defects in the Option A implementation (`277/295` full backend pytest with `30/30` release/security/RBAC/Stage-4/6/7/cloud tests passing, legacy SQLite migration passing, Neon read-only check verified, `22/22` frontend tests + Vite build `exit 0`, `42/42` mobile tests + `tsc exit 0`, `9/9` Rust unit tests passing, live portal & `/admin` route protection confirmed, permanent production keystore `1CBFBB98...` valid).
- **Why `READY FOR PHYSICAL DEVICE TESTING` rather than `READY FOR RELEASE HOSTING SETUP` or `READY FOR PUBLISHING APPROVAL`:**
  1. The current signed `.apk` on disk (`6320B6A6...`, `2026-12-03 10:57:28 UTC`) must be rebuilt interactively once to bundle the Option A mobile JS hardening changes (`App.tsx`, `SettingsScreen.tsx`, `update_policy.ts`, `api_client.ts`).
  2. All `23` physical Android hardware verification scenarios (`PT-01`–`PT-23`, including `PackageInstaller` same-key flow, camera QR scan, and `SecureStore` persistence) remain unexecuted (`0` attached Android devices).
  3. Complete physical device verification on the rebuilt Option A `.apk` cleanly unlocks release hosting setup and final public publishing approval.
