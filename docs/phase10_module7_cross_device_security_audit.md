# HEVIKA AI — Phase 10 Module 7: Cross-Device Security Audit

## Executive Summary
This audit reviews the communication, pairing, authentication, and synchronization architecture between the HEVIKA Windows Desktop sovereign node and the Android mobile companion. It resolves critical architectural vulnerability `HVK-NET-002` (Desktop LAN TLS & unencrypted bearer token exposure).

---

## 1. Scope of Audit
- `backend/app/api/v1/endpoints/cross_device.py` (Pairing & Sync routes)
- `backend/app/core/security.py` (Transport security, Bearer auth, loopback isolation, rate limiting)
- `backend/app/services/device_pairing_service.py` (Pairing ceremony, token issuance, rotation, revocation)
- `backend/app/services/lan_tls_service.py` (X.509 certificate generation, SHA-256 fingerprinting, SSLContext)
- `backend/app/services/cross_device_sync_service.py` (Two-way delta ledger, idempotency, conflict resolution)
- `mobile/src/services/api_client.ts` (Certificate pinning, transport checks, DoS limits)
- `mobile/src/services/storage.ts` (Keystore token storage, offline queue quarantine, account isolation)
- `mobile/src/services/sync_engine.ts` (Bi-directional delta synchronization, unpair handling)

---

## 2. Findings & Resolutions

### HVK-NET-002: Unencrypted Bearer Token Transmission Across LAN
- **Risk**: Remote companion devices transmitting bearer tokens over unencrypted HTTP across local Wi-Fi were vulnerable to packet interception.
- **Resolution**:
  - Implemented `LanTlsService` generating sovereign 2048-bit RSA self-signed certificates bound to Windows hostname and local IP.
  - Server-side transport security check in `get_authenticated_device()`: Any remote non-loopback request presenting a Bearer token over unencrypted HTTP is rejected with `HTTP 403 Forbidden`.
  - Android client-side validation in `api_client.ts`: Rejects non-loopback HTTP with `InsecureTransportError`.

### HVK-AUTH-005: Certificate Pinning & Spoofing Defense
- **Risk**: Blindly trusting self-signed certificates on Android could permit Man-in-the-Middle (MitM) attacks by malicious network devices.
- **Resolution**:
  - SHA-256 fingerprint computed and embedded in pairing ceremony payload and QR code (`hevika://pair?...&fp=<FINGERPRINT>`).
  - Android client pins the desktop certificate fingerprint upon pairing.
  - `MobileApiClient.validateCertificateFingerprint()` verifies certificate identity; mismatched certificates raise `CertificateMismatchError` and terminate connection.

### HVK-SYNC-004: Offline Queue Cross-Account Data Leakage
- **Risk**: `rebindOfflineQueueToDevice(newDeviceId)` previously rebound all offline mutations blindly to whatever device paired next, which could leak offline tasks to another desktop account.
- **Resolution**:
  - Offline queue items are tagged with `serverFingerprint`.
  - Re-pairing verifies whether the new session matches the origin server fingerprint.
  - Mismatched sessions keep mutations safely in `quarantined` status, preventing automatic cross-account sync without explicit user transfer.
