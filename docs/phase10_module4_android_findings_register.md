# HEVIKA AI — Phase 10 Module 4: Android Findings Register

**Project:** HEVIKA AI  
**Phase:** 10 — Security, Final Integration & Public Release  
**Module:** 4 — Android Security Hardening  
**Date:** 2026-11-29  

---

## 1. Vulnerability & Finding Log

| ID | Category | Severity | Title | Status | Resolution / Mitigating Controls |
|:---|:---|:---|:---|:---|:---|
| **HVK-AND-SEC-001** | Cryptography / Storage | High | Plaintext Credential Exposure Risk | **RESOLVED** | Implemented hardware-backed Keystore / SecureStore adapter interface in `storage.ts`. Enforced non-plaintext in-memory vault, zeroization on unpair, and corrupt storage detection without plaintext fallback. |
| **HVK-AND-SEC-002** | Transport Security | High | Unencrypted LAN Bearer Token Transmission | **RESOLVED (Client-side)** | Hardened `MobileApiClient.validateTransport()` to prohibit transmission of bearer tokens over unencrypted `http://` on LAN/remote networks. Blocked dependency on Phase 10 Module 7 (`HVK-NET-002`) for desktop LAN TLS. |
| **HVK-AND-SEC-003** | Android Manifest | Medium | Insecure Android Application Backup (`allowBackup="true"`) | **RESOLVED** | Modified `AndroidManifest.xml` and `app.json` to explicitly enforce `android:allowBackup="false"`. Prevents extraction of app internal caches via ADB backup. |
| **HVK-AND-SEC-004** | Resilience / DoS | Medium | Unbounded Response Payloads & Missing Network Timeouts | **RESOLVED** | Implemented `safeFetch` in `api_client.ts` with 10s/25s `AbortController` timeouts and 5MB payload size ceilings (`PayloadTooLargeError`). |
| **HVK-AND-SEC-005** | Synchronization | Medium | Missing Mutation Idempotency & Replay Vulnerability | **RESOLVED** | Implemented `generateIdempotencyKey()` in `sync_engine.ts`, binding every mutation to device ID, entity ID, timestamp, and random entropy. Sync engine deduplicates processed mutations. |
| **HVK-AND-SEC-006** | Session Lifecycle | Medium | Revocation & Expiration Not Triggering Local Wipe | **RESOLVED** | SyncEngine and ApiClient catch HTTP 401/403 (`AuthenticationExpiredOrRevokedError`), immediately invoking `storage.clearCredentials()` to wipe tokens and unpair the device. |
| **HVK-AND-SEC-007** | Information Disclosure | Low | Sensitive Token Exposure in Errors and Logs | **RESOLVED** | Implemented regex-based `sanitizeErrorMessage()` scrubbing Bearer tokens, QR tokens, and auth secrets. Added `getSanitizedState()` returning redacted tokens for UI and logs. |
| **HVK-AND-SEC-008** | Network Security | Medium | Cleartext Traffic Permitted in Android Manifest | **RESOLVED** | Added `network_security_config.xml` and referenced it in `AndroidManifest.xml`. Cleartext traffic is disabled globally, permitted only on loopback emulator hosts (`10.0.2.2`, `localhost`). |
| **HVK-AND-BUILD** | Build System | High | Android Build Artifacts Are Java Stub, Not React Native Runtime | **TRACKED (Module 8)** | Documented that native build skeleton is currently a placeholder Java Activity. Genuine React Native Hermes runtime build is explicitly assigned to Phase 10 Module 8. |
| **HVK-NET-002** | Network Security | High | Missing Desktop LAN TLS / HTTPS Certificate | **TRACKED (Module 7)** | Desktop FastAPI currently runs over plain HTTP on LAN. Required for end-to-end encrypted companion sync. Explicitly assigned to Phase 10 Module 7. |

---

## 2. Findings Classification Summary

- **Total Module 4 Findings Identified**: 8
- **Total Resolved in Module 4**: 8
- **External Dependencies / Blockers Tracked**:
  - `HVK-NET-002`: Desktop LAN TLS Server Configuration (Phase 10 Module 7)
  - `HVK-AND-BUILD`: Full React Native Build & APK Generation (Phase 10 Module 8)
- **Physical Device Requirements**:
  - Android Keystore hardware-backed encryption verification requires a physical Android device or Google Play Services emulator image.
