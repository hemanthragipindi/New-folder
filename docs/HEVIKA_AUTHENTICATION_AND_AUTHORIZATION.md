# HEVIKA AI — Authentication, Authorization & Endpoint Inventory (Stage 4)

**Milestone:** V2 Stabilization & Production Completion  
**Date:** 2026-12-02  
**Primary Focus:** `H-033` (`primary_user` fallback elimination & tenant isolation) and complete 173-route security classification.

---

## 1. Authentication Architecture (`auth_service.py` & `auth.py`)

- **Password Hashing (`hash_password`):** `hashlib.scrypt(..., n=16384, r=8, p=1, dklen=64)` with 16-byte CSPRNG salt and `hmac.compare_digest` verification; password length bounded to `8..128` chars (non-whitespace enforced).
- **Sessions & Tokens:** Opaque DB-backed tokens (`hevika_usr_<32B urlsafe>` stored as SHA-256 hash in `user_sessions.token_hash`, 30-day TTL; paired device tokens `hvk_dev_<24B hex>` stored as SHA-256 hash in `paired_devices.auth_token_hash`). No JWT library is used.
- **Stage 4 Auth Fixes Implemented:**
  1. Added constant dummy `scrypt` check on unknown-email login attempts to equalize CPU timing (`_DUMMY_PASSWORD_HASH`).
  2. Handled concurrent duplicate registration `IntegrityError` cleanly without HTTP 500 tracebacks.
  3. Joined `registered_devices` in `authenticate_session` so revoking a user device (`revoked_at IS NOT NULL`) invalidates its sessions immediately.
  4. Added `resolve_local_or_authenticated_user`: explicitly invalid/expired tokens always return `401`; unauthenticated requests in Cloud/Production deployments or from non-loopback hosts always return `401` (zero anonymous `primary_user` fallback in Cloud Mode); local loopback desktop resolves cleanly to `"primary_user"` (never `None`).
  5. Preserved HVK-NET-002 LAN HTTPS enforcement while ignoring spoofed `X-Forwarded-Proto: https` outside managed cloud deployments.

---

## 2. Pairing & Admin Update Authorization

- **Single-Time Pairing Token Delivery (`H-023` / Cross-Device):** `DevicePairingService.check_pairing_status` now strips `auth_token` from `pairing_sessions.client_metadata_json` and transitions status to `'completed'` after the first delivery.
- **Fail-Closed Device Capabilities:** `/api/v1/sync/workflows` and `/api/v1/sync/workflows/{approval_id}/decision` now default `workflows_view` and `workflows_approve` to `False` (`cross_device.py`), bind `approval_id` to the `confirmation_token` record (`cross_device_sync_service.py`), and rate-limit `/pairing/rotate_token` (`10/60s`).
- **Update Administration (`updates.py`):** Rate-limited `GET /api/v1/updates/admin/policies` (`20/60s`), rejected invalid Bearer tokens with `401` (`get_optional_valid_or_401_user`), and enforced `https://` on release distribution URLs. Full `/admin` RBAC (`H-031`) remains scheduled for Stage 6.

---

## 3. Complete Endpoint Classification Matrix (173 HTTP Routes, 0 WebSockets)

| Endpoint Group (`file`) | Count | Exposure Class | Auth & Ownership Control Enforced | Rate Limit |
| :--- | ---: | :--- | :--- | :--- |
| Root & Health (`/`, `/health`, `/api/v1/health`, `/favicon.ico`) | 4 | **Public** | None (read-only liveness JSON) | Global middleware |
| Internal Sidecar Shutdown (`/_internal/shutdown`) | 1 | **Internal Loopback** | Loopback IP check + constant-time `HEVIKA_SIDECAR_SHUTDOWN_TOKEN` | Loopback only |
| System Info (`/api/v1/info`) | 1 | **Public** | Read-only non-secret product metadata | Global |
| Auth Public (`/auth/register`, `/auth/login`) | 2 | **Public** | `scrypt` + normalized email validation | `10/60s`, `15/60s` IP |
| Auth Account (`/auth/me`, `/logout`, `/devices*`, `/sessions*`) | 7 | **Resource Owner** | `require_authenticated_user` + `user_id` DB filter | Inherits app controls |
| Updates Public (`/updates/manifest`, `/updates/check`) | 2 | **Public** | Read-only manifest evaluation | Global |
| Updates Admin (`/updates/admin/*`) | 4 | **Administrator** | `require_update_admin` (`X-Admin-Secret` or `UPDATE_ADMIN_EMAILS`) | `20/60s`–`30/60s` IP |
| AI Status & Read-Only Models (`/ai/status`, `/ai/models*`) | 3 | **Public** | Read-only status; `inspect_auth_header` validates token | Global |
| AI Model Pull (`/ai/models/pull`) | 1 | **Internal Loopback** | `enforce_loopback_only` + blocked (`403`) in Cloud Mode | Loopback only |
| AI Conversations & Chat (`/ai/conversations*`, `/ai/chat*`, `/chat*`) | 8 | **Authenticated User (Cloud) / Loopback Local** | `resolve_local_or_authenticated_user` (`401` unauth in Cloud, strict `owner_id` check; zero cross-user IDOR) | `30/60s` on `/chat*` |
| Voice Intelligence (`/api/v1/voice/*`) | 18 | **Authenticated User (Cloud) / Loopback Local** | Router `resolve_local_or_authenticated_user` + `voice_limiter` (`30–45/60s`) on STT/TTS/Interact | `30–45/60s` IP |
| Personal Intelligence (`/api/v1/personal/*`) | 42 | **Authenticated User (Cloud) / Resource Owner (Memory/Export/Purge)** | Router `resolve_local_or_authenticated_user` (`401` in Cloud) + `owner_id` memory/purge isolation | Global |
| Pairing Admin (`/pairing/start|pending|approve|devices*`) | 5 | **Internal Loopback** | `enforce_loopback_only` | Loopback only |
| Pairing Client (`/pairing/request`, `/pairing/check/*`) | 2 | **Public / Single-Use Code** | Session code/QR match + single-time token purge | `5/60s`, `60/60s` IP |
| Pairing Token Rotation (`/pairing/rotate_token`) | 1 | **Authenticated Device** | `get_authenticated_device` (`HVK-NET-002` TLS) | `10/60s` device |
| Cross-Device Sync & Workflows (`/sync/*`) | 5 | **Authenticated Device / Loopback Status** | `get_authenticated_device` + `verify_device_ownership` + fail-closed `workflows_*` caps | `30–120/60s` dev |
| System OS & Permissions (`/api/v1/system/*`) | 26 | **Internal Loopback Only** | Router `enforce_loopback_only` + removed `/system/permissions` & `/telemetry` from `ALLOWED_CLOUD_PREFIXES` | Loopback only |
| Autonomous Workflows (`/api/v1/workflows/*`) | 19 | **Internal Loopback Only** | Router `enforce_loopback_only` + atomic single-use `confirmation_token` | Loopback only |
| Assistant & Performance (`/assistant/*`, `/performance/*`) | 22 | **Local Host Controls** | `/performance/*` removed from `ALLOWED_CLOUD_PREFIXES` (blocked on Cloud/LAN) | Loopback / Local |
