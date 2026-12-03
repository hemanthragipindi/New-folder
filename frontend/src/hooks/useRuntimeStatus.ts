import { useState, useEffect, useCallback, useRef } from 'react';
import { AIStatusResponse, HealthResponse, UnifiedRuntimeStatus } from '../types';
import { tauriService } from '../services/tauri';
import { apiService } from '../services/api';

const DEFAULT_RUNTIME_STATUS: UnifiedRuntimeStatus = {
  desktop: 'running',
  cloud_connected: false,
  cloud_status: 'checking',
  cloud_api_url: apiService.getCloudBaseUrl(),
  backend: 'starting',
  backend_pid: null,
  model_name: 'Checking...',
  ai_ready: false,
  status_message: 'Initializing HEVIKA Cloud & Local Agent...',
  error_details: null,
  can_retry: false,
  ai_provider: 'groq',
  database_ready: false,
  groq_ready: false,
  model_available: false,
  auth_valid: false,
  auth_status: 'anonymous',
};

export function reconcileRuntimeStatus(
  baseStatus: UnifiedRuntimeStatus,
  healthResult: PromiseSettledResult<HealthResponse>,
  aiStatusResult: PromiseSettledResult<AIStatusResponse>
): UnifiedRuntimeStatus {
  const isWeb = baseStatus.desktop === 'web';
  const localBackendOk = isWeb || baseStatus.backend === 'ready';

  const healthData = healthResult.status === 'fulfilled' ? healthResult.value : null;
  const aiData = aiStatusResult.status === 'fulfilled' ? aiStatusResult.value : null;
  const aiFailed = aiStatusResult.status === 'rejected';

  const cloudConnected = Boolean((healthData || aiData || baseStatus.cloud_connected) && (!aiFailed || healthData));
  const databaseReady =
    aiData?.database_ready ?? healthData?.database_ready ?? (healthData ? healthData.status === 'healthy' : Boolean(baseStatus.database_ready));
  const aiProvider = aiData?.provider || healthData?.ai_provider || baseStatus.ai_provider || 'groq';

  // Never trust cached/Rust-side readiness if the dashboard's own Cloud API probe failed (e.g. CORS/TLS/network)
  const groqReady = aiFailed
    ? false
    : aiData
    ? Boolean(aiData.provider_ready ?? aiData.is_connected)
    : Boolean(baseStatus.groq_ready);
  const modelAvailable = aiFailed
    ? false
    : aiData
    ? Boolean(aiData.model_available)
    : Boolean(baseStatus.model_available);
  const modelName = aiFailed
    ? 'Unavailable'
    : aiData?.selected_model || (cloudConnected ? baseStatus.model_name : 'Offline');

  const authStatus = aiData?.auth_status || baseStatus.auth_status || 'anonymous';
  const authValid = aiData?.auth_valid ?? Boolean(baseStatus.auth_valid);

  // HTTP /health 200 alone NEVER marks ai_ready = true: requires Cloud API + Provider + Model + DB + Local Agent (desktop)
  const aiReady = Boolean(
    !aiFailed && cloudConnected && groqReady && modelAvailable && databaseReady && localBackendOk
  );

  let cloudStatus = 'offline';
  if (cloudConnected) {
    cloudStatus = !aiFailed && groqReady && modelAvailable && databaseReady ? 'ready' : 'degraded';
  }

  let statusMessage = baseStatus.status_message;
  let errorDetails = baseStatus.error_details ?? null;

  if (!cloudConnected) {
    const errReason =
      aiStatusResult.status === 'rejected' && aiStatusResult.reason instanceof Error
        ? aiStatusResult.reason.message
        : healthResult.status === 'rejected' && healthResult.reason instanceof Error
        ? healthResult.reason.message
        : `HEVIKA Cloud (${baseStatus.cloud_api_url}) is currently unreachable.`;
    statusMessage = isWeb
      ? 'HEVIKA Cloud currently unreachable.'
      : 'Cloud AI offline. Local Windows controls remain active.';
    errorDetails = errReason;
  } else if (aiFailed) {
    const errReason =
      aiStatusResult.reason instanceof Error
        ? aiStatusResult.reason.message
        : String(aiStatusResult.reason || 'Cloud AI API check failed from dashboard.');
    statusMessage = 'Cloud API unreachable from dashboard (check network, TLS, or CORS).';
    errorDetails = errReason;
  } else if (!databaseReady) {
    statusMessage = 'Cloud API reachable, but database health is degraded.';
    errorDetails = 'Cloud database readiness check failed.';
  } else if (!groqReady || !modelAvailable) {
    statusMessage = 'Cloud API reachable, but AI provider or model is unavailable.';
    errorDetails = aiData?.guidance || 'Groq Cloud AI inference is unavailable.';
  } else if (!localBackendOk) {
    statusMessage = 'Cloud AI available; waiting for Local Windows Agent.';
  } else {
    statusMessage = isWeb
      ? 'Connected to HEVIKA Cloud AI.'
      : 'HEVIKA Cloud & Local Agent Ready.';
    errorDetails = null;
  }

  return {
    ...baseStatus,
    cloud_connected: cloudConnected,
    cloud_status: cloudStatus,
    ai_provider: aiProvider,
    database_ready: Boolean(databaseReady),
    groq_ready: groqReady,
    model_available: modelAvailable,
    model_name: modelName,
    auth_valid: authValid,
    auth_status: authStatus,
    ai_ready: aiReady,
    status_message: statusMessage,
    error_details: errorDetails,
    can_retry: !aiReady,
  };
}

