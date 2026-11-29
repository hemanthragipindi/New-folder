import React, { useEffect, useRef } from 'react';
import { View, Text, StyleSheet, Animated, Easing, TouchableOpacity } from 'react-native';
import { AIOrbState } from '../types';
import { colors, radii, typography } from '../theme/tokens';

interface AIOrbProps {
  state: AIOrbState;
  onPress?: () => void;
  size?: number;
}

export const AIOrb: React.FC<AIOrbProps> = ({ state, onPress, size = 160 }) => {
  const pulseAnim = useRef(new Animated.Value(1)).current;
  const ringAnim = useRef(new Animated.Value(0)).current;
  const rotateAnim = useRef(new Animated.Value(0)).current;

  useEffect(() => {
    // 1. Core breathing pulse animation
    const pulseLoop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulseAnim, {
          toValue: state === 'speaking' ? 1.15 : state === 'listening' ? 1.1 : 1.05,
          duration: state === 'speaking' ? 450 : state === 'listening' ? 600 : 1800,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: true,
        }),
        Animated.timing(pulseAnim, {
          toValue: 0.95,
          duration: state === 'speaking' ? 450 : state === 'listening' ? 600 : 1800,
          easing: Easing.inOut(Easing.ease),
          useNativeDriver: true,
        }),
      ])
    );
    pulseLoop.start();

    // 2. Ripple rings animation
    const ringLoop = Animated.loop(
      Animated.timing(ringAnim, {
        toValue: 1,
        duration: state === 'listening' ? 1200 : 2400,
        easing: Easing.out(Easing.ease),
        useNativeDriver: true,
      })
    );
    ringLoop.start();

    // 3. Thinking orbiting rotation
    const rotateLoop = Animated.loop(
      Animated.timing(rotateAnim, {
        toValue: 1,
        duration: 2000,
        easing: Easing.linear,
        useNativeDriver: true,
      })
    );
    if (state === 'thinking') {
      rotateLoop.start();
    } else {
      rotateAnim.setValue(0);
    }

    return () => {
      pulseLoop.stop();
      ringLoop.stop();
      rotateLoop.stop();
    };
  }, [state, pulseAnim, ringAnim, rotateAnim]);

  // Color config mapped to the 6 states
  const getStateColors = () => {
    switch (state) {
      case 'listening':
        return {
          primary: colors.cyan,
          secondary: '#38bdf8',
          glow: 'rgba(0, 240, 255, 0.4)',
          statusLabel: 'Listening...',
        };
      case 'thinking':
        return {
          primary: colors.violet,
          secondary: '#c084fc',
          glow: 'rgba(138, 43, 226, 0.4)',
          statusLabel: 'Thinking...',
        };
      case 'speaking':
        return {
          primary: '#22d3ee',
          secondary: colors.cyan,
          glow: 'rgba(34, 211, 238, 0.5)',
          statusLabel: 'Speaking...',
        };
      case 'offline':
        return {
          primary: colors.amber,
          secondary: '#d97706',
          glow: 'rgba(245, 158, 11, 0.25)',
          statusLabel: 'Offline (Local Only)',
        };
      case 'error':
        return {
          primary: colors.rose,
          secondary: '#e11d48',
          glow: 'rgba(244, 63, 94, 0.4)',
          statusLabel: 'System Error',
        };
      case 'idle':
      default:
        return {
          primary: colors.cyan,
          secondary: colors.violet,
          glow: 'rgba(0, 240, 255, 0.3)',
          statusLabel: 'HEVIKA Ready',
        };
    }
  };

  const stateCfg = getStateColors();

  const spin = rotateAnim.interpolate({
    inputRange: [0, 1],
    outputRange: ['0deg', '360deg'],
  });

  const ringScale = ringAnim.interpolate({
    inputRange: [0, 1],
    outputRange: [1, 1.6],
  });

  const ringOpacity = ringAnim.interpolate({
    inputRange: [0, 0.5, 1],
    outputRange: [0.6, 0.3, 0],
  });

  return (
    <View style={styles.container}>
      {/* Outer Ripple Ring */}
      <Animated.View
        style={[
          styles.rippleRing,
          {
            width: size,
            height: size,
            borderRadius: size / 2,
            borderColor: stateCfg.primary,
            transform: [{ scale: ringScale }],
            opacity: ringOpacity,
          },
        ]}
      />

      {/* Orbiting Arcs when Thinking */}
      {state === 'thinking' && (
        <Animated.View
          style={[
            styles.orbitRing,
            {
              width: size * 1.25,
              height: size * 1.25,
              borderRadius: (size * 1.25) / 2,
              borderColor: stateCfg.secondary,
              transform: [{ rotate: spin }],
            },
          ]}
        />
      )}

      {/* Central Assistant Orb Core */}
      <TouchableOpacity activeOpacity={0.8} onPress={onPress}>
        <Animated.View
          style={[
            styles.coreOrb,
            {
              width: size,
              height: size,
              borderRadius: size / 2,
              borderColor: stateCfg.primary,
              backgroundColor: colors.backgroundElevated,
              shadowColor: stateCfg.primary,
              transform: [{ scale: pulseAnim }],
            },
          ]}
        >
          {/* Inner ambient glow layer */}
          <View
            style={[
              styles.innerAura,
              {
                width: size * 0.75,
                height: size * 0.75,
                borderRadius: (size * 0.75) / 2,
                backgroundColor: stateCfg.glow,
              },
            ]}
          />
          <Text style={[styles.brandText, { color: stateCfg.primary }]}>H</Text>
        </Animated.View>
      </TouchableOpacity>

      {/* Status Label Badge */}
      <View style={styles.badgeContainer}>
        <View style={[styles.statusDot, { backgroundColor: stateCfg.primary }]} />
        <Text style={styles.statusText}>{stateCfg.statusLabel}</Text>
      </View>
    </View>
  );
};

const styles = StyleSheet.create({
  container: {
    alignItems: 'center',
    justifyContent: 'center',
    marginVertical: 20,
    position: 'relative',
  },
  rippleRing: {
    position: 'absolute',
    borderWidth: 1.5,
  },
  orbitRing: {
    position: 'absolute',
    borderWidth: 2,
    borderTopColor: 'transparent',
    borderBottomColor: 'transparent',
  },
  coreOrb: {
    borderWidth: 2,
    alignItems: 'center',
    justifyContent: 'center',
    shadowOffset: { width: 0, height: 0 },
    shadowOpacity: 0.8,
    shadowRadius: 20,
    elevation: 15,
  },
  innerAura: {
    position: 'absolute',
    filter: 'blur(10px)',
  },
  brandText: {
    fontSize: 38,
    fontWeight: '800',
    fontFamily: 'monospace',
    letterSpacing: 2,
  },
  badgeContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    marginTop: 20,
    paddingHorizontal: 14,
    paddingVertical: 6,
    borderRadius: radii.full,
    backgroundColor: 'rgba(17, 23, 38, 0.85)',
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    gap: 8,
  },
  statusDot: {
    width: 8,
    height: 8,
    borderRadius: 4,
  },
  statusText: {
    ...typography.caption,
    color: colors.textPrimary,
    fontWeight: '500',
  },
});
