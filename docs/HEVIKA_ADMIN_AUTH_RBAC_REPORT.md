# HEVIKA AI — Stage 6 Workstream B: Admin Authentication, Bootstrap & RBAC Report

**Date:** 2026-12-03  
**Milestone:** V2 Stabilization & Production Completion (`Stage 6 of 12`)  
**Primary Files:** [`admin_service.py`](file:///A:/New%20folder/backend/app/services/admin_service.py), [`admin.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/admin.py), [`config.py`](file:///A:/New%20folder/backend/app/config.py)

---

## 1. Privilege Separation & Session Model

- Dedicated `hvk_adm_<32B CSPRNG>` short-lived sessions (`ADMIN_SESSION_TTL_HOURS = 8`) stored hashed (`SHA-256`) in `admin_sessions`.
- Ordinary user sessions (`hevika_usr_...`) are explicitly rejected with `HTTP 403` on all `/api/v1/admin/*` endpoints.
- Every admin request verifies fail-closed in DB (`AdminService.authenticate_admin_session`): checks `admin_sessions.revoked_at IS NULL`, `admin_sessions.expires_at > now`, `admin_users.is_active == 1`, `users.status == 'active'`, and `admin_users.role in ROLE_PERMISSIONS`.
- Suspending or disabling a user automatically revokes both `user_sessions` and `admin_sessions`.
- Login uses constant-time `scrypt` verification + equal-CPU dummy hash (`_DUMMY_ADMIN_PASSWORD_HASH`) and dual sliding-window rate limiters (`8/60s` per IP and per normalized email).

---

## 2. Server-Side RBAC Permission Matrix

| Capability (`Permission Key`) | `super_admin` | `admin` | `support` | `viewer` |
| :--- | :--- | :--- | :--- | :--- |
| View dashboard (`dashboard:view`) | **Yes** | **Yes** | **Yes** | **Yes** |
| View users (`users:view`) | **Yes** | **Yes** | **Yes** | **Yes** |
| Suspend users (`users:suspend`) | **Yes** | **Yes** | No | No |
| View access codes (`codes:view`) | **Yes** | **Yes** | **Yes** (Read-Only) | No |
| Generate / regenerate codes (`codes:create`) | **Yes** | **Yes** | No | No |
| Revoke access codes (`codes:revoke`) | **Yes** | **Yes** | No | No |
| View devices (`devices:view`) | **Yes** | **Yes** | **Yes** | **Yes** |
| Revoke user devices (`devices:revoke`) | **Yes** | **Yes** | **Yes** (Non-Admin Users) | No |
| Revoke admin devices (`devices:revoke_any`) | **Yes** | No | No | No |
| Manage administrators (`admins:manage`) | **Yes** | No | No | No |
| View audit logs (`audit:view`) | **Yes** | **Yes** | **Limited** (Operational) | **Limited** (Summary) |
| View sensitive system/admin audits (`audit:view_sensitive`) | **Yes** | No | No | No |
| Change system settings (`settings:manage`) | **Yes** | No | No | No |

- **Anti-Escalation Guards:** Non-`super_admin` accounts receive `403` attempting `/admin/administrators` or `/admin/settings/*`; `admin` cannot suspend a `super_admin`; `super_admin` cannot demote/deactivate themselves or remove the last active `super_admin`.

---

## 3. Safe Bootstrap & Secret Hygiene

- Zero public admin registration endpoints; zero hardcoded default admin accounts.
- `POST /api/v1/admin/bootstrap` fails closed (`503`) unless `ADMIN_BOOTSTRAP_TOKEN` (`>= 24` chars) is explicitly configured in server environment variables; optionally pins `ADMIN_BOOTSTRAP_EMAIL`; permanently closes (`409`) once any row exists in `admin_users`.
- Bootstrap secrets, admin passwords, and tokens are never logged; [`logging.py`](file:///A:/New%20folder/backend/app/core/logging.py) scrubs `hvk_adm_*` tokens and `bootstrap_token` key-value pairs automatically.

---

## 4. Verification Classification

- **Implemented & Security Tested (`test_stage6_admin_and_access_codes.py`):** Verified fail-closed bootstrap (`503`/`403`/`201`/`409`), ordinary user `403`, viewer/support/admin privilege ceilings, device revocation session kill, user suspension session kill, expired & logged-out session `401`, and login `429` rate limit.