export function useRuntimeStatus() {
  const [status, setStatus] = useState<UnifiedRuntimeStatus>(DEFAULT_RUNTIME_STATUS);
  const [isRetrying, setIsRetrying] = useState<boolean>(false);
  const webApiErrorRef = useRef<string | null>(null);

  const fetchStatus = useCallback(async () => {
    const tauriRes = await tauriService.getRuntimeStatus();
    const isDesktop = tauriService.isTauri();
    const baseSnapshot: UnifiedRuntimeStatus = tauriRes || {
      ...DEFAULT_RUNTIME_STATUS,
      desktop: 'web',
      backend: 'cloud',
      cloud_api_url: apiService.getCloudBaseUrl(),
    };

    // In Tauri desktop tray mode, avoid firing redundant HTTPS probes from hidden windows;
    // Rust RuntimeManager pushes live updates every 20s and frontend enriches auth when visible.
    if (isDesktop && typeof document !== 'undefined' && document.hidden && tauriRes) {
      setStatus(tauriRes);
      return;
    }

    const [healthRes, aiStatusRes] = await Promise.allSettled([
      isDesktop && tauriRes
        ? Promise.resolve({
            status: tauriRes.cloud_connected ? 'healthy' : 'degraded',
            uptime_seconds: 0,
            timestamp: new Date().toISOString(),
            version: '0.4.0',
            environment: 'production',
            platform: 'Windows',
            database_ready: tauriRes.database_ready,
            ai_provider: tauriRes.ai_provider,
            ai_configured: tauriRes.groq_ready,
          } as HealthResponse)
        : apiService.getCloudHealth(),
      apiService.getAIStatus(),
    ]);

    if (aiStatusRes.status === 'rejected') {
      webApiErrorRef.current =
        aiStatusRes.reason instanceof Error
          ? aiStatusRes.reason.message
          : String(aiStatusRes.reason || 'Cloud AI API check failed from dashboard.');
    } else {
      webApiErrorRef.current = null;
    }

    setStatus(reconcileRuntimeStatus(baseSnapshot, healthRes, aiStatusRes));
  }, []);

  useEffect(() => {
    fetchStatus();

    let unlisten: (() => void) | null = null;
    tauriService
      .listenToRuntimeStatus((newStatus) => {
        setStatus((prev) => {
          const webErr = webApiErrorRef.current;
          if (webErr) {
            return {
              ...newStatus,
              cloud_status: newStatus.cloud_connected ? 'degraded' : 'offline',
              groq_ready: false,
              model_available: false,
              model_name: 'Unavailable',
              ai_ready: false,
              status_message: 'Cloud API unreachable from dashboard (check network, TLS, or CORS).',
              error_details: webErr,
              can_retry: true,
              auth_valid: prev.auth_valid,
              auth_status: prev.auth_status,
            };
          }
          return {
            ...newStatus,
            auth_valid: prev.auth_valid,
            auth_status: prev.auth_status,
          };
        });
      })
      .then((fn) => {
        unlisten = fn;
      });

    const isDesktop = tauriService.isTauri();
    const pollMs = isDesktop ? 60000 : 30000;
    const timer = setInterval(() => {
      if (typeof document === 'undefined' || !document.hidden) {
        fetchStatus();
      }
    }, pollMs);

    const onVisibilityChange = () => {
      if (typeof document !== 'undefined' && !document.hidden) {
        fetchStatus();
      }
    };
    if (typeof document !== 'undefined') {
      document.addEventListener('visibilitychange', onVisibilityChange);
    }

    return () => {
      clearInterval(timer);
      if (typeof document !== 'undefined') {
        document.removeEventListener('visibilitychange', onVisibilityChange);
      }
      if (unlisten) unlisten();
    };
  }, [fetchStatus]);

  const retryStartup = async () => {
    setIsRetrying(true);
    setStatus((prev) => ({
      ...prev,
      cloud_status: 'checking',
      backend: 'starting',
      status_message: 'Reconnecting HEVIKA Cloud & Local Agent...',
    }));
    await tauriService.retryRuntimeStartup();
    setTimeout(() => {
      fetchStatus();
      setIsRetrying(false);
    }, 2000);
  };

  return {
    status,
    isRetrying,
    retryStartup,
    refetch: fetchStatus,
  };
}
