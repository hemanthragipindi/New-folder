# HEVIKA AI — Stage 6 Workstream E & H: Admin API & Deployment Readiness Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 6 of 12`)

---

## 1. Versioned REST Endpoints (`/api/v1/`)

### Admin Endpoints ([`admin.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/admin.py))
- `GET /api/v1/admin/bootstrap/status` (Public boolean status only)
- `POST /api/v1/admin/bootstrap` (5/300s IP rate limit; requires deployment `ADMIN_BOOTSTRAP_TOKEN`)
- `POST /api/v1/admin/auth/login` (8/60s IP + email rate limit; issues `hvk_adm_` token)
- `GET /api/v1/admin/auth/me` (`require_admin_session`)
- `POST /api/v1/admin/auth/logout` (`require_admin_session`)
- `GET /api/v1/admin/dashboard` (`dashboard:view`)
- `GET /api/v1/admin/system/health` (`dashboard:view`)
- `PUT /api/v1/admin/settings/update-policy` (`settings:manage` — `super_admin`, 20/60s)
- `GET /api/v1/admin/users` (`users:view`)
- `GET /api/v1/admin/users/{user_id}` (`users:view`)
- `PATCH /api/v1/admin/users/{user_id}/status` (`users:suspend`, 30/60s)
- `GET /api/v1/admin/devices` (`devices:view`)
- `POST /api/v1/admin/devices/{device_id}/revoke` (`devices:revoke`, 30/60s)
- `POST /api/v1/admin/access-codes` (`codes:create`, 20/60s)
- `GET /api/v1/admin/access-codes` (`codes:view`)
- `GET /api/v1/admin/access-codes/{code_id}` (`codes:view`)
- `POST /api/v1/admin/access-codes/{code_id}/revoke` (`codes:revoke`, 30/60s)
- `POST /api/v1/admin/access-codes/{code_id}/regenerate` (`codes:create`, 20/60s)
- `GET /api/v1/admin/access-codes/{code_id}/redemptions` (`codes:view`)
- `GET /api/v1/admin/redemptions` (`codes:view`)
- `GET /api/v1/admin/entitlements` (`users:view`)
- `GET /api/v1/admin/administrators` (`admins:manage` — `super_admin`)
- `POST /api/v1/admin/administrators` (`admins:manage` — `super_admin`, 15/60s)
- `GET /api/v1/admin/audit-logs` (`audit:view`)

### User Endpoints ([`access_codes.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/access_codes.py))
- `POST /api/v1/access-codes/redeem` (`require_authenticated_user`, 6/60s IP + user rate limit)
- `GET /api/v1/entitlements/me` (`require_authenticated_user`)

---

## 2. Deployment Readiness Checklist (Local Complete — Not Deployed Yet)

- **CORS & Origins ([`config.py`](file:///A:/New%20folder/backend/app/config.py), [`render.yaml`](file:///A:/New%20folder/render.yaml)):** `https://ai.hevikafunds.in` is in `CLOUD_ALLOWED_ORIGINS` with `PATCH` in `CORSMiddleware` methods and `Strict-Transport-Security` active in Cloud Mode.
- **Cloud Prefix Allowlist ([`security.py`](file:///A:/New%20folder/backend/app/core/security.py)):** Added `/api/v1/admin/`, `/api/v1/access-codes/`, and `/api/v1/entitlements/` to `ALLOWED_CLOUD_PREFIXES`.
- **Required Render Backend Env Vars (Before Approval Deploy):**
  1. `ACCESS_CODE_PEPPER`: High-entropy 64-hex random string to pepper HMAC-SHA256 access code hashes in Neon.
  2. `ADMIN_BOOTSTRAP_TOKEN`: High-entropy >= 32-char secret set temporarily to run `POST /api/v1/admin/bootstrap`, then cleared or kept rotated once `super_admin` is created.
  3. `ADMIN_BOOTSTRAP_EMAIL`: Optional email pin for initial bootstrap account.
- **Shared Multi-Worker Note:** `render.yaml` launches `--workers 2`; in-memory `RateLimiter` enforces quotas per worker instance cleanly (Redis shared bucket noted for later high-scale hardening if needed).
