import React from 'react';
import {
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  PanelLeftClose,
  PanelLeftOpen,
  ArrowLeft,
  Sparkles,
} from 'lucide-react';
import { BackendStatusState } from '../types';

interface HeaderProps {
  status: BackendStatusState;
  onRefresh: () => void;
  isCollapsed: boolean;
  onToggleCollapse: () => void;
  onReturnToAssistant?: () => void;
}

export const Header: React.FC<HeaderProps> = ({
  status,
  onRefresh,
  isCollapsed,
  onToggleCollapse,
  onReturnToAssistant,
}) => {
  return (
    <header className="h-16 px-6 bg-[#07090e]/80 backdrop-blur-xl border-b border-slate-800/80 flex items-center justify-between z-20">
      <div className="flex items-center gap-4">
        <button
          onClick={onToggleCollapse}
          className="p-2 rounded-lg text-slate-400 hover:text-white hover:bg-slate-900 border border-transparent hover:border-slate-800 transition-colors"
          title={isCollapsed ? 'Expand Sidebar' : 'Collapse Sidebar'}
        >
          {isCollapsed ? <PanelLeftOpen className="w-5 h-5" /> : <PanelLeftClose className="w-5 h-5" />}
        </button>

        {/* Back to Floating Assistant Button */}
        {onReturnToAssistant && (
          <button
            onClick={onReturnToAssistant}
            className="flex items-center gap-2 px-3 py-1.5 rounded-xl bg-cyan-950/70 hover:bg-cyan-900/80 text-cyan-300 border border-cyan-700/60 text-xs font-semibold shadow-glow-subtle transition-all"
            title="Return to primary Siri-style Voice Assistant"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">Floating Assistant</span>
            <Sparkles className="w-3 h-3 text-cyan-400 animate-pulse" />
          </button>
        )}

        <div className="hidden md:flex flex-col">
          <div className="flex items-center gap-2">
            <span className="font-semibold text-sm tracking-wide text-white">HEVIKA AI</span>
            <span className="text-slate-600">•</span>
            <span className="text-xs text-slate-400 font-normal">Dashboard & Management</span>
          </div>
        </div>
      </div>

      {/* Right controls: Backend Status Pill */}
      <div className="flex items-center gap-3">
        {status.isLoading ? (
          <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-slate-900 border border-slate-800 text-xs font-mono text-slate-400">
            <RefreshCw className="w-3.5 h-3.5 text-cyan-400 animate-spin" />
            <span>Connecting...</span>
          </div>
        ) : status.isConnected ? (
          <div className="flex items-center gap-2.5 px-3 py-1 rounded-full bg-emerald-950/40 border border-emerald-700/50 text-xs font-mono text-emerald-300">
            <CheckCircle2 className="w-3.5 h-3.5 text-emerald-400" />
            <span className="font-semibold">FastAPI Live</span>
            {status.latencyMs !== null && (
              <span className="text-emerald-400/80 border-l border-emerald-800/60 pl-2">
                {status.latencyMs}ms
              </span>
            )}
          </div>
        ) : (
          <div className="flex items-center gap-2 px-3 py-1 rounded-full bg-rose-950/40 border border-rose-700/50 text-xs font-mono text-rose-300">
            <AlertTriangle className="w-3.5 h-3.5 text-rose-400" />
            <span>Offline (Port 8000)</span>
          </div>
        )}

        <button
          onClick={onRefresh}
          className="p-2 rounded-lg text-slate-400 hover:text-cyan-400 hover:bg-slate-900 border border-transparent hover:border-slate-800 transition-colors"
          title="Refresh Backend Telemetry"
        >
          <RefreshCw className={`w-4 h-4 ${status.isLoading ? 'animate-spin' : ''}`} />
        </button>
      </div>
    </header>
  );
};
