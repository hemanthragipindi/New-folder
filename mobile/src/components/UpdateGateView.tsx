import React, { useState } from 'react';
import {
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
  Linking,
  ActivityIndicator,
} from 'react-native';
import {
  AndroidUpdateGateState,
  getInstalledAndroidVersionInfo,
} from '../services/update_policy';
import { colors, radii, spacing, typography } from '../theme/tokens';

interface UpdateGateViewProps {
  gate: AndroidUpdateGateState;
  onRetryCheck: () => Promise<void>;
  onDismiss: () => void;
}

export const UpdateGateView: React.FC<UpdateGateViewProps> = ({
  gate,
  onRetryCheck,
  onDismiss,
}) => {
  const [isChecking, setIsChecking] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const handleRetry = async () => {
    setIsChecking(true);
    setActionError(null);
    try {
      await onRetryCheck();
    } finally {
      setIsChecking(false);
    }
  };

  const handleOpenUpdateTarget = async () => {
    setActionError(null);
    const candidate = (gate.targetUrl || gate.policy?.portal_url || 'https://ai.hevikafunds.in').trim();
    const url = /^https:\/\//i.test(candidate) ? candidate : 'https://ai.hevikafunds.in';
    try {
      const supported = await Linking.canOpenURL(url);
      if (!supported) {
        setActionError('Unable to open update URL on this device.');
        return;
      }
      await Linking.openURL(url);
    } catch {
      setActionError('Failed to open verified update link.');
    }
  };

  // Safe non-blocking banner when offline
  if (gate.status === 'offline_grace' && gate.showBanner) {
    return (
      <View style={styles.bannerAmber}>
        <Text style={styles.bannerTitle}>{gate.headline}</Text>
        <Text style={styles.bannerDetail}>{gate.detail}</Text>
        <View style={styles.bannerActions}>
          <TouchableOpacity style={styles.btnSmallPrimary} onPress={handleRetry} disabled={isChecking}>
            <Text style={styles.btnSmallPrimaryText}>{isChecking ? 'Checking...' : 'Retry'}</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.btnSmallGhost} onPress={onDismiss}>
            <Text style={styles.btnSmallGhostText}>Dismiss</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }

  // Optional (0-24h) or Reminder (24-48h) banner
  if (!gate.shouldBlockApp && gate.showBanner && gate.policy) {
    const isReminder = gate.status === 'reminder';
    return (
      <View style={isReminder ? styles.bannerAmber : styles.bannerCyan}>
        <View style={styles.bannerHeaderRow}>
          <Text style={styles.bannerTitle}>{gate.headline}</Text>
          {gate.countdownLabel ? (
            <Text style={styles.countdownBadge}>{gate.countdownLabel}</Text>
          ) : null}
        </View>
        <Text style={styles.bannerDetail}>{gate.detail}</Text>
        {actionError ? <Text style={styles.errorText}>{actionError}</Text> : null}
        <View style={styles.bannerActions}>
          <TouchableOpacity style={styles.btnSmallPrimary} onPress={handleOpenUpdateTarget}>
            <Text style={styles.btnSmallPrimaryText}>Update Now</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.btnSmallGhost} onPress={onDismiss}>
            <Text style={styles.btnSmallGhostText}>Remind Me Later</Text>
          </TouchableOpacity>
        </View>
      </View>
    );
  }

  // Full-Screen Mandatory Blocking Update Gate (>=48h or critical security)
  if (gate.shouldBlockApp && gate.policy) {
    const policy = gate.policy;
    return (
      <ScrollView contentContainerStyle={styles.blockingContainer}>
        <View style={styles.blockingCard}>
          <Text style={styles.mandatoryBadge}>
            {policy.critical_security_update
              ? 'CRITICAL SECURITY ENFORCEMENT'
              : '48-HOUR GRACE PERIOD EXPIRED'}
          </Text>
          <Text style={styles.blockingTitle}>{gate.headline}</Text>
          <Text style={styles.blockingDetail}>{gate.detail}</Text>

          <View style={styles.metaBox}>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>Installed Version</Text>
              <Text style={styles.metaDanger}>
                v{getInstalledAndroidVersionInfo().version} (build{' '}
                {getInstalledAndroidVersionInfo().versionCode})
              </Text>
            </View>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>Required Version</Text>
              <Text style={styles.metaAccent}>v{policy.latest_version}</Text>
            </View>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>Published (UTC)</Text>
              <Text style={styles.metaMono}>{policy.release_published_at}</Text>
            </View>
            <View style={styles.metaRow}>
              <Text style={styles.metaLabel}>Deadline (UTC)</Text>
              <Text style={styles.metaMono}>{policy.mandatory_after}</Text>
            </View>
            {policy.sha256 ? (
              <View style={styles.metaCol}>
                <Text style={styles.metaLabel}>Verified APK SHA-256</Text>
                <Text style={styles.metaHash}>{policy.sha256}</Text>
              </View>
            ) : null}
          </View>

          {policy.release_notes?.length > 0 ? (
            <View style={styles.notesBox}>
              <Text style={styles.notesTitle}>Release Notes</Text>
              {policy.release_notes.map((n, idx) => (
                <Text key={idx} style={styles.noteLine}>
                  • {n}
                </Text>
              ))}
            </View>
          ) : null}

          {actionError ? <Text style={styles.errorText}>{actionError}</Text> : null}

          <TouchableOpacity style={styles.btnBlockingPrimary} onPress={handleOpenUpdateTarget}>
            <Text style={styles.btnBlockingPrimaryText}>{gate.actionLabel}</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.btnBlockingSecondary}
            onPress={handleRetry}
            disabled={isChecking}
          >
            {isChecking ? (
              <ActivityIndicator size="small" color={colors.cyan} />
            ) : (
              <Text style={styles.btnBlockingSecondaryText}>Re-Check Version Status</Text>
            )}
          </TouchableOpacity>

          <Text style={styles.safetyFooter}>
            Android requires manual installation confirmation. Your Keystore account session, device
            pairing, and offline queue remain preserved after updating.
          </Text>
        </View>
      </ScrollView>
    );
  }

  return null;
};

