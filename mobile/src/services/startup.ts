/**
 * Safe asynchronous startup coordinator for HEVIKA Mobile Companion.
 * Authenticates exclusively through Desktop-linked device credentials (no email/password login).
 */

import type { AndroidUpdateCheckPayload } from './update_policy.ts';

export type StartupDestination = 'link_desktop' | 'home';

export interface MobileStartupResult {
  status: 'ready';
  destination: StartupDestination;
  hasCredentials: boolean;
  isBackendReachable: boolean;
  updatePolicy: AndroidUpdateCheckPayload | null;
  updateError: string | null;
  storageWarning: string | null;
  revokedNotice: string | null;
  cachedTaskCount: number;
  cachedMessageCount: number;
}

export interface StartupStorageLike {
  loadStoredCredentials(): Promise<void>;
  getPairingState(): { isPaired: boolean; authToken: string | null; deviceId: string | null };
  clearCredentials(options?: { preservePendingData?: boolean; reason?: 'unpair' | 'logout' | 'token_revoked' | 'user_reset' }): Promise<void>;
  getCachedTasks(): unknown[];
  getCachedMessages(): unknown[];
  getAdapterError?: () => string | null;
}

export interface StartupApiLike {
  checkForUpdates(version: string, versionCode?: number): Promise<AndroidUpdateCheckPayload>;
  checkConnection(): Promise<boolean>;
  getDeviceInfo?(): Promise<{ device_id: string; status: string; owner_id?: string }>;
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
  installedVersionCode?: number;
}): Promise<MobileStartupResult> {
  const { storage, api, installedVersion, installedVersionCode } = params;

  let storageWarning: string | null = storage.getAdapterError?.() || null;
  let revokedNotice: string | null = null;

  // 1. Safely hydrate encrypted Keystore credentials (never crash on empty or corrupt storage)
  try {
    await storage.loadStoredCredentials();
  } catch (err) {
    storageWarning = safeErrorString(err, api);
  }

  // 2. Verify authentic linked-device credentials only (no demo / email-password bypass)
  let pairing = storage.getPairingState();
  let hasCredentials = Boolean(pairing?.isPaired && pairing?.authToken && pairing?.deviceId);

  let cachedTaskCount = 0;
  let cachedMessageCount = 0;
  try {
    cachedTaskCount = Array.isArray(storage.getCachedTasks()) ? storage.getCachedTasks().length : 0;
    cachedMessageCount = Array.isArray(storage.getCachedMessages()) ? storage.getCachedMessages().length : 0;
  } catch {
    cachedTaskCount = 0;
    cachedMessageCount = 0;
  }

  // 3. Probe update policy & real backend health concurrently without throwing offline errors
  const [updateSettled, connSettled] = await Promise.allSettled([
    installedVersionCode !== undefined
      ? api.checkForUpdates(installedVersion, installedVersionCode)
      : api.checkForUpdates(installedVersion),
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

  // 4. If device claims linked state and backend is reachable, verify device has not been revoked on Desktop
  if (hasCredentials && isBackendReachable && api.getDeviceInfo) {
    try {
      const dev = await api.getDeviceInfo();
      if (!dev || dev.status !== 'active') {
        await storage.clearCredentials({ preservePendingData: true, reason: 'token_revoked' });
        hasCredentials = false;
        revokedNotice = 'This Android device was revoked from HEVIKA Desktop. Please link again.';
      }
    } catch (err) {
      const errName = (err as any)?.name || '';
      const errMsg = safeErrorString(err, api);
      if (
        errName === 'AuthenticationExpiredOrRevokedError' ||
        /401|403|revoked|expired|invalid/i.test(errMsg)
      ) {
        await storage.clearCredentials({ preservePendingData: true, reason: 'token_revoked' });
        hasCredentials = false;
        revokedNotice = 'Device session expired or revoked on HEVIKA Desktop. Please link again.';
      }
    }
  }

  return {
    status: 'ready',
    destination: hasCredentials ? 'home' : 'link_desktop',
    hasCredentials,
    isBackendReachable,
    updatePolicy,
    updateError,
    storageWarning,
    revokedNotice,
    cachedTaskCount,
    cachedMessageCount,
  };
}
