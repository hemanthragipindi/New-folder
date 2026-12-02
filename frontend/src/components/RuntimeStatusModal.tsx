import React, { useState } from 'react';
import {
  X,
  RefreshCw,
  Cloud,
  Server,
  Shield,
  AlertTriangle,
  CheckCircle2,
  Copy,
  Check,
  FileText,
  Activity,
  Terminal,
} from 'lucide-react';
import { UnifiedRuntimeStatus } from '../types';
import { tauriService } from '../services/tauri';

interface RuntimeStatusModalProps {
  isOpen: boolean;
  onClose: () => void;
  status: UnifiedRuntimeStatus;
  onRetry: () => void;
  isRetrying: boolean;
}

export const RuntimeStatusModal: React.FC<RuntimeStatusModalProps> = ({
  isOpen,
  onClose,
  status,
  onRetry,
  isRetrying,
}) => {
  const [showDiagnostics, setShowDiagnostics] = useState<boolean>(false);
  const [diagnosticsText, setDiagnosticsText] = useState<string>('');
  const [isLoadingDiagnostics, setIsLoadingDiagnostics] = useState<boolean>(false);
  const [copiedDiagnostics, setCopiedDiagnostics] = useState<boolean>(false);

  if (!isOpen) return null;

  const handleOpenDiagnostics = async () => {
    setIsLoadingDiagnostics(true);
    setShowDiagnostics(true);
    const report = await tauriService.getRuntimeDiagnostics();
    setDiagnosticsText(report);
    setIsLoadingDiagnostics(false);
  };

  const handleCopyDiagnostics = () => {
    navigator.clipboard.writeText(diagnosticsText);
    setCopiedDiagnostics(true);
    setTimeout(() => setCopiedDiagnostics(false), 2500);
  };

  const getStatusBadge = (state: string) => {
    switch (state.toLowerCase()) {
      case 'ready':
      case 'running':
      case 'cloud':
      case 'available':
      case 'authenticated':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-emerald-950/80 text-emerald-400 border border-emerald-800">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            {state.charAt(0).toUpperCase() + state.slice(1)}
          </span>
        );
      case 'starting':
      case 'checking':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-cyan-950/80 text-cyan-300 border border-cyan-800">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-ping" />
            {state.charAt(0).toUpperCase() + state.slice(1)}
          </span>
        );
      case 'offline':
      case 'degraded':
      case 'anonymous':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-amber-950/80 text-amber-400 border border-amber-800">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            {state.charAt(0).toUpperCase() + state.slice(1)}
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-rose-950/80 text-rose-400 border border-rose-800">
            <span className="w-1.5 h-1.5 rounded-full bg-rose-400" />
            {state.charAt(0).toUpperCase() + state.slice(1)}
          </span>
        );
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="relative w-full max-w-2xl bg-[#090d16] border border-cyan-900/60 rounded-3xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800/80 bg-slate-950/60">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-cyan-950/80 border border-cyan-700/60 flex items-center justify-center text-cyan-400">
              <Cloud className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white">HEVIKA AI Service Health</h3>
              <p className="text-xs text-slate-400 font-mono">
                HEVIKA Cloud API + Bundled Local Windows Agent
              </p>
            </div>
          </div>
          <button
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition-colors"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        <div className="p-6 space-y-5 overflow-y-auto flex-1">
          <div
            className={`p-4 rounded-2xl border flex items-center justify-between gap-4 ${
              status.ai_ready
                ? 'bg-emerald-950/30 border-emerald-800/60 text-emerald-300'
                : 'bg-cyan-950/30 border-cyan-800/60 text-cyan-300'
            }`}
          >
            <div className="flex items-center gap-3">
              {status.ai_ready ? (
                <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0" />
              ) : !status.cloud_connected ? (
                <AlertTriangle className="w-6 h-6 text-amber-400 shrink-0" />
              ) : (
                <Activity className="w-6 h-6 text-cyan-400 shrink-0 animate-pulse" />
              )}
              <div>
                <p className="text-sm font-semibold text-white">{status.status_message}</p>
                <p className="text-xs opacity-80 font-mono mt-0.5">
                  {status.ai_ready
                    ? `Cloud AI (${status.model_name}) + Local Windows Agent active.`
                    : status.error_details || 'Managing cloud & local services automatically.'}
                </p>
              </div>
            </div>
            <button
              onClick={onRetry}
              disabled={isRetrying}
              className="px-3.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-mono text-slate-200 flex items-center gap-1.5 transition-all disabled:opacity-50 shrink-0"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRetrying ? 'animate-spin text-cyan-400' : ''}`} />
              <span>{isRetrying ? 'Checking...' : 'Reconnect'}</span>
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Terminal className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Native Desktop Shell</p>
                  <p className="text-[10px] text-slate-500 font-mono">Tauri 2 + Tray</p>
                </div>
              </div>
              {getStatusBadge(status.desktop)}
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Server className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Local Windows Agent</p>
                  <p className="text-[10px] text-slate-500 font-mono">Bundled Voice & OS Control</p>
                </div>
              </div>
              {getStatusBadge(status.backend)}
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Cloud className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">HEVIKA Cloud API</p>
                  <p className="text-[10px] text-slate-500 font-mono truncate max-w-[160px]">
                    {status.cloud_api_url}
                  </p>
                </div>
              </div>
              {getStatusBadge(status.cloud_status)}
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Shield className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">
                    {(status.ai_provider || 'groq').toUpperCase()} Provider
                  </p>
                  <p className="text-[10px] text-slate-500 font-mono">{status.model_name}</p>
                </div>
              </div>
              {getStatusBadge(
                status.cloud_status === 'checking'
                  ? 'checking'
                  : status.groq_ready
                  ? 'ready'
                  : status.cloud_connected
                  ? 'error'
                  : 'offline'
              )}
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Activity className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Model Availability</p>
                  <p className="text-[10px] text-slate-500 font-mono truncate max-w-[160px]">
                    {status.model_name}
                  </p>
                </div>
              </div>
              {getStatusBadge(
                status.cloud_status === 'checking'
                  ? 'checking'
                  : status.model_available
                  ? 'available'
                  : status.cloud_connected
                  ? 'error'
                  : 'offline'
              )}
            </div>

            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Server className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Database &amp; Auth</p>
                  <p className="text-[10px] text-slate-500 font-mono">
                    DB: {status.database_ready ? 'Ready' : 'Degraded'} • Session: {status.auth_status || 'anonymous'}
                  </p>
                </div>
              </div>
              {getStatusBadge(
                status.auth_status === 'invalid'
                  ? 'error'
                  : status.database_ready
                  ? status.auth_valid
                    ? 'authenticated'
                    : 'ready'
                  : 'degraded'
              )}
            </div>
          </div>

          <div className="border-t border-slate-800/80 pt-4 flex items-center justify-between">
            <button
              onClick={handleOpenDiagnostics}
              className="text-xs font-mono text-cyan-400 hover:text-cyan-300 flex items-center gap-1.5 transition-colors"
            >
              <FileText className="w-3.5 h-3.5" />
              <span>
                {showDiagnostics ? 'Refresh Diagnostics Log' : 'Inspect Diagnostic Logs & Process Tree'}
              </span>
            </button>
            <span className="text-[11px] font-mono text-slate-500">
              Logs saved in %APPDATA%\HEVIKA\logs
            </span>
          </div>

          {showDiagnostics && (
            <div className="space-y-2 p-4 rounded-2xl bg-slate-950 border border-slate-800">
              <div className="flex items-center justify-between pb-2 border-b border-slate-800/80">
                <span className="text-xs font-mono text-slate-300 flex items-center gap-1.5">
                  <Terminal className="w-3.5 h-3.5 text-cyan-400" />
                  <span>runtime-manager.log &amp; diagnostics</span>
                </span>
                <button
                  onClick={handleCopyDiagnostics}
                  className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-200 text-xs font-mono flex items-center gap-1.5 transition-colors"
                >
                  {copiedDiagnostics ? (
                    <>
                      <Check className="w-3 h-3 text-emerald-400" />
                      <span className="text-emerald-400">Copied!</span>
                    </>
                  ) : (
                    <>
                      <Copy className="w-3 h-3 text-slate-400" />
                      <span>Copy Report</span>
                    </>
                  )}
                </button>
              </div>

              {isLoadingDiagnostics ? (
                <div className="py-6 text-center text-xs font-mono text-slate-400 flex items-center justify-center gap-2">
                  <RefreshCw className="w-4 h-4 animate-spin text-cyan-400" />
                  <span>Reading diagnostics report...</span>
                </div>
              ) : (
                <pre className="text-[11px] font-mono text-slate-300 max-h-48 overflow-y-auto whitespace-pre-wrap select-text leading-relaxed">
                  {diagnosticsText}
                </pre>
              )}
            </div>
          )}
        </div>

        <div className="px-6 py-3.5 bg-slate-950/80 border-t border-slate-800/80 flex items-center justify-between">
          <span className="text-xs font-mono text-slate-500">
            HEVIKA AI v0.4.0 • Cloud-Powered + Local Control
          </span>
          <button
            onClick={onClose}
            className="px-4 py-1.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-white text-xs font-medium transition-colors"
          >
            Close
          </button>
        </div>
      </div>
    </div>
  );
};
