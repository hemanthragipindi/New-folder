/**
 * Android Companion 48-Hour Mandatory Update Enforcement Tests.
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import {
  compareAndroidVersions,
  evaluateAndroidUpdateGate,
  resolveAndroidUpdateAction,
} from '../src/services/update_policy.ts';
import type { AndroidUpdateCheckPayload } from '../src/services/update_policy.ts';

function samplePayload(
  overrides: Partial<AndroidUpdateCheckPayload> = {}
): AndroidUpdateCheckPayload {
  return {
    success: true,
    platform: 'android',
    current_version: '0.5.0',
    latest_version: '0.6.0',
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
    sha256: 'E'.repeat(64),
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
