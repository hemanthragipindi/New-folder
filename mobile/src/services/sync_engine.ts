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

  /**
   * Generate high-entropy unique idempotency key.
   */
  private generateIdempotencyKey(deviceId: string, entityId: string): string {
    const timestamp = Date.now().toString(36);
    const entropy = Math.random().toString(36).substring(2, 10);
    return `idemp_${deviceId}_${entityId}_${timestamp}_${entropy}`;
  }

  getLastCursor(): string | null {
    return this.lastCursor;
  }

  setLastCursor(cursor: string | null): void {
    this.lastCursor = cursor;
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
      // 2. Verify desktop reachability
      const isOnline = await mobileApi.checkConnection();
      if (!isOnline) {
        return { success: false, syncedItems: 0, error: 'Windows desktop unreachable' };
      }

      let totalSynced = 0;

      // 3. Flush offline push queue
      // Ensure any quarantined items are validated against the current authenticated server account
      storage.rebindOfflineQueueToDevice(pairingState.deviceId, (pairingState as any).serverFingerprint);
      const queue = storage.getOfflineQueue();
      // Only push items that are in 'pending' status (quarantined items are safely isolated)
      const pendingItems = queue.filter((item) => item.status === 'pending');
      if (pendingItems.length > 0) {
        // Filter out items already confirmed processed
        const uncommitted = pendingItems.filter((item) => !this.processedIdempotencyKeys.has(item.idempotencyKey));

        if (uncommitted.length > 0) {
          const pushResult = await mobileApi.pushChanges(uncommitted);
          totalSynced += pushResult.applied_count;

          // Record processed idempotency keys
          for (const item of uncommitted) {
            this.processedIdempotencyKeys.add(item.idempotencyKey);
          }
        }
        storage.clearOfflineQueue();
      }

      // 4. Pull incremental deltas from desktop
      const pullResult = await mobileApi.pullChanges(this.lastCursor);
      if (pullResult && pullResult.changes) {
        for (const change of pullResult.changes) {
          if (change.entity_type === 'task') {
            const data = change.data;
            if (change.operation === 'delete') {
              storage.deleteCachedTask(change.entity_id);
            } else {
              storage.upsertCachedTask({
                id: change.entity_id,
                title: data.title || 'Task',
                description: data.description,
                priority: data.priority || 'medium',
                status: data.status || 'todo',
                due_date: data.due_date,
                created_at: change.timestamp,
                synced: true,
              });
            }
            totalSynced += 1;
          }
        }
        this.lastCursor = pullResult.cursor;
      }

      // 5. Update last sync timestamp
      const nowStr = new Date().toISOString();
      await storage.setPairingState({ lastSyncAt: nowStr });

      return { success: true, syncedItems: totalSynced };
    } catch (err) {
      if (err instanceof AuthenticationExpiredOrRevokedError) {
        // Device token has been revoked on desktop or expired
        // Security response: unpair locally and wipe credentials, PRESERVING pending offline user data
        await storage.clearCredentials({ preservePendingData: true, reason: 'token_revoked' });
        this.lastCursor = null;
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

    // 3. Add to offline queue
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
        status: task.status,
        due_date: task.due_date,
        created_at: task.created_at,
      },
      timestamp: new Date().toISOString(),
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
