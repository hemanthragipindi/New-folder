# HEVIKA AI — Website & Backend Release Infrastructure Audit

**Audit & Hardening Date:** `2026-12-03`  
**Audit Scope:** Option A External Asset Release Hardening Completed Locally (`https://ai.hevikafunds.in`, `https://ai.hevikafunds.in/admin`, `https://hevika-ai.onrender.com`; no binary uploaded or deployed yet)  
**Target Production APK Evaluated:** [`mobile/android/app/build/outputs/apk/release/app-release.apk`](file:///a:/New%20folder/mobile/android/app/build/outputs/apk/release/app-release.apk) (`81,564,080` bytes, `SHA-256: 6320B6A67CE0AFCA867D254F19B118CD67712C241C6CFE23D090EF98A6B30268`, Cert `SHA-256: 1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9`, built `2026-12-03 10:57:28 UTC` prior to Option A TS hardening)

---

## 1. Executive Verdict: Is the Production APK Ready for Website Integration?

**LOCAL OPTION A CODE COMPLETE — REQUIRES INTERACTIVE APK REBUILD, PHYSICAL TEST, DEPLOYMENT & HOSTING BEFORE PUBLICATION.**  
The signed APK signing pipeline is cryptographically valid (`v2` + `v3`, `RSA 4096`, `ai.hevika.companion`, `0.5.0`, `versionCode 1`), and **Option A External Asset Release Hardening** has resolved the backend authentication bypass, release metadata validation gaps, portal certificate transparency, and Android client certificate pinning gaps locally:
1. **Stage 6 RBAC & Audit Logging Active (`Completed locally`):** `/api/v1/updates/admin/*` strictly enforces Stage 6 `hvk_adm_` `super_admin` permission (`settings:manage` via [`admin_auth.py`](file:///a:/New%20folder/backend/app/core/admin_auth.py)), legacy `X-Admin-Secret` / `UPDATE_ADMIN_EMAILS` bypasses are removed, and release actions log into `admin_audit_logs`.
2. **Strict Metadata & Cert Pinning Enforced (`Completed locally`):** Backend ([`update_policy_service.py`](file:///a:/New%20folder/backend/app/services/update_policy_service.py)) and frontend ([`PortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/PortalPage.tsx) + [`releasePortal.ts`](file:///a:/New%20folder/frontend/src/utils/releasePortal.ts)) enforce `https://`, numeric semantic `version`, integer `version_code >= 1`, 64-hex `sha256`, `size_bytes > 0`, `signed=True`, and production cert `1CBFBB98...` (rejecting `FAC61745...` debug certs).
3. **Live Production Observation (`Verified against production`, read-only `2026-12-03`):**
   - `https://ai.hevikafunds.in` (`200 OK`, `0` console errors, `14/14` network `200`/`304`) and `/admin` (`200 OK`, `401` across protected `/api/v1/admin/*` endpoints) are healthy, **but currently serve the Dec 2 pre-Option-A JS bundle** (`assets/index-B3-hpOpb.js`) and external `v1.0.0` `releases.json` / Neon fallback pointing to the legacy `60,679,903`-byte debug APK (`3ADAC09B...`, `signature_thumbprint: null`).
   - Read-only Neon inspection confirmed `release_policies` currently has `0` rows (`[]`) and does not yet have the additive `version_code` column (applied automatically by `pg_migrations` on next approved backend deploy).
4. **Remaining Pre-Release Gates:** Interactive rebuild of `app-release.apk` with Option A JS bundle (`scripts/build_android_signed.ps1`), physical device execution (`HEVIKA_ANDROID_PHYSICAL_DEVICE_TEST_PLAN.md`), external HTTPS hosting, Render deploy + Neon migration, and explicit publishing approval for live [`releases.json`](file:///a:/New%20folder/frontend/public/releases.json) / [`release_manifest.json`](file:///a:/New%20folder/backend/app/core/release_manifest.json).

---

## 2. Audit Findings & Classifications

### A. Website Download Portal ([`frontend/src/pages/PortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/PortalPage.tsx), [`frontend/public/releases.json`](file:///a:/New%20folder/frontend/public/releases.json))

| Check Area | Classification | Existing Implementation (`File` / `Symbol`) | Observed Finding & Risk |
| :--- | :--- | :--- | :--- |
| Manifest fetching & fallback | **PASS** | `PortalPage.tsx` `loadPortalData` (`L102-136`), `apiService.getReleaseManifest()` (`api.ts:L2355`) | Fetches static `/releases.json` first and overlays live `/api/v1/updates/manifest`; graceful fallback when backend is cold/unreachable. |
| HTTPS download gating | **PASS** | `PortalPage.tsx` `renderDownloadButton` (`L145-172`) | Requires `asset.verified === true && /^https:\/\//i.test(asset.download_url)` before exposing `<a href download>`. |
| Package metadata display | **PASS** | `PortalPage.tsx` (`L390-458`) | Shows version, `min_os`, `filename`, `formatBytes(size_bytes)`, 64-hex `sha256` with Copy button, and website-only `.apk` notice (Play Store `.aab` excluded). |
| Signed badge accuracy & cert display | **PASS** *(Hardened Option A)* | `PortalPage.tsx` (`canDownloadReleaseAsset`, `isProductionSignedAndroidAsset`), `releasePortal.ts` | Replaced hardcoded `"Signed APK"` badge with dynamic `Production Signed APK` / `Signature Pending` badge, shows `version_code` & copyable `signature_thumbprint`, and blocks download button unless `verified`, HTTPS URL, `size_bytes > 0`, valid 64-hex `sha256`, `signed`, and production cert `1CBFBB98...` match. |
| Website binary hosting / APK upload | **NOT IMPLEMENTED** | `render.yaml`, `hevika-frontend`, `hevika-ai` | Neither Render service hosts binary APKs; live `v1.0.0` links point to external GitHub Releases (`release/download/v1.0.0/...`). Render backend filesystem is ephemeral. |

### B. Backend Release APIs & Storage ([`updates.py`](file:///a:/New%20folder/backend/app/api/v1/endpoints/updates.py), [`update_policy_service.py`](file:///a:/New%20folder/backend/app/services/update_policy_service.py), [`admin.py`](file:///a:/New%20folder/backend/app/api/v1/endpoints/admin.py), [`database.py`](file:///a:/New%20folder/backend/app/db/database.py))

| Check Area | Classification | Existing Implementation | Observed Finding & Risk |
| :--- | :--- | :--- | :--- |
| Platform channel isolation | **PASS** | `release_policies` PK `platform IN ('windows','android')` | Windows (`0.4.0`) and Android (`0.5.0`) metadata, signatures, URLs, and 48h policies are cleanly isolated. |
| Public read endpoints | **PASS** | `GET /api/v1/updates/manifest`, `GET /api/v1/updates/check` (`updates.py:L94-105`) | Returns server-UTC timestamps (`server_time_utc`), enforcement phase, `updater_eligible`, `verified`, `signed`, `sha256`, `signature_thumbprint`. |
| Debug/unsigned enforcement guard | **PASS** | `is_release_updater_eligible` (`update_policy_service.py:L25-36`) | Blocks `updater_eligible = True` if `!signed` or Android `signature_thumbprint == ANDROID_DEBUG_CERT_SHA256` (`FAC61745...`). |
| Metadata validation on publish | **PASS** *(Hardened Option A)* | `AdminPublishReleaseRequest` (`updates.py`), `publish_release` (`update_policy_service.py`) | Enforces `https://` URLs, 64-hex `sha256`, `size_bytes > 0`, 64-hex `signature_thumbprint`, `version_code >= 1` + downgrade block, and rejects `signed=False`, debug cert (`FAC61745...`), or non-pinned Android cert on publish. |
| Release admin auth & RBAC consistency | **PASS** *(Hardened Option A)* | `admin_auth.py` (`require_permission("settings:manage")`), `updates.py` | Removed `X-Admin-Secret` and `UPDATE_ADMIN_EMAILS` (`hevika_usr_`) bypasses; `/api/v1/updates/admin/*` strictly enforces `hvk_adm_` `super_admin` RBAC and writes `release_published`, `release_publish_rejected`, `release_policy_modified`, and `release_withdrawn` to `admin_audit_logs`. |
| APK upload & server-side hash/cert check | **NOT IMPLEMENTED** | N/A | No multipart upload endpoint, no object storage backend (R2/S3/GCS), no server-side SHA-256/`apksigner` cert verification against an uploaded binary. |
| Draft / approval / release history / rollback | **NOT IMPLEMENTED** | `release_policies` (`database.py:L725-746, L1549-1570`) | Single row per platform overwritten via `ON CONFLICT (platform) DO UPDATE`; no `draft`/`approved`/`published`/`deprecated` workflow, no multi-version history table, no 1-click rollback (`withdraw_release` nulls `download_url`). |

### C. Admin Portal Release Functionality ([`AdminPortalPage.tsx`](file:///a:/New%20folder/frontend/src/pages/AdminPortalPage.tsx), [`adminApi.ts`](file:///a:/New%20folder/frontend/src/services/adminApi.ts))

| Admin Capability | Classification | Existing Evidence |
| :--- | :--- | :--- |
| View active `release_policies` & edit `minimum_supported_version` / `grace_period_hours` | **PASS** | `AdminPortalPage.tsx` `Settings` (`L402-415, L1313-1346`) & `System Health` (`L1213-1221`) via `PUT /api/v1/admin/settings/update-policy`. |
| Register new Android release (`version`, `versionCode`, `release_notes`) | **NOT IMPLEMENTED** | `adminApi.ts` exposes only `updatePolicyThreshold`; does not call `/api/v1/updates/admin/publish` or `/withdraw`. |
| Upload `.apk`, compute/view size + SHA-256 + cert fingerprint | **NOT IMPLEMENTED** | Zero UI or API support. |
| Draft → Approve → Publish → Deprecate / Rollback workflow | **NOT IMPLEMENTED** | Zero UI or database state machine support. |

---

## 3. Verification Tests Executed (Observed Post-Hardening Outcomes)

| Suite / Check | Outcome | Notes |
| :--- | :--- | :--- |
| `.venv\Scripts\python.exe -m pytest -v` (Full Backend Suite) | **277 Passed, 18 Failed** (`27 warnings`) | All `30/30` Option A / release / RBAC / Stage 4 & 6 & 7 / cloud compatibility tests passed cleanly; `18` failures are pre-existing plain-HTTP LAN (`9`), local Ollama (`7`), and Phase 8 throttle (`2`) tests. |
| `npm --prefix frontend test` + `npm --prefix frontend run build` | **22 / 22 Passed + Build `exit 0`** | Verified `PortalPage` / `releasePortal` gating (`version`, `version_code >= 1`, `canDownloadReleaseAsset`, `isProductionSignedAndroidAsset`), `/admin` RBAC, and `tsc -b && vite build` (`1,701` modules). |
| `scripts/verify_android_signing.ps1` + `aapt2` + `apksigner` | **Passed (`exit 0`)** | Verified `81,564,080` bytes, file SHA-256 `6320B6A67CE0AFCA867D254F19B118CD67712C241C6CFE23D090EF98A6B30268`, cert `1CBFBB98...`, `v2`+`v3`, non-debug (`LastWriteTimeUtc 2026-12-03 10:57:28`, pre-Option-A JS). |
| Live Neon DB & Portal Read-Only Checks | **Verified against production** | Neon `release_policies` `0` rows (`version_code` migration pending next deploy); live `ai.hevikafunds.in` (`200`), `/admin` (`200`, `401` pre-login APIs), live `releases.json`/`manifest` serving Dec 2 `v1.0.0` metadata. |
| Live external APK upload, Render deploy, Neon write | **NOT EXECUTED** | Awaits physical testing, external hosting decision, and explicit user publishing approval. |

---

## 4. Remaining Option B Sequence (Future Self-Service Portal)
1. **Resolved in Option A:** Unified release admin auth under Stage 6 `hvk_adm_` RBAC + `admin_audit_logs`, added `version_code` column + strict publish validation, and hardened `PortalPage.tsx` signed badge & certificate thumbprint transparency.
2. **Add `release_versions` History & Lifecycle Table (Option B):** Track multi-version history and `draft -> approved -> published -> deprecated -> withdrawn` transitions for 1-click rollback.
3. **Provision Persistent Object Storage (Option B):** Stream APKs to Cloudflare R2 / S3 and verify SHA-256 + `apksigner` cert server-side before approval.
4. **Build Admin Portal "Releases" Tab (Option B):** Add UI for registering/uploading APKs, inspecting certificate fingerprints, approving drafts, publishing, and rolling back.
