import React, { useState, useEffect } from 'react';
import {
  SafeAreaView,
  StatusBar,
  StyleSheet,
  View,
  Text,
  TouchableOpacity,
  Modal,
} from 'react-native';
import { MobileTab } from './src/types';
import { storage } from './src/services/storage';
import { HomeScreen } from './src/screens/HomeScreen';
import { ChatScreen } from './src/screens/ChatScreen';
import { TasksScreen } from './src/screens/TasksScreen';
import { WorkflowsScreen } from './src/screens/WorkflowsScreen';
import { SettingsScreen } from './src/screens/SettingsScreen';
import { PairingScreen } from './src/screens/PairingScreen';
import { colors, radii, typography, spacing } from './src/theme/tokens';

export default function App() {
  const [activeTab, setActiveTab] = useState<MobileTab>('home');
  const [isPairingOpen, setIsPairingOpen] = useState<boolean>(false);

  useEffect(() => {
    storage.loadStoredCredentials().catch(() => {
      // Corrupt credentials quarantined & cleared automatically by StorageService
    });
  }, []);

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
        <PairingScreen onClose={() => setIsPairingOpen(false)} />
      </Modal>
    </SafeAreaView>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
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
