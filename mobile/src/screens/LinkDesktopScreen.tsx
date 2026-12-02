import React, { useCallback, useEffect, useRef, useState } from 'react';
import {
  ActivityIndicator,
  KeyboardAvoidingView,
  Linking,
  Platform,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from 'react-native';
import { CameraView, useCameraPermissions, type BarcodeScanningResult } from 'expo-camera';
import { HPLogo } from '../components/HPLogo';
import { mobileApi } from '../services/api_client';
import { PRODUCTION_SERVER_URL, storage } from '../services/storage';
import { colors, radii, shadows, spacing, typography } from '../theme/tokens';
import {
  parseAndValidatePairingPayload,
  validateManualLinkingCode,
  validatePairingServerUrl,
} from '../utils/pairing';

type LinkingTab = 'qr' | 'code';

type PairingFlowStatus =
  | 'idle'
  | 'connecting'
  | 'awaiting_approval'
  | 'approved'
  | 'rejected'
  | 'expired'
  | 'unreachable'
  | 'error';

interface LinkDesktopScreenProps {
  onLinkedSuccess: () => void;
  onCancelModal?: () => void;
  initialDeepLink?: string | null;
  revokedNotice?: string | null;
  isModal?: boolean;
}

const POLL_INTERVAL_MS = 2000;
const DEFAULT_DEVICE_NAME = `Android (${Platform.OS})`;

export const LinkDesktopScreen: React.FC<LinkDesktopScreenProps> = ({
  onLinkedSuccess,
  onCancelModal,
  initialDeepLink,
  revokedNotice,
  isModal = false,
}) => {
  const [activeTab, setActiveTab] = useState<LinkingTab>('qr');
  const [permission, requestPermission] = useCameraPermissions();
  const [torchOn, setTorchOn] = useState<boolean>(false);

  const [serverUrlInput, setServerUrlInput] = useState<string>(
    storage.getPairingState().serverUrl || PRODUCTION_SERVER_URL
  );
  const [manualInput, setManualInput] = useState<string>('');
  const [deviceName, setDeviceName] = useState<string>(DEFAULT_DEVICE_NAME);

  const [flowStatus, setFlowStatus] = useState<PairingFlowStatus>('idle');
  const [statusMessage, setStatusMessage] = useState<string | null>(revokedNotice || null);
  const [activeSessionId, setActiveSessionId] = useState<string | null>(null);
  const [activeCodeLabel, setActiveCodeLabel] = useState<string | null>(null);

  const scanLockedRef = useRef<boolean>(false);
  const pollTimerRef = useRef<ReturnType<typeof setInterval> | null>(null);
  const handledInitialDeepLinkRef = useRef<string | null>(null);

  const stopPolling = useCallback(() => {
    if (pollTimerRef.current) {
      clearInterval(pollTimerRef.current);
      pollTimerRef.current = null;
    }
  }, []);

  useEffect(() => {
    return () => {
      stopPolling();
    };
  }, [stopPolling]);

  useEffect(() => {
    if (revokedNotice) {
      setStatusMessage(revokedNotice);
      setFlowStatus('error');
    }
  }, [revokedNotice]);

  const startApprovalPolling = useCallback(
    (sessionId: string) => {
      stopPolling();
      setActiveSessionId(sessionId);
      setFlowStatus('awaiting_approval');
      setStatusMessage(
        'Waiting for approval on your HEVIKA Desktop app (Devices -> Approve Request).'
      );

      pollTimerRef.current = setInterval(async () => {
        try {
          const check = await mobileApi.checkPairingStatus(sessionId);

          if ((check.status === 'approved' || check.status === 'completed') && check.authToken && check.deviceId) {
            stopPolling();
            await storage.setPairingState({
              isPaired: true,
              deviceId: check.deviceId,
              authToken: check.authToken,
              deviceName: deviceName.trim() || DEFAULT_DEVICE_NAME,
              lastSyncAt: new Date().toISOString(),
            });
            setFlowStatus('approved');
            setStatusMessage('Device approved and encrypted link established.');
            setTimeout(() => {
              onLinkedSuccess();
            }, 350);
          } else if (check.status === 'rejected') {
            stopPolling();
            scanLockedRef.current = false;
            setActiveSessionId(null);
            setFlowStatus('rejected');
            setStatusMessage('Linking request was denied on HEVIKA Desktop.');
          } else if (check.status === 'expired' || check.status === 'cancelled') {
            stopPolling();
            scanLockedRef.current = false;
            setActiveSessionId(null);
            setFlowStatus('expired');
            setStatusMessage(
              check.status === 'cancelled'
                ? 'Linking session was cancelled on HEVIKA Desktop.'
                : 'Pairing session expired. Generate a fresh QR or code on Desktop and retry.'
            );
          }
        } catch (err: any) {
          const safeMsg = mobileApi.sanitizeErrorMessage(err?.message || '');
          if (/expired|404|410/i.test(safeMsg)) {
            stopPolling();
            scanLockedRef.current = false;
            setActiveSessionId(null);
            setFlowStatus('expired');
            setStatusMessage('Pairing session expired or no longer exists. Start a new link on Desktop.');
          }
          // Transient polling errors are retried until session expires or user cancels
        }
      }, POLL_INTERVAL_MS);
    },
    [deviceName, onLinkedSuccess, stopPolling]
  );

  const submitPairingChallenge = useCallback(
    async (opts: {
      serverUrl: string;
      sessionCode: string;
      qrToken: string;
      certFingerprint?: string;
    }) => {
      const targetUrlCheck = validatePairingServerUrl(opts.serverUrl);
      if (!targetUrlCheck.ok) {
        scanLockedRef.current = false;
        setFlowStatus('error');
        setStatusMessage(targetUrlCheck.reason);
        return;
      }

      setFlowStatus('connecting');
      setStatusMessage('Connecting to HEVIKA server and verifying pairing challenge...');
      setActiveCodeLabel(opts.sessionCode);

      try {
        await storage.setPairingState({
          serverUrl: targetUrlCheck.normalizedUrl,
          ...(opts.certFingerprint ? { serverFingerprint: opts.certFingerprint } : {}),
        });
        setServerUrlInput(targetUrlCheck.normalizedUrl);

        const probe = await mobileApi.probeConnection();
        if (!probe.connected) {
          scanLockedRef.current = false;
          setFlowStatus('unreachable');
          setStatusMessage(
            probe.detail ||
              'Cannot reach HEVIKA server. Check your internet or Desktop connection and retry.'
          );
          return;
        }

        const res = await mobileApi.requestPairing(
          opts.sessionCode,
          opts.qrToken,
          deviceName.trim() || DEFAULT_DEVICE_NAME
        );

        if (res.success && res.sessionId) {
          startApprovalPolling(res.sessionId);
          return;
        }

        scanLockedRef.current = false;
        setFlowStatus('error');
        setStatusMessage(mobileApi.sanitizeErrorMessage(res.message || 'Invalid or expired pairing code.'));
      } catch (err: any) {
        scanLockedRef.current = false;
        setFlowStatus('error');
        setStatusMessage(mobileApi.sanitizeErrorMessage(err?.message || 'Failed to submit pairing request.'));
      }
    },
    [deviceName, startApprovalPolling]
  );

  const handlePayloadString = useCallback(
    async (rawPayload: string) => {
      const parsed = parseAndValidatePairingPayload(rawPayload);
      if (!parsed.ok) {
        scanLockedRef.current = false;
        setFlowStatus('error');
        setStatusMessage(parsed.reason);
        return;
      }

      const resolvedServer = parsed.payload.serverUrl || serverUrlInput.trim() || PRODUCTION_SERVER_URL;
      await submitPairingChallenge({
        serverUrl: resolvedServer,
        sessionCode: parsed.payload.sessionCode,
        qrToken: parsed.payload.qrToken,
        certFingerprint: parsed.payload.certFingerprint,
      });
    },
    [serverUrlInput, submitPairingChallenge]
  );

  useEffect(() => {
    if (
      initialDeepLink &&
      initialDeepLink !== handledInitialDeepLinkRef.current &&
      flowStatus === 'idle'
    ) {
      handledInitialDeepLinkRef.current = initialDeepLink;
      scanLockedRef.current = true;
      setActiveTab('qr');
      void handlePayloadString(initialDeepLink);
    }
  }, [flowStatus, handlePayloadString, initialDeepLink]);

  const handleBarCodeScanned = useCallback(
    (result: BarcodeScanningResult) => {
      if (scanLockedRef.current) {
        return;
      }
      if (flowStatus === 'connecting' || flowStatus === 'awaiting_approval' || flowStatus === 'approved') {
        return;
      }
      scanLockedRef.current = true;
      void handlePayloadString(result.data || '');
    },
    [flowStatus, handlePayloadString]
  );

  const handleSubmitManualLink = async () => {
    const trimmed = manualInput.trim();
    if (!trimmed) {
      setFlowStatus('error');
      setStatusMessage('Enter the 6-digit linking code shown on HEVIKA Desktop.');
      return;
    }

    if (trimmed.toLowerCase().startsWith('hevika://') || trimmed.toLowerCase().startsWith('ai.hevika.companion://')) {
      await handlePayloadString(trimmed);
      return;
    }

    const codeValidation = validateManualLinkingCode(trimmed);
    if (!codeValidation.ok) {
      setFlowStatus('error');
      setStatusMessage(codeValidation.reason);
      return;
    }

    const urlValidation = validatePairingServerUrl(serverUrlInput);
    if (!urlValidation.ok) {
      setFlowStatus('error');
      setStatusMessage(urlValidation.reason);
      return;
    }

    await submitPairingChallenge({
      serverUrl: urlValidation.normalizedUrl,
      sessionCode: codeValidation.code,
      qrToken: 'MANUAL',
    });
  };

  const handleResetFlow = () => {
    stopPolling();
    scanLockedRef.current = false;
    setActiveSessionId(null);
    setActiveCodeLabel(null);
    setFlowStatus('idle');
    setStatusMessage(null);
  };

  const renderStatusBanner = () => {
    if (!statusMessage && flowStatus === 'idle') {
      return null;
    }

    const isError =
      flowStatus === 'error' ||
      flowStatus === 'rejected' ||
      flowStatus === 'expired' ||
      flowStatus === 'unreachable';
    const isSuccess = flowStatus === 'approved';
    const isWaiting = flowStatus === 'connecting' || flowStatus === 'awaiting_approval';

    return (
      <View
        style={[
          styles.statusBanner,
          isError && styles.statusBannerError,
          isSuccess && styles.statusBannerSuccess,
          isWaiting && styles.statusBannerWaiting,
        ]}
      >
        <View style={styles.statusHeaderRow}>
          {isWaiting && <ActivityIndicator size="small" color={colors.cyan} />}
          <Text
            style={[
              styles.statusTitle,
              isError && { color: colors.rose },
              isSuccess && { color: colors.emerald },
              isWaiting && { color: colors.cyan },
            ]}
          >
            {flowStatus === 'connecting'
              ? 'Connecting...'
              : flowStatus === 'awaiting_approval'
              ? `Waiting for Desktop Approval${activeCodeLabel ? ` (${activeCodeLabel})` : ''}`
              : flowStatus === 'approved'
              ? 'Linked to HEVIKA Desktop'
              : flowStatus === 'rejected'
              ? 'Request Rejected'
              : flowStatus === 'expired'
              ? 'Session Expired'
              : flowStatus === 'unreachable'
              ? 'Server Unreachable'
              : 'Linking Issue'}
          </Text>
        </View>
        {statusMessage ? <Text style={styles.statusBody}>{statusMessage}</Text> : null}

        {(isWaiting || isError) && (
          <View style={styles.statusActionRow}>
            {isWaiting ? (
              <TouchableOpacity style={styles.secondaryActionBtn} onPress={handleResetFlow}>
                <Text style={styles.secondaryActionText}>Cancel Request</Text>
              </TouchableOpacity>
            ) : (
              <TouchableOpacity style={styles.secondaryActionBtn} onPress={handleResetFlow}>
                <Text style={styles.secondaryActionText}>Try Again</Text>
              </TouchableOpacity>
            )}
          </View>
        )}
      </View>
    );
  };

  const renderCameraSection = () => {
    if (flowStatus === 'awaiting_approval' || flowStatus === 'approved') {
      return (
        <View style={styles.card}>
          <Text style={styles.sectionTitle}>Step 2: Approve on HEVIKA Desktop</Text>
          <Text style={styles.instructionText}>
            Open <Text style={styles.highlightText}>HEVIKA Desktop &gt; Devices</Text> and click{' '}
            <Text style={styles.highlightText}>Approve Device</Text> to issue a hardware-stored
            companion token for {deviceName || DEFAULT_DEVICE_NAME}.
          </Text>
          {activeSessionId ? (
            <Text style={styles.sessionMeta}>Session: {activeSessionId}</Text>
          ) : null}
        </View>
      );
    }

    if (!permission) {
      return (
        <View style={styles.cameraFallbackCard}>
          <ActivityIndicator size="large" color={colors.cyan} />
          <Text style={styles.instructionText}>Checking camera permission...</Text>
        </View>
      );
    }

    if (!permission.granted) {
      return (
        <View style={styles.cameraFallbackCard}>
          <Text style={styles.sectionTitle}>Camera Access Needed for QR Linking</Text>
          <Text style={styles.instructionText}>
            HEVIKA only uses your camera while scanning the QR code shown in HEVIKA Desktop &gt;
            Devices. You can also switch to &ldquo;Link with Code&rdquo; at any time.
          </Text>
          {permission.canAskAgain ? (
            <TouchableOpacity style={styles.primaryBtn} onPress={() => void requestPermission()}>
              <Text style={styles.primaryBtnText}>Allow Camera Access</Text>
            </TouchableOpacity>
          ) : (
            <TouchableOpacity style={styles.primaryBtn} onPress={() => void Linking.openSettings()}>
              <Text style={styles.primaryBtnText}>Open Device Settings</Text>
            </TouchableOpacity>
          )}
          <TouchableOpacity style={styles.linkSwitchBtn} onPress={() => setActiveTab('code')}>
            <Text style={styles.linkSwitchText}>Use 6-Digit Pairing Code Instead</Text>
          </TouchableOpacity>
        </View>
      );
    }

    return (
      <View style={styles.cameraCard}>
        <View style={styles.cameraViewport}>
          <CameraView
            style={styles.cameraView}
            facing="back"
            enableTorch={torchOn}
            barcodeScannerSettings={{ barcodeTypes: ['qr'] }}
            onBarcodeScanned={
              flowStatus === 'idle' && !scanLockedRef.current ? handleBarCodeScanned : undefined
            }
          />
          <View pointerEvents="none" style={styles.reticleOverlay}>
            <View style={styles.reticleBox} />
          </View>
        </View>

        <View style={styles.cameraControls}>
          <TouchableOpacity
            style={styles.controlPill}
            onPress={() => setTorchOn((prev) => !prev)}
          >
            <Text style={styles.controlPillText}>{torchOn ? 'Flash On' : 'Flash Off'}</Text>
          </TouchableOpacity>

          <TouchableOpacity
            style={styles.controlPill}
            onPress={() => {
              scanLockedRef.current = false;
              setFlowStatus('idle');
              setStatusMessage(null);
            }}
          >
            <Text style={styles.controlPillText}>Reset Scanner</Text>
          </TouchableOpacity>
        </View>

        <Text style={styles.helperCaption}>
          Point at the QR code on HEVIKA Desktop -&gt; Devices -&gt; Pair Mobile Device.
        </Text>
      </View>
    );
  };

  return (
    <KeyboardAvoidingView
      style={styles.root}
      behavior={Platform.OS === 'ios' ? 'padding' : 'height'}
    >
      <ScrollView
        contentContainerStyle={styles.scrollContent}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
      >
        <View style={styles.header}>
          <View style={styles.headerTopRow}>
            <HPLogo size="md" />
            {isModal && onCancelModal ? (
              <TouchableOpacity onPress={onCancelModal} style={styles.closeBtn}>
                <Text style={styles.closeBtnText}>Close</Text>
              </TouchableOpacity>
            ) : null}
          </View>
          <Text style={styles.title}>Link to HEVIKA Desktop</Text>
          <Text style={styles.subtitle}>
            Your Android companion connects securely to your primary HEVIKA Desktop account. No
            separate mobile password is needed.
          </Text>
        </View>

        <View style={styles.stepsCard}>
          <Text style={styles.stepsTitle}>How to link</Text>
          <Text style={styles.stepLine}>1. Open HEVIKA Desktop on Windows and go to Devices.</Text>
          <Text style={styles.stepLine}>2. Click Pair Mobile Device to generate a live QR and PIN.</Text>
          <Text style={styles.stepLine}>3. Scan the QR code below or enter the 6-digit PIN.</Text>
        </View>

        <View style={styles.tabRow}>
          <TouchableOpacity
            style={[styles.tabBtn, activeTab === 'qr' && styles.tabBtnActive]}
            onPress={() => setActiveTab('qr')}
          >
            <Text style={[styles.tabBtnText, activeTab === 'qr' && styles.tabBtnTextActive]}>
              Scan QR Code
            </Text>
          </TouchableOpacity>
          <TouchableOpacity
            style={[styles.tabBtn, activeTab === 'code' && styles.tabBtnActive]}
            onPress={() => setActiveTab('code')}
          >
            <Text style={[styles.tabBtnText, activeTab === 'code' && styles.tabBtnTextActive]}>
              Link with Code
            </Text>
          </TouchableOpacity>
        </View>

        {renderStatusBanner()}

        <View style={styles.deviceNameRow}>
          <Text style={styles.label}>This Device Name</Text>
          <TextInput
            style={styles.input}
            value={deviceName}
            onChangeText={setDeviceName}
            placeholder="Android Phone"
            placeholderTextColor={colors.textMuted}
            editable={flowStatus !== 'connecting' && flowStatus !== 'awaiting_approval'}
          />
        </View>

        {activeTab === 'qr' ? (
          renderCameraSection()
        ) : (
          <View style={styles.card}>
            <Text style={styles.label}>HEVIKA Server URL (HTTPS)</Text>
            <TextInput
              style={[styles.input, styles.monoInput]}
              value={serverUrlInput}
              onChangeText={setServerUrlInput}
              autoCapitalize="none"
              autoCorrect={false}
              keyboardType="url"
              placeholder={PRODUCTION_SERVER_URL}
              placeholderTextColor={colors.textMuted}
              editable={flowStatus !== 'connecting' && flowStatus !== 'awaiting_approval'}
            />

            <Text style={[styles.label, { marginTop: spacing.md }]}>
              6-Digit Linking Code or hevika:// Link
            </Text>
            <TextInput
              style={[styles.input, styles.codeInput]}
              value={manualInput}
              onChangeText={setManualInput}
              autoCapitalize="none"
              autoCorrect={false}
              placeholder="123456 or hevika://pair?..."
              placeholderTextColor={colors.textMuted}
              editable={flowStatus !== 'connecting' && flowStatus !== 'awaiting_approval'}
            />

            <TouchableOpacity
              style={[
                styles.primaryBtn,
                (flowStatus === 'connecting' || flowStatus === 'awaiting_approval') &&
                  styles.primaryBtnDisabled,
              ]}
              onPress={() => void handleSubmitManualLink()}
              disabled={flowStatus === 'connecting' || flowStatus === 'awaiting_approval'}
            >
              <Text style={styles.primaryBtnText}>Request Desktop Link</Text>
            </TouchableOpacity>
          </View>
        )}
      </ScrollView>
    </KeyboardAvoidingView>
  );
};

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: colors.background,
  },
  scrollContent: {
    padding: spacing.lg,
    paddingBottom: spacing.xxl,
    gap: spacing.md,
  },
  header: {
    gap: spacing.xs,
  },
  headerTopRow: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    alignItems: 'center',
    marginBottom: spacing.xs,
  },
  closeBtn: {
    paddingHorizontal: spacing.md,
    paddingVertical: spacing.xs,
    borderRadius: radii.full,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.backgroundCard,
  },
  closeBtnText: {
    ...typography.caption,
    color: colors.textPrimary,
    fontWeight: '600',
  },
  title: {
    ...typography.h1,
  },
  subtitle: {
    ...typography.body,
    lineHeight: 20,
  },
  stepsCard: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    padding: spacing.md,
    gap: 4,
  },
  stepsTitle: {
    ...typography.caption,
    color: colors.cyan,
    fontWeight: '700',
    textTransform: 'uppercase',
    letterSpacing: 0.7,
    marginBottom: 4,
  },
  stepLine: {
    ...typography.caption,
    color: colors.textSecondary,
    lineHeight: 18,
  },
  tabRow: {
    flexDirection: 'row',
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.md,
    padding: 4,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
  },
  tabBtn: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: radii.sm,
    alignItems: 'center',
  },
  tabBtnActive: {
    backgroundColor: colors.cyanMuted,
    borderWidth: 1,
    borderColor: colors.cyanBorder,
  },
  tabBtnText: {
    ...typography.bodyBold,
    color: colors.textMuted,
  },
  tabBtnTextActive: {
    color: colors.cyan,
  },
  statusBanner: {
    borderRadius: radii.md,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.backgroundCard,
    padding: spacing.md,
    gap: spacing.xs,
  },
  statusBannerWaiting: {
    borderColor: colors.cyanBorder,
    backgroundColor: colors.cyanMuted,
  },
  statusBannerSuccess: {
    borderColor: colors.emerald,
    backgroundColor: colors.emeraldMuted,
  },
  statusBannerError: {
    borderColor: colors.rose,
    backgroundColor: colors.roseMuted,
  },
  statusHeaderRow: {
    flexDirection: 'row',
    alignItems: 'center',
    gap: spacing.sm,
  },
  statusTitle: {
    ...typography.bodyBold,
  },
  statusBody: {
    ...typography.caption,
    color: colors.textPrimary,
    lineHeight: 18,
  },
  statusActionRow: {
    flexDirection: 'row',
    marginTop: spacing.xs,
  },
  secondaryActionBtn: {
    paddingHorizontal: spacing.md,
    paddingVertical: 6,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.backgroundElevated,
  },
  secondaryActionText: {
    ...typography.caption,
    color: colors.textPrimary,
    fontWeight: '600',
  },
  deviceNameRow: {
    gap: spacing.xs,
  },
  card: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    padding: spacing.lg,
    gap: spacing.xs,
    ...shadows.card,
  },
  cameraFallbackCard: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.borderSubtle,
    padding: spacing.lg,
    alignItems: 'center',
    gap: spacing.md,
  },
  cameraCard: {
    backgroundColor: colors.backgroundCard,
    borderRadius: radii.lg,
    borderWidth: 1,
    borderColor: colors.cyanBorder,
    padding: spacing.md,
    gap: spacing.sm,
  },
  cameraViewport: {
    height: 290,
    borderRadius: radii.md,
    overflow: 'hidden',
    backgroundColor: '#000',
    position: 'relative',
  },
  cameraView: {
    flex: 1,
  },
  reticleOverlay: {
    ...StyleSheet.absoluteFillObject,
    alignItems: 'center',
    justifyContent: 'center',
  },
  reticleBox: {
    width: 190,
    height: 190,
    borderRadius: radii.md,
    borderWidth: 2,
    borderColor: colors.cyan,
    backgroundColor: 'transparent',
  },
  cameraControls: {
    flexDirection: 'row',
    justifyContent: 'space-between',
    gap: spacing.sm,
  },
  controlPill: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: radii.sm,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    backgroundColor: colors.backgroundElevated,
    alignItems: 'center',
  },
  controlPillText: {
    ...typography.caption,
    color: colors.textPrimary,
    fontWeight: '600',
  },
  helperCaption: {
    ...typography.caption,
    textAlign: 'center',
    color: colors.textSecondary,
  },
  sectionTitle: {
    ...typography.h3,
    textAlign: 'center',
  },
  instructionText: {
    ...typography.body,
    textAlign: 'center',
    lineHeight: 20,
  },
  highlightText: {
    color: colors.cyan,
    fontWeight: '600',
  },
  sessionMeta: {
    ...typography.mono,
    textAlign: 'center',
    marginTop: spacing.xs,
  },
  label: {
    ...typography.caption,
    color: colors.textSecondary,
    fontWeight: '600',
  },
  input: {
    backgroundColor: colors.backgroundElevated,
    borderWidth: 1,
    borderColor: colors.borderStrong,
    borderRadius: radii.md,
    paddingHorizontal: spacing.md,
    paddingVertical: 12,
    color: colors.textPrimary,
    fontSize: 14,
  },
  monoInput: {
    fontFamily: 'monospace',
    fontSize: 12,
  },
  codeInput: {
    fontFamily: 'monospace',
    fontSize: 15,
    letterSpacing: 1,
    textAlign: 'center',
  },
  primaryBtn: {
    marginTop: spacing.md,
    backgroundColor: colors.cyan,
    borderRadius: radii.md,
    paddingVertical: 13,
    paddingHorizontal: spacing.lg,
    alignItems: 'center',
    ...shadows.glowCyan,
  },
  primaryBtnDisabled: {
    opacity: 0.5,
  },
  primaryBtnText: {
    color: '#041218',
    fontWeight: '700',
    fontSize: 15,
  },
  linkSwitchBtn: {
    paddingVertical: spacing.xs,
  },
  linkSwitchText: {
    ...typography.caption,
    color: colors.cyan,
    fontWeight: '600',
  },
});
