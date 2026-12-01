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
} from 'react-native';
import { MobileTab } from './src/types';
import { storage } from './src/services/storage';
import { mobileApi } from './src/services/api_client';
import { initializeMobileStartup } from './src/services/startup';
import {
  evaluateAndroidUpdateGate,
  INSTALLED_ANDROID_VERSION,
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
import { AuthLoginScreen } from './src/screens/AuthLoginScreen';
import { colors, radii, typography, spacing } from './src/theme/tokens';

export default function App() {
  const [bootState, setBootState] = useState<'loading' | 'ready' | 'error'>('loading');
  const [bootError, setBootError] = useState<string | null>(null);
  const [storageWarning, setStorageWarning] = useState<string | null>(null);
  const [isBackendReachable, setIsBackendReachable] = useState<boolean>(false);
  const [isAuthenticated, setIsAuthenticated] = useState<boolean>(false);
  const [continueOffline, setContinueOffline] = useState<boolean>(false);

  const [activeTab, setActiveTab] = useState<MobileTab>('home');
  const [isPairingOpen, setIsPairingOpen] = useState<boolean>(false);
  const [rawUpdatePolicy, setRawUpdatePolicy] = useState<AndroidUpdateCheckPayload | null>(null);
  const [updateError, setUpdateError] = useState<string | null>(null);
  const [dismissedUpdateKey, setDismissedUpdateKey] = useState<string | null>(null);

  const syncAuthFlagsFromStorage = useCallback(() => {
    try {
      const cloud = storage.getCloudAccountState();
      const pairing = storage.getPairingState();
      setIsAuthenticated(Boolean(cloud?.token || (pairing?.isPaired && pairing?.authToken)));
    } catch {
      setIsAuthenticated(false);
    }
  }, []);

  const checkUpdates = useCallback(async () => {
    try {
      const data = await mobileApi.checkForUpdates(INSTALLED_ANDROID_VERSION);
      setRawUpdatePolicy(data);
      setUpdateError(null);
    } catch (err) {
      setRawUpdatePolicy(null);
      setUpdateError(
        mobileApi.sanitizeErrorMessage(err instanceof Error ? err.message : String(err))
      );
    }
  }, []);

  const runBootstrap = useCallback(async () => {
    setBootState('loading');
    setBootError(null);
    try {
      const result = await initializeMobileStartup({
        storage,
        api: mobileApi,
        installedVersion: INSTALLED_ANDROID_VERSION,
      });
      setIsAuthenticated(result.hasCredentials);
      setIsBackendReachable(result.isBackendReachable);
      setRawUpdatePolicy(result.updatePolicy);
      setUpdateError(result.updateError);
      setStorageWarning(result.storageWarning);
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

  useEffect(() => {
    runBootstrap();

    const sub = AppState.addEventListener('change', (nextState) => {
      if (nextState === 'active') {
        syncAuthFlagsFromStorage();
        checkUpdates();
      }
    });
    const interval = setInterval(() => {
      checkUpdates();
    }, 15 * 60 * 1000);

    return () => {
      sub.remove();
      clearInterval(interval);
    };
  }, [runBootstrap, checkUpdates, syncAuthFlagsFromStorage]);

  const updateGate = evaluateAndroidUpdateGate(
    rawUpdatePolicy,
    INSTALLED_ANDROID_VERSION,
    dismissedUpdateKey,
    updateError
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
          <TouchableOpacity
            style={styles.offlineBtn}
            onPress={() => {
              setContinueOffline(true);
              setBootState('ready');
            }}
          >
            <Text style={styles.offlineBtnText}>Open Offline Mode</Text>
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

  if (!isAuthenticated && !continueOffline) {
    return (
      <SafeAreaView style={styles.container}>
        <StatusBar barStyle="light-content" backgroundColor={colors.background} />
        <UpdateGateView
          gate={updateGate}
          onRetryCheck={checkUpdates}
          onDismiss={handleDismissUpdate}
        />
        <AuthLoginScreen
          isBackendReachable={isBackendReachable}
          storageWarning={storageWarning}
          onAuthSuccess={() => {
            syncAuthFlagsFromStorage();
            setActiveTab('home');
          }}
          onContinueOffline={() => {
            setContinueOffline(true);
            setActiveTab('home');
          }}
          onOpenPairing={() => setIsPairingOpen(true)}
        />
        <Modal visible={isPairingOpen} animationType="slide" presentationStyle="fullScreen">
          <PairingScreen
            onClose={() => {
              setIsPairingOpen(false);
              syncAuthFlagsFromStorage();
            }}
          />
        </Modal>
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
        return <SettingsScreen onOpenPairing={() => setIsPairingOpen(true)} />;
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
          onClose={() => {
            setIsPairingOpen(false);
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
