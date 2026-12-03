import React, { useEffect, useState } from 'react';
import {
  Shield,
  Download,
  Cpu,
  Smartphone,
  Monitor,
  Mic,
  CheckCircle2,
  Lock,
  Sparkles,
  Cloud,
  Terminal,
  AlertCircle,
  ExternalLink,
  Copy,
  Check,
  HelpCircle,
  Layers,
} from 'lucide-react';
import { apiService } from '../services/api';
import { CloudAccountPanel } from '../components/CloudAccountPanel';
import {
  canDownloadReleaseAsset,
  isProductionSignedAndroidAsset,
  isValidSha256Hex,
  type ReleaseAssetInfo,
} from '../utils/releasePortal';

interface ReleaseManifest {
  product: string;
  portal_url: string;
  api_url: string;
  updated_at: string;
  windows: ReleaseAssetInfo;
  android: ReleaseAssetInfo;
}

interface PortalPageProps {
  onOpenWebDashboard?: () => void;
  onOpenAdminPortal?: () => void;
}

const FALLBACK_MANIFEST: ReleaseManifest = {
  product: 'HEVIKA AI',
  portal_url: 'https://ai.hevikafunds.in',
  api_url: 'https://hevika-ai.onrender.com',
  updated_at: '2026-12-01T00:00:00Z',
  windows: {
    version: '0.4.0',
    filename: 'HEVIKA AI_0.4.0_x64-setup.exe',
    size_bytes: 0,
    sha256: 'PENDING_FINAL_BUILD',
    download_url: null,
    verified: false,
    signed: false,
    min_os: 'Windows 10 / 11 (64-bit)',
    release_notes: [
      'Cloud-powered Groq AI (openai/gpt-oss-120b + backup openai/gpt-oss-20b) via https://hevika-ai.onrender.com',
      'Bundled local Windows agent with invisible lifecycle management — no Python, Node.js, or Ollama required',
      'Background-first system tray startup with Siri-style floating circular voice orb',
      'Configurable openWakeWord engine & custom .onnx/.tflite acoustic model import',
    ],
  },
  android: {
    version: '0.5.0',
    version_code: 1,
    filename: 'hevika-ai-companion-v0.5.0-release.apk',
    size_bytes: 0,
    sha256: 'PENDING_FINAL_BUILD',
    download_url: null,
    verified: false,
    signed: false,
    signature_thumbprint: null,
    min_os: 'Android 8.0 (API 26) or higher',
    release_notes: [
      'Direct HTTPS cloud communication with https://hevika-ai.onrender.com',
      'Hardware-backed Android Keystore credential storage via Expo SecureStore',
      'Cloud account sign-in, cross-device pairing, and workflow monitoring',
    ],
  },
};

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return 'Pending build measurement';
  const mb = bytes / (1024 * 1024);
  return `${mb.toFixed(1)} MB (${bytes.toLocaleString()} bytes)`;
}

