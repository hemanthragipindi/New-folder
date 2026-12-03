/**
 * Pure TypeScript unit tests for HEVIKA Windows desktop update policy gate.
 * Run with: node --experimental-strip-types --test tests/updatePolicy.test.ts
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import {
  compareVersions,
  evaluateClientUpdateGate,
} from '../src/services/updatePolicy.ts';
import type { ServerUpdateCheckResponse } from '../src/services/updatePolicy.ts';
import {
  ANDROID_DEBUG_CERT_SHA256,
  canDownloadReleaseAsset,
  isProductionSignedAndroidAsset,
  PRODUCTION_ANDROID_CERT_SHA256,
  type ReleaseAssetInfo,
} from '../src/utils/releasePortal.ts';

function basePolicy(overrides: Partial<ServerUpdateCheckResponse> = {}): ServerUpdateCheckResponse {
  return {
    success: true,
    platform: 'windows',
    current_version: '0.4.0',
    latest_version: '0.5.0',
    minimum_supported_version: '0.4.0',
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
    download_url: 'https://ai.hevikafunds.in/downloads/HEVIKA_0.5.0.exe',
    sha256: 'A'.repeat(64),
    portal_url: 'https://ai.hevikafunds.in',
    release_notes: ['Security and performance enhancements'],
    ...overrides,
  };
}

test('Optional update in first 24 hours allows dismissal and does not block app', () => {
  const p = basePolicy({ enforcement_level: 'optional', hours_elapsed: 6, hours_remaining: 42 });
  const gate = evaluateClientUpdateGate(p, '0.4.0', null);
  assert.equal(gate.status, 'optional');
  assert.equal(gate.shouldBlockApp, false);
  assert.equal(gate.showBanner, true);
  assert.equal(gate.canDismiss, true);

  const dismissed = evaluateClientUpdateGate(p, '0.4.0', 'optional:0.5.0');
  assert.equal(dismissed.showBanner, false);
  assert.equal(dismissed.shouldBlockApp, false);
});

test('Reminder after 24 hours surfaces prominent banner even if optional notice was dismissed', () => {
  const p = basePolicy({ enforcement_level: 'reminder', hours_elapsed: 30, hours_remaining: 18 });
  const gate = evaluateClientUpdateGate(p, '0.4.0', 'optional:0.5.0');
  assert.equal(gate.status, 'reminder');
  assert.equal(gate.shouldBlockApp, false);
  assert.equal(gate.showBanner, true);
  assert.match(gate.countdownLabel || '', /18h/);
});

test('Mandatory update after 48h or critical security locks app and ignores dismissal', () => {
  const expired = basePolicy({
    enforcement_level: 'mandatory',
    mandatory_update: true,
    hours_elapsed: 49,
    hours_remaining: 0,
  });
  const gate = evaluateClientUpdateGate(expired, '0.4.0', 'reminder:0.5.0');
  assert.equal(gate.status, 'mandatory');
  assert.equal(gate.shouldBlockApp, true);
  assert.equal(gate.canDismiss, false);

  const critical = basePolicy({
    enforcement_level: 'mandatory',
    mandatory_update: true,
    critical_security_update: true,
  });
  const critGate = evaluateClientUpdateGate(critical, '0.4.0', 'optional:0.5.0');
  assert.equal(critGate.shouldBlockApp, true);
  assert.match(critGate.headline, /Critical Security Update/);
});

test('Withdrawn release, downgrade prevention, and offline fallback work safely', () => {
  const withdrawn = evaluateClientUpdateGate(
    basePolicy({ withdrawn: true, withdrawn_reason: 'Pulled due to bug' }),
    '0.4.0',
    null
  );
  assert.equal(withdrawn.status, 'withdrawn');
  assert.equal(withdrawn.shouldBlockApp, false);

  const newerInstalled = evaluateClientUpdateGate(
    basePolicy({ enforcement_level: 'mandatory', mandatory_update: true }),
    '0.6.0',
    null
  );
  assert.equal(newerInstalled.status, 'up_to_date');
  assert.equal(newerInstalled.shouldBlockApp, false);
  assert.equal(compareVersions('0.5.0', '0.4.0'), 1);

  const offline = evaluateClientUpdateGate(null, '0.4.0', null, 'Network request failed');
  assert.equal(offline.status, 'offline_grace');
  assert.equal(offline.shouldBlockApp, false);
  assert.equal(offline.showBanner, true);
});

test('Unsigned Windows release never triggers mandatory automatic updater block', () => {
  const unsignedWin = basePolicy({
    platform: 'windows',
    signed: false,
    updater_eligible: false,
    mandatory_update: true,
    enforcement_level: 'mandatory',
  });
  const gate = evaluateClientUpdateGate(unsignedWin, '0.4.0', null);
  assert.equal(gate.shouldBlockApp, false);
  assert.equal(gate.status, 'reminder');
  assert.equal(gate.canDismiss, true);
});

test('Release portal download button requires verified HTTPS, SHA-256, size, and Android production cert', () => {
  const validAndroid: ReleaseAssetInfo = {
    version: '0.5.0',
    version_code: 1,
    filename: 'hevika-ai-companion-v0.5.0-release.apk',
    size_bytes: 81564080,
    sha256: '6320B6A67CE0AFCA867D254F19B118CD67712C241C6CFE23D090EF98A6B30268',
    download_url: 'https://github.com/example/releases/download/v0.5.0/app-release.apk',
    verified: true,
    signed: true,
    signature_thumbprint: PRODUCTION_ANDROID_CERT_SHA256,
    min_os: 'Android 8.0 (API 26) or higher',
  };

  assert.equal(isProductionSignedAndroidAsset(validAndroid), true);
  assert.equal(canDownloadReleaseAsset(validAndroid, 'android'), true);

  assert.equal(canDownloadReleaseAsset({ ...validAndroid, verified: false }, 'android'), false);
  assert.equal(
    canDownloadReleaseAsset({ ...validAndroid, download_url: 'http://insecure.example/app.apk' }, 'android'),
    false
  );
  assert.equal(canDownloadReleaseAsset({ ...validAndroid, size_bytes: 0 }, 'android'), false);
  assert.equal(canDownloadReleaseAsset({ ...validAndroid, sha256: 'PENDING_FINAL_BUILD' }, 'android'), false);
  assert.equal(canDownloadReleaseAsset({ ...validAndroid, signed: false }, 'android'), false);
  assert.equal(
    canDownloadReleaseAsset({ ...validAndroid, signature_thumbprint: ANDROID_DEBUG_CERT_SHA256 }, 'android'),
    false
  );
  assert.equal(
    canDownloadReleaseAsset({ ...validAndroid, signature_thumbprint: 'AA'.repeat(32) }, 'android'),
    false
  );
  assert.equal(canDownloadReleaseAsset({ ...validAndroid, version: 'PENDING' }, 'android'), false);
  assert.equal(canDownloadReleaseAsset({ ...validAndroid, version_code: 0 }, 'android'), false);
  assert.equal(canDownloadReleaseAsset({ ...validAndroid, version_code: undefined }, 'android'), false);

  const validUnsignedWindows: ReleaseAssetInfo = {
    version: '0.4.0',
    filename: 'HEVIKA.AI_0.4.0_x64-setup.exe',
    size_bytes: 181324026,
    sha256: 'C'.repeat(64),
    download_url: 'https://github.com/example/releases/download/v1.0.0/HEVIKA.AI_0.4.0_x64-setup.exe',
    verified: true,
    signed: false,
    min_os: 'Windows 10 / 11 (64-bit)',
  };
  assert.equal(canDownloadReleaseAsset(validUnsignedWindows, 'windows'), true);
});