const styles = StyleSheet.create({
  bannerCyan: {
    backgroundColor: 'rgba(8, 51, 68, 0.92)',
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(34, 211, 238, 0.4)',
    padding: spacing.md,
    gap: 6,
  },
  bannerAmber: {
    backgroundColor: 'rgba(69, 26, 3, 0.92)',
    borderBottomWidth: 1,
    borderBottomColor: 'rgba(245, 158, 11, 0.45)',
    padding: spacing.md,
    gap: 6,
  },
  bannerHeaderRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    gap: 8,
  },
  bannerTitle: {
    ...typography.h3,
    fontSize: 13,
    color: colors.textPrimary,
    flex: 1,
  },
  countdownBadge: {
    fontSize: 10,
    fontWeight: '700',
    color: colors.cyan,
    backgroundColor: 'rgba(2, 6, 23, 0.7)',
    paddingHorizontal: 8,
    paddingVertical: 3,
    borderRadius: 999,
  },
  bannerDetail: {
    ...typography.body,
    fontSize: 12,
    color: colors.textSecondary,
  },
  bannerActions: {
    flexDirection: 'row',
    gap: 8,
    marginTop: 4,
  },
  btnSmallPrimary: {
    backgroundColor: colors.cyan,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: radii.md,
  },
  btnSmallPrimaryText: {
    color: '#020617',
    fontWeight: '700',
    fontSize: 12,
  },
  btnSmallGhost: {
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    paddingHorizontal: 12,
    paddingVertical: 7,
    borderRadius: radii.md,
  },
  btnSmallGhostText: {
    color: colors.textSecondary,
    fontSize: 12,
  },
  blockingContainer: {
    flexGrow: 1,
    backgroundColor: colors.background,
    justifyContent: 'center',
    padding: spacing.lg,
  },
  blockingCard: {
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.xl,
    borderWidth: 1,
    borderColor: 'rgba(34, 211, 238, 0.35)',
    padding: spacing.lg,
    gap: spacing.md,
  },
  mandatoryBadge: {
    color: '#fda4af',
    fontSize: 11,
    fontWeight: '700',
    letterSpacing: 0.8,
  },
  blockingTitle: {
    ...typography.h2,
    fontSize: 20,
    color: colors.textPrimary,
  },
  blockingDetail: {
    ...typography.body,
    fontSize: 13,
    color: colors.textSecondary,
    lineHeight: 19,
  },
  metaBox: {
    backgroundColor: 'rgba(2, 6, 23, 0.7)',
    borderRadius: radii.lg,
    padding: spacing.md,
    gap: 8,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
  },
  metaRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: 8,
  },
  metaCol: {
    gap: 4,
    paddingTop: 4,
    borderTopWidth: 1,
    borderTopColor: colors.borderSubtle,
  },
  metaLabel: {
    fontSize: 11,
    color: colors.textMuted,
  },
  metaDanger: {
    fontSize: 12,
    fontWeight: '700',
    color: '#fb7185',
  },
  metaAccent: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.cyan,
  },
  metaMono: {
    fontSize: 11,
    color: colors.textSecondary,
  },
  metaHash: {
    fontSize: 10,
    color: colors.cyan,
  },
  notesBox: {
    backgroundColor: 'rgba(15, 23, 42, 0.6)',
    borderRadius: radii.lg,
    padding: spacing.md,
    gap: 4,
  },
  notesTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.textPrimary,
    marginBottom: 2,
  },
  noteLine: {
    fontSize: 12,
    color: colors.textSecondary,
  },
  btnBlockingPrimary: {
    backgroundColor: colors.cyan,
    borderRadius: radii.lg,
    paddingVertical: 14,
    alignItems: 'center',
  },
  btnBlockingPrimaryText: {
    color: '#020617',
    fontWeight: '800',
    fontSize: 14,
  },
  btnBlockingSecondary: {
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    borderRadius: radii.lg,
    paddingVertical: 12,
    alignItems: 'center',
  },
  btnBlockingSecondaryText: {
    color: colors.cyan,
    fontWeight: '600',
    fontSize: 13,
  },
  safetyFooter: {
    fontSize: 11,
    color: colors.textMuted,
    textAlign: 'center',
    lineHeight: 16,
  },
  errorText: {
    fontSize: 12,
    color: '#fda4af',
  },
});
