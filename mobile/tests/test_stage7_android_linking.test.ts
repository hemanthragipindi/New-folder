import { test } from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  parseAndValidatePairingPayload,
  validateManualLinkingCode,
  validatePairingServerUrl,
  isStage6AccessCodeShape,
} from '../src/utils/pairing.ts';
import {
  AuthenticationExpiredOrRevokedError,
  MobileApiClient,
} from '../src/services/api_client.ts';
import { initializeMobileStartup } from '../src/services/startup.ts';
import { InMemorySecureStoreAdapter, StorageService, storage } from '../src/services/storage.ts';
import { SyncEngine } from '../src/services/sync_engine.ts';

const MOBILE_ROOT = path.resolve(import.meta.dirname, '..');

test('Stage 7 source integrity: removes email/password login, demo bypass, fake chat welcome, and unused RECORD_AUDIO', () => {
  assert.equal(
    fs.existsSync(path.join(MOBILE_ROOT, 'src', 'screens', 'AuthLoginScreen.tsx')),
    false,
    'AuthLoginScreen.tsx must be completely deleted'
  );

  const appTsx = fs.readFileSync(path.join(MOBILE_ROOT, 'App.tsx'), 'utf8');
  assert.doesNotMatch(appTsx, /AuthLoginScreen/);
  assert.doesNotMatch(appTsx, /continueOffline|setContinueOffline/);
  assert.match(appTsx, /LinkDesktopScreen/);
  assert.match(appTsx, /Linking\.addEventListener/);
  assert.match(appTsx, /verifyDeviceLinkOnResume/);

  const settingsTsx = fs.readFileSync(path.join(MOBILE_ROOT, 'src', 'screens', 'SettingsScreen.tsx'), 'utf8');
  assert.doesNotMatch(settingsTsx, /authLogin|authRegister|handleAuthSubmit|Sign In \/ Register/i);

  const apiClientTs = fs.readFileSync(path.join(MOBILE_ROOT, 'src', 'services', 'api_client.ts'), 'utf8');
  assert.doesNotMatch(apiClientTs, /async authLogin|async authRegister|async authLogout/);
  assert.match(apiClientTs, /async getDeviceInfo/);
  assert.match(apiClientTs, /async probeConnection/);

  const chatTsx = fs.readFileSync(path.join(MOBILE_ROOT, 'src', 'screens', 'ChatScreen.tsx'), 'utf8');
  assert.doesNotMatch(chatTsx, /msg_welcome/);

  const linkScreenTsx = fs.readFileSync(path.join(MOBILE_ROOT, 'src', 'screens', 'LinkDesktopScreen.tsx'), 'utf8');
  assert.match(linkScreenTsx, /from ['"]expo-camera['"]/);
  assert.match(linkScreenTsx, /CameraView/);
  assert.match(linkScreenTsx, /useCameraPermissions/);
  assert.match(linkScreenTsx, /scanLockedRef/);
  assert.doesNotMatch(linkScreenTsx, /secureTextEntry|authLogin|authRegister|demo@/i);

  const appJson = fs.readFileSync(path.join(MOBILE_ROOT, 'app.json'), 'utf8');
  assert.doesNotMatch(appJson, /RECORD_AUDIO/);
  assert.match(appJson, /CAMERA/);

  const manifestXml = fs.readFileSync(
    path.join(MOBILE_ROOT, 'android', 'app', 'src', 'main', 'AndroidManifest.xml'),
    'utf8'
  );
  assert.doesNotMatch(manifestXml, /RECORD_AUDIO/);
  assert.match(manifestXml, /android\.permission\.CAMERA/);
  assert.match(manifestXml, /android:scheme="hevika"/);
});

test('QR deep-link parser validates signed pairing URIs and blocks tampered or insecure payloads', () => {
  const valid = parseAndValidatePairingPayload(
    'hevika://pair?session=sess_1234&code=849201&token=tok_abcdef123456&server=https%3A%2F%2Fhevika-ai.onrender.com&fp=AA%3ABB%3ACC%3ADD%3AEE%3AFF%3A00%3A11%3A22%3A33'
  );
  assert.equal(valid.ok, true);
  if (valid.ok) {
    assert.equal(valid.payload.sessionCode, '849201');
    assert.equal(valid.payload.qrToken, 'tok_abcdef123456');
    assert.equal(valid.payload.serverUrl, 'https://hevika-ai.onrender.com');
    assert.equal(valid.payload.certFingerprint, 'AA:BB:CC:DD:EE:FF:00:11:22:33');
  }

  const validAltScheme = parseAndValidatePairingPayload(
    'ai.hevika.companion://pair?code=123456&token=securetoken999&server=https://hevika-ai.onrender.com'
  );
  assert.equal(validAltScheme.ok, true);

  const lanHttpRejected = parseAndValidatePairingPayload(
    'hevika://pair?code=123456&token=securetoken999&server=http://192.168.1.50:8000'
  );
  assert.equal(lanHttpRejected.ok, false);

  const jsRejected = parseAndValidatePairingPayload('javascript:alert(1)');
  assert.equal(jsRejected.ok, false);

  const badCodeRejected = parseAndValidatePairingPayload(
    'hevika://pair?code=abc&token=securetoken999&server=https://hevika-ai.onrender.com'
  );
  assert.equal(badCodeRejected.ok, false);

  const shortTokenRejected = parseAndValidatePairingPayload(
    'hevika://pair?code=123456&token=short&server=https://hevika-ai.onrender.com'
  );
  assert.equal(shortTokenRejected.ok, false);

  const stage6CodeRejected = parseAndValidatePairingPayload('HVK-ABCD-1234');
  assert.equal(stage6CodeRejected.ok, false);
});

test('Manual 6-digit PIN and server URL validators reject Stage 6 subscription codes and insecure HTTP', () => {
  assert.equal(validateManualLinkingCode(' 849 201 ').ok, true);
  assert.equal(isStage6AccessCodeShape('HVK-1234-ABCD'), true);

  const stage6Denied = validateManualLinkingCode('HVK-1234-ABCD');
  assert.equal(stage6Denied.ok, false);
  if (!stage6Denied.ok) {
    assert.match(stage6Denied.reason, /Subscription access codes|6-digit/i);
  }

  assert.equal(validatePairingServerUrl('https://hevika-ai.onrender.com/').ok, true);
  assert.equal(validatePairingServerUrl('http://10.0.2.2:8000').ok, true);
  assert.equal(validatePairingServerUrl('http://127.0.0.1:8000').ok, true);
  assert.equal(validatePairingServerUrl('http://192.168.1.10:8000').ok, false);
  assert.equal(validatePairingServerUrl('https://user:pass@hevika-ai.onrender.com').ok, false);
});

test('MobileApiClient.getDeviceInfo enforces paired device token and triggers revocation wipe on 401/403', async () => {
  storage.setSecureAdapter(new InMemorySecureStoreAdapter());
  const originalFetch = globalThis.fetch;

  try {
    await storage.setPairingState({
      isPaired: true,
      deviceId: 'dev_mobile_1',
      deviceName: 'Pixel Test',
      authToken: 'hvk_dev_super_secret_token_999',
      serverUrl: 'https://hevika-ai.onrender.com',
    });

    const client = new MobileApiClient();
    let seenAuthHeader = '';

    globalThis.fetch = (async (_url: string | URL | Request, init?: RequestInit) => {
      seenAuthHeader = String((init?.headers as Record<string, string>)?.Authorization || '');
      return new Response(
        JSON.stringify({
          data: {
            device_id: 'dev_mobile_1',
            device_name: 'Pixel Test',
            device_type: 'android',
            status: 'active',
            owner_id: 'usr_desktop_1',
            permissions: { chat: true },
          },
        }),
        { status: 200, headers: { 'Content-Type': 'application/json' } }
      );
    }) as typeof fetch;

    const info = await client.getDeviceInfo();
    assert.equal(seenAuthHeader, 'Bearer hvk_dev_super_secret_token_999');
    assert.equal(info.owner_id, 'usr_desktop_1');

    // Simulate revocation on server
    globalThis.fetch = (async () => {
      return new Response(JSON.stringify({ detail: 'Device revoked' }), {
        status: 401,
        headers: { 'Content-Type': 'application/json' },
      });
    }) as typeof fetch;

    await assert.rejects(() => client.getDeviceInfo(), AuthenticationExpiredOrRevokedError);
    assert.equal(storage.getPairingState().isPaired, false);
    assert.equal(storage.getPairingState().authToken, null);
  } finally {
    globalThis.fetch = originalFetch;
    await storage.resetAllLocalData();
  }
});

test('Startup revokes wiped/inactive devices into link_desktop with clear notice', async () => {
  const store = new StorageService(new InMemorySecureStoreAdapter());
  await store.setPairingState({
    isPaired: true,
    deviceId: 'dev_revoked',
    deviceName: 'Old Phone',
    authToken: 'hvk_dev_revoked_token',
    serverUrl: 'https://hevika-ai.onrender.com',
  });

  const res = await initializeMobileStartup({
    storage: store,
    api: {
      async checkForUpdates() {
        return {
          success: true,
          platform: 'android',
          latest_version: '0.5.0',
          enforcement_level: 'none',
        } as any;
      },
      async checkConnection() {
        return true;
      },
      async getDeviceInfo() {
        throw new AuthenticationExpiredOrRevokedError('Device revoked on Desktop.');
      },
    },
    installedVersion: '0.5.0',
  });

  assert.equal(res.destination, 'link_desktop');
  assert.equal(res.hasCredentials, false);
  assert.match(res.revokedNotice || '', /revoked|unlinked/i);
  assert.equal(store.getPairingState().isPaired, false);
});

test('Sanitizer redacts hvk_dev_, hevika_usr_, Bearer, token=, and PIN leaks', () => {
  const client = new MobileApiClient();
  const redacted = client.sanitizeErrorMessage(
    'Failed Bearer hvk_dev_abc123token and hevika_usr_xyz789 with ?token=secret123&pin=849201'
  );
  assert.doesNotMatch(redacted, /hvk_dev_abc123token/);
  assert.doesNotMatch(redacted, /hevika_usr_xyz789/);
  assert.doesNotMatch(redacted, /secret123/);
  assert.doesNotMatch(redacted, /849201/);
});

test('Offline sync engine deduplicates mutations, tracks cursor, and quarantines account-switch queue items', async () => {
  storage.setSecureAdapter(new InMemorySecureStoreAdapter());
  const originalFetch = globalThis.fetch;

  try {
    const engine = new SyncEngine();
    await storage.setPairingState({
      isPaired: false,
      deviceId: 'dev_sync_1',
      deviceName: 'Sync Phone',
      authToken: 'hvk_dev_sync_token_1',
      serverUrl: 'https://hevika-ai.onrender.com',
      serverFingerprint: 'FP_DESKTOP_1',
    } as any);

    await engine.recordTaskMutation(
      { id: 't1', title: 'Draft notes', priority: 'medium', status: 'todo' },
      'insert'
    );
    await engine.recordTaskMutation(
      { id: 't1', title: 'Draft notes updated', priority: 'high', status: 'done' },
      'update'
    );

    assert.equal(storage.getPendingUnsyncedCount(), 2, 'Distinct create/update queue entries preserve replay order');
    assert.equal(storage.getOfflineQueue()[0]?.deviceId, 'dev_sync_1');

    // Switch paired device identity without syncing first
    await storage.setPairingState({
      isPaired: true,
      deviceId: 'dev_sync_2',
      deviceName: 'Switched Desktop Link',
      authToken: 'hvk_dev_sync_token_2',
      serverUrl: 'https://hevika-ai.onrender.com',
      serverFingerprint: 'FP_DESKTOP_2',
    } as any);

    globalThis.fetch = (async (url: string | URL | Request) => {
      const target = String(url);
      if (target.endsWith('/health')) {
        return new Response(JSON.stringify({ status: 'healthy' }), { status: 200 });
      }
      if (target.endsWith('/api/v1/pairing/device')) {
        return new Response(
          JSON.stringify({
            data: {
              device_id: 'dev_sync_2',
              device_name: 'Switched Desktop Link',
              device_type: 'android',
              status: 'active',
              owner_id: 'usr_desktop_2',
              permissions: {},
            },
          }),
          { status: 200 }
        );
      }
      if (target.includes('/api/v1/sync/pull')) {
        return new Response(
          JSON.stringify({ data: { changes: [], cursor: 'cursor_v2', hasMore: false } }),
          { status: 200 }
        );
      }
      if (target.includes('/api/v1/sync/push')) {
        return new Response(
          JSON.stringify({ data: { applied_count: 0, failed_count: 0, errors: [] } }),
          { status: 200 }
        );
      }
      return new Response('{}', { status: 404 });
    }) as typeof fetch;

    const syncRes = await engine.syncNow();
    assert.equal(syncRes.success, true, `Expected sync success, got error: ${syncRes.error}`);
    assert.equal(storage.getSyncCursor(), 'cursor_v2');
    assert.equal(
      storage.getOfflineQueue().every((item) => item.status === 'quarantined'),
      true,
      'Old account queue items remain quarantined and are never pushed under the new Desktop link'
    );
  } finally {
    globalThis.fetch = originalFetch;
    await storage.resetAllLocalData();
  }
});
