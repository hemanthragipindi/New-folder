import React from 'react';
import { Terminal, Shield, Cpu, HardDrive, Layers, Server, Activity } from 'lucide-react';
import { BackendStatusState, UnifiedRuntimeStatus } from '../types';

interface StatusBarProps {
  status: BackendStatusState;
  runtimeStatus?: UnifiedRuntimeStatus;
  onOpenRuntimeModal?: () => void;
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
        return 'text-emerald-400 bg-emerald-950/60 border-emerald-800/80';
      case 'starting':
      case 'checking':
      case 'downloading':
      case 'initializing':
        return 'text-cyan-400 bg-cyan-950/60 border-cyan-800/80';
      case 'missing':
        return 'text-amber-400 bg-amber-950/60 border-amber-800/80';
      default:
        return 'text-rose-400 bg-rose-950/60 border-rose-800/80';
    }
  };

  return (
    <footer className="h-8 px-4 bg-[#05070d] border-t border-slate-800/80 text-[11px] font-mono text-slate-400 flex items-center justify-between z-20 select-none">
      <div className="flex items-center gap-3 overflow-hidden">
        <button
          onClick={onOpenRuntimeModal}
          className="flex items-center gap-1.5 text-cyan-400 hover:text-cyan-300 transition-colors"
          title="Open HEVIKA Runtime Manager"
        >
          <Terminal className="w-3 h-3" />
          <span className="font-semibold">HEVIKA-RUNTIME</span>
        </button>

        <span className="text-slate-700">|</span>

        {/* Runtime Badges */}
        {runtimeStatus && (
          <div className="flex items-center gap-2 overflow-hidden">
            <button
              onClick={onOpenRuntimeModal}
              className={`px-1.5 py-0.5 rounded border text-[10px] flex items-center gap-1 transition-transform hover:scale-105 ${getPillColor(
                runtimeStatus.ollama
              )}`}
              title={`Ollama: ${runtimeStatus.ollama}`}
            >
              <Cpu className="w-2.5 h-2.5" />
              <span>OLLAMA: {runtimeStatus.ollama.toUpperCase()}</span>
            </button>

            <button
              onClick={onOpenRuntimeModal}
              className={`hidden sm:flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] transition-transform hover:scale-105 ${getPillColor(
                runtimeStatus.backend
              )}`}
              title={`Backend: ${runtimeStatus.backend}`}
            >
              <Server className="w-2.5 h-2.5" />
              <span>BACKEND: {runtimeStatus.backend.toUpperCase()}</span>
            </button>

            <button
              onClick={onOpenRuntimeModal}
              className={`hidden md:flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] transition-transform hover:scale-105 ${getPillColor(
                runtimeStatus.model
              )}`}
              title={`Model: ${runtimeStatus.model}`}
            >
              <Layers className="w-2.5 h-2.5" />
              <span>MODEL: {runtimeStatus.model.toUpperCase()}</span>
            </button>

            <button
              onClick={onOpenRuntimeModal}
              className={`hidden lg:flex items-center gap-1 px-1.5 py-0.5 rounded border text-[10px] transition-transform hover:scale-105 ${
                runtimeStatus.ai_ready
                  ? 'text-emerald-400 bg-emerald-950/60 border-emerald-800/80'
                  : 'text-amber-400 bg-amber-950/60 border-amber-800/80'
              }`}
              title={`AI Readiness: ${runtimeStatus.ai_ready ? 'Ready' : 'Initializing'}`}
            >
              <Activity className="w-2.5 h-2.5" />
              <span>AI: {runtimeStatus.ai_ready ? 'READY' : 'INIT'}</span>
            </button>
          </div>
        )}

        <span className="hidden sm:inline text-slate-700">|</span>

        <div className="hidden xl:flex items-center gap-1.5">
          <HardDrive className="w-3 h-3 text-slate-500" />
          <span>Platform: {status.info?.platform || 'Windows 10/11'}</span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <button
          onClick={onOpenRuntimeModal}
          className="flex items-center gap-1.5 text-slate-400 hover:text-cyan-400 transition-colors"
        >
          <Shield className="w-3 h-3 text-cyan-400" />
          <span>Localhost Only</span>
        </button>

        <span className="text-slate-700">|</span>

        <span className="text-cyan-400 font-semibold">
          v{status.info?.version || '0.4.0'}
        </span>
      </div>
    </footer>
  );
};
