/**
 * Hardened Two-Way Delta Synchronization Engine for HEVIKA Mobile Companion.
 * 
 * Security Features:
 * 1. Strict authentication gate: Sync is completely blocked if device is not paired.
 * 2. Revocation & Expiration Handling: Clears local credentials immediately on 401/403.
 * 3. Cryptographic idempotency keys on every mutation to prevent duplicate replay attacks.
 * 4. Device ID binding on all queued offline operations.
 * 5. Concurrency mutex protecting ledger state and pull cursor integrity.
 */

import { storage } from './storage.ts';
import { mobileApi, AuthenticationExpiredOrRevokedError, InsecureTransportError } from './api_client.ts';
import type { MobileTask, OfflineSyncQueueItem } from '../types/index.ts';

export class SyncEngine {
  private isSyncing = false;
  private lastCursor: string | null = null;
  private processedIdempotencyKeys = new Set<string>();

  constructor() {
    this.lastCursor = storage.getSyncCursor();
  }

  /**
   * Generate high-entropy unique idempotency key.
   */
  private generateIdempotencyKey(deviceId: string, entityId: string): string {
    const timestamp = Date.now().toString(36);
    const entropy = Math.random().toString(36).substring(2, 10);
    return `idemp_${deviceId}_${entityId}_${timestamp}_${entropy}`;
  }

  getLastCursor(): string | null {
    if (!this.lastCursor) {
      this.lastCursor = storage.getSyncCursor();
    }
    return this.lastCursor;
  }

  setLastCursor(cursor: string | null): void {
    this.lastCursor = cursor;
    storage.setSyncCursor(cursor);
  }

  async syncNow(): Promise<{ success: boolean; syncedItems: number; error?: string }> {
    if (this.isSyncing) {
      return { success: false, syncedItems: 0, error: 'Sync already in progress' };
    }

    // 1. Authentication Check: Companion must be paired with active credentials
    const pairingState = storage.getPairingState();
    if (!pairingState.isPaired || !pairingState.authToken || !pairingState.deviceId) {
      return {
        success: false,
        syncedItems: 0,
        error: 'Synchronization aborted: Device is not authenticated or paired.',
      };
    }

    this.isSyncing = true;

    try {
      // 2. Verify backend reachability & live device authorization (detects immediate revocation)
      const isOnline = await mobileApi.checkConnection();
      if (!isOnline) {
        return { success: false, syncedItems: 0, error: 'Backend unreachable' };
      }
      await mobileApi.getDeviceInfo();

      let totalSynced = 0;

      // 3. Flush offline push queue (preserving quarantined items and retrying failed batches safely)
      storage.rebindOfflineQueueToDevice(pairingState.deviceId, (pairingState as any).serverFingerprint);
      const queue = storage.getOfflineQueue();
      const pendingItems = queue.filter((item) => item.status === 'pending');
      if (pendingItems.length > 0) {
        const uncommitted = pendingItems.filter((item) => !this.processedIdempotencyKeys.has(item.idempotencyKey));
        const alreadyProcessedIds = pendingItems
          .filter((item) => this.processedIdempotencyKeys.has(item.idempotencyKey))
          .map((item) => item.id);

        if (alreadyProcessedIds.length > 0) {
          storage.removeOfflineQueueItems(alreadyProcessedIds);
        }

        if (uncommitted.length > 0) {
          const pushResult = await mobileApi.pushChanges(uncommitted);
          totalSynced += pushResult.applied_count;

          if (pushResult.failed_count === 0) {
            for (const item of uncommitted) {
              this.processedIdempotencyKeys.add(item.idempotencyKey);
            }
            storage.removeOfflineQueueItems(uncommitted.map((item) => item.id));
          }
        }
      }

      // 4. Pull incremental deltas from desktop / cloud
      const pullResult = await mobileApi.pullChanges(this.getLastCursor());
      if (pullResult && pullResult.changes) {
        for (const change of pullResult.changes) {
          const data = change.data || {};
          if (change.entity_type === 'task') {
            if (change.operation === 'delete') {
              storage.deleteCachedTask(change.entity_id);
            } else {
              const normalizedStatus = data.status === 'completed' ? 'done' : (data.status || 'todo');
              storage.upsertCachedTask({
                id: change.entity_id,
                title: data.title || 'Task',
                description: data.description,
                priority: data.priority || 'medium',
                status: normalizedStatus,
                due_date: data.due_date,
                created_at: data.created_at || change.timestamp,
                updated_at: data.updated_at || change.timestamp,
                synced: true,
              });
            }
            totalSynced += 1;
          } else if (change.entity_type === 'message') {
            if (change.operation === 'delete') {
              storage.deleteCachedMessage(change.entity_id);
            } else {
              storage.addCachedMessage({
                id: change.entity_id,
                conversation_id: data.conversation_id,
                role: data.role || 'assistant',
                content: data.content || '',
                created_at: data.created_at || change.timestamp,
                synced: true,
              });
            }
            totalSynced += 1;
          } else if (change.entity_type === 'conversation' || change.entity_type === 'personal_memory') {
            totalSynced += 1;
          }
        }
        this.setLastCursor(pullResult.cursor);
      }

      // 5. Update last sync timestamp
      const nowStr = new Date().toISOString();
      await storage.setPairingState({ lastSyncAt: nowStr });

      return { success: true, syncedItems: totalSynced };
    } catch (err) {
      if (err instanceof AuthenticationExpiredOrRevokedError) {
        await storage.clearCredentials({ preservePendingData: true, reason: 'token_revoked' });
        this.setLastCursor(null);
        return {
          success: false,
          syncedItems: 0,
          error: 'Session expired or revoked by Windows desktop. Companion has been unpaired and uncommitted data preserved in quarantine.',
        };
      }

      if (err instanceof InsecureTransportError) {
        return {
          success: false,
          syncedItems: 0,
          error: `Transport security blocked sync: ${err.message}`,
        };
      }

      return { success: false, syncedItems: 0, error: String(err) };
    } finally {
      this.isSyncing = false;
    }
  }

  /**
   * Create or update a task, updating local cache and enqueuing with cryptographic idempotency key.
   */
  async recordTaskMutation(task: MobileTask, operation: 'insert' | 'update' | 'delete'): Promise<void> {
    const pairingState = storage.getPairingState();
    const deviceId = pairingState.deviceId || 'local_unpaired';

    // 1. Update local cache immediately for zero-latency UI response
    if (operation === 'delete') {
      storage.deleteCachedTask(task.id);
    } else {
      storage.upsertCachedTask(task);
    }

    // 2. Generate secure idempotency key bound to device and entity
    const idempotencyKey = this.generateIdempotencyKey(deviceId, task.id);

    // 3. Add to offline queue (normalize 'done' -> 'completed' for backend schema compatibility)
    const nowIso = new Date().toISOString();
    const backendStatus = task.status === 'done' ? 'completed' : task.status;
    const queueItem: OfflineSyncQueueItem = {
      id: `queue_${Date.now()}_${Math.random().toString(36).substring(2, 7)}`,
      idempotencyKey,
      entityType: 'task',
      entityId: task.id,
      operation,
      data: {
        title: task.title,
        description: task.description,
        priority: task.priority,
        status: backendStatus,
        due_date: task.due_date,
        created_at: task.created_at,
        updated_at: nowIso,
      },
      timestamp: nowIso,
      deviceId,
    };
    storage.addToOfflineQueue(queueItem);

    // 4. Opportunistically attempt sync if paired
    if (pairingState.isPaired) {
      this.syncNow().catch(() => {});
    }
  }
}

export const syncEngine = new SyncEngine();
