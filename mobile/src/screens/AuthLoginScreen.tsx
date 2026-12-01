import React, { useState } from 'react';
import {
  View,
  Text,
  TextInput,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
  ActivityIndicator,
} from 'react-native';
import { HPLogo } from '../components/HPLogo';
import { mobileApi } from '../services/api_client';
import { colors, radii, spacing, typography } from '../theme/tokens';

interface AuthLoginScreenProps {
  isBackendReachable: boolean;
  storageWarning?: string | null;
  onAuthSuccess: () => void;
  onContinueOffline: () => void;
  onOpenPairing: () => void;
}

export const AuthLoginScreen: React.FC<AuthLoginScreenProps> = ({
  isBackendReachable,
  storageWarning,
  onAuthSuccess,
  onContinueOffline,
  onOpenPairing,
}) => {
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const handleSubmit = async () => {
    const cleanEmail = email.trim();
    if (!cleanEmail || !password) {
      setErrorMsg('Please enter your email and password.');
      return;
    }
    setErrorMsg(null);
    setIsSubmitting(true);
    try {
      const res =
        mode === 'register'
          ? await mobileApi.authRegister(cleanEmail, password, displayName.trim() || cleanEmail.split('@')[0])
          : await mobileApi.authLogin(cleanEmail, password);

      if (res.success) {
        setPassword('');
        onAuthSuccess();
      } else {
        setErrorMsg(res.message || 'Sign in failed. Please check your credentials.');
      }
    } catch (err) {
      setErrorMsg(
        mobileApi.sanitizeErrorMessage(
          err instanceof Error ? err.message : 'Unable to reach HEVIKA Cloud right now.'
        )
      );
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.container} keyboardShouldPersistTaps="handled">
      <View style={styles.brandBlock}>
        <HPLogo size="lg" />
        <Text style={styles.title}>HEVIKA AI</Text>
        <Text style={styles.tagline}>Your Intelligence. Your Control.</Text>
        <View style={[styles.statusBadge, !isBackendReachable && styles.statusBadgeOffline]}>
          <View
            style={[
              styles.statusDot,
              { backgroundColor: isBackendReachable ? colors.emerald : colors.amber },
            ]}
          />
          <Text
            style={[
              styles.statusText,
              { color: isBackendReachable ? colors.emerald : colors.amber },
            ]}
          >
            {isBackendReachable
              ? 'Cloud Connected (hevika-ai.onrender.com)'
              : 'Offline / Cloud Unreachable — Local Mode Ready'}
          </Text>
        </View>
      </View>

      {storageWarning ? (
        <View style={styles.warningCard}>
          <Text style={styles.warningTitle}>Secure Storage Reset Notice</Text>
          <Text style={styles.warningBody}>
            Android Keystore credentials could not be read and were cleared safely ({storageWarning}).
            Please sign in again.
          </Text>
        </View>
      ) : null}

      <View style={styles.card}>
        <Text style={styles.cardTitle}>
          {mode === 'login' ? 'Sign In to HEVIKA Cloud' : 'Create HEVIKA Cloud Account'}
        </Text>

        {mode === 'register' ? (
          <TextInput
            style={styles.input}
            value={displayName}
            onChangeText={setDisplayName}
            placeholder="Display Name"
            placeholderTextColor={colors.textMuted}
          />
        ) : null}

        <TextInput
          style={styles.input}
          value={email}
          onChangeText={setEmail}
          placeholder="Email address"
          placeholderTextColor={colors.textMuted}
          autoCapitalize="none"
          autoCorrect={false}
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

        {errorMsg ? (
          <View style={styles.errorBox}>
            <Text style={styles.errorText}>{errorMsg}</Text>
          </View>
        ) : null}

        <TouchableOpacity
          style={[styles.primaryBtn, isSubmitting && styles.btnDisabled]}
          onPress={handleSubmit}
          disabled={isSubmitting}
          activeOpacity={0.8}
        >
          {isSubmitting ? (
            <ActivityIndicator size="small" color="#000000" />
          ) : (
            <Text style={styles.primaryBtnText}>
              {mode === 'login' ? 'Sign In' : 'Create Account'}
            </Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity
          style={styles.switchBtn}
          onPress={() => {
            setErrorMsg(null);
            setMode(mode === 'login' ? 'register' : 'login');
          }}
        >
          <Text style={styles.switchText}>
            {mode === 'login'
              ? 'Need a HEVIKA account? Create one'
              : 'Already have an account? Sign In'}
          </Text>
        </TouchableOpacity>
      </View>

      <View style={styles.secondaryActions}>
        <TouchableOpacity style={styles.secondaryBtn} onPress={onOpenPairing} activeOpacity={0.8}>
          <Text style={styles.secondaryBtnText}>Pair Windows Desktop Instead</Text>
        </TouchableOpacity>

        <TouchableOpacity style={styles.ghostBtn} onPress={onContinueOffline} activeOpacity={0.8}>
          <Text style={styles.ghostBtnText}>Continue Offline (Local Tasks & Preview)</Text>
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flexGrow: 1,
    padding: spacing.lg,
    justifyContent: 'center',
    backgroundColor: colors.background,
    gap: spacing.md,
  },
  brandBlock: {
    alignItems: 'center',
    gap: 8,
    marginBottom: spacing.sm,
  },
  title: {
    ...typography.h1,
    color: colors.textPrimary,
    letterSpacing: 1,
  },
  tagline: {
    ...typography.caption,
    color: colors.cyan,
    fontSize: 12,
  },
  statusBadge: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: 6,
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: radii.full,
    backgroundColor: colors.emeraldMuted,
    borderWidth: 1,
    borderColor: colors.emerald,
    marginTop: 4,
  },
  statusBadgeOffline: {
    backgroundColor: colors.amberMuted,
    borderColor: colors.amber,
  },
  statusDot: {
    width: 7,
    height: 7,
    borderRadius: 4,
  },
  statusText: {
    fontSize: 11,
    fontWeight: '600',
  },
  warningCard: {
    backgroundColor: 'rgba(245, 158, 11, 0.12)',
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.amber,
    padding: spacing.md,
    gap: 4,
  },
  warningTitle: {
    fontSize: 12,
    fontWeight: '700',
    color: colors.amber,
  },
  warningBody: {
    fontSize: 11,
    color: colors.textSecondary,
    lineHeight: 16,
  },
  card: {
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.xl,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    padding: spacing.lg,
    gap: spacing.sm,
  },
  cardTitle: {
    ...typography.h3,
    color: colors.textPrimary,
    marginBottom: 4,
  },
  input: {
    height: 46,
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    color: colors.textPrimary,
    paddingHorizontal: spacing.md,
    fontSize: 14,
  },
  errorBox: {
    backgroundColor: 'rgba(239, 68, 68, 0.14)',
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: '#ef4444',
    padding: spacing.sm,
  },
  errorText: {
    fontSize: 12,
    color: '#fca5a5',
  },
  primaryBtn: {
    height: 46,
    borderRadius: radii.md,
    backgroundColor: colors.cyan,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: 4,
  },
  btnDisabled: {
    opacity: 0.6,
  },
  primaryBtnText: {
    color: '#000000',
    fontWeight: '700',
    fontSize: 14,
  },
  switchBtn: {
    alignItems: 'center',
    paddingVertical: 8,
  },
  switchText: {
    color: colors.cyan,
    fontSize: 12,
    fontWeight: '600',
  },
  secondaryActions: {
    gap: spacing.sm,
  },
  secondaryBtn: {
    height: 44,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.cyanBorder,
    backgroundColor: colors.cyanMuted,
    alignItems: 'center',
    justifyContent: 'center',
  },
  secondaryBtnText: {
    color: colors.cyan,
    fontSize: 13,
    fontWeight: '600',
  },
  ghostBtn: {
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  ghostBtnText: {
    color: colors.textMuted,
    fontSize: 12,
    fontWeight: '600',
  },
});
