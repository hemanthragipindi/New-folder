# HEVIKA AI — Phase 10 Module 7: Sync Security & Account Isolation Implementation

## Overview
This document details the synchronization hardening, token lifecycle management, and offline queue account isolation implemented for the cross-device integration layer.

---

## 1. Device Token Lifecycle
- **Token Format**: High-entropy 48-hex character bearer tokens (`hvk_dev_<hex24>`).
- **Server-Side Storage**: Raw tokens are never stored in SQLite; only SHA-256 cryptographic hashes (`auth_token_hash`) are persisted.
- **Single-Use Delivery**: Delivered exactly once to mobile companion via `GET /api/v1/pairing/check/{session_id}` and immediately purged from pairing session metadata.
- **Token Rotation**: Endpoint `POST /api/v1/pairing/rotate_token` allows active companion devices to rotate bearer tokens, invalidating the previous token hash and generating a new token.
- **Immediate Revocation**: `DELETE /api/v1/pairing/devices/{device_id}` immediately marks device status as `revoked`. Revoked tokens are rejected with `HTTP 401 Unauthorized` on all subsequent requests.

---

## 2. Device Ownership Verification
- In `verify_device_ownership(auth_device, claimed_device_id)`:
  - If a sync request contains a `device_id`, it must strictly match `auth_device['id']`.
  - Mismatches are rejected with `HTTP 403 Forbidden`, preventing Device A from poisoning or reading records belonging to Device B.

---

## 3. Offline Queue Account Isolation
- In [mobile/src/services/storage.ts](file:///A:/New%20folder/mobile/src/services/storage.ts) `rebindOfflineQueueToDevice`:
  - Each `OfflineSyncQueueItem` is tagged with `serverFingerprint`.
  - Upon pairing with a desktop node, `rebindOfflineQueueToDevice(newDeviceId, currentServerFingerprint)` checks whether the items originated from the same server.
  - If the server fingerprint matches, items are set to `pending` and eligible for push.
  - If the server fingerprint differs, items remain safely in `quarantined` state with `Account isolation: Item belongs to previous server account`, preventing automatic leakage into a different account.
  - User can authorize explicit transfer via `forceTransfer: true`.
