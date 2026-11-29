# HEVIKA AI — Phase 10 Module 2: Backend & API Security Hardening

**Document Version:** 1.0.0  
**Phase:** 10 (Security, Integration & Production Readiness)  
**Module:** 2 (Backend & API Security Hardening)  
**Date:** 2026-11-28  
**Status:** Completed & Verified  

---

## 1. Executive Summary

During Phase 10 Module 1 (Complete Project Audit), three critical backend architecture and security findings were identified in the HEVIKA AI ecosystem:
1. **`HVK-SEC-001` (High Severity)**: Unprotected cross-device synchronization endpoints (`/sync/pull`, `/sync/push`, `/sync/workflows`, `/sync/workflows/{id}/decision`) allowing unauthorized data extraction and remote execution without token verification.
2. **`HVK-NET-001` (Medium Severity)**: Discrepancy between FastAPI default loopback binding (`127.0.0.1`) and companion pairing advertising LAN IP addresses, leaving remote access uncontrolled if exposed to local networks.
3. **`HVK-SYS-001` (Medium Severity)**: Unhandled `PermissionError` [WinError 5] when encountering Windows system directories (such as `System Volume Information`), causing crashes in file traversal routines.

Module 2 has successfully resolved all three vulnerabilities without disrupting existing application features or breaking backwards compatibility with Phases 1 through 9.

---

## 2. Security Architecture & Threat Model

### 2.1 Defense-in-Depth Model

HEVIKA AI implements a multi-tier defense boundary:

```
[ Incoming HTTP Request ]
          │
          ▼
┌────────────────────────────────────────────────────────┐
│ Tier 1: Request Size Limiter Middleware                 │
│ Rejects payloads > 10 MB with HTTP 413                 │
└────────────────────────────────┬───────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────┐
│ Tier 2: LAN Security Boundary Middleware               │
│ - Loopback callers (127.0.0.1, ::1) allowed all routes │
│ - Remote LAN callers rejected (HTTP 403) unless LAN    │
│   Companion Access is explicitly toggled by user       │
│ - If LAN enabled, remote callers restricted ONLY to    │
│   approved companion routes (/pairing/*, /sync/*)      │
│ - Administrative desktop routes BLOCKED from network   │
└────────────────────────────────┬───────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────┐
│ Tier 3: Multi-Layer Sliding-Window Rate Limiter        │
│ - Public IP limits:                                    │
│   • /pairing/request: Max 5 attempts / 60 seconds      │
│   • /pairing/check: Max 60 polls / 60 seconds          │
│ - Authenticated Device Quota limits:                   │
│   • /sync/pull: Max 120 pulls / 60 seconds per device  │
│   • /sync/push: Max 120 pushes / 60 seconds per device │
│   • /sync/workflows: Max 60 views / 60s per device     │
│   • /sync/workflows/{id}/decision: Max 30 / 60s        │
└────────────────────────────────┬───────────────────────┘
                                 │
                                 ▼
┌────────────────────────────────────────────────────────┐
│ Tier 4: Cryptographic Device Authentication            │
│ - Mandatory Authorization: Bearer <token>              │
│ - SHA-256 hash lookup against SQLite paired_devices    │
│ - Active status verification (revoked = HTTP 401)      │
│ - Device identity spoofing prevention (HTTP 403)       │
│ - Capability-based permission gating (HTTP 403)        │
└────────────────────────────────┬───────────────────────┘
                                 │
                                 ▼
[ Protected Service Execution & Delta Sync Engine ]
```

---

## 3. Vulnerability Resolutions

