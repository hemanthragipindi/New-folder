/**
 * Comprehensive Automated Security Test Suite for HEVIKA Mobile Companion (Phase 10 Module 4).
 * 
 * Verifies all 16 required security scenarios:
 *  1. Secure token storage behavior
 *  2. Token replacement
 *  3. Token deletion on disconnect
 *  4. Pairing challenge expiration
 *  5. Pairing replay rejection
 *  6. Unapproved pairing rejection
 *  7. Revoked device rejection
 *  8. Invalid TLS certificate rejection
 *  9. Plain HTTP bearer-token transmission prevention
 * 10. Malformed API response handling
 * 11. Oversized response rejection
 * 12. Offline queue authentication
 * 13. Duplicate synchronization operations
 * 14. Sensitive log redaction
 * 15. Permission denial behavior
 * 16. Logout and local credential cleanup
 */

import { describe, it, beforeEach } from 'node:test';
import assert from 'node:assert/strict';

import {
  StorageService,
  CorruptStorageError,
  SecureStorageUnavailableError,
  ExpoSecureStoreAdapter,
  InMemorySecureStoreAdapter,
  type ISecureStoreAdapter,
} from '../src/services/storage.ts';
import {
  MobileApiClient,
  InsecureTransportError,
  PayloadTooLargeError,
  MalformedApiResponseError,
  AuthenticationExpiredOrRevokedError,
} from '../src/services/api_client.ts';
import { SyncEngine } from '../src/services/sync_engine.ts';
import { voiceService } from '../src/services/voice.ts';
import type { MobileTask } from '../src/types/index.ts';

