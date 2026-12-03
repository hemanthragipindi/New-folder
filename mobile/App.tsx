import React, { useState, useEffect, useCallback } from 'react';
import {
  SafeAreaView,
  StatusBar,
  StyleSheet,
  View,
  Text,
  TouchableOpacity,
  Modal,
  AppState,
  ActivityIndicator,
  Linking,
} from 'react-native';
import { MobileTab } from './src/types';
import { storage } from './src/services/storage';
import { mobileApi } from './src/services/api_client';
import { initializeMobileStartup } from './src/services/startup';
import { parseAndValidatePairingPayload } from './src/utils/pairing';
import {
  evaluateAndroidUpdateGate,
  getInstalledAndroidVersionInfo,
  PRODUCTION_ANDROID_CERT_SHA256,
  AndroidUpdateCheckPayload,
} from './src/services/update_policy';
import { UpdateGateView } from './src/components/UpdateGateView';
import { HPLogo } from './src/components/HPLogo';
import { HomeScreen } from './src/screens/HomeScreen';
import { ChatScreen } from './src/screens/ChatScreen';
import { TasksScreen } from './src/screens/TasksScreen';
import { WorkflowsScreen } from './src/screens/WorkflowsScreen';
import { SettingsScreen } from './src/screens/SettingsScreen';
import { PairingScreen } from './src/screens/PairingScreen';
import { LinkDesktopScreen } from './src/screens/LinkDesktopScreen';
import { colors, radii, typography, spacing } from './src/theme/tokens';

