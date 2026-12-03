/**
 * Server-controlled 48-hour mandatory update policy evaluator for HEVIKA Android Companion.
 * Strictly trusts UTC timestamps and enforcement flags from the server, never local device clocks.
 */

export const INSTALLED_ANDROID_VERSION = '0.5.0';
export const INSTALLED_ANDROID_VERSION_CODE = 1;
export const PRODUCTION_ANDROID_CERT_SHA256 =
  '1CBFBB98E0CA43E97AFB90D93BFDD48291E5D3C7C39342035B7AE2CC1E3AF8E9';
export const ANDROID_DEBUG_CERT_SHA256 =
  'FAC61745DC0903786FB9EDE62A962B399F7348F0BB6F899B8332667591033B9C';

export interface InstalledAndroidVersionInfo {
  version: string;
  versionCode: number;
}

export function getInstalledAndroidVersionInfo(
  override?: Partial<InstalledAndroidVersionInfo>
): InstalledAndroidVersionInfo {
  if (override?.version || override?.versionCode) {
    return {
      version: (override.version || INSTALLED_ANDROID_VERSION).trim(),
      versionCode:
        typeof override.versionCode === 'number' && Number.isFinite(override.versionCode) && override.versionCode > 0
          ? Math.floor(override.versionCode)
          : INSTALLED_ANDROID_VERSION_CODE,
    };
  }

  let version = INSTALLED_ANDROID_VERSION;
  let versionCode = INSTALLED_ANDROID_VERSION_CODE;

  try {
    const bridgeInfo = (globalThis as any)?.__HEVIKA_APP_INFO__;
    if (bridgeInfo?.version && typeof bridgeInfo.version === 'string') {
      version = bridgeInfo.version.trim() || version;
    }
    if (typeof bridgeInfo?.versionCode === 'number' && bridgeInfo.versionCode > 0) {
      versionCode = Math.floor(bridgeInfo.versionCode);
    }
  } catch {
    // Fallback below
  }

  try {
    if (typeof require !== 'undefined') {
      // @ts-ignore - app.json is bundled by Metro when building native Android binaries
      const appConfig = require('../../app.json');
      const cfgVersion = appConfig?.expo?.version;
      const cfgVersionCode = appConfig?.expo?.android?.versionCode;
      if (typeof cfgVersion === 'string' && cfgVersion.trim()) {
        version = cfgVersion.trim();
      }
      if (typeof cfgVersionCode === 'number' && Number.isFinite(cfgVersionCode) && cfgVersionCode > 0) {
        versionCode = Math.floor(cfgVersionCode);
      }
    }
  } catch {
    // Node ESM test environment falls back cleanly to static build constants
  }

  return { version, versionCode };
}

export function normalizeSigningThumbprint(value?: string | null): string {
  return (value || '').replace(/:/g, '').trim().toUpperCase();
}

export function isValidSha256Hex(value?: string | null): boolean {
  return /^[0-9A-F]{64}$/.test(normalizeSigningThumbprint(value));
}

export type AndroidUpdateEnforcementLevel = 'none' | 'optional' | 'reminder' | 'mandatory';

export interface AndroidUpdateCheckPayload {
  success: boolean;
  platform: 'android';
  current_version: string | null;
  current_version_code?: number | null;
  latest_version: string;
  version_code?: number | null;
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

export function resolveAndroidUpdateAction(
  policy: AndroidUpdateCheckPayload,
  expectedSigningCertSha256: string | null = PRODUCTION_ANDROID_CERT_SHA256
): {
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

  const presentedThumbprint = normalizeSigningThumbprint(policy.signature_thumbprint);
  const pinnedThumbprint = normalizeSigningThumbprint(
    expectedSigningCertSha256 ?? PRODUCTION_ANDROID_CERT_SHA256
  );
  const signatureIdentityValid =
    policy.signed === true &&
    isValidSha256Hex(presentedThumbprint) &&
    presentedThumbprint !== ANDROID_DEBUG_CERT_SHA256 &&
    isValidSha256Hex(pinnedThumbprint) &&
    presentedThumbprint === pinnedThumbprint;

  const hasValidHash =
    typeof policy.sha256 === 'string' && /^[0-9a-f]{64}$/i.test(policy.sha256.trim());
  const hasValidSize =
    typeof policy.size_bytes === 'number' &&
    Number.isFinite(policy.size_bytes) &&
    policy.size_bytes > 0;
  const hasValidVersionCode =
    policy.version_code === undefined ||
    policy.version_code === null ||
    (typeof policy.version_code === 'number' &&
      Number.isInteger(policy.version_code) &&
      policy.version_code >= 1);

  if (
    policy.verified === true &&
    signatureIdentityValid &&
    policy.download_url &&
    policy.download_url.toLowerCase().startsWith('https://') &&
    hasValidHash &&
    hasValidSize &&
    hasValidVersionCode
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
  installedVersion: string = getInstalledAndroidVersionInfo().version,
  dismissedKey: string | null = null,
  fetchError: string | null = null,
  expectedSigningCertSha256: string | null = PRODUCTION_ANDROID_CERT_SHA256,
  installedVersionCode: number = getInstalledAndroidVersionInfo().versionCode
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

  const versionCmp = compareAndroidVersions(installedVersion, policy.latest_version);
  const remoteVersionCode =
    typeof policy.version_code === 'number' && Number.isFinite(policy.version_code)
      ? Math.floor(policy.version_code)
      : null;
  const hasNewerVersionCode =
    versionCmp === 0 &&
    remoteVersionCode !== null &&
    installedVersionCode < remoteVersionCode &&
    policy.update_available;

  if (versionCmp > 0 || (versionCmp === 0 && !hasNewerVersionCode)) {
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

  const action = resolveAndroidUpdateAction(policy, expectedSigningCertSha256);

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
