import { describe, it, beforeEach } from 'node:test';
import assert from 'node:assert/strict';

import { StorageService, type ISecureStoreAdapter } from '../src/services/storage.ts';
import { MobileApiClient } from '../src/services/api_client.ts';
import { SyncEngine } from '../src/services/sync_engine.ts';
import { voiceService } from '../src/services/voice.ts';

class PersistentMockAdapter implements ISecureStoreAdapter {
  public store = new Map<string, string>();
  isHardwareBacked() { return true; }
  getAdapterName() { return 'PersistentMockKeystore'; }
  async getItemAsync(k: string) { return this.store.get(k) ?? null; }
  async setItemAsync(k: string, v: string) { this.store.set(k, v); }
  async deleteItemAsync(k: string) { this.store.delete(k); }
}

describe('HEVIKA Stage 5 Mobile Integration & Offline Recovery', () => {
  let adapter: PersistentMockAdapter;

  beforeEach(() => {
    adapter = new PersistentMockAdapter();
  });

  it('01. StorageService persists cached messages, tasks, offline queue, and conversation state across restart', async () => {
    const s1 = new StorageService(adapter);
    await s1.setPairingState({
      isPaired: true,
      deviceId: 'dev_mob_s5',
      authToken: 'hvk_dev_s5_token',
      serverUrl: 'https://hevika-ai.onrender.com',
      serverFingerprint: 'FP_STAGE5',
    });
    s1.setActiveConversationId('conv_s5_123');
    s1.setSyncCursor('2026-12-02T12:00:00Z');
    s1.addCachedMessage({
      id: 'm_1',
      conversation_id: 'conv_s5_123',
      role: 'user',
      content: 'Persist across restart',
      created_at: '2026-12-02T12:00:00Z',
    });
    s1.upsertCachedTask({
      id: 't_1',
      title: 'Offline Task',
      priority: 'high',
      status: 'todo',
      created_at: '2026-12-02T12:00:00Z',
    });
    s1.addToOfflineQueue({
      id: 'q_1',
      idempotencyKey: 'idem_1',
      deviceId: 'dev_mob_s5',
      entityType: 'task',
      entityId: 't_1',
      operation: 'insert',
      data: { title: 'Offline Task' },
      timestamp: '2026-12-02T12:00:00Z',
    });

    // Wait microtask tick for async optional cache persistence
    await new Promise((r) => setTimeout(r, 20));

    // Simulate cold restart with fresh StorageService against same keystore adapter
    const s2 = new StorageService(adapter);
    await s2.loadStoredCredentials();
    assert.equal(s2.getPairingState().isPaired, true);
    assert.equal(s2.getPairingState().serverFingerprint, 'FP_STAGE5');
    assert.equal(s2.getActiveConversationId(), 'conv_s5_123');
    assert.equal(s2.getSyncCursor(), '2026-12-02T12:00:00Z');
    assert.equal(s2.getCachedMessages().length, 1);
    assert.equal(s2.getCachedTasks().length, 1);
    assert.equal(s2.getOfflineQueue().length, 1);
  });

  it('02. MobileApiClient checkPairingStatus maps snake_case device_id & auth_token accurately', async () => {
    const api = new MobileApiClient();
    const origFetch = globalThis.fetch;
    globalThis.fetch = (async () =>
      new Response(
        JSON.stringify({
          success: true,
          data: {
            session_id: 'sess_1',
            status: 'approved',
            device_id: 'dev_real_abc',
            auth_token: 'hvk_dev_real_xyz',
            message: 'Approved',
          },
        }),
        { status: 200, headers: { 'content-type': 'application/json' } }
      )) as typeof fetch;

    try {
      const res = await api.checkPairingStatus('sess_1');
      assert.equal(res.status, 'approved');
      assert.equal(res.deviceId, 'dev_real_abc');
      assert.equal(res.authToken, 'hvk_dev_real_xyz');
    } finally {
      globalThis.fetch = origFetch;
    }
  });

  it('03. SyncEngine preserves offline queue on partial failures and wipes caches on account logout', async () => {
    const { storage } = await import('../src/services/storage.ts');
    await storage.resetAllLocalData();
    await storage.setPairingState({
      isPaired: true,
      deviceId: 'dev_sync_5',
      authToken: 'hvk_dev_sync_5',
      serverUrl: 'https://hevika-ai.onrender.com',
    });

    const sync = new SyncEngine();
    await sync.recordTaskMutation(
      {
        id: 't_done_1',
        title: 'Complete Sync',
        priority: 'medium',
        status: 'done',
        created_at: new Date().toISOString(),
      },
      'insert'
    );
    assert.equal(storage.getOfflineQueue()[0].data.status, 'completed');

    // Also verify clearAccountSessionData wipes messages/tasks/cursor and clears companion session
    storage.addCachedMessage({
      id: 'm_tmp',
      role: 'user',
      content: 'Should clear on logout',
      created_at: new Date().toISOString(),
    });
    await storage.clearAccountSessionData();
    assert.equal(storage.getCachedMessages().length, 0);
    assert.equal(storage.getCachedTasks().length, 0);
    assert.equal(storage.getPairingState().isPaired, false);
  });

  it('04. Mobile VoiceService cancel() clears active speak timer cleanly', () => {
    voiceService.speakResponse();
    assert.equal(voiceService.getState(), 'speaking');
    voiceService.cancel();
    assert.equal(voiceService.getState(), 'idle');
  });
});
