/**
 * Server-controlled 48-hour mandatory update policy evaluator for HEVIKA Android Companion.
 * Strictly trusts UTC timestamps and enforcement flags from the server, never local device clocks.
 */

export const INSTALLED_ANDROID_VERSION = '0.5.0';

export type AndroidUpdateEnforcementLevel = 'none' | 'optional' | 'reminder' | 'mandatory';

export interface AndroidUpdateCheckPayload {
  success: boolean;
  platform: 'android';
  current_version: string | null;
  latest_version: string;
  minimum_supported_version: string;
  release_published_at: string;
  mandatory_after: string;
  server_time_utc: string;
  hours_elapsed: number;
  hours_remaining: number;
  update_available: boolean;
  enforcement_level: AndroidUpdateEnforcementLevel;
  mandatory_update: boolean;
  critical_security_update: boolean;
  withdrawn: boolean;
  withdrawn_reason?: string | null;
  is_downgrade_blocked?: boolean;
  message?: string;
  verified: boolean;
  signed: boolean;
  filename?: string | null;
  size_bytes?: number;
  sha256?: string | null;
  download_url?: string | null;
  signature_thumbprint?: string | null;
  play_store_url?: string | null;
  distribution_channel?: 'direct' | 'play_store';
  portal_url: string;
  release_notes: string[];
  requires_user_confirmation?: boolean;
  preserves_app_data?: boolean;
}

export interface AndroidUpdateGateState {
  status: 'up_to_date' | 'optional' | 'reminder' | 'mandatory' | 'offline_grace' | 'withdrawn';
  shouldBlockApp: boolean;
  showBanner: boolean;
  canDismiss: boolean;
  headline: string;
  detail: string;
  countdownLabel: string | null;
  actionLabel: string;
  targetUrl: string | null;
  hasVerifiedDirectBinary: boolean;
  distributionChannel: 'play_store' | 'direct_apk' | 'portal' | 'none';
  policy: AndroidUpdateCheckPayload | null;
}

export function compareAndroidVersions(a: string, b: string): number {
  const parse = (v: string): number[] =>
    (v || '0.0.0')
      .trim()
      .replace(/^[vV]/, '')
      .split(/[-+]/)[0]
      .split('.')
      .map((s) => {
        const n = parseInt(s.replace(/[^\d]/g, ''), 10);
        return Number.isFinite(n) ? n : 0;
      });

  const pa = parse(a);
  const pb = parse(b);
  const len = Math.max(pa.length, pb.length);
  for (let i = 0; i < len; i++) {
    const va = pa[i] ?? 0;
    const vb = pb[i] ?? 0;
    if (va > vb) return 1;
    if (va < vb) return -1;
  }
  return 0;
}

function formatHours(hoursRemaining: number): string {
  if (!Number.isFinite(hoursRemaining) || hoursRemaining <= 0) {
    return 'Deadline reached';
  }
  const mins = Math.max(1, Math.round(hoursRemaining * 60));
  const h = Math.floor(mins / 60);
  const m = mins % 60;
  return h > 0 ? `${h}h ${m}m remaining` : `${m}m remaining`;
}

export function resolveAndroidUpdateAction(policy: AndroidUpdateCheckPayload): {
  actionLabel: string;
  targetUrl: string | null;
  hasVerifiedDirectBinary: boolean;
  distributionChannel: 'play_store' | 'direct_apk' | 'portal' | 'none';
} {
  if (policy.withdrawn) {
    return {
      actionLabel: 'Release Withdrawn',
      targetUrl: null,
      hasVerifiedDirectBinary: false,
      distributionChannel: 'none',
    };
  }

  if (policy.distribution_channel === 'play_store' && policy.play_store_url) {
    return {
      actionLabel: 'Update via Google Play',
      targetUrl: policy.play_store_url,
      hasVerifiedDirectBinary: true,
      distributionChannel: 'play_store',
    };
  }

  if (
    policy.verified &&
    policy.signed &&
    policy.download_url &&
    policy.download_url.toLowerCase().startsWith('https://') &&
    policy.sha256 &&
    policy.sha256.length === 64
  ) {
    return {
      actionLabel: 'Download Verified APK',
      targetUrl: policy.download_url,
      hasVerifiedDirectBinary: true,
      distributionChannel: 'direct_apk',
    };
  }

  return {
    actionLabel: 'Open Download Portal',
    targetUrl: policy.portal_url || 'https://ai.hevikafunds.in',
    hasVerifiedDirectBinary: false,
    distributionChannel: 'portal',
  };
}

