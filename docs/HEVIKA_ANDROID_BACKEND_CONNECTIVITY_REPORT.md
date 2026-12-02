# HEVIKA AI — Android Backend Connectivity & Live Cloud Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Backend Reachability, Pairing API Compatibility & Production Readiness  
**Workspace:** `mobile/src/services/api_client.ts`, `backend/app/api/v1/endpoints/cross_device.py`

---

## 1. Connectivity Architecture & Error Classification

[`MobileApiClient`](file:///A:/New%20folder/mobile/src/services/api_client.ts) was hardened to avoid false-positive online indicators and silent error swallowing:

- `probeConnection()` returns structured reachability state: `{ connected, status: 'connected' | 'unreachable' | 'invalid_response', detail? }`.
- Primary probe inspects `GET /health` expecting HTTP `200` with `{ "status": "healthy" }` (falling back cleanly to `/api/v1/sync/status` if needed for compatibility).
- Invalid payloads, non-JSON responses, TLS fingerprint mismatches, insecure plain HTTP across LAN, and timeouts (`DEFAULT_TIMEOUT_MS = 15000ms` for API calls, `4500ms` for probes) return distinct typed errors (`MalformedApiResponseError`, `CertificateMismatchError`, `InsecureTransportError`, `PayloadTooLargeError`, `AuthenticationExpiredOrRevokedError`).
- `GET /api/v1/pairing/device` (`getDeviceInfo()`) attaches the linked `hvk_dev_` token with `requiresAuth = true` and enforces revocation wipe (`storage.clearCredentials({ preservePendingData: true, reason: 'token_revoked' })`) if the server responds `401` or `403`.

---

## 2. Live Render Cloud Probe Observations (2026-12-03, Read-Only)

Direct HTTPS probes against `https://hevika-ai.onrender.com`:

| Endpoint | Live HTTP Status | Observed Payload / Diagnostic Finding |
| :--- | :--- | :--- |
| `GET /health` | `200 OK` | `{"status":"healthy","version":"0.4.0","environment":"production"}` (`uptime_seconds: 81439.61`) |
| `GET /api/v1/info` | `200 OK` | `{"product":"HEVIKA AI","version":"0.4.0","environment":"production"}` |
| `GET /api/v1/updates/check?platform=android&current_version=0.5.0` | `200 OK` | `{"latest_version":"0.5.0","enforcement_level":"none","size_bytes":60679903,"sha256":"3ADAC09B9A6F85AB4C19E6A0FD40997BF161BFF144CC832B3E4C14A3E9A79EB6","signature_thumbprint":null}` |
| `GET /api/v1/pairing/device` (unauth) | **`404 Not Found`** | Stage 7 backend additions (`/api/v1/pairing/device`, `/api/v1/pairing/cancel/{session_id}`, and `pairing_sessions.owner_id`) exist in local workspace `backend/` and have **NOT** been deployed to Render yet (deployment prohibited during Stage 7). |

> [!IMPORTANT]
> Because current un-redeployed Render returns `404` on `/api/v1/pairing/device`, `MobileApiClient.getDeviceInfo()` throws `MalformedApiResponseError` (NOT `AuthenticationExpiredOrRevokedError`) on `404`. Both [`startup.ts`](file:///A:/New%20folder/mobile/src/services/startup.ts) and [`App.tsx`](file:///A:/New%20folder/mobile/App.tsx) wipe credentials **strictly** on `AuthenticationExpiredOrRevokedError` (`401`/`403`), preventing false unpairing against older backend builds until Stage 8/12 deployment ships `/api/v1/pairing/device`.
