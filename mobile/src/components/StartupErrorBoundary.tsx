import React from 'react';
import {
  SafeAreaView,
  View,
  Text,
  TouchableOpacity,
  StyleSheet,
  ScrollView,
} from 'react-native';
import { colors, radii, spacing, typography } from '../theme/tokens';
import { mobileApi } from '../services/api_client';

interface StartupErrorBoundaryState {
  hasError: boolean;
  errorMessage: string | null;
  retryNonce: number;
}

interface StartupErrorBoundaryProps {
  children: React.ReactNode;
}

/**
 * Top-level React Error Boundary ensuring unexpected UI or initialization exceptions
 * render a dark, recoverable recovery screen instead of crashing the Android process.
 */
export class StartupErrorBoundary extends React.Component<
  StartupErrorBoundaryProps,
  StartupErrorBoundaryState
> {
  constructor(props: StartupErrorBoundaryProps) {
    super(props);
    this.state = {
      hasError: false,
      errorMessage: null,
      retryNonce: 0,
    };
  }

  static getDerivedStateFromError(error: unknown): Partial<StartupErrorBoundaryState> {
    const raw = error instanceof Error ? `${error.name}: ${error.message}` : String(error);
    return {
      hasError: true,
      errorMessage: mobileApi.sanitizeErrorMessage(raw || 'Unexpected runtime error'),
    };
  }

  componentDidCatch(error: unknown, info: React.ErrorInfo): void {
    try {
      const msg = mobileApi.sanitizeErrorMessage(String(error));
      console.warn('[HEVIKA ErrorBoundary]', msg, info?.componentStack || '');
    } catch {
      // Ignore secondary logging failures
    }
  }

  private handleRetry = (): void => {
    this.setState((prev) => ({
      hasError: false,
      errorMessage: null,
      retryNonce: prev.retryNonce + 1,
    }));
  };

  render(): React.ReactNode {
    if (this.state.hasError) {
      return (
        <SafeAreaView style={styles.container}>
          <ScrollView contentContainerStyle={styles.content}>
            <View style={styles.card}>
              <Text style={styles.badge}>SAFE RECOVERY MODE</Text>
              <Text style={styles.title}>HEVIKA Encountered a Startup Error</Text>
              <Text style={styles.subtitle}>
                Your local credentials and offline tasks remain safely preserved in protected storage.
              </Text>
              <View style={styles.detailBox}>
                <Text style={styles.detailText}>
                  {this.state.errorMessage || 'Unknown initialization error.'}
                </Text>
              </View>
              <TouchableOpacity style={styles.retryButton} onPress={this.handleRetry} activeOpacity={0.8}>
                <Text style={styles.retryText}>Retry Startup</Text>
              </TouchableOpacity>
            </View>
          </ScrollView>
        </SafeAreaView>
      );
    }

    return <React.Fragment key={this.state.retryNonce}>{this.props.children}</React.Fragment>;
  }
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    flexGrow: 1,
    justifyContent: 'center',
    padding: spacing.lg,
  },
  card: {
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.xl,
    borderWidth: 1,
    borderColor: colors.amber,
    padding: spacing.lg,
    gap: spacing.md,
  },
  badge: {
    ...typography.caption,
    color: colors.amber,
    fontWeight: '700',
    letterSpacing: 1.2,
  },
  title: {
    ...typography.h2,
    color: colors.textPrimary,
  },
  subtitle: {
    ...typography.body,
    color: colors.textSecondary,
    lineHeight: 20,
  },
  detailBox: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    padding: spacing.md,
  },
  detailText: {
    fontFamily: 'monospace',
    fontSize: 12,
    color: colors.textMuted,
  },
  retryButton: {
    height: 46,
    borderRadius: radii.md,
    backgroundColor: colors.cyan,
    alignItems: 'center',
    justifyContent: 'center',
  },
  retryText: {
    color: '#000000',
    fontWeight: '700',
    fontSize: 14,
  },
});
