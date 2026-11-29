import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  ScrollView,
  Alert,
} from 'react-native';
import { Header } from '../components/Header';
import { storage } from '../services/storage';
import { mobileApi } from '../services/api_client';
import { syncEngine } from '../services/sync_engine';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface SettingsScreenProps {
  onOpenPairing: () => void;
}

export const SettingsScreen: React.FC<SettingsScreenProps> = ({ onOpenPairing }) => {
  const [serverUrl, setServerUrl] = useState<string>('');
  const [isOnline, setIsOnline] = useState<boolean>(false);
  const [pairingState, setPairingState] = useState(storage.getPairingState());
  const [queueCount, setQueueCount] = useState<number>(0);

  const refreshState = async () => {
    const state = storage.getPairingState();
    setPairingState(state);
    setServerUrl(state.serverUrl);
    setQueueCount(storage.getOfflineQueue().length);
    const online = await mobileApi.checkConnection();
    setIsOnline(online);
  };

  useEffect(() => {
    refreshState();
  }, []);

  const handleSaveServerUrl = async () => {
    await storage.setPairingState({ serverUrl: serverUrl.trim() });
    const online = await mobileApi.checkConnection();
    setIsOnline(online);
    Alert.alert('Configuration Saved', online ? 'Connected to desktop successfully!' : 'Desktop unreachable at this URL.');
  };

  const handleForceSync = async () => {
    const res = await syncEngine.syncNow();
    await refreshState();
    if (res.success) {
      Alert.alert('Sync Complete', `Synchronized ${res.syncedItems} item(s) with Windows desktop.`);
    } else {
      Alert.alert('Sync Failed', res.error || 'Unable to sync.');
    }
  };

  const handleUnpair = () => {
    Alert.alert(
      'Unpair Device',
      'Unpair this phone from HEVIKA desktop? Authentication credentials will be removed. Your uncommitted offline tasks will be preserved.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Unpair (Preserve Data)',
          style: 'destructive',
          onPress: async () => {
            await storage.clearCredentials({ preservePendingData: true, reason: 'unpair' });
            await refreshState();
          },
        },
      ]
    );
  };

  const handleResetAllData = () => {
    Alert.alert(
      'Erase All Local Data',
      'Are you sure you want to permanently erase all companion credentials, cached tasks, and offline queues? This cannot be undone.',
      [
        { text: 'Cancel', style: 'cancel' },
        {
          text: 'Erase Everything',
          style: 'destructive',
          onPress: async () => {
            await storage.resetAllLocalData();
            await refreshState();
            Alert.alert('Reset Complete', 'All local data has been securely erased.');
          },
        },
      ]
    );
  };

  return (
    <View style={styles.container}>
      <Header title="Settings & Ecosystem" isOnline={isOnline} onOpenPairing={onOpenPairing} />

      <ScrollView contentContainerStyle={styles.content}>
        {/* Device State Card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Companion Identity</Text>
          <View style={styles.row}>
            <Text style={styles.label}>Device Name</Text>
            <Text style={styles.value}>{pairingState.deviceName}</Text>
          </View>
          <View style={styles.row}>
            <Text style={styles.label}>Pairing Status</Text>
            <Text style={[styles.value, { color: pairingState.isPaired ? colors.emerald : colors.amber }]}>
              {pairingState.isPaired ? 'AUTHORIZED' : 'NOT PAIRED'}
            </Text>
          </View>
          <View style={styles.row}>
            <Text style={styles.label}>Device ID</Text>
            <Text style={styles.monoValue}>{pairingState.deviceId || 'Unassigned'}</Text>
          </View>
          <View style={styles.row}>
            <Text style={styles.label}>Last Synced</Text>
            <Text style={styles.value}>
              {pairingState.lastSyncAt ? new Date(pairingState.lastSyncAt).toLocaleTimeString() : 'Never'}
            </Text>
          </View>
        </View>

        {/* Server Endpoint Card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Desktop Endpoint (Local LAN)</Text>
          <Text style={styles.desc}>
            The IP address where HEVIKA FastAPI backend is running on your Windows computer.
          </Text>

          <TextInput
            style={styles.input}
            value={serverUrl}
            onChangeText={setServerUrl}
            placeholder="http://192.168.1.150:8000"
            placeholderTextColor={colors.textMuted}
            autoCapitalize="none"
            autoCorrect={false}
          />

          <TouchableOpacity style={styles.btnPrimary} onPress={handleSaveServerUrl}>
            <Text style={styles.btnPrimaryText}>Save & Test Connection</Text>
          </TouchableOpacity>
        </View>

        {/* Sync Operations */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Data Synchronization</Text>
          <View style={styles.row}>
            <Text style={styles.label}>Offline Changes Queued</Text>
            <Text style={[styles.monoValue, { color: queueCount > 0 ? colors.amber : colors.cyan }]}>
              {queueCount}
            </Text>
          </View>

          <TouchableOpacity style={styles.btnSecondary} onPress={handleForceSync}>
            <Text style={styles.btnSecondaryText}>Force Two-Way Sync Now</Text>
          </TouchableOpacity>
        </View>

        {/* Pairing Actions */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>Security & Pairing</Text>
          <TouchableOpacity style={styles.btnSecondary} onPress={onOpenPairing}>
            <Text style={styles.btnSecondaryText}>Pair with QR Code / PIN</Text>
          </TouchableOpacity>

          {pairingState.isPaired && (
            <TouchableOpacity style={styles.btnUnpair} onPress={handleUnpair}>
              <Text style={styles.btnUnpairText}>Unpair from Desktop</Text>
            </TouchableOpacity>
          )}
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
    padding: spacing.md,
    gap: spacing.md,
    paddingBottom: 40,
  },
  card: {
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.xl,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    gap: spacing.sm,
  },
  cardTitle: {
    ...typography.h3,
    fontSize: 14,
    color: colors.textPrimary,
    marginBottom: 4,
  },
  desc: {
    ...typography.caption,
    color: colors.textMuted,
    lineHeight: 16,
  },
  row: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    paddingVertical: 4,
  },
  label: {
    ...typography.caption,
    color: colors.textSecondary,
  },
  value: {
    ...typography.bodyBold,
    fontSize: 12,
  },
  monoValue: {
    ...typography.mono,
    fontSize: 11,
  },
  input: {
    height: 44,
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    paddingHorizontal: spacing.md,
    color: colors.textPrimary,
    fontFamily: 'monospace',
    fontSize: 13,
    marginVertical: 4,
  },
  btnPrimary: {
    height: 44,
    backgroundColor: colors.cyan,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 4,
  },
  btnPrimaryText: {
    color: '#000000',
    fontWeight: '700',
    fontSize: 13,
  },
  btnSecondary: {
    height: 44,
    backgroundColor: colors.backgroundCard,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 4,
  },
  btnSecondaryText: {
    color: colors.textPrimary,
    fontWeight: '600',
    fontSize: 13,
  },
  btnUnpair: {
    height: 44,
    backgroundColor: 'rgba(244, 63, 94, 0.1)',
    borderWidth: 1,
    borderColor: 'rgba(244, 63, 94, 0.3)',
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 4,
  },
  btnUnpairText: {
    color: colors.rose,
    fontWeight: '700',
    fontSize: 13,
  },
});
