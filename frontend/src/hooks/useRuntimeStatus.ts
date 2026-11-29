import { useState, useEffect, useCallback } from 'react';
import { UnifiedRuntimeStatus } from '../types';
import { tauriService } from '../services/tauri';

const DEFAULT_RUNTIME_STATUS: UnifiedRuntimeStatus = {
  desktop: 'running',
  ollama: 'starting',
  ollama_installed: false,
  ollama_managed: false,
  ollama_path: null,
  backend: 'starting',
  backend_pid: null,
  model: 'checking',
  model_name: 'llama3.2:latest',
  model_installed: false,
  ai_ready: false,
  status_message: 'Initializing HEVIKA runtime services...',
  error_details: null,
  can_retry: false,
  stop_ollama_on_exit: false,
};

export function useRuntimeStatus() {
  const [status, setStatus] = useState<UnifiedRuntimeStatus>(DEFAULT_RUNTIME_STATUS);
  const [isRetrying, setIsRetrying] = useState<boolean>(false);

  const fetchStatus = useCallback(async () => {
    const res = await tauriService.getRuntimeStatus();
    if (res) {
      setStatus(res);
    }
  }, []);

  useEffect(() => {
    fetchStatus();

    // Subscribe to live push updates from Rust RuntimeManager
    let unlisten: (() => void) | null = null;
    tauriService.listenToRuntimeStatus((newStatus) => {
      setStatus(newStatus);
    }).then((fn) => {
      unlisten = fn;
    });

    const timer = setInterval(fetchStatus, 6000);
    return () => {
      clearInterval(timer);
      if (unlisten) unlisten();
    };
  }, [fetchStatus]);

  const retryStartup = async () => {
    setIsRetrying(true);
    setStatus(prev => ({
      ...prev,
      ollama: 'starting',
      backend: 'starting',
      status_message: 'Restarting coordinated startup sequence...',
    }));
    await tauriService.retryRuntimeStartup();
    setTimeout(() => {
      fetchStatus();
      setIsRetrying(false);
    }, 2500);
  };

  const setStopOllamaOnExit = async (stop: boolean) => {
    await tauriService.setStopOllamaOnExit(stop);
    setStatus(prev => ({ ...prev, stop_ollama_on_exit: stop }));
  };

  return {
    status,
    isRetrying,
    retryStartup,
    setStopOllamaOnExit,
    refetch: fetchStatus,
  };
}
