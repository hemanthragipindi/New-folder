import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import {
  StorageService,
  CorruptStorageError,
  type ISecureStoreAdapter,
} from '../src/services/storage.ts';
import { initializeMobileStartup } from '../src/services/startup.ts';

test('Android entry point registers root component main via index.ts', () => {
  const pkg = JSON.parse(
    fs.readFileSync(path.resolve('package.json'), 'utf8')
  );
  assert.equal(pkg.main, 'index.ts');

  const indexSrc = fs.readFileSync(path.resolve('index.ts'), 'utf8');
  assert.match(indexSrc, /registerRootComponent/);
  assert.match(indexSrc, /StartupErrorBoundary/);
  assert.match(indexSrc, /ErrorUtils/);
  assert.match(indexSrc, /unhandledrejection/);
});

test('First installation with no credentials opens cleanly to login without crashing', async () => {
  const store = new StorageService();
  const res = await initializeMobileStartup({
    storage: store,
    api: {
      async checkForUpdates() {
        return {
          success: true,
          platform: 'android',
          current_version: '0.5.0',
          latest_version: '0.5.0',
          minimum_supported_version: '0.5.0',
          release_published_at: '2026-12-01T00:00:00Z',
          mandatory_after: '2026-12-03T00:00:00Z',
          server_time_utc: '2026-12-01T12:00:00Z',
          hours_elapsed: 12,
          hours_remaining: 36,
          update_available: false,
          enforcement_level: 'none',
          mandatory_update: false,
          critical_security_update: false,
          withdrawn: false,
          verified: true,
          signed: true,
          portal_url: 'https://ai.hevikafunds.in',
          release_notes: [],
        };
      },
      async checkConnection() {
        return true;
      },
    },
    installedVersion: '0.5.0',
  });

  assert.equal(res.status, 'ready');
  assert.equal(res.destination, 'link_desktop');
  assert.equal(res.hasCredentials, false);
  assert.equal(res.isBackendReachable, true);
  assert.equal(res.storageWarning, null);
  assert.equal(res.cachedTaskCount, 0);
  assert.equal(res.cachedMessageCount, 0);
});

test('Offline startup and unreachable backend/update manifest never crash the app', async () => {
  const store = new StorageService();
  const res = await initializeMobileStartup({
    storage: store,
    api: {
      async checkForUpdates() {
        throw new Error('Network request failed: timeout connecting to hevika-ai.onrender.com Bearer secret_should_redact');
      },
      async checkConnection() {
        throw new Error('ECONNREFUSED');
      },
      sanitizeErrorMessage(msg: string) {
        return msg.replace(/Bearer\s+\S+/gi, 'Bearer [REDACTED]');
      },
    },
    installedVersion: '0.5.0',
  });

  assert.equal(res.status, 'ready');
  assert.equal(res.destination, 'link_desktop');
  assert.equal(res.isBackendReachable, false);
  assert.equal(res.updatePolicy, null);
  assert.ok(res.updateError);
  assert.doesNotMatch(res.updateError || '', /secret_should_redact/);
});

test('Existing stored Desktop-linked device routes directly to home even when offline', async () => {
  const store = new StorageService();
  await store.setPairingState({
    isPaired: true,
    deviceId: 'dev_123',
    deviceName: 'Pixel 9 Pro',
    authToken: 'hvk_dev_valid_mobile_token',
    serverUrl: 'https://hevika-ai.onrender.com',
  });

  const freshInstance = new StorageService((store as any).secureAdapter);
  const res = await initializeMobileStartup({
    storage: freshInstance,
    api: {
      async checkForUpdates() {
        throw new Error('Offline');
      },
      async checkConnection() {
        return false;
      },
    },
    installedVersion: '0.5.0',
  });

  assert.equal(res.status, 'ready');
  assert.equal(res.destination, 'home');
  assert.equal(res.hasCredentials, true);
  assert.equal(res.isBackendReachable, false);
});

test('Legacy stored cloudAccount alone cannot bypass Desktop linking', async () => {
  const store = new StorageService();
  await store.setCloudAccountState({
    token: 'hevika_usr_legacy_token',
    email: 'user@hevikafunds.in',
    displayName: 'HEVIKA User',
    userId: 'usr_123',
  });

  const freshInstance = new StorageService((store as any).secureAdapter);
  const res = await initializeMobileStartup({
    storage: freshInstance,
    api: {
      async checkForUpdates() {
        throw new Error('Offline');
      },
      async checkConnection() {
        return false;
      },
    },
    installedVersion: '0.5.0',
  });

  assert.equal(res.status, 'ready');
  assert.equal(res.destination, 'link_desktop');
  assert.equal(res.hasCredentials, false);
});

test('Corrupt SecureStore fails closed into recoverable link_desktop warning instead of crashing', async () => {
  const corruptAdapter: ISecureStoreAdapter = {
    isHardwareBacked: () => true,
    getAdapterName: () => 'MockKeystoreCorrupt',
    async getItemAsync() {
      throw new CorruptStorageError('KeyPermanentlyInvalidatedException');
    },
    async setItemAsync() {},
    async deleteItemAsync() {},
  };

  const store = new StorageService(corruptAdapter);
  const res = await initializeMobileStartup({
    storage: store,
    api: {
      async checkForUpdates() {
        throw new Error('Offline');
      },
      async checkConnection() {
        return false;
      },
    },
    installedVersion: '0.5.0',
  });

  assert.equal(res.status, 'ready');
  assert.equal(res.destination, 'link_desktop');
  assert.equal(res.hasCredentials, false);
  assert.match(res.storageWarning || '', /Corrupt/i);
});
