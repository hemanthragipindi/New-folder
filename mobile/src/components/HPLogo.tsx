import React from 'react';
import { View, Text, StyleSheet } from 'react-native';
import { colors, radii } from '../theme/tokens';

interface HPLogoProps {
  size?: 'sm' | 'md' | 'lg';
}

export const HPLogo: React.FC<HPLogoProps> = ({ size = 'md' }) => {
  const dim = size === 'sm' ? 28 : size === 'lg' ? 44 : 36;
  const fontSize = size === 'sm' ? 12 : size === 'lg' ? 18 : 15;

  return (
    <View
      style={[
        styles.container,
        {
          width: dim,
          height: dim,
          borderRadius: radii.md,
        },
      ]}
    >
      <View style={styles.innerGlow} />
      <Text style={[styles.monogram, { fontSize }]}>HP</Text>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    backgroundColor: '#0c121e',
    borderWidth: 1.5,
    borderColor: 'rgba(0, 240, 255, 0.4)',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    overflow: 'hidden',
  },
  innerGlow: {
    ...StyleSheet.absoluteFillObject,
    backgroundColor: 'rgba(0, 240, 255, 0.08)',
  },
  monogram: {
    fontWeight: '800',
    color: colors.cyan,
    letterSpacing: 1,
    fontFamily: 'monospace',
  },
});
