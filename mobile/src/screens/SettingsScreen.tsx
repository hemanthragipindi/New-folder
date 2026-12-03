import React, { useEffect, useState } from 'react';
import {
  ActivityIndicator,
  Alert,
  Linking,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { Header } from '../components/Header';
import { mobileApi } from '../services/api_client';
import { storage } from '../services/storage';
import { syncEngine } from '../services/sync_engine';
import {
  evaluateAndroidUpdateGate,
  getInstalledAndroidVersionInfo,
  PRODUCTION_ANDROID_CERT_SHA256,
} from '../services/update_policy';
import { colors, radii, spacing, typography } from '../theme/tokens';
import { validatePairingServerUrl } from '../utils/pairing';

interface SettingsScreenProps {
  onOpenPairing: () => void;
  onUnpaired?: () => void;
}

export const SettingsScreen: React.FC<SettingsScreenProps> = ({
  onOpenPairing,
  onUnpaired,
}) => {
  const [serverUrl, setServerUrl] = useState<string>('');
  const [isOnline, setIsOnline] = useState<boolean>(false);
  const [pairingState, setPairingState] = useState(storage.getPairingState());
  const [queueCount, setQueueCount] = useState<number>(0);
  const [linkedOwner, setLinkedOwner] = useState<string | null>(null);
  const [isCheckingDevice, setIsCheckingDevice] = useState<boolean>(false);
  const [isSyncing, setIsSyncing] = useState<boolean>(false);

  const adapterInfo = storage.getAdapterInfo();

  const refreshState = async () => {
    const state = storage.getPairingState();
    setPairingState(state);
    setServerUrl(state.serverUrl);
    setQueueCount(storage.getPendingUnsyncedCount());

    const probe = await mobileApi.probeConnection();
    setIsOnline(probe.connected);

    if (probe.connected && state.isPaired && state.authToken) {
      setIsCheckingDevice(true);
      try {
        const info = await mobileApi.getDeviceInfo();
        setLinkedOwner(info.owner_id || null);
      } catch (err: any) {
        if (err?.name === 'AuthenticationExpiredOrRevokedError') {
          await storage.clearCredentials({ preservePendingData: false, reason: 'token_revoked' });
          setPairingState(storage.getPairingState());
          setLinkedOwner(null);
          onUnpaired?.();
        }
      } finally {
        setIsCheckingDevice(false);
      }
    }
  };

  useEffect(() => {
    void refreshState();
  }, []);

  const installedVersionInfo = getInstalledAndroidVersionInfo();

  const handleCheckUpdates = async () => {
    try {
      const policy = await mobileApi.checkForUpdates(
        installedVersionInfo.version,
        installedVersionInfo.versionCode
      );
      const decision = evaluateAndroidUpdateGate(
        policy,
        installedVersionInfo.version,
        null,
        null,
        PRODUCTION_ANDROID_CERT_SHA256,
        installedVersionInfo.versionCode
      );
      if (decision.status === 'up_to_date') {
        Alert.alert(
          'HEVIKA Mobile Up to Date',
          `You are running the latest version (${installedVersionInfo.version}, build ${installedVersionInfo.versionCode}).`
        );
      } else {
        const message =
          decision.detail ||
          `HEVIKA Android v${policy?.latest_version || installedVersionInfo.version} status: ${decision.status}.`;
        if (decision.targetUrl && decision.targetUrl.toLowerCase().startsWith('https://')) {
          const targetUrl = decision.targetUrl;
          Alert.alert(decision.headline, message, [
            { text: 'Later', style: 'cancel' },
            {
              text: decision.actionLabel || 'Open Update',
              onPress: () => {
                void Linking.openURL(targetUrl).catch(() => undefined);
              },
            },
          ]);
        } else {
          Alert.alert(decision.headline, message);
        }
      }
    } catch (err: any) {
      Alert.alert(
        'Update Check Failed',
        mobileApi.sanitizeErrorMessage(err?.message || 'Unknown error.')
      );
    }
  };

  const handleSaveServerUrl = async () => {
    const validation = validatePairingServerUrl(serverUrl);
    if (!validation.ok) {
      Alert.alert('Invalid Server URL', validation.reason);
      return;
    }

    await storage.setPairingState({ serverUrl: validation.normalizedUrl });
    setServerUrl(validation.normalizedUrl);

    const probe = await mobileApi.probeConnection();
    setIsOnline(probe.connected);
    Alert.alert(
      'Endpoint Saved',
      probe.connected
        ? `Connected to ${validation.normalizedUrl}`
        : `Saved ${validation.normalizedUrl}, but the server health probe failed (${probe.detail || 'unreachable'}).`
    );
  };

  const handleForceSync = async () => {
    setIsSyncing(true);
    try {
      const res = await syncEngine.syncNow();
      setQueueCount(storage.getPendingUnsyncedCount());
      setPairingState(storage.getPairingState());
      Alert.alert(
        res.success ? 'Sync Complete' : 'Sync Pending',
        res.success
          ? `Synced ${res.syncedItems} update(s).`
          : res.error || 'Desktop / Cloud unreachable. Changes remain queued locally.'
      );
    } finally {
      setIsSyncing(false);
    }
  };

  const handleUnpair = () => {
    Alert.alert(
      'Unlink This Device',
      'Disconnect this phone from HEVIKA Desktop and wipe local companion credentials?',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Unlink',
          style: 'destructive',
          onPress: async () => {
            await storage.clearCredentials({ preservePendingData: false, reason: 'logout' });
            setPairingState(storage.getPairingState());
            setLinkedOwner(null);
            onUnpaired?.();
          },
        },
      ]
    );
  };

  const handleResetAllData = () => {
    Alert.alert(
      'Erase All Local Data',
      'This deletes cached conversations, offline tasks, sync queue items, and device linking keys on this phone.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Erase Everything',
          style: 'destructive',
          onPress: async () => {
            await storage.resetAllLocalData();
            setPairingState(storage.getPairingState());
            setQueueCount(0);
            setLinkedOwner(null);
            onUnpaired?.();
          },
        },
      ]
    );
  };

  return (
    <View style={styles.container}>
      <Header title="Companion Settings" isOnline={isOnline} onOpenPairing={onOpenPairing} />

      <ScrollView contentContainerStyle={styles.content}>
        <View style={styles.card}>
          <View style={styles.rowHeader}>
            <Text style={styles.cardTitle}>Linked HEVIKA Desktop</Text>
            {isCheckingDevice && <ActivityIndicator size="small" color={colors.cyan} />}
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Link Status</Text>
            <Text
              style={[
                styles.infoValue,
                { color: pairingState.isPaired ? colors.emerald : colors.rose },
              ]}
            >
              {pairingState.isPaired ? 'Linked Companion' : 'Not Linked'}
            </Text>
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Device Name</Text>
            <Text style={styles.infoValue}>{pairingState.deviceName || 'Android Phone'}</Text>
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Device ID</Text>
            <Text style={styles.monoValue}>{pairingState.deviceId || 'None'}</Text>
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Desktop Account</Text>
            <Text style={styles.monoValue}>{linkedOwner || (pairingState.isPaired ? 'Verified offline' : 'None')}</Text>
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Secure Storage</Text>
            <Text style={styles.infoValue}>
              {adapterInfo.isHardwareBacked ? 'Android Keystore' : adapterInfo.adapterName}
            </Text>
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Connection</Text>
            <Text style={[styles.infoValue, { color: isOnline ? colors.emerald : colors.amber }]}>
              {isOnline ? 'Connected' : 'Offline / Unreachable'}
            </Text>
          </View>

          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Offline Queue</Text>
            <Text style={styles.infoValue}>{queueCount} pending</Text>
          </View>

          <View style={styles.buttonRow}>
            <TouchableOpacity style={styles.secondaryBtn} onPress={onOpenPairing}>
              <Text style={styles.secondaryBtnText}>Switch Desktop</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.secondaryBtn}
              onPress={() => void handleForceSync()}
              disabled={isSyncing}
            >
              <Text style={styles.secondaryBtnText}>
                {isSyncing ? 'Syncing...' : 'Sync Now'}
              </Text>
            </TouchableOpacity>
          </View>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Backend Server Endpoint</Text>
          <Text style={styles.helperText}>
            Production requires HTTPS. Local loopback (10.0.2.2 / localhost) is permitted only for
            local development.
          </Text>
          <TextInput
            style={styles.input}
            value={serverUrl}
            onChangeText={setServerUrl}
            autoCapitalize="none"
            autoCorrect={false}
            keyboardType="url"
            placeholder="https://hevika-ai.onrender.com"
            placeholderTextColor={colors.textMuted}
          />
          <TouchableOpacity style={styles.primaryBtn} onPress={() => void handleSaveServerUrl()}>
            <Text style={styles.primaryBtnText}>Save &amp; Test Connection</Text>
          </TouchableOpacity>
        </View>

        <View style={styles.card}>
          <Text style={styles.cardTitle}>Application &amp; Security</Text>
          <View style={styles.infoRow}>
            <Text style={styles.infoLabel}>Installed Version</Text>
            <Text style={styles.monoValue}>
              v{installedVersionInfo.version} (build {installedVersionInfo.versionCode})
            </Text>
          </View>

          <TouchableOpacity style={styles.secondaryBtnFull} onPress={() => void handleCheckUpdates()}>
            <Text style={styles.secondaryBtnText}>Check for Updates</Text>
          </TouchableOpacity>

          <TouchableOpacity style={styles.dangerBtn} onPress={handleUnpair}>
            <Text style={styles.dangerBtnText}>Unlink Device</Text>
          </TouchableOpacity>

          <TouchableOpacity style={styles.dangerBtnOutline} onPress={handleResetAllData}>
            <Text style={styles.dangerBtnText}>Erase All Local Data</Text>
          </TouchableOpacity>
        </View>
      </ScrollView>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    padding: spacing.lg,
    paddingBottom: spacing.xxl,
    gap: spacing.md,
  },
  card: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  rowHeader: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  cardTitle: {
    ...typography.h3,
    marginBottom: 4,
  },
  helperText: {
    ...typography.caption,
    lineHeight: 18,
  },
  infoRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 4,
    borderBottomWidth: 1,
    borderBottomColor: colors.borderSubtle,
  },
  infoLabel: {
    ...typography.caption,
    color: colors.textSecondary,
  },
  infoValue: {
    ...typography.bodyBold,
    fontSize: 13,
  },
  monoValue: {
    ...typography.mono,
    maxWidth: '60%',
  },
  buttonRow: {
    flexDirection: 'row',
    gap: spacing.sm,
    marginTop: spacing.xs,
  },
  secondaryBtn: {
    flex: 1,
    backgroundColor: colors.backgroundElevated,
    borderWidth: 1,
    borderColor: colors.cyanBorder,
    borderRadius: radii.md,
    paddingVertical: 11,
    alignItems: 'center',
  },
  secondaryBtnFull: {
    backgroundColor: colors.backgroundElevated,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    paddingVertical: 12,
    alignItems: 'center',
    marginTop: spacing.xs,
  },
  secondaryBtnText: {
    color: colors.cyan,
    fontWeight: '600',
    fontSize: 13,
  },
  input: {
    backgroundColor: colors.backgroundElevated,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    paddingHorizontal: spacing.md,
    paddingVertical: 11,
    color: colors.textPrimary,
    fontFamily: 'monospace',
    fontSize: 12,
  },
  primaryBtn: {
    backgroundColor: colors.cyan,
    borderRadius: radii.md,
    paddingVertical: 12,
    alignItems: 'center',
  },
  primaryBtnText: {
    color: '#041218',
    fontWeight: '700',
    fontSize: 14,
  },
  dangerBtn: {
    backgroundColor: colors.roseMuted,
    borderWidth: 1,
    borderColor: colors.rose,
    borderRadius: radii.md,
    paddingVertical: 12,
    alignItems: 'center',
    marginTop: spacing.xs,
  },
  dangerBtnOutline: {
    borderWidth: 1,
    borderColor: colors.rose,
    borderRadius: radii.md,
    paddingVertical: 12,
    alignItems: 'center',
  },
  dangerBtnText: {
    color: colors.rose,
    fontWeight: '700',
    fontSize: 13,
  },
});
