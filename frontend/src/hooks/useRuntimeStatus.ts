import { useState, useEffect, useCallback } from 'react';
import { UnifiedRuntimeStatus } from '../types';
import { tauriService } from '../services/tauri';
import { apiService } from '../services/api';

const DEFAULT_RUNTIME_STATUS: UnifiedRuntimeStatus = {
  desktop: 'running',
  cloud_connected: false,
  cloud_status: 'checking',
  cloud_api_url: apiService.getCloudBaseUrl(),
  backend: 'starting',
  backend_pid: null,
  model_name: 'openai/gpt-oss-120b',
  ai_ready: false,
  status_message: 'Initializing HEVIKA Cloud & Local Agent...',
  error_details: null,
  can_retry: false,
};

export function useRuntimeStatus() {
  const [status, setStatus] = useState<UnifiedRuntimeStatus>(DEFAULT_RUNTIME_STATUS);
  const [isRetrying, setIsRetrying] = useState<boolean>(false);

  const fetchStatus = useCallback(async () => {
    const res = await tauriService.getRuntimeStatus();
    if (res) {
      setStatus(res);
      return;
    }

    // Web mode runtime snapshot
    try {
      await apiService.getCloudHealth();
      setStatus({
        desktop: 'web',
        cloud_connected: true,
        cloud_status: 'ready',
        cloud_api_url: apiService.getCloudBaseUrl(),
        backend: 'cloud',
        backend_pid: null,
        model_name: 'openai/gpt-oss-120b',
        ai_ready: true,
        status_message: 'Connected to HEVIKA Cloud AI.',
        error_details: null,
        can_retry: false,
      });
    } catch {
      setStatus((prev) => ({
        ...prev,
        desktop: 'web',
        cloud_connected: false,
        cloud_status: 'offline',
        ai_ready: false,
        status_message: 'HEVIKA Cloud currently unreachable.',
        can_retry: true,
      }));
    }
  }, []);

  useEffect(() => {
    fetchStatus();

    let unlisten: (() => void) | null = null;
    tauriService
      .listenToRuntimeStatus((newStatus) => {
        setStatus(newStatus);
      })
      .then((fn) => {
        unlisten = fn;
      });

    const timer = setInterval(fetchStatus, 10000);
    return () => {
      clearInterval(timer);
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