### 3.1 `HVK-SEC-001`: Mandatory Cross-Device Bearer Authentication
- **Location**: [`A:/New folder/backend/app/api/v1/endpoints/cross_device.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/cross_device.py)
- **Implementation**:
  - Attached FastAPI dependency `get_authenticated_device` to `/sync/pull`, `/sync/push`, `/sync/workflows`, and `/sync/workflows/{approval_id}/decision`.
  - Client must submit `Authorization: Bearer <hvk_dev_token>`.
  - Token is hashed with SHA-256 and matched against `paired_devices.auth_token_hash`.
  - Rejection with `HTTP 401 Unauthorized` for missing, malformed, unknown, or revoked tokens.
  - Implemented `verify_device_ownership(auth_device, requested_device_id)` preventing Device A from querying or mutating data claiming Device B's identity (`HTTP 403 Forbidden`).
  - Gated remote workflow inspection behind `workflows_view` permission and decision submission behind `workflows_approve` permission.

### 3.2 `HVK-NET-001`: Controlled LAN Architecture & Route Allowlist
- **Location**: [`A:/New folder/backend/app/core/security.py`](file:///A:/New%20folder/backend/app/core/security.py), [`A:/New folder/backend/app/main.py`](file:///A:/New%20folder/backend/app/main.py)
- **Implementation**:
  - **Loopback by Default**: Backend binds to `127.0.0.1:8000`.
  - **Explicit User Opt-In**: Remote LAN connections require enabling `lan_companion_access` in `system_permissions` (managed via SQLite and desktop settings).
  - **Strict Allowlist**: Even when LAN access is enabled, remote callers may ONLY access:
    - `/api/v1/pairing/request`
    - `/api/v1/pairing/check/{session_id}`
    - `/api/v1/sync/*`
  - **Desktop Isolation**: All administrative, file management, process management, prompt engineering, and OS control endpoints strictly enforce loopback origin (`enforce_loopback_only`), returning `HTTP 403 Forbidden` if called from external IP addresses.
  - **Pairing Ceremony Advertising**: `DevicePairingService.start_pairing_session()` advertises `http://127.0.0.1:8000` unless LAN companion access is enabled, in which case verified local LAN IPs are included.

### 3.3 `HVK-SYS-001`: Robust File Permission Error Handling
- **Location**: [`A:/New folder/backend/app/services/windows_file_service.py`](file:///A:/New%20folder/backend/app/services/windows_file_service.py)
- **Implementation**:
  - `WindowsFileService.canonicalize_and_validate_path` wraps symlink traversal, `Path.resolve()`, and file existence checks in `try...except (PermissionError, OSError)`. Inaccessible paths cleanly return `(False, None, "Access denied: [error]")`.
  - `WindowsFileService.list_approved_directories` defensively wraps directory iteration in exception handlers, preventing crashes when encountering restricted system directories (e.g., `System Volume Information`, `$RECYCLE.BIN`).
  - `WindowsFileService.create_folder` wraps existence probes and directory creation in defensive handlers.

---

## 4. Cryptographic Token Lifecycle

1. **Generation**:
   - Device tokens are generated using cryptographically secure random bytes: `f"hvk_dev_{secrets.token_hex(24)}"`.
   - Single-use pairing confirmation tokens are generated via `secrets.token_urlsafe(32)`.
2. **Storage**:
   - Raw tokens are NEVER stored in plaintext in the database.
   - Only the SHA-256 digest (`hashlib.sha256(token.encode('utf-8')).hexdigest()`) is stored in `paired_devices.auth_token_hash`.
3. **Delivery**:
   - The token is delivered to the mobile client exactly once upon desktop user approval via `/pairing/check/{session_id}` and immediately purged from pairing session metadata.
4. **Revocation**:
   - Desktop user can revoke any paired device via `/pairing/devices/{device_id}`.
   - Status transitions to `revoked`. Revoked device tokens are rejected immediately on subsequent requests.

### 4.1 Token Expiration Architecture & Compensating Controls
- **Pairing Ceremony Expiration**: The pairing code and QR session have an explicit 10-minute TTL (`SESSION_TTL_SECONDS = 600`) and are marked `expired` automatically.
- **Issued Device Token Lifetime**: Once a companion device is authorized, issued bearer tokens intentionally do **not** feature an automatic time-to-live (TTL) expiration in the `paired_devices` table.
- **Security Design Rationale**: HEVIKA AI operates on a persistent device association paradigm (analogous to Bluetooth, KDE Connect, or Spotify Connect device pairings) where re-prompting the user to pair their primary mobile device every N days would disrupt passive offline synchronization and workflow notifications.
- **Compensating Security Controls**:
  1. *Instantaneous Revocation*: The desktop user has immediate one-click revocation power over any paired companion device via the Devices dashboard.
  2. *Cryptographic Digesting*: Raw tokens are never at rest in SQLite; only SHA-256 hashes are persisted.
  3. *Device Identity Binding*: Token validation verifies that the token owner matches the `device_id` in mutations, preventing cross-device impersonation.
  4. *Capability Revocation*: Individual permissions (`workflows_approve`, `workflows_view`, etc.) can be toggled off per device without re-pairing.
  5. *Activity Auditing*: The desktop records `last_seen_at` and observed `ip_address` on every authenticated request.

### 4.2 LAN Transport Layer Security Status (Unresolved Architecture Requirement)
> [!WARNING]
> **LAN Transport Security Limitation**:
> Transport Layer Security (HTTPS / TLS) is currently **NOT IMPLEMENTED** across local network connections.
> - Uvicorn currently binds over plain HTTP without an active SSL/TLS context (`SSL_KEYFILE` and `SSL_CERTFILE` are null in default configuration).
> - Pairing URLs advertise `http://{lan_ip}:8000`.
> - The Android mobile companion communicates via cleartext HTTP `fetch()` requests.
> - Consequently, Bearer tokens and synchronized data payloads are transmitted in unencrypted plaintext across the local Wi-Fi network.
> - Implementing local HTTPS requires generating a local Root CA on Windows and installing/trusting it within the Android user trust store, or using mutual TLS (mTLS). This remains a documented security limitation scheduled for production release hardening.

---

## 5. Summary of Modified and Created Files

| File | Status | Description |
| :--- | :--- | :--- |
| [`backend/app/core/security.py`](file:///A:/New%20folder/backend/app/core/security.py) | **Created** | Core security module: `RateLimiter`, `LANSecurityManager`, `get_authenticated_device`, `require_device_permission`, `verify_device_ownership`, `enforce_loopback_only`. |
| [`backend/app/api/v1/endpoints/cross_device.py`](file:///A:/New%20folder/backend/app/api/v1/endpoints/cross_device.py) | **Modified** | Hardened router with Bearer token authentication, device ownership validation, permission gating, loopback isolation, and rate limiters. |
| [`backend/app/services/windows_file_service.py`](file:///A:/New%20folder/backend/app/services/windows_file_service.py) | **Modified** | Resolved `HVK-SYS-001` with defensive `PermissionError` and `OSError` handlers across path validation and folder operations. |
| [`backend/app/services/device_pairing_service.py`](file:///A:/New%20folder/backend/app/services/device_pairing_service.py) | **Modified** | Dynamic URL generation based on LAN security settings; defaults to loopback. |
| [`backend/app/config.py`](file:///A:/New%20folder/backend/app/config.py) | **Modified** | Added security constants (`LAN_ACCESS_ENABLED`, `MAX_REQUEST_BODY_SIZE_BYTES = 10 MB`). |
| [`backend/app/main.py`](file:///A:/New%20folder/backend/app/main.py) | **Modified** | Registered request size limit middleware and LAN security middleware. |
| [`backend/tests/test_phase10_module2_security.py`](file:///A:/New%20folder/backend/tests/test_phase10_module2_security.py) | **Created** | 13 comprehensive automated security test cases covering authentication, spoofing, rate limiting, and permission errors. |
| [`backend/tests/run_security_tests.py`](file:///A:/New%20folder/backend/tests/run_security_tests.py) | **Created** | High-performance test runner executing the complete security test suite in milliseconds. |

---

## 6. Database Protection & Migration Integrity

- **Pre-Migration Backup Location**: [`A:/New folder/backend/data/backups/hevika_backup_phase10_module2_pre.db`](file:///A:/New%20folder/backend/data/backups/hevika_backup_phase10_module2_pre.db)
- **Backup Size**: 827,392 bytes
- **Integrity Check**: Pre-existing user data, conversations, memories, tasks, and pairing credentials remained intact throughout security changes.
