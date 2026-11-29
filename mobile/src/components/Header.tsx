import React from 'react';
import { View, Text, StyleSheet, TouchableOpacity } from 'react-native';
import { HPLogo } from './HPLogo';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface HeaderProps {
  title?: string;
  isOnline: boolean;
  onOpenPairing?: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  title = 'HEVIKA AI',
  isOnline,
  onOpenPairing,
}) => {
  return (
    <View style={styles.container}>
      <View style={styles.left}>
        <HPLogo size="sm" />
        <View style={styles.titleCol}>
          <Text style={styles.title}>{title}</Text>
          <Text style={styles.subtitle}>Mobile Ecosystem Node</Text>
        </View>
      </View>

      <TouchableOpacity
        style={[
          styles.statusPill,
          {
            backgroundColor: isOnline ? colors.emeraldMuted : colors.amberMuted,
            borderColor: isOnline ? colors.emerald : colors.amber,
          },
        ]}
        onPress={onOpenPairing}
        activeOpacity={0.7}
      >
        <View
          style={[
            styles.dot,
            { backgroundColor: isOnline ? colors.emerald : colors.amber },
          ]}
        />
        <Text
          style={[
            styles.statusLabel,
            { color: isOnline ? colors.emerald : colors.amber },
          ]}
        >
          {isOnline ? 'Synced' : 'Pair Desktop'}
        </Text>
      </TouchableOpacity>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    height: 56,
    flexDirection: 'row',
    alignItems: 'center',
    justifyContent: 'space-between',
    paddingHorizontal: spacing.md,
    backgroundColor: colors.background,
    borderBottomWidth: 1,
    borderBottomColor: colors.borderSubtle,
  },
  left: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 10,
  },
  titleCol: {
    justifyContent: 'center',
  },
  title: {
    ...typography.h3,
    fontSize: 15,
    letterSpacing: 0.5,
  },
  subtitle: {
    ...typography.caption,
    fontSize: 10,
    color: colors.textMuted,
  },
  statusPill: {
    flexDirection: 'row',
    alignItems: 'center',
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: radii.full,
    borderWidth: 1,
    gap: 6,
  },
  dot: {
    width: 6,
    height: 6,
    borderRadius: 3,
  },
  statusLabel: {
    fontSize: 11,
    fontWeight: '600',
    fontFamily: 'monospace',
  },
});
