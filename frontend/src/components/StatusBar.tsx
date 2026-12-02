import React from 'react';
import { Terminal, Shield, Cloud, Layers, Server, Activity } from 'lucide-react';
import { BackendStatusState, UnifiedRuntimeStatus } from '../types';

interface StatusBarProps {
  status: BackendStatusState;
  runtimeStatus?: UnifiedRuntimeStatus;
  onOpenRuntimeModal?: () => void;
}

export function formatProviderModelLabel(runtimeStatus: UnifiedRuntimeStatus): string {
  const provider = (runtimeStatus.ai_provider || 'groq').toUpperCase();
  if (runtimeStatus.cloud_status === 'checking' && (!runtimeStatus.model_name || runtimeStatus.model_name === 'Checking...')) {
    return `${provider}: CHECKING`;
  }
  if (!runtimeStatus.cloud_connected) {
    return `${provider}: OFFLINE`;
  }
  if (!runtimeStatus.groq_ready) {
    return `${provider}: UNAVAILABLE`;
  }
  const rawModel = runtimeStatus.model_name || '';
  const shortModel = rawModel.includes('/') ? rawModel.split('/').pop() || rawModel : rawModel;
  if (!runtimeStatus.model_available) {
    return `${provider}: ${shortModel || 'MISSING'} (UNAVAILABLE)`;
  }
  return `${provider}: ${shortModel || 'READY'}`;
}

export function deriveOverallAILabel(runtimeStatus: UnifiedRuntimeStatus): 'READY' | 'DEGRADED' | 'OFFLINE' | 'CHECKING' {
  if (runtimeStatus.ai_ready) return 'READY';
  if (runtimeStatus.cloud_status === 'checking') return 'CHECKING';
  if (!runtimeStatus.cloud_connected) return 'OFFLINE';
  return 'DEGRADED';
}

export const StatusBar: React.FC<StatusBarProps> = ({
  status,
  runtimeStatus,
  onOpenRuntimeModal,
}) => {
  const getPillColor = (val?: string) => {
    switch (val?.toLowerCase()) {
      case 'ready':
      case 'running':
      case 'cloud':
        return 'text-emerald-400 bg-emerald-950/60 border-emerald-800/80';
      case 'starting':
      case 'checking':
      case 'initializing':
        return 'text-cyan-400 bg-cyan-950/60 border-cyan-800/80';
      case 'offline':
      case 'degraded':
        return 'text-amber-400 bg-amber-950/60 border-amber-800/80';
      default:
        return 'text-rose-400 bg-rose-950/60 border-rose-800/80';
    }
  };

  const modelPillTone = (rs: UnifiedRuntimeStatus): string => {
    if (rs.cloud_status === 'checking') {
      return 'text-cyan-300 bg-cyan-950/40 border-cyan-800/60';
    }
    if (rs.cloud_connected && rs.groq_ready && rs.model_available) {
      return 'text-cyan-300 bg-cyan-950/40 border-cyan-800/60';
    }
    if (!rs.cloud_connected) {
      return 'text-amber-400 bg-amber-950/50 border-amber-800/70';
    }
    return 'text-rose-400 bg-rose-950/50 border-rose-800/70';
  };

  const overallAILabel = runtimeStatus ? deriveOverallAILabel(runtimeStatus) : 'CHECKING';

  return (
    <footer className="h-8 px-4 bg-[#05070d] border-t border-slate-800/80 text-[11px] font-mono text-slate-400 flex items-center justify-between z-20 select-none">
      <div className="flex items-center gap-3 overflow-hidden">
        <button
          onClick={onOpenRuntimeModal}
          className="flex items-center gap-1.5 text-cyan-400 hover:text-cyan-300 transition-colors"
          title="Open HEVIKA Service Health"
        >
          <Terminal className="w-3 h-3" />
          <span className="font-semibold">HEVIKA-RUNTIME</span>
        </button>

        <span className="text-slate-700">|</span>

        {runtimeStatus && (
          <div className="flex items-center gap-2 overflow-hidden">
            <button
              onClick={onOpenRuntimeModal}
              className={`px-1.5 py-0.5 rounded border text-[10px] flex items-center gap-1 transition-transform hover:scale-105 ${getPillColor(
                runtimeStatus.cloud_status
              )}`}
              title={`Cloud API (${runtimeStatus.cloud_api_url}): ${runtimeStatus.cloud_status}`}
            >
              <Cloud className="w-2.5 h-2.5" />
              <span>CLOUD: {runtimeStatus.cloud_status.toUpperCase()}</span>
            </button>

            <button
              onClick={onOpenRuntimeModal}
              className={`hidden sm:flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] transition-transform hover:scale-105 ${getPillColor(
                runtimeStatus.backend
              )}`}
              title={`Local Windows Agent: ${runtimeStatus.backend}`}
            >
              <Server className="w-2.5 h-2.5" />
              <span>AGENT: {runtimeStatus.backend.toUpperCase()}</span>
            </button>

            <button
              onClick={onOpenRuntimeModal}
              className={`hidden md:flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] transition-transform hover:scale-105 ${modelPillTone(
                runtimeStatus
              )}`}
              title={`Provider: ${runtimeStatus.ai_provider || 'groq'} | Model: ${runtimeStatus.model_name} | Available: ${runtimeStatus.model_available ? 'Yes' : 'No'}`}
            >
              <Layers className="w-2.5 h-2.5" />
              <span>{formatProviderModelLabel(runtimeStatus)}</span>
            </button>

            <button
              onClick={onOpenRuntimeModal}
              className={`hidden lg:flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] transition-transform hover:scale-105 ${
                overallAILabel === 'READY'
                  ? 'text-emerald-400 bg-emerald-950/60 border-emerald-800/80'
                  : overallAILabel === 'CHECKING'
                  ? 'text-cyan-400 bg-cyan-950/60 border-cyan-800/80'
                  : 'text-amber-400 bg-amber-950/60 border-amber-800/80'
              }`}
              title={`Overall Readiness: ${runtimeStatus.status_message}`}
            >
              <Activity className="w-2.5 h-2.5" />
              <span>AI: {overallAILabel}</span>
            </button>
          </div>
        )}
      </div>

      <div className="flex items-center gap-3">
        <button
          onClick={onOpenRuntimeModal}
          className="flex items-center gap-1.5 text-slate-400 hover:text-cyan-400 transition-colors"
        >
          <Shield className="w-3 h-3 text-cyan-400" />
          <span>HTTPS Cloud + Local IPC</span>
        </button>

        <span className="text-slate-700">|</span>

        <span className="text-cyan-400 font-semibold">
          v{status.info?.version || '0.4.0'}
        </span>
      </div>
    </footer>
  );
};