export function evaluateAndroidUpdateGate(
  policy: AndroidUpdateCheckPayload | null,
  installedVersion: string = INSTALLED_ANDROID_VERSION,
  dismissedKey: string | null = null,
  fetchError: string | null = null
): AndroidUpdateGateState {
  if (!policy) {
    return {
      status: 'offline_grace',
      shouldBlockApp: false,
      showBanner: Boolean(fetchError),
      canDismiss: true,
      headline: 'Update Check Offline',
      detail:
        fetchError ||
        'Could not reach HEVIKA Cloud to verify version policy. Running safely offline until connection is restored.',
      countdownLabel: null,
      actionLabel: 'Retry Check',
      targetUrl: null,
      hasVerifiedDirectBinary: false,
      distributionChannel: 'none',
      policy: null,
    };
  }

  if (policy.withdrawn) {
    return {
      status: 'withdrawn',
      shouldBlockApp: false,
      showBanner: false,
      canDismiss: true,
      headline: 'Release Withdrawn',
      detail: policy.withdrawn_reason || 'Release was withdrawn by administrators.',
      countdownLabel: null,
      actionLabel: 'Dismiss',
      targetUrl: null,
      hasVerifiedDirectBinary: false,
      distributionChannel: 'none',
      policy,
    };
  }

  if (compareAndroidVersions(installedVersion, policy.latest_version) >= 0) {
    return {
      status: 'up_to_date',
      shouldBlockApp: false,
      showBanner: false,
      canDismiss: true,
      headline: 'Up to Date',
      detail: `HEVIKA Companion v${installedVersion} is up to date.`,
      countdownLabel: null,
      actionLabel: 'Up to Date',
      targetUrl: null,
      hasVerifiedDirectBinary: false,
      distributionChannel: 'none',
      policy,
    };
  }

  const action = resolveAndroidUpdateAction(policy);

  if (policy.mandatory_update || policy.enforcement_level === 'mandatory') {
    return {
      status: 'mandatory',
      shouldBlockApp: true,
      showBanner: true,
      canDismiss: false,
      headline: policy.critical_security_update
        ? `Critical Security Update (v${policy.latest_version})`
        : `Mandatory Update Required (v${policy.latest_version})`,
      detail:
        policy.message ||
        'The 48-hour grace period has expired. Please install the required Android update to continue.',
      countdownLabel: 'Mandatory now',
      ...action,
      policy,
    };
  }

  if (policy.enforcement_level === 'reminder' && policy.update_available) {
    const dismissed = dismissedKey === `reminder:${policy.latest_version}`;
    return {
      status: 'reminder',
      shouldBlockApp: false,
      showBanner: !dismissed,
      canDismiss: true,
      headline: `Update Required Soon (v${policy.latest_version})`,
      detail:
        policy.message ||
        'Install the latest signed HEVIKA APK or Play Store update before the 48-hour deadline.',
      countdownLabel: formatHours(policy.hours_remaining),
      ...action,
      policy,
    };
  }

  if (policy.enforcement_level === 'optional' && policy.update_available) {
    const dismissed =
      dismissedKey === `optional:${policy.latest_version}` ||
      dismissedKey === `reminder:${policy.latest_version}`;
    return {
      status: 'optional',
      shouldBlockApp: false,
      showBanner: !dismissed,
      canDismiss: true,
      headline: `HEVIKA v${policy.latest_version} Available`,
      detail: policy.message || 'A new companion update is available.',
      countdownLabel: formatHours(policy.hours_remaining),
      ...action,
      policy,
    };
  }

  return {
    status: 'up_to_date',
    shouldBlockApp: false,
    showBanner: false,
    canDismiss: true,
    headline: 'Up to Date',
    detail: 'You are on the latest supported Android version.',
    countdownLabel: null,
    actionLabel: 'Up to Date',
    targetUrl: null,
    hasVerifiedDirectBinary: false,
    distributionChannel: 'none',
    policy,
  };
}
