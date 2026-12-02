# HEVIKA AI — Android Companion Synchronization & Offline Queue Report (Stage 7)

**Milestone:** V2 Stabilization & Production Completion  
**Stage:** Stage 7 — Delta Sync, Device Authorization Verification & Account Isolation  
**Files:** [`sync_engine.ts`](file:///A:/New%20folder/mobile/src/services/sync_engine.ts), [`storage.ts`](file:///A:/New%20folder/mobile/src/services/storage.ts), [`cross_device_sync_service.py`](file:///A:/New%20folder/backend/app/services/cross_device_sync_service.py)

---

## 1. Synchronization Pipeline Overview

[`SyncEngine.syncNow()`](file:///A:/New%20folder/mobile/src/services/sync_engine.ts) executes an ordered 5-phase sequence:

1. **Local Credential Gate**: Verifies `pairingState.isPaired`, `pairingState.authToken`, and `pairingState.deviceId`. Unlinked devices abort cleanly without network traffic.
2. **Reachability & Active-Link Verification (Stage 7 Addition)**:
   - Calls `mobileApi.checkConnection()` (`probeConnection()`).
   - Calls `await mobileApi.getDeviceInfo()` (`GET /api/v1/pairing/device`). If the Desktop user revoked the device since the last sync, `AuthenticationExpiredOrRevokedError` triggers immediate credential wipe (`clearCredentials({ preservePendingData: true, reason: 'token_revoked' })`), resets `syncCursor` to `null`, and halts outbound sync while preserving queued local edits safely in quarantine.
3. **Offline Queue Quarantine & Push (`POST /api/v1/sync/push`)**:
   - Invokes `storage.rebindOfflineQueueToDevice(pairingState.deviceId, serverFingerprint)` prior to pushing.
   - Mutations created under a different `serverFingerprint` transition cleanly to `status = 'quarantined'` and are **never** flushed to a newly linked Desktop account without explicit user transfer confirmation.
   - Each mutation carries an `idempotencyKey` (`idemp_<deviceId>_<entityId>_...`), preventing replay duplication in `processedIdempotencyKeys` and backend sync tables.
4. **Incremental Cursor Pull (`GET /api/v1/sync/pull?device_id=...&since=...`)**:
   - Applies task (`create`/`update`/`delete`), message (`add`/`delete`), and conversation deltas to local cache, updating `syncCursor`.
5. **Timestamp Update**: Stores `lastSyncAt` in SecureStore metadata (`hevika_pairing_meta`).

---

## 2. Account & Storage Isolation

- `StorageService.clearAccountSessionData()` now calls `clearCredentials({ preservePendingData: false, reason: 'logout' })`, erasing all device keys, caches, cursor state, and pending queue items cleanly on intentional unlink/logout (`SettingsScreen.tsx` -> **Unlink Device** / **Erase All Local Data**).
- Revocation during background sync (`token_revoked`) clears credentials while retaining quarantined pending items (`preservePendingData: true`) for integrity and auditability.
- Verified across [`test_stage7_android_linking.test.ts`](file:///A:/New%20folder/mobile/tests/test_stage7_android_linking.test.ts), [`test_stage5_integration.test.ts`](file:///A:/New%20folder/mobile/tests/test_stage5_integration.test.ts), and [`test_android_security.test.ts`](file:///A:/New%20folder/mobile/tests/test_android_security.test.ts) (`39/39` mobile tests passed).
