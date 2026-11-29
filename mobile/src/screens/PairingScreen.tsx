import React, { useState } from 'react';
import {
  View,
  Text,
  StyleSheet,
  TextInput,
  TouchableOpacity,
  ScrollView,
  ActivityIndicator,
  Alert,
} from 'react-native';
import { HPLogo } from '../components/HPLogo';
import { storage } from '../services/storage';
import { mobileApi } from '../services/api_client';
import { syncEngine } from '../services/sync_engine';
import { colors, radii, typography, spacing } from '../theme/tokens';

interface PairingScreenProps {
  onClose: () => void;
}

export const PairingScreen: React.FC<PairingScreenProps> = ({ onClose }) => {
  const [pinCode, setPinCode] = useState<string>('');
  const [serverUrl, setServerUrl] = useState<string>(storage.getPairingState().serverUrl);
  const [isScanning, setIsScanning] = useState<boolean>(true);
  const [isLoading, setIsLoading] = useState<boolean>(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  const handleManualPair = async () => {
    if (!pinCode.trim() || pinCode.length < 6) {
      Alert.alert('Invalid PIN', 'Please enter the 6-digit PIN displayed on your Windows desktop.');
      return;
    }

    setIsLoading(true);
    setStatusMessage('Connecting to Windows Desktop...');

    // Save configured server URL
    await storage.setPairingState({ serverUrl: serverUrl.trim() });

    try {
      // 1. Submit pairing request
      const reqRes = await mobileApi.requestPairing(
        pinCode.trim(),
        `token_${pinCode.trim()}`,
        'HEVIKA Android'
      );

      if (!reqRes.success || !reqRes.sessionId) {
        setStatusMessage(reqRes.message || 'Pairing request rejected.');
        setIsLoading(false);
        return;
      }

      const sessionId = reqRes.sessionId;
      setStatusMessage('Pairing request sent! Please click "Approve" on your Windows desktop.');

      // 2. Poll for desktop approval
      let attempts = 0;
      const pollTimer = setInterval(async () => {
        attempts += 1;
        try {
          const check = await mobileApi.checkPairingStatus(sessionId);
          if (check.status === 'approved') {
            clearInterval(pollTimer);
            await storage.setPairingState({
              isPaired: true,
              deviceId: check.deviceId || `dev_${Date.now()}`,
              authToken: check.authToken || null,
              lastSyncAt: new Date().toISOString(),
            });
            setStatusMessage('Pairing Approved! Initiating two-way sync...');
            await syncEngine.syncNow();
            setIsLoading(false);
            Alert.alert('Pairing Success', 'Your Android device is now connected to HEVIKA Windows.', [
              { text: 'Done', onPress: onClose },
            ]);
          } else if (check.status === 'rejected') {
            clearInterval(pollTimer);
            setStatusMessage('Pairing request was denied on Windows desktop.');
            setIsLoading(false);
          } else if (attempts > 30) {
            clearInterval(pollTimer);
            setStatusMessage('Pairing timed out. Please try again.');
            setIsLoading(false);
          }
        } catch {
          // ignore transient poll error
        }
      }, 2000);
    } catch (err) {
      setStatusMessage(`Pairing failed: ${String(err)}`);
      setIsLoading(false);
    }
  };

  const simulateQrScan = () => {
    // Simulate detecting desktop QR payload
    setPinCode('849201');
    setIsScanning(false);
  };

  return (
    <ScrollView style={styles.container} contentContainerStyle={styles.content}>
      {/* Header */}
      <View style={styles.header}>
        <HPLogo size="md" />
        <Text style={styles.title}>Pair with Windows</Text>
        <Text style={styles.subtitle}>
          Connect securely over your local network using QR code or 6-digit PIN.
        </Text>
      </View>

      {/* QR Scanner Viewfinder Simulation */}
      {isScanning ? (
        <View style={styles.scannerCard}>
          <View style={styles.viewfinder}>
            <View style={[styles.corner, styles.cornerTL]} />
            <View style={[styles.corner, styles.cornerTR]} />
            <View style={[styles.corner, styles.cornerBL]} />
            <View style={[styles.corner, styles.cornerBR]} />
            <View style={styles.scanLine} />
            <Text style={styles.scanPrompt}>Point camera at desktop QR code</Text>
          </View>
          <TouchableOpacity style={styles.scanSimButton} onPress={simulateQrScan}>
            <Text style={styles.scanSimText}>Simulate QR Detection</Text>
          </TouchableOpacity>
        </View>
      ) : (
        <View style={styles.detectedBanner}>
          <Text style={styles.detectedText}>QR Code Recognized: PIN {pinCode}</Text>
        </View>
      )}

      {/* Manual PIN Entry */}
      <View style={styles.formCard}>
        <Text style={styles.inputLabel}>Manual 6-Digit PIN</Text>
        <TextInput
          style={styles.pinInput}
          placeholder="e.g. 849201"
          placeholderTextColor={colors.textMuted}
          keyboardType="numeric"
          maxLength={6}
          value={pinCode}
          onChangeText={setPinCode}
        />

        <Text style={[styles.inputLabel, { marginTop: spacing.md }]}>Windows Desktop Server LAN IP</Text>
        <TextInput
          style={styles.textInput}
          placeholder="http://192.168.1.150:8000"
          placeholderTextColor={colors.textMuted}
          value={serverUrl}
          onChangeText={setServerUrl}
          autoCapitalize="none"
          autoCorrect={false}
        />

        {statusMessage && (
          <View style={styles.statusBox}>
            <Text style={styles.statusBoxText}>{statusMessage}</Text>
          </View>
        )}

        <TouchableOpacity
          style={[styles.pairButton, (!pinCode || isLoading) && styles.pairButtonDisabled]}
          onPress={handleManualPair}
          disabled={!pinCode || isLoading}
        >
          {isLoading ? (
            <ActivityIndicator size="small" color="#000000" />
          ) : (
            <Text style={styles.pairButtonText}>Connect & Request Pairing</Text>
          )}
        </TouchableOpacity>

        <TouchableOpacity style={styles.cancelButton} onPress={onClose}>
          <Text style={styles.cancelButtonText}>Cancel</Text>
        </TouchableOpacity>
      </View>
    </ScrollView>
  );
};

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: colors.background,
  },
  content: {
    padding: spacing.lg,
    alignItems: 'center',
    paddingBottom: 40,
  },
  header: {
    alignItems: 'center',
    marginVertical: spacing.lg,
    gap: 8,
  },
  title: {
    ...typography.h2,
    marginTop: 4,
  },
  subtitle: {
    ...typography.caption,
    textAlign: 'center',
    maxWidth: 280,
  },
  scannerCard: {
    width: '100%',
    alignItems: 'center',
    marginBottom: spacing.lg,
  },
  viewfinder: {
    width: 220,
    height: 220,
    borderRadius: radii.lg,
    backgroundColor: 'rgba(12, 16, 26, 0.7)',
    borderWidth: 1,
    borderColor: 'rgba(0, 240, 255, 0.2)',
    alignItems: 'center',
    justifyContent: 'center',
    position: 'relative',
    overflow: 'hidden',
  },
  corner: {
    position: 'absolute',
    width: 24,
    height: 24,
    borderColor: colors.cyan,
  },
  cornerTL: { top: 12, left: 12, borderTopWidth: 3, borderLeftWidth: 3 },
  cornerTR: { top: 12, right: 12, borderTopWidth: 3, borderRightWidth: 3 },
  cornerBL: { bottom: 12, left: 12, borderBottomWidth: 3, borderLeftWidth: 3 },
  cornerBR: { bottom: 12, right: 12, borderBottomWidth: 3, borderRightWidth: 3 },
  scanLine: {
    width: '80%',
    height: 2,
    backgroundColor: colors.cyan,
    opacity: 0.7,
  },
  scanPrompt: {
    ...typography.caption,
    color: colors.cyan,
    marginTop: 16,
    fontSize: 11,
  },
  scanSimButton: {
    marginTop: 10,
    paddingVertical: 6,
    paddingHorizontal: 14,
    borderRadius: radii.full,
    backgroundColor: colors.cyanMuted,
    borderWidth: 1,
    borderColor: colors.cyanBorder,
  },
  scanSimText: {
    ...typography.caption,
    color: colors.cyan,
    fontWeight: '600',
  },
  detectedBanner: {
    paddingVertical: 10,
    paddingHorizontal: 16,
    backgroundColor: colors.emeraldMuted,
    borderWidth: 1,
    borderColor: colors.emerald,
    borderRadius: radii.md,
    marginBottom: spacing.md,
    width: '100%',
    alignItems: 'center',
  },
  detectedText: {
    ...typography.caption,
    color: colors.emerald,
    fontWeight: '600',
  },
  formCard: {
    width: '100%',
    backgroundColor: colors.backgroundElevated,
    borderRadius: radii.xl,
    padding: spacing.lg,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    gap: 8,
  },
  inputLabel: {
    ...typography.caption,
    fontWeight: '600',
    color: colors.textSecondary,
    marginBottom: 4,
  },
  pinInput: {
    height: 54,
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1.5,
    borderColor: colors.cyanBorder,
    color: colors.cyan,
    fontSize: 24,
    fontWeight: '700',
    fontFamily: 'monospace',
    textAlign: 'center',
    letterSpacing: 6,
  },
  textInput: {
    height: 44,
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    color: colors.textPrimary,
    paddingHorizontal: spacing.md,
    fontSize: 13,
    fontFamily: 'monospace',
  },
  statusBox: {
    padding: spacing.md,
    borderRadius: radii.md,
    backgroundColor: colors.backgroundCard,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    marginVertical: spacing.sm,
  },
  statusBoxText: {
    ...typography.caption,
    color: colors.cyan,
    textAlign: 'center',
  },
  pairButton: {
    height: 48,
    backgroundColor: colors.cyan,
    borderRadius: radii.md,
    alignItems: 'center',
    justifyContent: 'center',
    marginTop: spacing.sm,
  },
  pairButtonDisabled: {
    opacity: 0.5,
  },
  pairButtonText: {
    color: '#000000',
    fontWeight: '700',
    fontSize: 14,
  },
  cancelButton: {
    height: 40,
    alignItems: 'center',
    justifyContent: 'center',
  },
  cancelButtonText: {
    ...typography.caption,
    color: colors.textMuted,
  },
});
