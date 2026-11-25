import { useState, useEffect, useCallback } from 'react';
import { BackendStatusState } from '../types';
import { apiService } from '../services/api';

export function useBackendStatus(pollIntervalMs: number = 10000): BackendStatusState & { refetch: () => Promise<void> } {
  const [state, setState] = useState<BackendStatusState>({
    isConnected: false,
    isLoading: true,
    error: null,
    lastChecked: null,
    latencyMs: null,
    health: null,
    info: null,
  });

  const checkStatus = useCallback(async () => {
    const startTime = performance.now();
    try {
      const [health, info] = await Promise.all([
        apiService.getHealth(),
        apiService.getInfo(),
      ]);
      const latency = Math.round(performance.now() - startTime);

      setState({
        isConnected: true,
        isLoading: false,
        error: null,
        lastChecked: new Date(),
        latencyMs: latency,
        health,
        info,
      });
    } catch (err: unknown) {
      const latency = Math.round(performance.now() - startTime);
      const errorMessage = err instanceof Error ? err.message : 'Unknown connection error';
      setState(prev => ({
        ...prev,
        isConnected: false,
        isLoading: false,
        error: errorMessage,
        lastChecked: new Date(),
        latencyMs: latency,
      }));
    }
  }, []);

  useEffect(() => {
    checkStatus();
    const interval = setInterval(checkStatus, pollIntervalMs);
    return () => clearInterval(interval);
  }, [checkStatus, pollIntervalMs]);

  return { ...state, refetch: checkStatus };
}