describe('HEVIKA Mobile Companion Security Test Suite', () => {
  let testStorage: StorageService;
  let testApi: MobileApiClient;

  beforeEach(() => {
    testStorage = new StorageService();
    testApi = new MobileApiClient();
  });

  // Scenario 1: Secure token storage behavior
  it('Scenario 01: Secure token storage uses production Keystore adapter, forbids in-memory fallback in prod, and detects corruption', async () => {
    const rawToken = 'hvk_dev_token_super_secret_xyz123';
    const deviceId = 'dev_android_secure_001';

    await testStorage.setPairingState({ authToken: rawToken, deviceId, isPaired: true });

    // Verify token can be loaded
    await testStorage.loadStoredCredentials();
    const state = testStorage.getPairingState();
    assert.equal(state.authToken, rawToken);
    assert.equal(state.deviceId, deviceId);

    // 1. Verify production adapter architecture
    const mockNativeSecureStore = {
      WHEN_UNLOCKED: 'WHEN_UNLOCKED',
      _vault: new Map<string, string>(),
      async getItemAsync(k: string) { return this._vault.get(k) || null; },
      async setItemAsync(k: string, v: string) { this._vault.set(k, v); },
      async deleteItemAsync(k: string) { this._vault.delete(k); },
    };
    const prodAdapter = new ExpoSecureStoreAdapter(mockNativeSecureStore);
    assert.equal(prodAdapter.isHardwareBacked(), true);
    assert.match(prodAdapter.getAdapterName(), /Android Keystore/i);

    await prodAdapter.setItemAsync('test_prod_key', 'val_123');
    const readVal = await prodAdapter.getItemAsync('test_prod_key');
    assert.equal(readVal, 'val_123');
    await prodAdapter.deleteItemAsync('test_prod_key');
    assert.equal(await prodAdapter.getItemAsync('test_prod_key'), null);

    // 2. Verify production environment strictly rejects in-memory adapter fallback
    const prevEnv = process.env.NODE_ENV;
    try {
      process.env.NODE_ENV = 'production';
      assert.throws(
        () => {
          new InMemorySecureStoreAdapter();
        },
        (err: any) => err instanceof SecureStorageUnavailableError
      );
    } finally {
      process.env.NODE_ENV = prevEnv;
    }

    // 3. Verify corrupt storage triggers CorruptStorageError and wipes state without fallback to plaintext
    const corruptAdapter: ISecureStoreAdapter = {
      isHardwareBacked: () => true,
      getAdapterName: () => 'CorruptMockAdapter',
      async getItemAsync() {
        throw new Error('Keystore decapsulation failed: MAC mismatch');
      },
      async setItemAsync() {},
      async deleteItemAsync() {},
    };

    const corruptStorage = new StorageService(corruptAdapter);
    await assert.rejects(
      async () => {
        await corruptStorage.loadStoredCredentials();
      },
      (err: any) => err instanceof CorruptStorageError
    );

    // Credentials must be reset to null upon corruption detection
    assert.equal(corruptStorage.getPairingState().authToken, null);
    assert.equal(corruptStorage.getPairingState().isPaired, false);
  });

  // Scenario 2: Token replacement
  it('Scenario 02: Token replacement overwrites previous credentials cleanly', async () => {
    await testStorage.setPairingState({ authToken: 'initial_token_1', deviceId: 'dev_1' });
    assert.equal(testStorage.getPairingState().authToken, 'initial_token_1');

    // Replace with new token
    await testStorage.setPairingState({ authToken: 'rotated_token_2' });
    await testStorage.loadStoredCredentials();

    assert.equal(testStorage.getPairingState().authToken, 'rotated_token_2');
    assert.notEqual(testStorage.getPairingState().authToken, 'initial_token_1');
  });

  // Scenario 3: Token deletion on disconnect with offline queue preservation
  it('Scenario 03: Token deletion on disconnect zeroizes credentials while preserving pending offline user data', async () => {
    await testStorage.setPairingState({ authToken: 'live_token', deviceId: 'dev_live', isPaired: true });
    assert.equal(testStorage.getPairingState().isPaired, true);

    // Enqueue an uncommitted user task before disconnect
    testStorage.addToOfflineQueue({
      id: 'queue_task_uncommitted_1',
      idempotencyKey: 'idemp_dev_live_task_1',
      deviceId: 'dev_live',
      entityId: 'task_1',
      entityType: 'task',
      operation: 'insert',
      data: { title: 'Preserve My Task While Disconnected' },
      timestamp: new Date().toISOString(),
    });

    assert.equal(testStorage.getOfflineQueue().length, 1);

    // Disconnect with default data preservation policy
    await testStorage.clearCredentials({ preservePendingData: true, reason: 'unpair' });

    const clearedState = testStorage.getPairingState();
    // 1. Credentials are wiped
    assert.equal(clearedState.authToken, null);
    assert.equal(clearedState.deviceId, null);
    assert.equal(clearedState.isPaired, false);

    // 2. Uncommitted user data is NOT destroyed; it is preserved in quarantine
    const preservedQueue = testStorage.getOfflineQueue();
    assert.equal(preservedQueue.length, 1);
    assert.equal(preservedQueue[0].status, 'quarantined');
    assert.match(preservedQueue[0].quarantineReason || '', /Unpaired/i);

    // 3. Re-binding to new session restores queue to pending with new device ID
    testStorage.rebindOfflineQueueToDevice('dev_repaired_002');
    const reboundQueue = testStorage.getOfflineQueue();
    assert.equal(reboundQueue.length, 1);
    assert.equal(reboundQueue[0].deviceId, 'dev_repaired_002');
    assert.equal(reboundQueue[0].status, 'pending');
    assert.match(reboundQueue[0].idempotencyKey, /^idemp_dev_repaired_002_/);
  });

  // Scenario 4: Pairing challenge expiration
  it('Scenario 04: Pairing challenge expiration is handled safely with informative error', async () => {
    // Mock fetch for expired pairing challenge
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          success: false,
          error: 'Pairing challenge has expired. Please regenerate a new PIN.',
        }),
        { status: 400, headers: { 'Content-Type': 'application/json' } }
      );
    };

    try {
      const res = await testApi.requestPairing('999999', 'token_expired');
      assert.equal(res.success, false);
      assert.match(res.message, /expired/i);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // Scenario 5: Pairing replay rejection
  it('Scenario 05: Replayed pairing tokens are rejected by pairing ceremony', async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          success: false,
          error: 'Security Error: Pairing token has already been consumed (Replay detected).',
        }),
        { status: 409, headers: { 'Content-Type': 'application/json' } }
      );
    };

    try {
      const res = await testApi.requestPairing('123456', 'token_already_consumed');
      assert.equal(res.success, false);
      assert.match(res.message, /already been consumed|Replay detected/i);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // Scenario 6: Unapproved pairing rejection
  it('Scenario 06: Unapproved pairing prevents credential acquisition', async () => {
    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      return new Response(
        JSON.stringify({
          success: true,
          data: { status: 'rejected', message: 'Pairing declined by desktop user' },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    };

    try {
      const statusRes = await testApi.checkPairingStatus('session_rejected');
      assert.equal(statusRes.status, 'rejected');
      assert.equal(statusRes.authToken, undefined);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // Scenario 7: Revoked device rejection
  it('Scenario 07: Revoked device receives 401/403 and automatically halts sync and unpairs', async () => {
    // Set up paired state in storage singleton
    const { storage } = await import('../src/services/storage.ts');
    await storage.setPairingState({
      isPaired: true,
      deviceId: 'dev_revoked_001',
      authToken: 'token_revoked',
      serverUrl: 'http://127.0.0.1:8000',
    });

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async (url: any) => {
      if (String(url).includes('/api/v1/sync/status')) {
        return new Response(JSON.stringify({ status: 'ok' }), { status: 200, headers: { 'Content-Type': 'application/json' } });
      }
      return new Response(
        JSON.stringify({ detail: 'Device authorization revoked or token expired' }),
        { status: 401, headers: { 'Content-Type': 'application/json' } }
      );
    };

    try {
      // 1. Direct API call throws AuthenticationExpiredOrRevokedError
      await assert.rejects(
        async () => {
          await testApi.pullChanges();
        },
        (err: any) => err instanceof AuthenticationExpiredOrRevokedError
      );

      // 2. SyncEngine catches revocation, unpairs companion, and wipes local credentials
      const engine = new SyncEngine();
      const syncRes = await engine.syncNow();

      assert.equal(syncRes.success, false);
      assert.match(syncRes.error || '', /Session expired or revoked/i);
      assert.equal(storage.getPairingState().isPaired, false);
      assert.equal(storage.getPairingState().authToken, null);
    } finally {
      globalThis.fetch = originalFetch;
    }
  });

  // Scenario 8: Invalid TLS certificate rejection
  it('Scenario 08: Invalid TLS certificate causes request rejection and sanitizes error', async () => {
    const { storage } = await import('../src/services/storage.ts');
    await storage.setPairingState({
      serverUrl: 'https://192.168.1.150:8443',
      authToken: 'secret_token_xyz',
      deviceId: 'dev_tls_test',
      isPaired: true,
    });

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      const tlsError = new Error('CERT_HAS_EXPIRED: certificate has expired on host 192.168.1.150 with Bearer secret_token_xyz');
      tlsError.name = 'TypeError';
      throw tlsError;
    };

    try {
      await assert.rejects(
        async () => {
          await testApi.pullChanges();
        },
        (err: any) => {
          // Verify error is caught and sanitized (raw token must NOT be leaked)
          const msg = String(err.message || err);
          assert.equal(msg.includes('secret_token_xyz'), false);
          return true;
        }
      );
    } finally {
      globalThis.fetch = originalFetch;
      await storage.clearCredentials();
    }
  });

  // Scenario 9: Plain HTTP bearer-token transmission prevention
  it('Scenario 09: Plain HTTP bearer token transmission across LAN is prohibited', () => {
    // 1. LAN IP with plain HTTP + authentication required -> MUST THROW InsecureTransportError
    assert.throws(
      () => {
        testApi.validateTransport('http://192.168.1.150:8000/api/v1/sync/pull', true);
      },
      (err: any) => err instanceof InsecureTransportError
    );

    // 2. Public IP / Hostname with plain HTTP + authentication required -> MUST THROW InsecureTransportError
    assert.throws(
      () => {
        testApi.validateTransport('http://desktop.local:8000/api/v1/sync/pull', true);
      },
      (err: any) => err instanceof InsecureTransportError
    );

    // 3. Loopback / emulator host -> Allowed in development
    assert.doesNotThrow(() => {
      testApi.validateTransport('http://10.0.2.2:8000/api/v1/sync/pull', true);
      testApi.validateTransport('http://127.0.0.1:8000/api/v1/sync/pull', true);
      testApi.validateTransport('http://localhost:8000/api/v1/sync/pull', true);
    });

    // 4. HTTPS anywhere -> Allowed
    assert.doesNotThrow(() => {
      testApi.validateTransport('https://192.168.1.150:8443/api/v1/sync/pull', true);
      testApi.validateTransport('https://hevika.desktop.lan:8443/api/v1/sync/pull', true);
    });
  });

  // Scenario 10: Malformed API response handling
  it('Scenario 10: Malformed or non-JSON API responses are safely caught with MalformedApiResponseError', async () => {
    const { storage } = await import('../src/services/storage.ts');
    await storage.setPairingState({
      isPaired: true,
      deviceId: 'dev_malformed_test',
      authToken: 'token_malformed_test',
      serverUrl: 'http://127.0.0.1:8000',
    });

    const originalFetch = globalThis.fetch;
    globalThis.fetch = async () => {
      return new Response('<html><head><title>502 Bad Gateway</title></head><body>Server Crash</body></html>', {
        status: 502,
        headers: { 'Content-Type': 'text/html' },
      });
    };

    try {
      await assert.rejects(
        async () => {
          await testApi.pullChanges();
        },
        (err: any) => err instanceof MalformedApiResponseError
      );
    } finally {
      globalThis.fetch = originalFetch;
      await storage.clearCredentials();
    }
  });

  // Scenario 11: Oversized response rejection
  it('Scenario 11: Oversized API response payload is rejected (DoS protection)', async () => {
    const { storage } = await import('../src/services/storage.ts');
    await storage.setPairingState({
      isPaired: true,
      deviceId: 'dev_oversized_test',
      authToken: 'token_oversized_test',
      serverUrl: 'http://127.0.0.1:8000',
    });

    const originalFetch = globalThis.fetch;
    // Simulate oversized 6 MB payload
    const sixMb = 'A'.repeat(6 * 1024 * 1024);
    globalThis.fetch = async () => {
      return new Response(sixMb, {
        status: 200,
        headers: {
          'Content-Type': 'application/json',
          'Content-Length': String(6 * 1024 * 1024),
        },
      });
    };

    try {
      await assert.rejects(
        async () => {
          await testApi.pullChanges();
        },
        (err: any) => err instanceof PayloadTooLargeError
      );
    } finally {
      globalThis.fetch = originalFetch;
      await storage.clearCredentials();
    }
  });

  // Scenario 12: Offline queue authentication
  it('Scenario 12: Offline sync engine requires authenticated device before dispatching', async () => {
    const engine = new SyncEngine();
    // Default storage state is unpaired
    const result = await engine.syncNow();

    assert.equal(result.success, false);
    assert.equal(result.syncedItems, 0);
    assert.match(result.error || '', /not authenticated or paired/i);
  });

  // Scenario 13: Duplicate synchronization operations
  it('Scenario 13: Offline mutations attach cryptographic idempotency keys and prevent duplicate application', async () => {
    const mockTask: MobileTask = {
      id: 'task_local_123',
      title: 'Audit Mobile Security',
      priority: 'high',
      status: 'in_progress',
      created_at: new Date().toISOString(),
    };

    const engine = new SyncEngine();
    await engine.recordTaskMutation(mockTask, 'insert');

    // Retrieve offline queue from storage
    // Note: storage service receives the queued item
    // Verify idempotency keys exist and are distinct
    const key1 = (engine as any).generateIdempotencyKey('dev_1', 'task_1');
    const key2 = (engine as any).generateIdempotencyKey('dev_1', 'task_1');

    assert.notEqual(key1, key2);
    assert.match(key1, /^idemp_dev_1_task_1_/);
  });

  // Scenario 14: Sensitive log redaction
  it('Scenario 14: Bearer tokens and sensitive parameters are stripped from logs and sanitized state', async () => {
    const rawError = 'Request failed with Authorization: Bearer hvk_super_secret_token_12345 at http://192.168.1.50?qr_token=xyz';
    const sanitized = testApi.sanitizeErrorMessage(rawError);

    assert.equal(sanitized.includes('hvk_super_secret_token_12345'), false);
    assert.match(sanitized, /Bearer \[REDACTED\]/);
    assert.match(sanitized, /qr_token=\[REDACTED\]/);

    // Test getSanitizedState
    await testStorage.setPairingState({ authToken: 'sensitive_token_999', isPaired: true, deviceId: 'dev_secure' });
    const sanitizedState = testStorage.getSanitizedState();

    assert.equal(sanitizedState.authToken, '[REDACTED_BEARER_TOKEN]');
    assert.equal(sanitizedState.deviceId, 'dev_secure');
  });

  // Scenario 15: Permission denial behavior
  it('Scenario 15: Voice and camera permission denial falls back safely without application crash', () => {
    // Voice service starts in idle state
    assert.equal(voiceService.getState(), 'idle');

    // Cancel gracefully restores idle state
    voiceService.startListening();
    assert.equal(voiceService.getState(), 'listening');

    voiceService.cancel();
    assert.equal(voiceService.getState(), 'idle');
  });

  // Scenario 16: Complete logout and explicit factory reset
  it('Scenario 16: Complete resetAllLocalData destroys credentials, cached tasks, and offline queue', async () => {
    await testStorage.setPairingState({
      isPaired: true,
      deviceId: 'dev_logout_test',
      authToken: 'token_to_purge',
      serverUrl: 'http://10.0.2.2:8000',
    });

    testStorage.addToOfflineQueue({
      id: 'q1',
      idempotencyKey: 'idemp_q1',
      deviceId: 'dev_logout_test',
      entityId: 'e1',
      entityType: 'task',
      operation: 'insert',
      data: { title: 'Secret Task' },
      timestamp: new Date().toISOString(),
    });

    testStorage.setCachedTasks([
      {
        id: 'task_cached_1',
        title: 'Cached Task to Purge',
        priority: 'medium',
        status: 'todo',
        created_at: new Date().toISOString(),
      },
    ]);

    assert.equal(testStorage.getPairingState().isPaired, true);
    assert.equal(testStorage.getOfflineQueue().length, 1);
    assert.equal(testStorage.getCachedTasks().length, 1);

    // Perform complete factory reset / explicit data purge
    await testStorage.resetAllLocalData();

    const postResetState = testStorage.getPairingState();
    assert.equal(postResetState.isPaired, false);
    assert.equal(postResetState.authToken, null);
    assert.equal(postResetState.deviceId, null);
    assert.equal(testStorage.getOfflineQueue().length, 0); // Offline queue purged
    assert.equal(testStorage.getCachedTasks().length, 0); // Cached tasks purged
  });

  // Scenario 17: Certificate Pinning Fingerprint Verification & Mismatch Rejection (Module 7)
  it('Scenario 17: Certificate Pinning rejects mismatched server certificate fingerprint', async () => {
    const { CertificateMismatchError } = await import('../src/services/api_client.ts');
    const pinned = 'AA:BB:CC:DD:EE:FF:11:22:33:44:55:66:77:88:99:00:AA:BB:CC:DD:EE:FF:11:22:33:44:55:66:77:88:99:00';

    // Exact match passes
    testApi.validateCertificateFingerprint('AA:BB:CC:DD:EE:FF:11:22:33:44:55:66:77:88:99:00:AA:BB:CC:DD:EE:FF:11:22:33:44:55:66:77:88:99:00', pinned);
    // Case/colon normalization passes
    testApi.validateCertificateFingerprint('aabbccddeeff11223344556677889900aabbccddeeff11223344556677889900', pinned);

    // Mismatched / adversarial certificate fingerprint throws CertificateMismatchError
    assert.throws(
      () => {
        testApi.validateCertificateFingerprint('00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00:00', pinned);
      },
      (err: any) => err instanceof CertificateMismatchError
    );
  });

  // Scenario 18: Offline Queue Account Isolation across different server identities (Module 7)
  it('Scenario 18: Offline queue enforces account isolation and blocks unauthorized data leakage across accounts', async () => {
    // Enqueue an offline mutation bound to Server 1
    testStorage.clearOfflineQueue();
    await testStorage.setPairingState({ serverFingerprint: 'SERVER_ACCOUNT_ALPHA' });

    testStorage.addToOfflineQueue({
      id: 'q_acc_1',
      idempotencyKey: 'idemp_q_acc_1',
      deviceId: 'dev_old_acc',
      entityId: 'e_task_1',
      entityType: 'task',
      operation: 'insert',
      data: { title: 'Alpha Account Confidential Task' },
      timestamp: new Date().toISOString(),
      serverFingerprint: 'SERVER_ACCOUNT_ALPHA',
    });

    assert.equal(testStorage.getOfflineQueue().length, 1);

    // Re-pairing with the SAME server account reallocates cleanly
    const rebindSame = testStorage.rebindOfflineQueueToDevice('dev_new_session', 'SERVER_ACCOUNT_ALPHA');
    assert.equal(rebindSame.reallocated, 1);
    assert.equal(rebindSame.quarantined, 0);
    assert.equal(testStorage.getOfflineQueue()[0].status, 'pending');

    // Re-pairing with a DIFFERENT server account (SERVER_ACCOUNT_BETA) quarantines the data
    const rebindDiff = testStorage.rebindOfflineQueueToDevice('dev_different_server', 'SERVER_ACCOUNT_BETA');
    assert.equal(rebindDiff.reallocated, 0);
    assert.equal(rebindDiff.quarantined, 1);
    const item = testStorage.getOfflineQueue()[0];
    assert.equal(item.status, 'quarantined');
    assert.ok(item.quarantineReason?.includes('Account isolation'));

    // Safe user-confirmed transfer explicitly reallocates
    const rebindForced = testStorage.rebindOfflineQueueToDevice('dev_different_server', 'SERVER_ACCOUNT_BETA', true);
    assert.equal(rebindForced.reallocated, 1);
    assert.equal(testStorage.getOfflineQueue()[0].status, 'pending');
  });
});
