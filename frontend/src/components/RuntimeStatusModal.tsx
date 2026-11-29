import React, { useState, useRef } from 'react';
import {
  X,
  RefreshCw,
  Cpu,
  Server,
  Layers,
  Shield,
  Download,
  AlertTriangle,
  CheckCircle2,
  ExternalLink,
  Copy,
  Check,
  FileText,
  Activity,
  Terminal,
} from 'lucide-react';
import { UnifiedRuntimeStatus, ModelPullProgress } from '../types';
import { tauriService } from '../services/tauri';
import { apiService } from '../services/api';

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

  // Model download state
  const [isDownloadingModel, setIsDownloadingModel] = useState<boolean>(false);
  const [downloadProgress, setDownloadProgress] = useState<ModelPullProgress | null>(null);
  const [downloadError, setDownloadError] = useState<string | null>(null);
  const abortControllerRef = useRef<AbortController | null>(null);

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

  const handleStartModelDownload = async () => {
    setIsDownloadingModel(true);
    setDownloadError(null);
    setDownloadProgress({ type: 'start', status: 'Starting model download...', percentage: 0 });

    const controller = new AbortController();
    abortControllerRef.current = controller;

    await apiService.pullModelStream(
      status.model_name || 'llama3.2:latest',
      (progress) => {
        setDownloadProgress(progress);
      },
      () => {
        setIsDownloadingModel(false);
        setDownloadProgress({ type: 'done', status: 'Download and verification complete!', percentage: 100 });
        onRetry();
      },
      (err) => {
        setIsDownloadingModel(false);
        setDownloadError(err);
      },
      controller.signal
    );
  };

  const handleCancelDownload = () => {
    if (abortControllerRef.current) {
      abortControllerRef.current.abort();
      abortControllerRef.current = null;
    }
    setIsDownloadingModel(false);
    setDownloadError('Download was cancelled.');
  };

  const getStatusBadge = (state: string) => {
    switch (state.toLowerCase()) {
      case 'ready':
      case 'running':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-emerald-950/80 text-emerald-400 border border-emerald-800">
            <span className="w-1.5 h-1.5 rounded-full bg-emerald-400 animate-pulse" />
            Ready
          </span>
        );
      case 'starting':
      case 'checking':
      case 'downloading':
      case 'initializing':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-cyan-950/80 text-cyan-300 border border-cyan-800">
            <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-ping" />
            {state.charAt(0).toUpperCase() + state.slice(1)}
          </span>
        );
      case 'missing':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-amber-950/80 text-amber-400 border border-amber-800">
            <span className="w-1.5 h-1.5 rounded-full bg-amber-400" />
            Missing
          </span>
        );
      case 'offline':
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-slate-900 text-slate-400 border border-slate-700">
            <span className="w-1.5 h-1.5 rounded-full bg-slate-500" />
            Offline
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-mono font-medium bg-rose-950/80 text-rose-400 border border-rose-800">
            <span className="w-1.5 h-1.5 rounded-full bg-rose-400" />
            Error
          </span>
        );
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md animate-fadeIn">
      <div className="relative w-full max-w-2xl bg-[#090d16] border border-cyan-900/60 rounded-3xl shadow-2xl overflow-hidden flex flex-col max-h-[90vh]">
        {/* Header */}
        <div className="flex items-center justify-between px-6 py-4 border-b border-slate-800/80 bg-slate-950/60">
          <div className="flex items-center gap-3">
            <div className="w-9 h-9 rounded-xl bg-cyan-950/80 border border-cyan-700/60 flex items-center justify-center text-cyan-400">
              <Cpu className="w-5 h-5" />
            </div>
            <div>
              <h3 className="text-base font-bold text-white flex items-center gap-2">
                HEVIKA AI Runtime Manager
              </h3>
              <p className="text-xs text-slate-400 font-mono">
                Unified service monitoring, local engines & diagnostics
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

        {/* Content Body */}
        <div className="p-6 space-y-5 overflow-y-auto flex-1">
          {/* Progress / Status banner */}
          <div className={`p-4 rounded-2xl border flex items-center justify-between gap-4 ${
            status.ai_ready
              ? 'bg-emerald-950/30 border-emerald-800/60 text-emerald-300'
              : status.ollama === 'missing'
              ? 'bg-amber-950/30 border-amber-800/60 text-amber-300'
              : 'bg-cyan-950/30 border-cyan-800/60 text-cyan-300'
          }`}>
            <div className="flex items-center gap-3">
              {status.ai_ready ? (
                <CheckCircle2 className="w-6 h-6 text-emerald-400 shrink-0" />
              ) : status.ollama === 'missing' ? (
                <AlertTriangle className="w-6 h-6 text-amber-400 shrink-0" />
              ) : (
                <Activity className="w-6 h-6 text-cyan-400 shrink-0 animate-pulse" />
              )}
              <div>
                <p className="text-sm font-semibold text-white">
                  {status.status_message}
                </p>
                <p className="text-xs opacity-80 font-mono mt-0.5">
                  {status.ai_ready
                    ? 'All services active and ready for local private inference.'
                    : 'System initializing services automatically.'}
                </p>
              </div>
            </div>
            <button
              onClick={onRetry}
              disabled={isRetrying}
              className="px-3.5 py-1.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-mono text-slate-200 flex items-center gap-1.5 transition-all disabled:opacity-50 shrink-0 shadow-sm"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isRetrying ? 'animate-spin text-cyan-400' : ''}`} />
              <span>{isRetrying ? 'Retrying...' : 'Retry'}</span>
            </button>
          </div>

          {/* 5 Status Badges Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 gap-3">
            {/* Desktop Shell */}
            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Terminal className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Desktop Shell</p>
                  <p className="text-[10px] text-slate-500 font-mono">Tauri 2 Native</p>
                </div>
              </div>
              {getStatusBadge(status.desktop)}
            </div>

            {/* Ollama Runtime */}
            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Cpu className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Ollama Runtime</p>
                  <p className="text-[10px] text-slate-500 font-mono">Port 11434</p>
                </div>
              </div>
              {getStatusBadge(status.ollama)}
            </div>

            {/* FastAPI Backend */}
            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Server className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">FastAPI Backend</p>
                  <p className="text-[10px] text-slate-500 font-mono">Port 8000</p>
                </div>
              </div>
              {getStatusBadge(status.backend)}
            </div>

            {/* Model Availability */}
            <div className="p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Layers className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">Llama Model</p>
                  <p className="text-[10px] text-slate-500 font-mono truncate max-w-[80px]" title={status.model_name}>
                    {status.model_name}
                  </p>
                </div>
              </div>
              {getStatusBadge(status.model)}
            </div>

            {/* Overall AI Readiness */}
            <div className="sm:col-span-2 p-3.5 rounded-2xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <Shield className="w-4 h-4 text-cyan-400" />
                <div>
                  <p className="text-xs font-medium text-slate-300">AI Readiness</p>
                  <p className="text-[10px] text-slate-500 font-mono">Private On-Device Inference</p>
                </div>
              </div>
              {getStatusBadge(status.ai_ready ? 'Ready' : 'Initializing')}
            </div>
          </div>

          {/* Conditional Screen 1: Ollama Missing First-Launch Setup */}
          {status.ollama === 'missing' && (
            <div className="p-5 rounded-2xl bg-gradient-to-br from-amber-950/40 via-slate-900/70 to-slate-950 border border-amber-600/40 space-y-4">
              <div className="flex items-start gap-3">
                <AlertTriangle className="w-5 h-5 text-amber-400 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <h4 className="text-sm font-semibold text-white">
                    Ollama Local AI Runtime Required
                  </h4>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    HEVIKA AI executes all intelligence on-device via Ollama for complete privacy without cloud telemetry or fees. Ollama was not detected on this machine.
                  </p>
                </div>
              </div>

              <div className="p-3 rounded-xl bg-slate-950/70 border border-slate-800 text-[11px] text-slate-400 font-mono space-y-1">
                <p>1. Download and run the official Windows installer from ollama.com</p>
                <p>2. Once installed, return here and click &quot;Check Installation&quot;</p>
                <p>3. HEVIKA will automatically launch and configure the runtime</p>
              </div>

              <div className="flex flex-wrap gap-3 pt-1">
                <a
                  href="https://ollama.com/download"
                  target="_blank"
                  rel="noreferrer"
                  className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs flex items-center gap-2 transition-colors shadow-sm"
                >
                  <Download className="w-3.5 h-3.5" />
                  <span>Download Ollama for Windows</span>
                  <ExternalLink className="w-3 h-3 opacity-70" />
                </a>
                <button
                  onClick={onRetry}
                  disabled={isRetrying}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-white font-medium text-xs flex items-center gap-2 transition-colors border border-slate-700"
                >
                  <RefreshCw className={`w-3.5 h-3.5 ${isRetrying ? 'animate-spin' : ''}`} />
                  <span>I&apos;ve Installed It — Check Again</span>
                </button>
              </div>
            </div>
          )}

          {/* Conditional Screen 2: Model Missing Confirmation Dialog */}
          {status.ollama === 'ready' && status.model === 'missing' && (
            <div className="p-5 rounded-2xl bg-gradient-to-br from-cyan-950/40 via-slate-900/70 to-slate-950 border border-cyan-600/40 space-y-4">
              <div className="flex items-start gap-3">
                <Download className="w-5 h-5 text-cyan-400 shrink-0 mt-0.5" />
                <div className="space-y-1">
                  <h4 className="text-sm font-semibold text-white">
                    Download Recommended Model: Llama 3.2 (~2.0 GB)
                  </h4>
                  <p className="text-xs text-slate-300 leading-relaxed">
                    Ollama is ready! To enable voice intelligence and private chat, Llama 3.2 (3B) must be downloaded once.
                  </p>
                </div>
              </div>

              {isDownloadingModel ? (
                <div className="space-y-3 p-4 rounded-xl bg-slate-950/70 border border-slate-800">
                  <div className="flex items-center justify-between text-xs font-mono">
                    <span className="text-cyan-300 truncate max-w-[320px]">
                      {downloadProgress?.status || 'Downloading layers...'}
                    </span>
                    <span className="text-white font-bold">
                      {downloadProgress?.percentage ?? 0}%
                    </span>
                  </div>
                  <div className="w-full h-2 rounded-full bg-slate-800 overflow-hidden">
                    <div
                      className="h-full bg-gradient-to-r from-cyan-500 to-blue-500 transition-all duration-300"
                      style={{ width: `${downloadProgress?.percentage ?? 0}%` }}
                    />
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-mono text-slate-400">
                    <span>
                      {downloadProgress?.completed
                        ? `${(downloadProgress.completed / (1024 * 1024)).toFixed(0)} MB`
                        : '0 MB'}{' '}
                      / {downloadProgress?.total
                        ? `${(downloadProgress.total / (1024 * 1024)).toFixed(0)} MB`
                        : '~2000 MB'}
                    </span>
                    <button
                      onClick={handleCancelDownload}
                      className="text-rose-400 hover:text-rose-300 transition-colors"
                    >
                      Cancel Download
                    </button>
                  </div>
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-3 pt-1">
                  <button
                    onClick={handleStartModelDownload}
                    className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-xs flex items-center gap-2 transition-all shadow-[0_0_15px_rgba(0,240,255,0.2)]"
                  >
                    <Download className="w-4 h-4" />
                    <span>Download Llama 3.2 Now (~2.0 GB)</span>
                  </button>
                  <span className="text-xs text-slate-400 font-mono">
                    Requires approx. 2.5 GB free disk space
                  </span>
                </div>
              )}

              {downloadError && (
                <p className="text-xs text-rose-400 font-mono">
                  Error: {downloadError}
                </p>
              )}
            </div>
          )}

          {/* Diagnostics Section Toggle */}
          <div className="border-t border-slate-800/80 pt-4 flex items-center justify-between">
            <button
              onClick={handleOpenDiagnostics}
              className="text-xs font-mono text-cyan-400 hover:text-cyan-300 flex items-center gap-1.5 transition-colors"
            >
              <FileText className="w-3.5 h-3.5" />
              <span>{showDiagnostics ? 'Refresh Diagnostics Log' : 'Inspect Diagnostic Logs & Process Tree'}</span>
            </button>
            <span className="text-[11px] font-mono text-slate-500">
              Logs saved in %APPDATA%\HEVIKA\logs
            </span>
          </div>

          {/* Diagnostics Report Viewer */}
          {showDiagnostics && (
            <div className="space-y-2 p-4 rounded-2xl bg-slate-950 border border-slate-800">
              <div className="flex items-center justify-between pb-2 border-b border-slate-800/80">
                <span className="text-xs font-mono text-slate-300 flex items-center gap-1.5">
                  <Terminal className="w-3.5 h-3.5 text-cyan-400" />
                  <span>runtime-manager.log & system diagnostics</span>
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

        {/* Footer */}
        <div className="px-6 py-3.5 bg-slate-950/80 border-t border-slate-800/80 flex items-center justify-between">
          <span className="text-xs font-mono text-slate-500">
            HEVIKA AI v0.4.0 • Zero Cloud Telemetry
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
