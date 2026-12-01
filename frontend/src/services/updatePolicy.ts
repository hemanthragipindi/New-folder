/**
 * Client-side evaluation helper for HEVIKA server-controlled 48-hour mandatory updates.
 * Strictly trusts server-provided UTC timestamps and enforcement flags, never local device clocks.
 */

export type UpdateEnforcementLevel = 'none' | 'optional' | 'reminder' | 'mandatory';

export interface ServerUpdateCheckResponse {
  success: boolean;
  platform: 'windows' | 'android';
  current_version: string | null;
  latest_version: string;
  minimum_supported_version: string;
  release_published_at: string;
  mandatory_after: string;
  server_time_utc: string;
  hours_elapsed: number;
  hours_remaining: number;
  grace_period_hours?: number;
  update_available: boolean;
  enforcement_level: UpdateEnforcementLevel;
  mandatory_update: boolean;
  critical_security_update: boolean;
  withdrawn: boolean;
  withdrawn_reason?: string | null;
  is_downgrade_blocked?: boolean;
  message?: string;
  verified: boolean;
  signed: boolean;
  updater_eligible?: boolean;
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
  offline_grace_policy?: string;
}

export interface EvaluatedClientUpdateGate {
  status: 'up_to_date' | 'optional' | 'reminder' | 'mandatory' | 'offline_grace' | 'withdrawn';
  shouldBlockApp: boolean;
  showBanner: boolean;
  canDismiss: boolean;
  headline: string;
  detail: string;
  countdownLabel: string | null;
  policy: ServerUpdateCheckResponse | null;
  offlineError: string | null;
}

export function compareVersions(a: string, b: string): number {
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

export function formatRemainingHours(hoursRemaining: number): string {
  if (!Number.isFinite(hoursRemaining) || hoursRemaining <= 0) {
    return 'Deadline reached';
  }
  const totalMinutes = Math.max(1, Math.round(hoursRemaining * 60));
  const h = Math.floor(totalMinutes / 60);
  const m = totalMinutes % 60;
  if (h > 0) return `${h}h ${m}m remaining`;
  return `${m}m remaining`;
}

export function evaluateClientUpdateGate(
  policy: ServerUpdateCheckResponse | null,
  installedVersion: string,
  dismissedVersion: string | null = null,
  fetchError: string | null = null
): EvaluatedClientUpdateGate {
  if (!policy) {
    return {
      status: 'offline_grace',
      shouldBlockApp: false,
      showBanner: Boolean(fetchError),
      canDismiss: true,
      headline: 'Update Check Unavailable Offline',
      detail:
        fetchError ||
        'Could not reach HEVIKA update server right now. Running in safe temporary offline mode; update policy will re-check automatically.',
      countdownLabel: null,
      policy: null,
      offlineError: fetchError,
    };
  }

  if (policy.withdrawn) {
    return {
      status: 'withdrawn',
      shouldBlockApp: false,
      showBanner: false,
      canDismiss: true,
      headline: 'Release Withdrawn',
      detail: policy.withdrawn_reason || 'Latest release was withdrawn by administrators.',
      countdownLabel: null,
      policy,
      offlineError: null,
    };
  }

  // Prevent downgrades if installed version >= published latest version
  if (compareVersions(installedVersion, policy.latest_version) >= 0) {
    return {
      status: 'up_to_date',
      shouldBlockApp: false,
      showBanner: false,
      canDismiss: true,
      headline: 'Up to Date',
      detail: `HEVIKA AI v${installedVersion} is current.`,
      countdownLabel: null,
      policy,
      offlineError: null,
    };
  }

  const windowsUnsignedAutoInstallBlocked =
    policy.platform === 'windows' && (!policy.signed || policy.updater_eligible === false);

  const hasMandatoryDeadlineOrCritical =
    (policy.mandatory_update === true || policy.enforcement_level === 'mandatory') &&
    !windowsUnsignedAutoInstallBlocked;

  if (windowsUnsignedAutoInstallBlocked && (policy.mandatory_update === true || policy.enforcement_level === 'mandatory')) {
    return {
      status: 'reminder',
      shouldBlockApp: false,
      showBanner: true,
      canDismiss: true,
      headline: `HEVIKA AI v${policy.latest_version} Available on Portal`,
      detail:
        policy.message ||
        'Download manually from https://ai.hevikafunds.in (SHA-256 verified; automatic installer requires Authenticode signing).',
      countdownLabel: 'Manual download',
      policy,
      offlineError: null,
    };
  }

  if (hasMandatoryDeadlineOrCritical) {
    return {
      status: 'mandatory',
      shouldBlockApp: true,
      showBanner: true,
      canDismiss: false,
      headline: policy.critical_security_update
        ? `Critical Security Update Required (v${policy.latest_version})`
        : `Mandatory Update Required (v${policy.latest_version})`,
      detail:
        policy.message ||
        'The 48-hour update window has ended. Please install the required HEVIKA update to continue.',
      countdownLabel: 'Mandatory now',
      policy,
      offlineError: null,
    };
  }

  if (policy.enforcement_level === 'reminder' && policy.update_available) {
    const dismissed = dismissedVersion === `reminder:${policy.latest_version}`;
    return {
      status: 'reminder',
      shouldBlockApp: false,
      showBanner: !dismissed,
      canDismiss: true,
      headline: `Action Required: HEVIKA v${policy.latest_version} Required Soon`,
      detail:
        policy.message ||
        'Mandatory enforcement begins 48 hours after release publication. Update now to avoid interruption.',
      countdownLabel: formatRemainingHours(policy.hours_remaining),
      policy,
      offlineError: null,
    };
  }

  if (policy.enforcement_level === 'optional' && policy.update_available) {
    const dismissed =
      dismissedVersion === `optional:${policy.latest_version}` ||
      dismissedVersion === `reminder:${policy.latest_version}`;
    return {
      status: 'optional',
      shouldBlockApp: false,
      showBanner: !dismissed,
      canDismiss: true,
      headline: `HEVIKA AI v${policy.latest_version} Available`,
      detail: policy.message || 'A new stable release is available.',
      countdownLabel: formatRemainingHours(policy.hours_remaining),
      policy,
      offlineError: null,
    };
  }

  return {
    status: 'up_to_date',
    shouldBlockApp: false,
    showBanner: false,
    canDismiss: true,
    headline: 'Up to Date',
    detail: 'You are on the latest supported release.',
    countdownLabel: null,
    policy,
    offlineError: null,
  };
}