export default function App() {
  const [bootState, setBootState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [bootError, setBootError] = useState<string | null>(null);
  const [storageWarning, setStorageWarning] = useState<string | null>(null);
  const [revokedNotice, setRevokedNotice] = useState<string | null>(null);
  const [isBackendReachable, setIsBackendReachable] = useState<boolean>(false);
  const [isLinked, setIsLinked] = useState<boolean>(false);
  const [pendingDeepLink, setPendingDeepLink] = useState<string | null>(null);

  const [activeTab, setActiveTab] = useState<MobileTab>('home');
  const [isPairingOpen, setIsPairingOpen] = useState<boolean>(false);
  const [rawUpdatePolicy, setRawUpdatePolicy] = useState<AndroidUpdateCheckPayload | null>(null);
  const [updateError, setUpdateError] = useState<string | null>(null);
  const [dismissedUpdateKey, setDismissedUpdateKey] = useState<string | null>(null);

  const syncAuthFlagsFromStorage = useCallback(() => {
    try {
      const pairing = storage.getPairingState();
      setIsLinked(Boolean(pairing?.isPaired && pairing?.authToken && pairing?.deviceId));
    } catch {
      setIsLinked(false);
    }
  }, []);

  const installedVersionInfo = getInstalledAndroidVersionInfo();

  const checkUpdates = useCallback(async () => {
    try {
      const data = await mobileApi.checkForUpdates(
        installedVersionInfo.version,
        installedVersionInfo.versionCode
      );
      setRawUpdatePolicy(data);
      setUpdateError(null);
    } catch (err) {
      setRawUpdatePolicy(null);
      setUpdateError(
        mobileApi.sanitizeErrorMessage(err instanceof Error ? err.message : String(err))
      );
    }
  }, [installedVersionInfo.version, installedVersionInfo.versionCode]);

  const runBootstrap = useCallback(async () => {
    setBootState('loading');
    setBootError(null);
    try {
      const result = await initializeMobileStartup({
        storage,
        api: mobileApi,
        installedVersion: installedVersionInfo.version,
        installedVersionCode: installedVersionInfo.versionCode,
      });
      setIsLinked(result.destination === 'home' && result.hasCredentials);
      setIsBackendReachable(result.isBackendReachable);
      setRawUpdatePolicy(result.updatePolicy);
      setUpdateError(result.updateError);
      setStorageWarning(result.storageWarning);
      setRevokedNotice(result.revokedNotice);
      setBootState('ready');
    } catch (err) {
      setBootError(
        mobileApi.sanitizeErrorMessage(
          err instanceof Error ? err.message : 'Unable to initialize HEVIKA companion.'
        )
      );
      setBootState('error');
    }
  }, []);

  const verifyDeviceLinkOnResume = useCallback(async () => {
    const pairing = storage.getPairingState();
    if (!pairing?.isPaired || !pairing?.authToken || !pairing?.deviceId) {
      return;
    }
    try {
      await mobileApi.getDeviceInfo();
      setIsBackendReachable(true);
    } catch (err: any) {
      if (err?.name === 'AuthenticationExpiredOrRevokedError') {
        await storage.clearCredentials({ preservePendingData: false, reason: 'token_revoked' });
        setIsLinked(false);
        setRevokedNotice('This companion device was revoked from HEVIKA Desktop. Please link again.');
      }
    }
  }, []);

  const handleIncomingDeepLink = useCallback((url: string | null | undefined) => {
    if (!url) return;
    const validated = parseAndValidatePairingPayload(url);
    if (!validated.ok) {
      return;
    }
    setPendingDeepLink(url);
    const pairing = storage.getPairingState();
    if (pairing?.isPaired && pairing?.authToken) {
      setIsPairingOpen(true);
    }
  }, []);

  useEffect(() => {
    runBootstrap();
    const unsubAuth = storage.subscribeAuthChange(() => {
      syncAuthFlagsFromStorage();
    });

    void Linking.getInitialURL().then(handleIncomingDeepLink).catch(() => {});
    const urlSub = Linking.addEventListener('url', ({ url }) => {
      handleIncomingDeepLink(url);
    });

    const sub = AppState.addEventListener('change', (nextState) => {
      if (nextState === 'active') {
        syncAuthFlagsFromStorage();
        void verifyDeviceLinkOnResume();
        checkUpdates();
      }
    });
    const interval = setInterval(() => {
      checkUpdates();
    }, 15 * 60 * 1000);

    return () => {
      unsubAuth();
      urlSub.remove();
      sub.remove();
      clearInterval(interval);
    };
  }, [runBootstrap, checkUpdates, syncAuthFlagsFromStorage, verifyDeviceLinkOnResume, handleIncomingDeepLink]);

  const updateGate = evaluateAndroidUpdateGate(
    rawUpdatePolicy,
    installedVersionInfo.version,
    dismissedUpdateKey,
    updateError,
    PRODUCTION_ANDROID_CERT_SHA256,
    installedVersionInfo.versionCode
  );

  const handleDismissUpdate = () => {
    if (rawUpdatePolicy) {
      setDismissedUpdateKey(`${updateGate.status}:${rawUpdatePolicy.latest_version}`);
    } else {
      setUpdateError(null);
    }
  };

  if (bootState === 'loading') {
    return (
      <SafeAreaView style={styles.splashContainer}>
        <StatusBar barStyle="light-content" backgroundColor={colors.background} />
        <View style={styles.splashInner}>
          <HPLogo size="lg" />
          <Text style={styles.splashTitle}>HEVIKA AI</Text>
          <Text style={styles.splashSub}>Initializing secure companion...</Text>
          <ActivityIndicator size="small" color={colors.cyan} style={{ marginTop: 12 }} />
        </View>
      </SafeAreaView>
    );
  }

  if (bootState === 'error') {
    return (
      <SafeAreaView style={styles.splashContainer}>
        <StatusBar barStyle="light-content" backgroundColor={colors.background} />
        <View style={styles.errorCard}>
          <Text style={styles.errorBadge}>STARTUP RECOVERY</Text>
          <Text style={styles.errorTitle}>Unable to Complete Startup</Text>
          <Text style={styles.errorBody}>
            {bootError || 'An unexpected error occurred while initializing HEVIKA.'}
          </Text>
          <TouchableOpacity style={styles.retryBtn} onPress={runBootstrap}>
            <Text style={styles.retryBtnText}>Retry Initialization</Text>
          </TouchableOpacity>
        </View>
      </SafeAreaView>
    );
  }

  if (updateGate.shouldBlockApp) {
    return (
      <SafeAreaView style={styles.container}>
        <StatusBar barStyle="light-content" backgroundColor={colors.background} />
        <UpdateGateView
          gate={updateGate}
          onRetryCheck={checkUpdates}
          onDismiss={handleDismissUpdate}
        />
      </SafeAreaView>
    );
  }

  if (!isLinked) {
    return (
      <SafeAreaView style={styles.container}>
        <StatusBar barStyle="light-content" backgroundColor={colors.background} />
        <UpdateGateView
          gate={updateGate}
          onRetryCheck={checkUpdates}
          onDismiss={handleDismissUpdate}
        />
        <LinkDesktopScreen
          initialDeepLink={pendingDeepLink}
          revokedNotice={
            revokedNotice ||
            storageWarning ||
            (!isBackendReachable
              ? 'Server unreachable right now. Point camera at Desktop QR or check connection when ready.'
              : null)
          }
          onLinkedSuccess={() => {
            setPendingDeepLink(null);
            setRevokedNotice(null);
            syncAuthFlagsFromStorage();
            setActiveTab('home');
          }}
        />
      </SafeAreaView>
    );
  }

  const renderActiveScreen = () => {
    switch (activeTab) {
      case 'home':
        return <HomeScreen onNavigate={setActiveTab} onOpenPairing={() => setIsPairingOpen(true)} />;
      case 'chat':
        return <ChatScreen onOpenPairing={() => setIsPairingOpen(true)} />;
      case 'tasks':
        return <TasksScreen onOpenPairing={() => setIsPairingOpen(true)} />;
      case 'workflows':
        return <WorkflowsScreen onOpenPairing={() => setIsPairingOpen(true)} />;
      case 'settings':
        return (
          <SettingsScreen
            onOpenPairing={() => setIsPairingOpen(true)}
            onUnpaired={() => {
              syncAuthFlagsFromStorage();
              setRevokedNotice(null);
              setActiveTab('home');
            }}
          />
        );
      default:
        return <HomeScreen onNavigate={setActiveTab} onOpenPairing={() => setIsPairingOpen(true)} />;
    }
  };

  const navItems: { id: MobileTab; label: string; icon: string }[] = [
    { id: 'home', label: 'Home', icon: '⌂' },
    { id: 'chat', label: 'Chat', icon: '💬' },
    { id: 'tasks', label: 'Tasks', icon: '✓' },
    { id: 'workflows', label: 'Flows', icon: '⚡' },
    { id: 'settings', label: 'Settings', icon: '⚙' },
  ];

  return (
    <SafeAreaView style={styles.container}>
      <StatusBar barStyle="light-content" backgroundColor={colors.background} />

      <UpdateGateView
        gate={updateGate}
        onRetryCheck={checkUpdates}
        onDismiss={handleDismissUpdate}
      />

      <View style={styles.screenContainer}>{renderActiveScreen()}</View>

      {/* Bottom Glass Navigation Bar */}
      <View style={styles.bottomNav}>
        {navItems.map((item) => {
          const isActive = activeTab === item.id;
          return (
            <TouchableOpacity
              key={item.id}
              style={[styles.navButton, isActive && styles.navButtonActive]}
              onPress={() => setActiveTab(item.id)}
              activeOpacity={0.7}
            >
              <Text
                style={[
                  styles.navIcon,
                  { color: isActive ? colors.cyan : colors.textMuted },
                ]}
              >
                {item.icon}
              </Text>
              <Text
                style={[
                  styles.navLabel,
                  { color: isActive ? colors.cyan : colors.textMuted },
                ]}
              >
                {item.label}
              </Text>
            </TouchableOpacity>
          );
        })}
      </View>

      {/* Pairing Modal */}
      <Modal visible={isPairingOpen} animationType="slide" presentationStyle="fullScreen">
        <PairingScreen
          initialDeepLink={pendingDeepLink}
          onClose={() => {
            setIsPairingOpen(false);
            setPendingDeepLink(null);
            syncAuthFlagsFromStorage();
          }}
        />
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  splashContainer: {
    flex: 1,
    backgroundColor: colors.background,
    alignItems: 'center',
    justifyContent: 'center',
    padding: spacing.lg,
  },
  splashInner: {
    alignItems: 'center',
    gap: 8,
  },
  splashTitle: {
    ...typography.h1,
    color: colors.textPrimary,
    letterSpacing: 1.2,
    marginTop: 4,
  },
  splashSub: {
    ...typography.caption,
    color: colors.textMuted,
  },
  errorCard: {
    width: '100%',
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.xl,
    borderWidth: 1,
    borderColor: colors.amber,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  errorBadge: {
    ...typography.caption,
    color: colors.amber,
    fontWeight: '700',
    letterSpacing: 1,
  },
  errorTitle: {
    ...typography.h2,
    color: colors.textPrimary,
  },
  errorBody: {
    ...typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
  },
  retryBtn: {
    height: 46,
    borderRadius: radii.md,
    backgroundColor: colors.cyan,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 8,
  },
  retryBtnText: {
    color: '#000000',
    fontWeight: '700',
    fontSize: 14,
  },
  offlineBtn: {
    height: 42,
    alignItems: 'center',
    justifyContent: 'center',
  },
  offlineBtnText: {
    color: colors.cyan,
    fontSize: 13,
    fontWeight: '600',
  },
  screenContainer: {
    flex: 1,
  },
  bottomNav: {
    height: 60,
    flexDirection: 'row',
    backgroundColor: colors.backgroundElevated,
    borderTopWidth: 1,
    borderTopColor: colors.borderSubtle,
    alignItems: 'center',
    justifyContent: 'space-around',
    paddingHorizontal: spacing.sm,
  },
  navButton: {
    alignItems: 'center',
    justifyContent: 'center',
    paddingVertical: 6,
    paddingHorizontal: 12,
    borderRadius: radii.md,
  },
  navButtonActive: {
    backgroundColor: 'rgba(0, 240, 255, 0.08)',
  },
  navIcon: {
    fontSize: 18,
    fontWeight: '700',
    marginBottom: 2,
  },
  navLabel: {
    ...typography.caption,
    fontSize: 10,
    fontWeight: '600',
  },
});
