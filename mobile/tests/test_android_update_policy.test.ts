/**
 * Android Companion 48-Hour Mandatory Update Enforcement Tests.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import {
  compareAndroidVersions,
  evaluateAndroidUpdateGate,
  getInstalledAndroidVersionInfo,
  PRODUCTION_ANDROID_CERT_SHA256,
  resolveAndroidUpdateAction,
} from '../src/services/update_policy.ts';
import type { AndroidUpdateCheckPayload } from '../src/services/update_policy.ts';
import { mobileApi } from '../src/services/api_client.ts';
import { PRODUCTION_SERVER_URL, storage } from '../src/services/storage.ts';

function samplePayload(
  overrides: Partial<AndroidUpdateCheckPayload> = {}
): AndroidUpdateCheckPayload {
  return {
    success: true,
    platform: 'android',
    current_version: '0.5.0',
    current_version_code: 1,
    latest_version: '0.6.0',
    version_code: 2,
    minimum_supported_version: '0.5.0',
    release_published_at: '2026-12-01T00:00:00Z',
    mandatory_after: '2026-12-03T00:00:00Z',
    server_time_utc: '2026-12-01T12:00:00Z',
    hours_elapsed: 12.0,
    hours_remaining: 36.0,
    update_available: true,
    enforcement_level: 'optional',
    mandatory_update: false,
    critical_security_update: false,
    withdrawn: false,
    verified: true,
    signed: true,
    size_bytes: 81564080,
    sha256: 'E'.repeat(64),
    signature_thumbprint: PRODUCTION_ANDROID_CERT_SHA256,
    download_url: 'https://ai.hevikafunds.in/downloads/hevika-v0.6.0.apk',
    distribution_channel: 'direct',
    portal_url: 'https://ai.hevikafunds.in',
    release_notes: ['Android sync reliability upgrade'],
    requires_user_confirmation: true,
    preserves_app_data: true,
    ...overrides,
  };
}

test('Android optional (0-24h) and reminder (24-48h) phases behave cleanly', () => {
  const opt = evaluateAndroidUpdateGate(
    samplePayload({ enforcement_level: 'optional', hours_elapsed: 5, hours_remaining: 43 }),
    '0.5.0',
    null
  );
  assert.equal(opt.status, 'optional');
  assert.equal(opt.shouldBlockApp, false);
  assert.equal(opt.canDismiss, true);

  const dismissedOpt = evaluateAndroidUpdateGate(
    samplePayload({ enforcement_level: 'optional', hours_elapsed: 5, hours_remaining: 43 }),
    '0.5.0',
    'optional:0.6.0'
  );
  assert.equal(dismissedOpt.showBanner, false);

  const rem = evaluateAndroidUpdateGate(
    samplePayload({ enforcement_level: 'reminder', hours_elapsed: 30, hours_remaining: 18 }),
    '0.5.0',
    'optional:0.6.0'
  );
  assert.equal(rem.status, 'reminder');
  assert.equal(rem.showBanner, true);
  assert.equal(rem.shouldBlockApp, false);
});

test('Android mandatory enforcement after 48h or critical security blocks app', () => {
  const gate = evaluateAndroidUpdateGate(
    samplePayload({ enforcement_level: 'mandatory', mandatory_update: true, hours_remaining: 0 }),
    '0.5.0',
    'reminder:0.6.0'
  );
  assert.equal(gate.status, 'mandatory');
  assert.equal(gate.shouldBlockApp, true);
  assert.equal(gate.canDismiss, false);
  assert.equal(gate.distributionChannel, 'direct_apk');
  assert.equal(gate.actionLabel, 'Download Verified APK');
});

test('Android supports Play Store channel vs signed APK validation and rejects insecure/unverified URLs', () => {
  const playAction = resolveAndroidUpdateAction(
    samplePayload({
      distribution_channel: 'play_store',
      play_store_url: 'https://play.google.com/store/apps/details?id=ai.hevika.companion',
    })
  );
  assert.equal(playAction.distributionChannel, 'play_store');
  assert.equal(playAction.actionLabel, 'Update via Google Play');

  // Unverified or plain HTTP direct APK must NOT trigger direct binary install
  const insecureAction = resolveAndroidUpdateAction(
    samplePayload({
      download_url: 'http://insecure.example.com/hevika.apk',
      verified: true,
    })
  );
  assert.equal(insecureAction.distributionChannel, 'portal');
  assert.equal(insecureAction.hasVerifiedDirectBinary, false);
});

test('Android offline grace, withdrawn release, and downgrade prevention', () => {
  const offline = evaluateAndroidUpdateGate(null, '0.5.0', null, 'Network unavailable');
  assert.equal(offline.status, 'offline_grace');
  assert.equal(offline.shouldBlockApp, false);
  assert.equal(offline.showBanner, true);

  const withdrawn = evaluateAndroidUpdateGate(
    samplePayload({ withdrawn: true, withdrawn_reason: 'Defective APK pulled' }),
    '0.5.0',
    null
  );
  assert.equal(withdrawn.status, 'withdrawn');
  assert.equal(withdrawn.shouldBlockApp, false);

  const downgradeBlocked = evaluateAndroidUpdateGate(
    samplePayload({ enforcement_level: 'mandatory', mandatory_update: true }),
    '0.7.0',
    null
  );
  assert.equal(downgradeBlocked.status, 'up_to_date');
  assert.equal(downgradeBlocked.shouldBlockApp, false);
  assert.equal(compareAndroidVersions('0.6.0', '0.5.0'), 1);
});

test('Android rejects unsigned, debug-signed, or mismatched-certificate direct APK updates even when SHA-256 matches', () => {
  const unsignedAction = resolveAndroidUpdateAction(
    samplePayload({
      signed: false,
      verified: true,
      sha256: 'F'.repeat(64),
    })
  );
  assert.equal(unsignedAction.hasVerifiedDirectBinary, false);
  assert.equal(unsignedAction.distributionChannel, 'portal');

  const debugCertAction = resolveAndroidUpdateAction(
    samplePayload({
      signed: true,
      verified: true,
      signature_thumbprint: 'FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C',
    })
  );
  assert.equal(debugCertAction.hasVerifiedDirectBinary, false);
  assert.equal(debugCertAction.distributionChannel, 'portal');

  const pinnedMismatch = resolveAndroidUpdateAction(
    samplePayload({
      signature_thumbprint: 'AA'.repeat(32),
    }),
    'BB'.repeat(32)
  );
  assert.equal(pinnedMismatch.hasVerifiedDirectBinary, false);

  const pinnedMatch = resolveAndroidUpdateAction(
    samplePayload({
      signature_thumbprint: 'bb:'.repeat(31) + 'bb',
    }),
    'BB'.repeat(32)
  );
  assert.equal(pinnedMatch.hasVerifiedDirectBinary, true);
  assert.equal(pinnedMatch.distributionChannel, 'direct_apk');

  const missingThumbprint = resolveAndroidUpdateAction(
    samplePayload({ signature_thumbprint: null })
  );
  assert.equal(missingThumbprint.hasVerifiedDirectBinary, false);
  assert.equal(missingThumbprint.distributionChannel, 'portal');

  const zeroSize = resolveAndroidUpdateAction(samplePayload({ size_bytes: 0 }));
  assert.equal(zeroSize.hasVerifiedDirectBinary, false);

  const zeroVersionCode = resolveAndroidUpdateAction(samplePayload({ version_code: 0 }));
  assert.equal(zeroVersionCode.hasVerifiedDirectBinary, false);
});

test('Android version_code triggers update on same semantic version when build number increases', () => {
  const sameVersionNewBuild = evaluateAndroidUpdateGate(
    samplePayload({
      latest_version: '0.5.0',
      version_code: 2,
      enforcement_level: 'reminder',
      update_available: true,
    }),
    '0.5.0',
    null,
    null,
    PRODUCTION_ANDROID_CERT_SHA256,
    1
  );
  assert.equal(sameVersionNewBuild.status, 'reminder');
  assert.equal(sameVersionNewBuild.hasVerifiedDirectBinary, true);

  const sameBuildUpToDate = evaluateAndroidUpdateGate(
    samplePayload({
      latest_version: '0.5.0',
      version_code: 2,
      enforcement_level: 'reminder',
      update_available: true,
    }),
    '0.5.0',
    null,
    null,
    PRODUCTION_ANDROID_CERT_SHA256,
    2
  );
  assert.equal(sameBuildUpToDate.status, 'up_to_date');

  const installedInfo = getInstalledAndroidVersionInfo();
  assert.equal(installedInfo.version, '0.5.0');
  assert.equal(installedInfo.versionCode >= 1, true);
});

test('Android checkForUpdates pins PRODUCTION_SERVER_URL even when desktop serverUrl is customized', async () => {
  const originalState = storage.getPairingState();
  const originalFetch = globalThis.fetch;
  let capturedUrl = '';

  await storage.setPairingState({ serverUrl: 'http://192.168.1.55:8000' });
  globalThis.fetch = (async (input: any) => {
    capturedUrl = String(input);
    return new Response(JSON.stringify(samplePayload()), {
      status: 200,
      headers: { 'Content-Type': 'application/json' },
    });
  }) as typeof fetch;

  try {
    const res = await mobileApi.checkForUpdates('0.5.0', 1);
    assert.equal(res.latest_version, '0.6.0');
    assert.equal(capturedUrl.startsWith(`${PRODUCTION_SERVER_URL}/api/v1/updates/check`), true);
    assert.match(capturedUrl, /current_version=0\.5\.0/);
    assert.match(capturedUrl, /current_version_code=1/);
  } finally {
    globalThis.fetch = originalFetch;
    await storage.setPairingState({ serverUrl: originalState.serverUrl });
  }
});
