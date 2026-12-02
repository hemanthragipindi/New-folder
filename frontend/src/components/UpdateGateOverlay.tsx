import React, { useEffect, useState } from 'react';
import {
  ShieldAlert,
  Download,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  ExternalLink,
  Clock,
  Lock,
  Power,
  X,
} from 'lucide-react';
import { EvaluatedClientUpdateGate } from '../services/updatePolicy';
import { apiService } from '../services/api';
import { tauriService } from '../services/tauri';

interface UpdateGateOverlayProps {
  gate: EvaluatedClientUpdateGate;
  installedVersion: string;
  onRetryCheck: () => Promise<void>;
  onDismissOptional: () => void;
}

export const UpdateGateOverlay: React.FC<UpdateGateOverlayProps> = ({
  gate,
  installedVersion,
  onRetryCheck,
  onDismissOptional,
}) => {
  const [isChecking, setIsChecking] = useState(false);
  const [isDownloading, setIsDownloading] = useState(false);
  const [progressPct, setProgressPct] = useState(0);
  const [progressMsg, setProgressMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [verifiedArtifact, setVerifiedArtifact] = useState<{
    installer_path: string;
    sha256: string;
    signature_status: string;
    signature_verified: boolean;
  } | null>(null);

  useEffect(() => {
    let unlisten: (() => void) | null = null;
    tauriService
      .listenToUpdateProgress((ev) => {
        setProgressPct(ev.percent ?? 0);
        setProgressMsg(ev.message);
      })
      .then((fn) => {
        unlisten = fn;
      });
    return () => {
      if (unlisten) unlisten();
    };
  }, []);

  const policy = gate.policy;

  const handleRetry = async () => {
    setIsChecking(true);
    setErrorMsg(null);
    try {
      await onRetryCheck();
    } finally {
      setIsChecking(false);
    }
  };

  const handleDownloadAndInstall = async () => {
    if (!policy) return;
    if (policy.platform === 'windows' && (!policy.signed || policy.updater_eligible === false)) {
      setErrorMsg(
        'Automatic native installation is disabled because the current Windows installer is Authenticode NotSigned. Please download manually from the official portal and verify the SHA-256 checksum.'
      );
      return;
    }
    if (!policy.verified || !policy.download_url || !policy.sha256) {
      setErrorMsg(
        'A verified installer download URL or SHA-256 checksum is not available yet. Please open the official portal or retry shortly.'
      );
      return;
    }

    setErrorMsg(null);
    setIsDownloading(true);
    setProgressPct(0);
    try {
      const artifact = await tauriService.downloadAndVerifyUpdate({
        downloadUrl: policy.download_url,
        expectedSha256: policy.sha256,
        targetVersion: policy.latest_version,
        expectedThumbprint: policy.signature_thumbprint,
        requireSignature: true,
      });
      setVerifiedArtifact(artifact);
      await tauriService.installVerifiedUpdate(
        artifact.installer_path,
        artifact.sha256,
        true
      );
    } catch (err) {
      setErrorMsg(err instanceof Error ? err.message : String(err));
    } finally {
      setIsDownloading(false);
    }
  };

  // Safe non-blocking banner during offline check failure
  if (gate.status === 'offline_grace' && gate.showBanner) {
    return (
      <div className="bg-slate-900/95 border-b border-amber-500/35 px-4 py-2 flex items-center justify-between gap-3 text-xs">
        <div className="flex items-center gap-2 text-amber-200">
          <AlertTriangle className="w-4 h-4 text-amber-400 shrink-0" />
          <span>{gate.detail}</span>
        </div>
        <div className="flex items-center gap-2 shrink-0">
          <button
            type="button"
            onClick={handleRetry}
            disabled={isChecking}
            className="px-2.5 py-1 rounded-lg bg-amber-500/20 hover:bg-amber-500/30 text-amber-200 border border-amber-500/40 font-medium inline-flex items-center gap-1"
          >
            <RefreshCw className={`w-3 h-3 ${isChecking ? 'animate-spin' : ''}`} />
            <span>Retry</span>
          </button>
          <button
            type="button"
            onClick={onDismissOptional}
            className="p-1 text-slate-400 hover:text-white"
            title="Dismiss Notice"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    );
  }

  // Optional (0-24h) or Reminder (24-48h) non-blocking banner with Update Now + Remind Me Later
  if (!gate.shouldBlockApp && gate.showBanner && policy) {
    const isReminder = gate.status === 'reminder';
    return (
      <div
        className={`border-b px-4 py-2.5 flex flex-wrap items-center justify-between gap-3 text-xs ${
          isReminder
            ? 'bg-amber-950/60 border-amber-500/50 text-amber-100'
            : 'bg-cyan-950/50 border-cyan-500/35 text-cyan-100'
        }`}
      >
        <div className="flex items-center gap-2.5 min-w-0">
          {isReminder ? (
            <Clock className="w-4 h-4 text-amber-400 shrink-0 animate-pulse" />
          ) : (
            <Download className="w-4 h-4 text-cyan-400 shrink-0" />
          )}
          <div className="truncate">
            <span className="font-semibold">{gate.headline}</span>
            {gate.countdownLabel && (
              <span className="ml-2 px-2 py-0.5 rounded-full bg-slate-950/60 border border-white/10 font-mono text-[10px]">
                {gate.countdownLabel}
              </span>
            )}
            <span className="ml-2 text-slate-300 hidden sm:inline">{gate.detail}</span>
          </div>
        </div>

        <div className="flex items-center gap-2 shrink-0">
          {errorMsg && <span className="text-rose-300 text-[11px] max-w-xs truncate">{errorMsg}</span>}
          {isDownloading ? (
            <span className="font-mono text-[11px] text-cyan-300">
              {progressMsg || `Downloading ${progressPct}%`}
            </span>
          ) : (
            <>
              <button
                type="button"
                onClick={handleDownloadAndInstall}
                className="px-3 py-1 rounded-lg bg-gradient-to-r from-cyan-400 to-blue-600 text-slate-950 font-semibold hover:opacity-95"
              >
                Update Now
              </button>
              <button
                type="button"
                onClick={onDismissOptional}
                className="px-2.5 py-1 rounded-lg bg-slate-900/80 border border-slate-700 text-slate-300 hover:text-white"
              >
                Remind Me Later
              </button>
            </>
          )}
        </div>
      </div>
    );
  }

  // Full-Screen Mandatory Blocking Update Screen (>=48h or critical security update)
  if (gate.shouldBlockApp && policy) {
    return (
      <div className="fixed inset-0 z-50 bg-[#040814]/98 backdrop-blur-xl flex items-center justify-center p-6 overflow-y-auto">
        <div className="w-full max-w-xl rounded-2xl bg-[#081024] border border-cyan-500/35 shadow-[0_0_50px_rgba(34,211,238,0.18)] p-7 space-y-5">
          <div className="flex items-start justify-between gap-4">
            <div className="flex items-center gap-3">
              <div className="p-3 rounded-xl bg-rose-950/70 border border-rose-500/40 text-rose-300">
                <ShieldAlert className="w-7 h-7" />
              </div>
              <div>
                <div className="inline-flex items-center gap-1.5 text-[11px] font-mono uppercase tracking-wider text-rose-300">
                  <Lock className="w-3 h-3" />
                  <span>
                    {policy.critical_security_update
                      ? 'Critical Security Enforcement'
                      : '48-Hour Grace Period Expired'}
                  </span>
                </div>
                <h1 className="text-xl font-bold text-white mt-0.5">{gate.headline}</h1>
              </div>
            </div>
            <span className="px-2.5 py-1 rounded-full text-[11px] font-mono bg-slate-950 border border-slate-800 text-slate-300">
              v{installedVersion} → v{policy.latest_version}
            </span>
          </div>

          <p className="text-sm text-slate-300 leading-relaxed">{gate.detail}</p>

          <div className="grid grid-cols-2 gap-3 text-xs bg-slate-950/70 border border-slate-800 rounded-xl p-3.5 font-mono">
            <div>
              <div className="text-slate-500">Installed Version</div>
              <div className="text-rose-300">v{installedVersion}</div>
            </div>
            <div>
              <div className="text-slate-500">Minimum Supported</div>
              <div className="text-cyan-300">v{policy.minimum_supported_version}</div>
            </div>
            <div>
              <div className="text-slate-500">Published (UTC)</div>
              <div className="text-slate-200 truncate">{policy.release_published_at}</div>
            </div>
            <div>
              <div className="text-slate-500">Enforcement Deadline</div>
              <div className="text-amber-300 truncate">{policy.mandatory_after}</div>
            </div>
          </div>

          {policy.release_notes?.length > 0 && (
            <div className="rounded-xl bg-slate-950/50 border border-slate-800/80 p-3.5 space-y-1.5">
              <div className="text-xs font-semibold text-slate-200">What&apos;s New in v{policy.latest_version}</div>
              <ul className="space-y-1 text-xs text-slate-300">
                {policy.release_notes.map((note, idx) => (
                  <li key={idx} className="flex items-start gap-2">
                    <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />
                    <span>{note}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {(isDownloading || progressMsg) && (
            <div className="space-y-1.5">
              <div className="flex justify-between text-xs font-mono text-cyan-300">
                <span>{progressMsg || 'Preparing update...'}</span>
                <span>{progressPct}%</span>
              </div>
              <div className="h-2 rounded-full bg-slate-900 overflow-hidden border border-slate-800">
                <div
                  className="h-full bg-gradient-to-r from-cyan-400 to-blue-600 transition-all duration-200"
                  style={{ width: `${progressPct}%` }}
                />
              </div>
            </div>
          )}

          {verifiedArtifact && (
            <div className="rounded-xl bg-emerald-950/40 border border-emerald-500/35 px-3.5 py-2.5 text-xs text-emerald-200">
              {verifiedArtifact.signature_verified
                ? `Verified SHA-256 & Authenticode Signature (${verifiedArtifact.signature_status}). Launching installer...`
                : `Verified SHA-256 checksum (Authenticode: ${verifiedArtifact.signature_status}).`}
            </div>
          )}

          {errorMsg && (
            <div className="rounded-xl bg-rose-950/50 border border-rose-500/40 px-3.5 py-2.5 text-xs text-rose-200 flex items-start gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
              <span>{errorMsg}</span>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3 pt-1">
            <button
              type="button"
              onClick={handleDownloadAndInstall}
              disabled={isDownloading}
              className="flex-1 min-w-[200px] inline-flex items-center justify-center gap-2 px-5 py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-slate-950 font-semibold text-sm disabled:opacity-50"
            >
              <Download className="w-4 h-4" />
              <span>{isDownloading ? 'Updating HEVIKA...' : 'Download Verified Update & Restart'}</span>
            </button>

            <button
              type="button"
              onClick={handleRetry}
              disabled={isChecking || isDownloading}
              className="px-4 py-3 rounded-xl bg-slate-900 border border-slate-700 text-slate-200 hover:border-cyan-500/40 text-xs font-medium inline-flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isChecking ? 'animate-spin' : ''}`} />
              <span>Retry Check</span>
            </button>

            <a
              href={apiService.isSafeHttpsUrl(policy.portal_url) ? policy.portal_url : 'https://ai.hevikafunds.in'}
              target="_blank"
              rel="noopener noreferrer"
              className="px-4 py-3 rounded-xl bg-slate-900 border border-slate-700 text-cyan-300 hover:border-cyan-500/40 text-xs font-medium inline-flex items-center gap-1.5"
            >
              <span>Portal</span>
              <ExternalLink className="w-3.5 h-3.5" />
            </a>

            {tauriService.isTauri() && (
              <button
                type="button"
                onClick={() => tauriService.quitApplication()}
                className="px-3.5 py-3 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-rose-300 text-xs inline-flex items-center gap-1"
                title="Quit HEVIKA"
              >
                <Power className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <p className="text-[11px] text-slate-400 text-center">
            All conversations, local memories, wake-word preferences, and signed-in accounts are preserved during update.
          </p>
        </div>
      </div>
    );
  }

  return null;
};
