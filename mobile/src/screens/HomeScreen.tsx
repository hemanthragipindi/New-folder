import React, { useState, useEffect } from 'react';
import { View, Text, StyleSheet, TouchableOpacity, ScrollView } from 'react-native';
import { AIOrb } from '../components/AIOrb';
import { Header } from '../components/Header';
import { AIOrbState, MobileTab } from '../types';
import { voiceService } from '../services/voice';
import { mobileApi } from '../services/api_client';
import { syncEngine } from '../services/sync_engine';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface HomeScreenProps {
  onNavigate: (tab: MobileTab) => void;
  onOpenPairing: () => void;
}

export const HomeScreen: React.FC<HomeScreenProps> = ({ onNavigate, onOpenPairing }) => {
  const [orbState, setOrbState] = useState<AIOrbState>('idle');
  const [isOnline, setIsOnline] = useState<boolean>(true);

  useEffect(() => {
    const unsub = voiceService.subscribe((s) => setOrbState(s));
    // Check initial connection safely without throwing on offline state
    mobileApi
      .checkConnection()
      .then((online) => {
        setIsOnline(online);
        if (!online) setOrbState('offline');
      })
      .catch(() => {
        setIsOnline(false);
        setOrbState('offline');
      });

    return () => unsub();
  }, []);

  const handleOrbPress = () => {
    if (orbState === 'idle') {
      voiceService.startListening();
      setTimeout(() => {
        voiceService.processPrompt();
        setTimeout(() => {
          voiceService.speakResponse();
        }, 1200);
      }, 2500);
    } else {
      voiceService.cancel();
    }
  };

  const handleManualSync = async () => {
    await syncEngine.syncNow();
    const online = await mobileApi.checkConnection();
    setIsOnline(online);
  };

  return (
    <View style={styles.container}>
      <Header isOnline={isOnline} onOpenPairing={onOpenPairing} />

      <ScrollView contentContainerStyle={styles.content}>
        {/* Core Orb Experience */}
        <View style={styles.orbSection}>
          <AIOrb state={orbState} onPress={handleOrbPress} size={150} />
          <Text style={styles.instruction}>
            {orbState === 'listening'
              ? 'Listening to your voice...'
              : orbState === 'thinking'
              ? 'Thinking via HEVIKA Cloud...'
              : orbState === 'speaking'
              ? 'Speaking response...'
              : orbState === 'offline'
              ? 'Cloud unreachable. Tap Settings to check connection.'
              : 'Tap the orb to interact with HEVIKA Cloud'}
          </Text>
        </View>

        {/* Quick Action Matrix */}
        <View style={styles.quickActions}>
          <Text style={styles.sectionTitle}>Ecosystem Actions</Text>

          <View style={styles.grid}>
            <TouchableOpacity
              style={styles.card}
              onPress={() => onNavigate('chat')}
              activeOpacity={0.75}
            >
              <View style={[styles.iconCircle, { backgroundColor: colors.cyanMuted }]}>
                <Text style={[styles.iconText, { color: colors.cyan }]}>💬</Text>
              </View>
              <Text style={styles.cardTitle}>AI Chat</Text>
              <Text style={styles.cardDesc}>Cloud AI powered by Groq</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.card}
              onPress={() => onNavigate('tasks')}
              activeOpacity={0.75}
            >
              <View style={[styles.iconCircle, { backgroundColor: colors.emeraldMuted }]}>
                <Text style={[styles.iconText, { color: colors.emerald }]}>✓</Text>
              </View>
              <Text style={styles.cardTitle}>Tasks</Text>
              <Text style={styles.cardDesc}>Shared todo list & offline queue</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.card}
              onPress={() => onNavigate('workflows')}
              activeOpacity={0.75}
            >
              <View style={[styles.iconCircle, { backgroundColor: colors.violetMuted }]}>
                <Text style={[styles.iconText, { color: colors.violet }]}>⚡</Text>
              </View>
              <Text style={styles.cardTitle}>Workflows</Text>
              <Text style={styles.cardDesc}>Remote monitoring & approvals</Text>
            </TouchableOpacity>

            <TouchableOpacity
              style={styles.card}
              onPress={onOpenPairing}
              activeOpacity={0.75}
            >
              <View style={[styles.iconCircle, { backgroundColor: colors.amberMuted }]}>
                <Text style={[styles.iconText, { color: colors.amber }]}>📱</Text>
              </View>
              <Text style={styles.cardTitle}>Pairing</Text>
              <Text style={styles.cardDesc}>QR scanner & desktop link</Text>
            </TouchableOpacity>
          </View>
        </View>

        {/* Sync Status Banner */}
        <TouchableOpacity style={styles.syncBanner} onPress={handleManualSync}>
          <View style={styles.syncRow}>
            <Text style={styles.syncLabel}>Two-Way Delta Sync</Text>
            <Text style={[styles.syncValue, { color: isOnline ? colors.emerald : colors.amber }]}>
              {isOnline ? 'Online • Tap to Sync' : 'Offline'}
            </Text>
          </View>
        </TouchableOpacity>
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
    paddingBottom: 40,
  },
  orbSection: {
    alignItems: 'center',
    justifyContent: 'center',
    marginVertical: 12,
  },
  instruction: {
    ...typography.caption,
    color: colors.textSecondary,
    marginTop: 8,
    textAlign: 'center',
  },
  quickActions: {
    marginTop: spacing.lg,
  },
  sectionTitle: {
    ...typography.h3,
    fontSize: 14,
    color: colors.textSecondary,
    marginBottom: spacing.md,
    textTransform: 'uppercase',
    letterSpacing: 1,
  },
  grid: {
    flexDirection: 'row',
    flexWrap: 'wrap',
    gap: spacing.md,
    justifyContent: 'space-between',
  },
  card: {
    width: '47%',
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.lg,
    padding: spacing.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
  },
  iconCircle: {
    width: 36,
    height: 36,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: spacing.sm,
  },
  iconText: {
    fontSize: 18,
  },
  cardTitle: {
    ...typography.bodyBold,
    marginBottom: 2,
  },
  cardDesc: {
    ...typography.caption,
    fontSize: 11,
    color: colors.textMuted,
  },
  syncBanner: {
    marginTop: spacing.xl,
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.backgroundElevated,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
  },
  syncRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
  },
  syncLabel: {
    ...typography.caption,
    fontWeight: '600',
    color: colors.textSecondary,
  },
  syncValue: {
    ...typography.mono,
    fontSize: 11,
  },
});
