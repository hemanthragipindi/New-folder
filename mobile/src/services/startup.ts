/**
 * Safe asynchronous startup coordinator for HEVIKA Mobile Companion.
 * Guarantees that missing credentials, empty caches, offline devices, unreachable
 * backend/update endpoints, or SecureStore read errors never terminate the app.
 */

import type { AndroidUpdateCheckPayload } from './update_policy.ts';

export type StartupDestination = 'login' | 'home';

export interface MobileStartupResult {
  status: 'ready';
  destination: StartupDestination;
  hasCredentials: boolean;
  isBackendReachable: boolean;
  updatePolicy: AndroidUpdateCheckPayload | null;
  updateError: string | null;
  storageWarning: string | null;
  cachedTaskCount: number;
  cachedMessageCount: number;
}

export interface StartupStorageLike {
  loadStoredCredentials(): Promise<void>;
  getCloudAccountState(): { token: string | null; email: string | null; displayName: string | null; userId: string | null };
  getPairingState(): { isPaired: boolean; authToken: string | null; deviceId: string | null };
  getCachedTasks(): unknown[];
  getCachedMessages(): unknown[];
  getAdapterError?: () => string | null;
}

export interface StartupApiLike {
  checkForUpdates(version: string): Promise<AndroidUpdateCheckPayload>;
  checkConnection(): Promise<boolean>;
  sanitizeErrorMessage?(msg: string): string;
}

function safeErrorString(err: unknown, api: StartupApiLike): string {
  const raw = err instanceof Error ? err.message : String(err || 'Unknown error');
  return api.sanitizeErrorMessage ? api.sanitizeErrorMessage(raw) : raw;
}

export async function initializeMobileStartup(params: {
  storage: StartupStorageLike;
  api: StartupApiLike;
  installedVersion: string;
}): Promise<MobileStartupResult> {
  const { storage, api, installedVersion } = params;

  let storageWarning: string | null = storage.getAdapterError?.() || null;

  // 1. Safely hydrate encrypted credentials (never crash on empty or corrupt storage)
  try {
    await storage.loadStoredCredentials();
  } catch (err) {
    storageWarning = safeErrorString(err, api);
  }

  // 2. Determine authentication state without failing on missing cached data
  const cloud = storage.getCloudAccountState();
  const pairing = storage.getPairingState();
  const hasCredentials = Boolean(cloud?.token || (pairing?.isPaired && pairing?.authToken));

  let cachedTaskCount = 0;
  let cachedMessageCount = 0;
  try {
    cachedTaskCount = Array.isArray(storage.getCachedTasks()) ? storage.getCachedTasks().length : 0;
    cachedMessageCount = Array.isArray(storage.getCachedMessages()) ? storage.getCachedMessages().length : 0;
  } catch {
    cachedTaskCount = 0;
    cachedMessageCount = 0;
  }

  // 3. Probe update policy and backend health concurrently without throwing on offline errors
  const [updateSettled, connSettled] = await Promise.allSettled([
    api.checkForUpdates(installedVersion),
    api.checkConnection(),
  ]);

  let updatePolicy: AndroidUpdateCheckPayload | null = null;
  let updateError: string | null = null;
  if (updateSettled.status === 'fulfilled' && updateSettled.value) {
    updatePolicy = updateSettled.value;
  } else if (updateSettled.status === 'rejected') {
    updateError = safeErrorString(updateSettled.reason, api);
  }

  const isBackendReachable =
    connSettled.status === 'fulfilled' ? Boolean(connSettled.value) : false;

  return {
    status: 'ready',
    destination: hasCredentials ? 'home' : 'login',
    hasCredentials,
    isBackendReachable,
    updatePolicy,
    updateError,
    storageWarning,
    cachedTaskCount,
    cachedMessageCount,
  };
}