export const PortalPage: React.FC<PortalPageProps> = ({ onOpenWebDashboard, onOpenAdminPortal }) => {
  const [manifest, setManifest] = useState<ReleaseManifest>(FALLBACK_MANIFEST);
  const [cloudOnline, setCloudOnline] = useState<boolean | null>(null);
  const [copiedHash, setCopiedHash] = useState<string | null>(null);

  useEffect(() => {
    let mounted = true;

    const loadPortalData = async () => {
      try {
        const res = await fetch('/releases.json', { headers: { Accept: 'application/json' } });
        if (res.ok) {
          const json = await res.json();
          if (mounted && json?.windows && json?.android) {
            setManifest(json);
          }
        }
      } catch {
        // Ignore static fallback error
      }

      try {
        const cloudManifest = await apiService.getReleaseManifest();
        if (mounted && cloudManifest?.windows && cloudManifest?.android) {
          setManifest(cloudManifest);
        }
      } catch {
        // Keep local /releases.json snapshot if cloud endpoint hasn't deployed manifest yet
      }

      try {
        await apiService.getCloudHealth();
        if (mounted) setCloudOnline(true);
      } catch {
        if (mounted) setCloudOnline(false);
      }
    };

    loadPortalData();
    return () => {
      mounted = false;
    };
  }, []);

  const handleCopySha = (label: string, sha: string) => {
    if (!sha || sha === 'PENDING_FINAL_BUILD') return;
    navigator.clipboard?.writeText(sha);
    setCopiedHash(label);
    setTimeout(() => setCopiedHash(null), 2000);
  };

  const renderDownloadButton = (
    asset: ReleaseAssetInfo,
    platformLabel: string,
    platform: 'windows' | 'android'
  ) => {
    const canDownload = canDownloadReleaseAsset(asset, platform);
    if (canDownload && asset.download_url) {
      return (
        <a
          href={asset.download_url}
          download={asset.filename}
          rel="noopener noreferrer"
          className="w-full inline-flex items-center justify-center gap-2.5 px-5 py-3.5 rounded-xl bg-gradient-to-r from-cyan-400 via-sky-500 to-blue-600 text-slate-950 font-semibold text-sm shadow-[0_0_25px_rgba(34,211,238,0.35)] hover:shadow-[0_0_32px_rgba(34,211,238,0.55)] transition-all"
        >
          <Download className="w-4 h-4" />
          <span>Download {platformLabel} ({asset.filename})</span>
        </a>
      );
    }

    return (
      <div className="w-full rounded-xl bg-slate-950/80 border border-amber-500/30 px-4 py-3 text-left">
        <div className="flex items-center gap-2 text-xs font-semibold text-amber-300">
          <AlertCircle className="w-4 h-4 shrink-0" />
          <span>
            {platform === 'android' && asset.verified && !isProductionSignedAndroidAsset(asset)
              ? 'Production Signature Verification Required'
              : 'Verified Public Release Pending Upload'}
          </span>
        </div>
        <p className="text-[11px] text-slate-400 mt-1 leading-relaxed">
          Build artifact metadata & SHA-256 verification are published below. Direct installer link activates automatically once hosted release URL, file integrity, and required signing checks pass.
        </p>
      </div>
    );
  };

  return (
    <div className="min-h-screen bg-[#040814] text-slate-100 selection:bg-cyan-500/30 selection:text-cyan-200 overflow-y-auto">
      {/* Subtle Cosmic Backdrop */}
      <div
        className="fixed inset-0 pointer-events-none"
        style={{
          background:
            'radial-gradient(circle at 18% 12%, rgba(34,211,238,0.12), transparent 40%), radial-gradient(circle at 82% 20%, rgba(124,58,237,0.12), transparent 45%), radial-gradient(circle at 50% 90%, rgba(37,99,235,0.12), transparent 45%)',
        }}
      />

      {/* Top Navigation */}
      <header className="relative z-10 border-b border-cyan-500/15 bg-[#040814]/80 backdrop-blur-xl sticky top-0">
        <div className="max-w-6xl mx-auto px-6 py-4 flex items-center justify-between gap-4">
          <div className="flex items-center gap-3">
            <div
              className="w-9 h-9 rounded-full flex items-center justify-center shadow-[0_0_20px_rgba(34,211,238,0.4)]"
              style={{
                background: 'radial-gradient(circle at 30% 30%, #22d3ee, #2563eb 55%, #4c1d95)',
              }}
            >
              <Sparkles className="w-4 h-4 text-white" />
            </div>
            <div>
              <div className="font-bold tracking-tight text-white text-base">HEVIKA AI</div>
              <div className="text-[11px] text-cyan-300/80 font-mono">ai.hevikafunds.in</div>
            </div>
          </div>

          <nav className="hidden md:flex items-center gap-6 text-xs font-medium text-slate-300">
            <a href="#downloads" className="hover:text-cyan-300 transition-colors">Downloads</a>
            <a href="#features" className="hover:text-cyan-300 transition-colors">Architecture</a>
            <a href="#install" className="hover:text-cyan-300 transition-colors">Setup Guide</a>
            <a href="#security" className="hover:text-cyan-300 transition-colors">Privacy & Security</a>
            <a href="#support" className="hover:text-cyan-300 transition-colors">Support</a>
          </nav>

          <div className="flex items-center gap-3">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full bg-slate-900/90 border border-slate-700/70 text-[11px] font-mono">
              <span
                className={`w-2 h-2 rounded-full ${
                  cloudOnline === true
                    ? 'bg-emerald-400'
                    : cloudOnline === false
                    ? 'bg-amber-400'
                    : 'bg-cyan-400 animate-pulse'
                }`}
              />
              <span className="text-slate-300">
                {cloudOnline === true
                  ? 'Cloud API Live'
                  : cloudOnline === false
                  ? 'Cloud Check'
                  : 'Checking API'}
              </span>
            </div>
            {onOpenWebDashboard && (
              <button
                type="button"
                onClick={onOpenWebDashboard}
                className="text-xs px-3 py-1.5 rounded-lg border border-cyan-500/30 bg-cyan-950/30 text-cyan-300 hover:bg-cyan-900/40 transition-colors"
              >
                Console
              </button>
            )}
          </div>
        </div>
      </header>

      <main className="relative z-10 max-w-6xl mx-auto px-6 py-14 space-y-20">
        {/* Hero Section */}
        <section className="text-center max-w-3xl mx-auto space-y-6">
          <div className="inline-flex items-center gap-2 px-3.5 py-1.5 rounded-full bg-cyan-950/50 border border-cyan-500/30 text-cyan-300 text-xs font-mono">
            <Cloud className="w-3.5 h-3.5" />
            <span>Cloud Intelligence + Native Windows & Android Ecosystem</span>
          </div>

          <h1 className="text-4xl sm:text-5xl font-extrabold tracking-tight text-white leading-tight">
            Your Intelligence.{' '}
            <span className="bg-gradient-to-r from-cyan-300 via-sky-400 to-violet-400 bg-clip-text text-transparent">
              Your Control.
            </span>
          </h1>

          <p className="text-base sm:text-lg text-slate-300 leading-relaxed">
            One Intelligence. Your Devices. Your Control. Download HEVIKA AI for Windows and Android
            for instant cloud-powered reasoning, hands-free voice activation, and seamless device
            orchestration — with zero manual setup.
          </p>

          <div className="flex flex-wrap items-center justify-center gap-3 pt-2">
            <a
              href="#downloads"
              className="inline-flex items-center gap-2 px-6 py-3 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-slate-950 font-semibold text-sm shadow-[0_0_25px_rgba(34,211,238,0.3)] hover:opacity-95 transition-opacity"
            >
              <Download className="w-4 h-4" />
              <span>Get HEVIKA AI</span>
            </a>
            <a
              href="#install"
              className="inline-flex items-center gap-2 px-5 py-3 rounded-xl bg-slate-900/80 border border-slate-700/80 text-slate-200 font-medium text-sm hover:border-cyan-500/40 transition-colors"
            >
              <span>Installation Guide</span>
            </a>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-4 pt-3 text-xs text-slate-400 font-mono">
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
              No Python Required
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
              No Node.js Required
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
              No Ollama Required
            </span>
            <span className="flex items-center gap-1.5">
              <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
              No API Key Setup
            </span>
          </div>
        </section>

        {/* Downloads Section */}
        <section id="downloads" className="space-y-6">
          <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-2">
            <div>
              <h2 className="text-2xl font-bold text-white">Official Downloads</h2>
              <p className="text-sm text-slate-400 mt-1">
                Every binary is verified with SHA-256 checksums before release publication.
              </p>
            </div>
            <span className="text-xs font-mono text-slate-400">
              API Endpoint: <span className="text-cyan-300">{manifest.api_url}</span>
            </span>
          </div>

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
            {/* Windows Installer Card */}
            <div className="rounded-2xl bg-[#081024]/85 border border-cyan-500/25 p-6 space-y-5 shadow-[0_12px_40px_rgba(2,6,23,0.6)]">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-center gap-3">
                  <div className="p-3 rounded-xl bg-cyan-950/60 border border-cyan-500/30 text-cyan-300">
                    <Monitor className="w-6 h-6" />
                  </div>
                  <div>
                    <h3 className="text-lg font-bold text-white">Windows Desktop Assistant</h3>
                    <p className="text-xs text-slate-400 font-mono">
                      v{manifest.windows.version} • {manifest.windows.min_os}
                    </p>
                  </div>
                </div>
                <span className="px-2.5 py-1 rounded-full text-[11px] font-mono bg-cyan-950/60 border border-cyan-500/30 text-cyan-300">
                  {manifest.windows.signed ? 'Signed NSIS (.exe)' : 'NSIS (.exe) • Unsigned'}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs bg-slate-950/60 rounded-xl p-3.5 border border-slate-800/80">
                <div>
                  <div className="text-slate-500">Package</div>
                  <div className="text-slate-200 font-mono truncate" title={manifest.windows.filename}>
                    {manifest.windows.filename}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">Installer Size</div>
                  <div className="text-slate-200 font-mono">
                    {formatBytes(manifest.windows.size_bytes)}
                  </div>
                </div>
                <div className="col-span-2 pt-1 border-t border-slate-800/70">
                  <div className="flex items-center justify-between text-slate-500 mb-1">
                    <span>SHA-256 Checksum</span>
                    {manifest.windows.sha256 !== 'PENDING_FINAL_BUILD' && (
                      <button
                        type="button"
                        onClick={() => handleCopySha('win', manifest.windows.sha256)}
                        className="inline-flex items-center gap-1 text-cyan-400 hover:text-cyan-300"
                      >
                        {copiedHash === 'win' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                        <span>{copiedHash === 'win' ? 'Copied' : 'Copy'}</span>
                      </button>
                    )}
                  </div>
                  <div className="text-[11px] font-mono text-cyan-200/90 break-all">
                    {manifest.windows.sha256}
                  </div>
                </div>
              </div>

              {manifest.windows.release_notes && (
                <ul className="space-y-1.5 text-xs text-slate-300">
                  {manifest.windows.release_notes.map((note, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />
                      <span>{note}</span>
                    </li>
                  ))}
                </ul>
              )}

              {renderDownloadButton(manifest.windows, 'Windows Installer', 'windows')}

              {manifest.windows.verified && manifest.windows.download_url && !manifest.windows.signed && (
                <p className="text-[11px] text-amber-300/90">
                  Integrity verified via SHA-256 checksum. Authenticode publisher code signing is not
                  yet attached (`NotSigned`), so Windows SmartScreen may ask for confirmation and
                  automatic in-app mandatory updates remain paused.
                </p>
              )}
            </div>

            {/* Android APK Card */}
            <div className="rounded-2xl bg-[#081024]/85 border border-violet-500/25 p-6 space-y-5 shadow-[0_12px_40px_rgba(2,6,23,0.6)]">
              <div className="flex items-start justify-between gap-4">
                <div className="flex items-center gap-3">
                  <div className="p-3 rounded-xl bg-violet-950/60 border border-violet-500/30 text-violet-300">
                    <Smartphone className="w-6 h-6" />
                  </div>
                  <div>
                    <h3 className="text-lg font-bold text-white">Android Companion App</h3>
                    <p className="text-xs text-slate-400 font-mono">
                      v{manifest.android.version}
                      {manifest.android.version_code ? ` (build ${manifest.android.version_code})` : ''} • {manifest.android.min_os}
                    </p>
                  </div>
                </div>
                <span
                  className={
                    isProductionSignedAndroidAsset(manifest.android)
                      ? 'px-2.5 py-1 rounded-full text-[11px] font-mono bg-emerald-950/70 border border-emerald-500/40 text-emerald-300'
                      : manifest.android.signed
                        ? 'px-2.5 py-1 rounded-full text-[11px] font-mono bg-violet-950/60 border border-violet-500/30 text-violet-300'
                        : 'px-2.5 py-1 rounded-full text-[11px] font-mono bg-amber-950/70 border border-amber-500/40 text-amber-300'
                  }
                >
                  {isProductionSignedAndroidAsset(manifest.android)
                    ? 'Production Signed APK'
                    : manifest.android.signed
                      ? 'Signed APK'
                      : 'Signature Pending'}
                </span>
              </div>

              <div className="grid grid-cols-2 gap-3 text-xs bg-slate-950/60 rounded-xl p-3.5 border border-slate-800/80">
                <div>
                  <div className="text-slate-500">Package</div>
                  <div className="text-slate-200 font-mono truncate" title={manifest.android.filename}>
                    {manifest.android.filename}
                  </div>
                </div>
                <div>
                  <div className="text-slate-500">APK Size</div>
                  <div className="text-slate-200 font-mono">
                    {formatBytes(manifest.android.size_bytes)}
                  </div>
                </div>
                <div className="col-span-2 pt-1 border-t border-slate-800/70">
                  <div className="flex items-center justify-between text-slate-500 mb-1">
                    <span>SHA-256 Checksum</span>
                    {isValidSha256Hex(manifest.android.sha256) && (
                      <button
                        type="button"
                        onClick={() => handleCopySha('android', manifest.android.sha256)}
                        className="inline-flex items-center gap-1 text-violet-400 hover:text-violet-300"
                      >
                        {copiedHash === 'android' ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                        <span>{copiedHash === 'android' ? 'Copied' : 'Copy'}</span>
                      </button>
                    )}
                  </div>
                  <div className="text-[11px] font-mono text-violet-200/90 break-all">
                    {manifest.android.sha256}
                  </div>
                </div>
                <div className="col-span-2 pt-1 border-t border-slate-800/70">
                  <div className="flex items-center justify-between text-slate-500 mb-1">
                    <span>Signing Certificate (SHA-256)</span>
                    {isValidSha256Hex(manifest.android.signature_thumbprint) && (
                      <button
                        type="button"
                        onClick={() =>
                          handleCopySha('android_cert', manifest.android.signature_thumbprint || '')
                        }
                        className="inline-flex items-center gap-1 text-violet-400 hover:text-violet-300"
                      >
                        {copiedHash === 'android_cert' ? (
                          <Check className="w-3 h-3" />
                        ) : (
                          <Copy className="w-3 h-3" />
                        )}
                        <span>{copiedHash === 'android_cert' ? 'Copied' : 'Copy'}</span>
                      </button>
                    )}
                  </div>
                  <div className="text-[11px] font-mono text-slate-300 break-all">
                    {manifest.android.signature_thumbprint || 'Pending verified signing certificate fingerprint'}
                  </div>
                </div>
              </div>

              {manifest.android.release_notes && (
                <ul className="space-y-1.5 text-xs text-slate-300">
                  {manifest.android.release_notes.map((note, idx) => (
                    <li key={idx} className="flex items-start gap-2">
                      <CheckCircle2 className="w-3.5 h-3.5 text-violet-400 shrink-0 mt-0.5" />
                      <span>{note}</span>
                    </li>
                  ))}
                </ul>
              )}

              {renderDownloadButton(manifest.android, 'Android APK', 'android')}

              <p className="text-[11px] text-slate-500">
                Direct website downloads distribute the permanently signed installable `.apk` build only. Android App
                Bundles (`.aab`) remain reserved for Google Play Store distribution.
              </p>
            </div>
          </div>
        </section>

        {/* Architecture & Features */}
        <section id="features" className="space-y-6">
          <div>
            <h2 className="text-2xl font-bold text-white">Unified Ecosystem Architecture</h2>
            <p className="text-sm text-slate-400 mt-1">
              Designed to work immediately after installation without technical configuration.
            </p>
          </div>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
            <div className="rounded-2xl bg-[#081024]/70 border border-slate-800/90 p-5 space-y-2.5">
              <Cloud className="w-5 h-5 text-cyan-400" />
              <h3 className="font-semibold text-white">Cloud Groq Reasoning</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                Fast cloud inference on <code className="text-cyan-300">openai/gpt-oss-120b</code>{' '}
                with automatic fallback to <code className="text-cyan-300">openai/gpt-oss-20b</code>{' '}
                and Neon PostgreSQL account history.
              </p>
            </div>

            <div className="rounded-2xl bg-[#081024]/70 border border-slate-800/90 p-5 space-y-2.5">
              <Mic className="w-5 h-5 text-sky-400" />
              <h3 className="font-semibold text-white">Background Orb & Wake Word</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                Starts quietly in the Windows tray. Summon the Siri-style floating circular orb via
                hotword (<code className="text-sky-300">openWakeWord</code> ONNX) or{' '}
                <code className="text-sky-300">Alt+Space</code>.
              </p>
            </div>

            <div className="rounded-2xl bg-[#081024]/70 border border-slate-800/90 p-5 space-y-2.5">
              <Layers className="w-5 h-5 text-violet-400" />
              <h3 className="font-semibold text-white">Invisible Local Agent</h3>
              <p className="text-xs text-slate-400 leading-relaxed">
                A bundled Windows agent executes voice capture, TTS, and safe desktop automation
                silently inside a managed Job Object — zero visible terminals.
              </p>
            </div>
          </div>
        </section>

        {/* System Requirements & Installation Guides */}
        <section id="install" className="grid grid-cols-1 lg:grid-cols-2 gap-6">
          <div className="rounded-2xl bg-[#081024]/70 border border-slate-800/90 p-6 space-y-4">
            <div className="flex items-center gap-2 text-cyan-300 font-semibold">
              <Terminal className="w-4 h-4" />
              <h3>Windows Installation & Requirements</h3>
            </div>
            <ul className="text-xs text-slate-300 space-y-2 list-disc list-inside">
              <li>OS: Windows 10 (64-bit) or Windows 11 with Microsoft Edge WebView2 Runtime.</li>
              <li>Memory & Storage: 4 GB RAM minimum, ~500 MB free disk space, microphone optional for voice.</li>
              <li>Install: Run <code className="text-cyan-300">{manifest.windows.filename}</code> and follow the wizard.</li>
              <li>Launch HEVIKA AI — it runs in the system tray, starts its bundled local service automatically, and connects to <code className="text-cyan-300">hevika-ai.onrender.com</code>.</li>
            </ul>
          </div>

          <div className="rounded-2xl bg-[#081024]/70 border border-slate-800/90 p-6 space-y-4">
            <div className="flex items-center gap-2 text-violet-300 font-semibold">
              <Cpu className="w-4 h-4" />
              <h3>Android Installation & Requirements</h3>
            </div>
            <ul className="text-xs text-slate-300 space-y-2 list-disc list-inside">
              <li>OS: Android 8.0 (API 26) or newer (ARM64 / x86_64 compatible).</li>
              <li>Install: Download <code className="text-violet-300">{manifest.android.filename}</code> and allow app installs from your browser if prompted.</li>
              <li>Open HEVIKA AI Companion and sign in with your HEVIKA Cloud account (same email & password as Windows desktop).</li>
              <li>No API keys or manual server IP entry needed — pre-configured for <code className="text-violet-300">https://hevika-ai.onrender.com</code>.</li>
            </ul>
          </div>
        </section>

        {/* Privacy & Security */}
        <section id="security" className="rounded-2xl bg-[#081024]/80 border border-cyan-500/20 p-6 space-y-4">
          <div className="flex items-center gap-2.5">
            <Shield className="w-5 h-5 text-emerald-400" />
            <h2 className="text-xl font-bold text-white">Privacy & Security Architecture</h2>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 text-xs text-slate-300">
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1.5">
              <div className="font-semibold text-white flex items-center gap-1.5">
                <Lock className="w-3.5 h-3.5 text-emerald-400" />
                Zero Embedded Inference Secrets
              </div>
              <p className="text-slate-400 leading-relaxed">
                Desktop installers and Android APKs contain zero Groq API keys or database secrets.
                All AI inference runs exclusively through authenticated backend APIs.
              </p>
            </div>
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1.5">
              <div className="font-semibold text-white flex items-center gap-1.5">
                <Shield className="w-3.5 h-3.5 text-cyan-400" />
                User-Scoped Data Isolation
              </div>
              <p className="text-slate-400 leading-relaxed">
                Conversations and registered devices in Neon PostgreSQL are strictly scoped to your
                authenticated account ID; sessions are stored in OS/Keystore secure storage.
              </p>
            </div>
            <div className="p-4 rounded-xl bg-slate-950/60 border border-slate-800/80 space-y-1.5">
              <div className="font-semibold text-white flex items-center gap-1.5">
                <Mic className="w-3.5 h-3.5 text-violet-400" />
                Local On-Device Wake Detection
              </div>
              <p className="text-slate-400 leading-relaxed">
                Wake-word detection executes locally using openWakeWord ONNX neural models. Audio
                only leaves the device when a command is captured for your request.
              </p>
            </div>
          </div>
        </section>

        {/* Cloud Account & Access Code Redemption */}
        <section id="account" className="space-y-4">
          <CloudAccountPanel />
        </section>

        {/* Support Footer */}
        <footer id="support" className="border-t border-slate-800/80 pt-8 pb-6 flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4 text-xs text-slate-400">
          <div className="space-y-1">
            <div className="font-semibold text-slate-200 flex items-center gap-1.5">
              <HelpCircle className="w-4 h-4 text-cyan-400" />
              HEVIKA AI Official Portal • ai.hevikafunds.in
            </div>
            <p>
              Verify installers with PowerShell:{' '}
              <code className="text-cyan-300">Get-FileHash -Algorithm SHA256 .\HEVIKA*.exe</code>
            </p>
          </div>
          <div className="flex items-center gap-4">
            {onOpenAdminPortal && (
              <a
                href="/admin"
                onClick={(e) => {
                  e.preventDefault();
                  onOpenAdminPortal();
                }}
                className="inline-flex items-center gap-1 text-slate-300 hover:text-cyan-300 font-mono"
              >
                <Shield className="w-3 h-3" />
                <span>Admin Portal</span>
              </a>
            )}
            <a
              href="https://hevika-ai.onrender.com/health"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-slate-300 hover:text-cyan-300"
            >
              <span>API Health</span>
              <ExternalLink className="w-3 h-3" />
            </a>
            <a
              href="https://hevikafunds.in"
              target="_blank"
              rel="noreferrer"
              className="inline-flex items-center gap-1 text-slate-300 hover:text-cyan-300"
            >
              <span>HEVIKA Funds</span>
              <ExternalLink className="w-3 h-3" />
            </a>
          </div>
        </footer>
      </main>
    </div>
  );
};
