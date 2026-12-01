import React, { useState, useEffect } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  ScrollView,
  Alert,
  Linking,
} from 'react-native';
import { Header } from '../components/Header';
import { storage, PRODUCTION_SERVER_URL } from '../services/storage';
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
  const [cloudAccount, setCloudAccount] = useState(storage.getCloudAccountState());
  const [queueCount, setQueueCount] = useState<number>(0);

  // Cloud Auth Form State
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState<string>('');
  const [password, setPassword] = useState<string>('');
  const [displayName, setDisplayName] = useState<string>('');
  const [isAuthenticating, setIsAuthenticating] = useState<boolean>(false);

  const refreshState = async () => {
    const state = storage.getPairingState();
    setPairingState(state);
    setCloudAccount(storage.getCloudAccountState());
    setServerUrl(state.serverUrl);
    setQueueCount(storage.getOfflineQueue().length);
    try {
      const online = await mobileApi.checkConnection();
      setIsOnline(online);
    } catch {
      setIsOnline(false);
    }
  };

  useEffect(() => {
    refreshState();
  }, []);

  const handleAuthSubmit = async () => {
    if (!email.trim() || !password) {
      Alert.alert('Missing Credentials', 'Please enter your email and password.');
      return;
    }
    setIsAuthenticating(true);
    try {
      const res =
        authMode === 'register'
          ? await mobileApi.authRegister(email.trim(), password, displayName.trim() || email.split('@')[0])
          : await mobileApi.authLogin(email.trim(), password);
      if (res.success) {
        setPassword('');
        await refreshState();
        Alert.alert('HEVIKA Cloud', res.message);
      } else {
        Alert.alert('Authentication Failed', res.message);
      }
    } catch (err) {
      Alert.alert('Authentication Error', mobileApi.sanitizeErrorMessage(String(err)));
    } finally {
      setIsAuthenticating(false);
    }
  };

  const handleCloudSignOut = async () => {
    await mobileApi.authLogout();
    await refreshState();
    Alert.alert('Signed Out', 'Cloud credentials removed from Android Keystore.');
  };

  const handleCheckUpdates = async () => {
    try {
      const res = await mobileApi.checkForUpdates('0.5.0');
      const msg = res.update_available
        ? `Update v${res.latest_version} is available! Visit ai.hevikafunds.in to download the verified APK.`
        : `You are running the latest version (v${res.latest_version}).`;
      Alert.alert(
        'HEVIKA Updates',
        msg,
        res.update_available && res.download_url
          ? [
              { text: 'Later', style: 'cancel' },
              { text: 'Open Portal', onPress: () => Linking.openURL(res.portal_url || 'https://ai.hevikafunds.in') },
            ]
          : [{ text: 'OK' }]
      );
    } catch (err) {
      Alert.alert('Update Check Failed', mobileApi.sanitizeErrorMessage(String(err)));
    }
  };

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

        {/* Cloud Account Card (Android Keystore Backed) */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>HEVIKA Cloud Account</Text>
          {cloudAccount.token ? (
            <View style={{ gap: 6 }}>
              <View style={styles.row}>
                <Text style={styles.label}>Account</Text>
                <Text style={styles.value}>{cloudAccount.displayName || cloudAccount.email}</Text>
              </View>
              <View style={styles.row}>
                <Text style={styles.label}>Keystore Protection</Text>
                <Text style={[styles.value, { color: colors.emerald }]}>Hardware Backed</Text>
              </View>
              <TouchableOpacity style={styles.btnUnpair} onPress={handleCloudSignOut}>
                <Text style={styles.btnUnpairText}>Sign Out of Cloud Account</Text>
              </TouchableOpacity>
            </View>
          ) : (
            <View style={{ gap: 6 }}>
              <Text style={styles.desc}>
                Sign in or create an account to access HEVIKA Cloud AI (https://hevika-ai.onrender.com).
              </Text>
              {authMode === 'register' && (
                <TextInput
                  style={styles.input}
                  value={displayName}
                  onChangeText={setDisplayName}
                  placeholder="Display Name"
                  placeholderTextColor={colors.textMuted}
                />
              )}
              <TextInput
                style={styles.input}
                value={email}
                onChangeText={setEmail}
                placeholder="Email"
                placeholderTextColor={colors.textMuted}
                autoCapitalize="none"
                keyboardType="email-address"
              />
              <TextInput
                style={styles.input}
                value={password}
                onChangeText={setPassword}
                placeholder="Password (min 8 chars)"
                placeholderTextColor={colors.textMuted}
                secureTextEntry
              />
              <TouchableOpacity
                style={styles.btnPrimary}
                onPress={handleAuthSubmit}
                disabled={isAuthenticating}
              >
                <Text style={styles.btnPrimaryText}>
                  {isAuthenticating ? 'Connecting...' : authMode === 'register' ? 'Create Account' : 'Sign In'}
                </Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.btnSecondary}
                onPress={() => setAuthMode(authMode === 'login' ? 'register' : 'login')}
              >
                <Text style={styles.btnSecondaryText}>
                  {authMode === 'login' ? 'Need an account? Register' : 'Already have an account? Sign In'}
                </Text>
              </TouchableOpacity>
            </View>
          )}
        </View>

        {/* Server Endpoint Card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>HEVIKA API Endpoint (HTTPS)</Text>
          <Text style={styles.desc}>
            Production Cloud API: {PRODUCTION_SERVER_URL}
          </Text>

          <TextInput
            style={styles.input}
            value={serverUrl}
            onChangeText={setServerUrl}
            placeholder={PRODUCTION_SERVER_URL}
            placeholderTextColor={colors.textMuted}
            autoCapitalize="none"
            autoCorrect={false}
          />

          <TouchableOpacity style={styles.btnPrimary} onPress={handleSaveServerUrl}>
            <Text style={styles.btnPrimaryText}>Save &amp; Test Connection</Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={styles.btnSecondary}
            onPress={() => {
              setServerUrl(PRODUCTION_SERVER_URL);
              storage.setPairingState({ serverUrl: PRODUCTION_SERVER_URL }).then(refreshState);
            }}
          >
            <Text style={styles.btnSecondaryText}>Use Production Cloud HTTPS</Text>
          </TouchableOpacity>
        </View>

        {/* Updates Card */}
        <View style={styles.card}>
          <Text style={styles.cardTitle}>App Updates &amp; Security</Text>
          <Text style={styles.desc}>
            Current Version: v0.5.0 • Updates open in the official portal (never silently installed).
          </Text>
          <TouchableOpacity style={styles.btnSecondary} onPress={handleCheckUpdates}>
            <Text style={styles.btnSecondaryText}>Check for Updates</Text>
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
