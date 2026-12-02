import React, { useState, useEffect, useRef } from 'react';
import {
  Settings,
  Monitor,
  Shield,
  Cloud,
  Server,
  Layers,
  CheckCircle,
  FileText,
  Activity,
  Terminal,
  Radio,
  Mic,
  Upload,
  RotateCcw,
  Play,
  AlertTriangle,
  Download,
  RefreshCw,
  UserCheck,
  LogOut,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { tauriService } from '../services/tauri';
import { apiService, CloudUserProfile } from '../services/api';
import { UnifiedRuntimeStatus, WakeWordStatus, WakeWordModelInfo } from '../types';

interface SettingsPageProps {
  runtimeStatus?: UnifiedRuntimeStatus;
  onOpenRuntimeModal?: () => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  runtimeStatus,
  onOpenRuntimeModal,
}) => {
  const isTauri = tauriService.isTauri();
  const [autostartEnabled, setAutostartEnabled] = useState<boolean>(false);
  const [alwaysOnTop, setAlwaysOnTop] = useState<boolean>(true);
  const [followUpSec, setFollowUpSec] = useState<number>(() => {
    try {
      const v = localStorage.getItem('hevika_followup_timeout_sec');
      return v ? parseInt(v, 10) : 5;
    } catch {
      return 5;
    }
  });
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  // Voice & AI -> Wake Word state
  const [wwStatus, setWwStatus] = useState<WakeWordStatus | null>(null);
  const [wwEnabled, setWwEnabled] = useState<boolean>(false);
  const [wwPhrase, setWwPhrase] = useState<string>('Hey HEVIKA');
  const [wwModel, setWwModel] = useState<string>('hey_jarvis');
  const [wwThreshold, setWwThreshold] = useState<number>(0.5);
  const [isApplyingWw, setIsApplyingWw] = useState<boolean>(false);
  const [isTestingWw, setIsTestingWw] = useState<boolean>(false);
  const [wwTestResult, setWwTestResult] = useState<string | null>(null);
  const customFileInputRef = useRef<HTMLInputElement | null>(null);

  // Cloud Account & Updates state
  const [user, setUser] = useState<CloudUserProfile | null>(apiService.getStoredUser());
  const [updateInfo, setUpdateInfo] = useState<any>(null);
  const [isCheckingUpdate, setIsCheckingUpdate] = useState<boolean>(false);

  const loadSettingsData = async () => {
    try {
      const ww = await apiService.getWakeWordStatus();
      setWwStatus(ww);
      setWwEnabled(ww.is_active);
      setWwPhrase(ww.wake_phrase || 'Hey HEVIKA');
      setWwModel(ww.active_model || 'hey_jarvis');
      setWwThreshold(ww.threshold ?? 0.5);
    } catch {
      // local agent might be offline in web preview
    }

    if (apiService.getStoredToken()) {
      apiService
        .authMe()
        .then((res) => setUser(res.user))
        .catch(() => setUser(null));
    }
  };

  useEffect(() => {
    if (isTauri) {
      tauriService.isAutostartEnabled().then(setAutostartEnabled);
    }
    loadSettingsData();
    const onAuthChanged = () => {
      setUser(apiService.getStoredUser());
    };
    window.addEventListener('hevika-auth-changed', onAuthChanged);
    window.addEventListener('storage', onAuthChanged);
    return () => {
      window.removeEventListener('hevika-auth-changed', onAuthChanged);
      window.removeEventListener('storage', onAuthChanged);
    };
  }, [isTauri]);

  const showToast = (msg: string) => {
    setErrorBanner(null);
    setStatusMessage(msg);
    setTimeout(() => setStatusMessage(null), 4000);
  };

  const handleToggleAutostart = async () => {
    const next = !autostartEnabled;
    const res = await tauriService.toggleAutostart(next);
    setAutostartEnabled(res);
    showToast(
      res
        ? 'HEVIKA will automatically launch in background tray mode at Windows login.'
        : 'Windows autostart disabled.'
    );
  };

  const handleToggleAlwaysOnTop = async () => {
    const next = !alwaysOnTop;
    setAlwaysOnTop(next);
    await tauriService.setAlwaysOnTop(next);
    showToast(next ? 'Floating Voice Orb set to Always-on-Top.' : 'Always-on-Top disabled.');
  };

  const handleFollowUpChange = (val: number) => {
    setFollowUpSec(val);
    try {
      localStorage.setItem('hevika_followup_timeout_sec', String(val));
    } catch {
      // ignore
    }
    showToast(`Follow-up listening timeout saved (${val}s).`);
  };

  const handleApplyWakeWord = async () => {
    setIsApplyingWw(true);
    setErrorBanner(null);
    setWwTestResult(null);
    try {
      const updated = await apiService.controlWakeWord(
        wwEnabled,
        wwPhrase,
        wwThreshold,
        wwModel
      );
      setWwStatus(updated);
      setWwEnabled(updated.is_active);
      setWwModel(updated.active_model);
      setWwPhrase(updated.wake_phrase);
      showToast(
        `Wake-word configuration applied (${updated.active_model}, listener: ${
          updated.is_active ? 'ACTIVE' : 'PAUSED'
        }).`
      );
    } catch (err: unknown) {
      setErrorBanner(err instanceof Error ? err.message : 'Failed to apply wake-word settings.');
    } finally {
      setIsApplyingWw(false);
    }
  };

  const handleResetWakeWord = async () => {
    setIsApplyingWw(true);
    setErrorBanner(null);
    try {
      const res = await apiService.resetWakeWordDefaults();
      setWwStatus(res);
      setWwEnabled(res.is_active);
      setWwModel(res.active_model);
      setWwPhrase(res.wake_phrase);
      setWwThreshold(res.threshold);
      showToast('Wake-word settings restored to factory defaults (Hey HEVIKA / hey_jarvis).');
    } catch (err: unknown) {
      setErrorBanner(err instanceof Error ? err.message : 'Failed to reset wake-word settings.');
    } finally {
      setIsApplyingWw(false);
    }
  };

  const handleTestWakeWord = async () => {
    setIsTestingWw(true);
    setWwTestResult(null);
    try {
      const res = await apiService.testWakeWord();
      setWwTestResult(res.message || `Engine: ${res.engine}, Model loaded: ${res.model_loaded}`);
    } catch (err: unknown) {
      setWwTestResult(err instanceof Error ? err.message : 'Wake-word verification failed.');
    } finally {
      setIsTestingWw(false);
    }
  };

  const handleImportCustomModel = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIsApplyingWw(true);
    setErrorBanner(null);
    try {
      const res = await apiService.importCustomWakeWordModel(file, wwPhrase);
      await loadSettingsData();
      if (res.model?.id) {
        setWwModel(res.model.id);
      }
      showToast(res.message);
    } catch (err: unknown) {
      setErrorBanner(err instanceof Error ? err.message : 'Custom model validation failed.');
    } finally {
      setIsApplyingWw(false);
      if (customFileInputRef.current) customFileInputRef.current.value = '';
    }
  };

  const handleCheckUpdates = async () => {
    setIsCheckingUpdate(true);
    try {
      const res = await apiService.checkForUpdates('windows', '0.4.0');
      setUpdateInfo(res);
    } catch (err: unknown) {
      setErrorBanner(err instanceof Error ? err.message : 'Unable to check for updates.');
    } finally {
      setIsCheckingUpdate(false);
    }
  };

  const handleSignOut = async () => {
    await apiService.authLogout();
    setUser(null);
    showToast('Signed out from HEVIKA Cloud.');
  };

  const supportedModels: WakeWordModelInfo[] = wwStatus?.supported_models || [];

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      <SectionHeader
        icon={Settings}
        title="Settings & Control Centre"
        subtitle="Voice & AI Wake Word, Floating Orb Behavior, Cloud Connectivity, Privacy, and Updates"
      />

      {statusMessage && (
        <div className="p-3.5 rounded-xl bg-cyan-950/60 border border-cyan-800 text-cyan-300 text-xs font-mono flex items-center gap-2 animate-fadeIn">
          <CheckCircle className="w-4 h-4 text-emerald-400 shrink-0" />
          <span>{statusMessage}</span>
        </div>
      )}

      {errorBanner && (
        <div className="p-3.5 rounded-xl bg-rose-950/50 border border-rose-800 text-rose-300 text-xs font-mono flex items-center gap-2">
          <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0" />
          <span>{errorBanner}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* 1. VOICE & AI -> CONFIGURABLE WAKE WORD */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-800 pb-3">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Radio className="w-4 h-4 text-cyan-400" />
                <span>Voice &amp; AI → Wake Word</span>
              </h4>
              <div className="flex items-center gap-2 text-[10px] font-mono">
                <span
                  className={`px-2 py-0.5 rounded border ${
                    wwStatus?.is_active
                      ? 'bg-emerald-950/60 text-emerald-300 border-emerald-700/60'
                      : 'bg-slate-900 text-slate-400 border-slate-700'
                  }`}
                >
                  Listener: {wwStatus?.is_active ? 'LISTENING' : 'STANDBY'}
                </span>
                <span
                  className={`px-2 py-0.5 rounded border flex items-center gap-1 ${
                    wwStatus?.microphone_active
                      ? 'bg-cyan-950/60 text-cyan-300 border-cyan-700/60'
                      : 'bg-slate-900 text-slate-400 border-slate-700'
                  }`}
                >
                  <Mic className="w-2.5 h-2.5" />
                  <span>Mic: {wwStatus?.microphone_status || 'Standby'}</span>
                </span>
              </div>
            </div>

            <div className="space-y-4 text-xs font-mono">
              {/* Background Listening Toggle */}
              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Background Wake-Word Listening</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Processed 100% locally via openWakeWord (ONNX). Continuous microphone audio is never uploaded to Groq.
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setWwEnabled(!wwEnabled)}
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors shrink-0 ${
                    wwEnabled ? 'bg-cyan-600' : 'bg-slate-800'
                  }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${
                      wwEnabled ? 'translate-x-5' : 'translate-x-0'
                    }`}
                  />
                </button>
              </div>

              {/* Active Display Phrase & Model Selection */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="space-y-1.5">
                  <label className="text-slate-400">Active Wake Phrase Label</label>
                  <input
                    type="text"
                    value={wwPhrase}
                    onChange={(e) => setWwPhrase(e.target.value)}
                    placeholder="Hey HEVIKA"
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 focus:border-cyan-500 text-slate-200 outline-none"
                  />
                </div>

                <div className="space-y-1.5">
                  <label className="text-slate-400">Verified Acoustic Model</label>
                  <select
                    value={wwModel}
                    onChange={(e) => setWwModel(e.target.value)}
                    className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 focus:border-cyan-500 text-cyan-300 outline-none"
                  >
                    {supportedModels.length > 0 ? (
                      supportedModels.map((m) => (
                        <option key={m.id} value={m.id} disabled={!m.is_available}>
                          {m.display_name} {!m.is_available ? '(Not Downloaded)' : ''}
                        </option>
                      ))
                    ) : (
                      <>
                        <option value="hey_jarvis">Hey Jarvis (Default openWakeWord ONNX)</option>
                        <option value="alexa">Alexa (openWakeWord ONNX)</option>
                        <option value="hey_mycroft">Hey Mycroft (openWakeWord ONNX)</option>
                        <option value="hey_rhasspy">Hey Rhasspy (openWakeWord ONNX)</option>
                        <option value="timer">Timer (openWakeWord ONNX)</option>
                        <option value="weather">Weather (openWakeWord ONNX)</option>
                      </>
                    )}
                  </select>
                </div>
              </div>

              {/* Custom Model Import & Limitation Notice */}
              <div className="p-3.5 rounded-xl bg-amber-950/20 border border-amber-800/40 space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div>
                    <p className="font-semibold text-amber-200">Custom Wake-Word Model Import (.onnx / .tflite)</p>
                    <p className="text-[11px] text-slate-300 font-sans leading-relaxed mt-0.5">
                      {wwStatus?.custom_phrase_limitation ||
                        'Typing arbitrary text does not synthesize a neural detector. Built-in models work immediately; for a custom "Hey HEVIKA" trigger, import a trained .onnx or .tflite openWakeWord model file.'}
                    </p>
                  </div>
                  <input
                    ref={customFileInputRef}
                    type="file"
                    accept=".onnx,.tflite"
                    onChange={handleImportCustomModel}
                    className="hidden"
                  />
                  <button
                    type="button"
                    onClick={() => customFileInputRef.current?.click()}
                    className="px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 border border-cyan-700/50 text-cyan-300 text-xs flex items-center gap-1.5 shrink-0"
                  >
                    <Upload className="w-3.5 h-3.5" />
                    <span>Import Model</span>
                  </button>
                </div>
              </div>

              {/* Sensitivity Threshold */}
              <div className="space-y-1.5">
                <div className="flex justify-between">
                  <label className="text-slate-400">Detection Threshold</label>
                  <span className="text-cyan-300 font-bold">{wwThreshold.toFixed(2)}</span>
                </div>
                <input
                  type="range"
                  min={0.2}
                  max={0.95}
                  step={0.05}
                  value={wwThreshold}
                  onChange={(e) => setWwThreshold(parseFloat(e.target.value))}
                  className="w-full accent-cyan-400"
                />
              </div>

              {/* Action Buttons */}
              <div className="flex flex-wrap items-center gap-2.5 pt-1">
                <button
                  type="button"
                  onClick={handleApplyWakeWord}
                  disabled={isApplyingWw}
                  className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-xs flex items-center gap-1.5 disabled:opacity-50"
                >
                  <CheckCircle className="w-3.5 h-3.5" />
                  <span>{isApplyingWw ? 'Applying...' : 'Save & Apply'}</span>
                </button>

                <button
                  type="button"
                  onClick={handleTestWakeWord}
                  disabled={isTestingWw}
                  className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-cyan-300 text-xs flex items-center gap-1.5"
                >
                  <Play className="w-3.5 h-3.5" />
                  <span>{isTestingWw ? 'Testing...' : 'Test Wake Word'}</span>
                </button>

                <button
                  type="button"
                  onClick={handleResetWakeWord}
                  disabled={isApplyingWw}
                  className="px-3.5 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-300 text-xs flex items-center gap-1.5"
                >
                  <RotateCcw className="w-3.5 h-3.5" />
                  <span>Reset to Default</span>
                </button>
              </div>

              {wwTestResult && (
                <p className="text-[11px] text-emerald-300 bg-emerald-950/30 border border-emerald-800/40 rounded-lg px-3 py-2">
                  {wwTestResult}
                </p>
              )}
            </div>
          </div>

          {/* 2. ASSISTANT & WINDOWS INTEGRATION */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Monitor className="w-4 h-4 text-cyan-400" />
                <span>Assistant &amp; Windows Desktop Integration</span>
              </h4>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
                {isTauri ? 'Native Shell Active' : 'Web Shell'}
              </span>
            </div>

            <div className="space-y-3 text-xs font-mono">
              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Start with Windows (Background Tray)</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Launch quietly in the system tray at login without opening the full dashboard
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleToggleAutostart}
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors ${
                    autostartEnabled ? 'bg-cyan-600' : 'bg-slate-800'
                  }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${
                      autostartEnabled ? 'translate-x-5' : 'translate-x-0'
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Floating Orb Always on Top</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Keep the Siri-style voice orb above full-screen windows when active
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleToggleAlwaysOnTop}
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors ${
                    alwaysOnTop ? 'bg-cyan-600' : 'bg-slate-800'
                  }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${
                      alwaysOnTop ? 'translate-x-5' : 'translate-x-0'
                    }`}
                  />
                </button>
              </div>

              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Follow-up Window Timeout</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Wait before hiding the floating orb after HEVIKA finishes speaking
                  </p>
                </div>
                <select
                  value={followUpSec}
                  onChange={(e) => handleFollowUpChange(parseInt(e.target.value, 10))}
                  className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700 text-cyan-300"
                >
                  <option value={0}>Hide Immediately (0s)</option>
                  <option value={5}>5 Seconds (Default)</option>
                  <option value={10}>10 Seconds</option>
                  <option value={15}>15 Seconds</option>
                </select>
              </div>

              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Global Activation Shortcut</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Summon or hide the floating circular orb from anywhere on Windows
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <kbd className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700 text-cyan-400 font-bold">
                    Alt + Space
                  </kbd>
                  <button
                    onClick={() => tauriService.toggleAssistant()}
                    className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px]"
                  >
                    Summon Orb
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* 3. CLOUD & LOCAL ARCHITECTURE ENDPOINTS */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Cloud className="w-4 h-4 text-cyan-400" />
              <span>Cloud AI &amp; Local Agent Architecture</span>
            </h4>

            <div className="space-y-3 text-xs font-mono">
              <div className="space-y-1">
                <label className="text-slate-400">HEVIKA Cloud API (Render + Neon + Groq)</label>
                <input
                  type="text"
                  disabled
                  value={`${apiService.getCloudBaseUrl()} (HTTPS Encrypted)`}
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-cyan-400 cursor-not-allowed"
                />
              </div>

              <div className="space-y-1">
                <label className="text-slate-400">Bundled Local Windows Agent (Voice &amp; OS Control)</label>
                <input
                  type="text"
                  disabled
                  value={`${apiService.getBaseUrl()} (Managed Child Process • Loopback Only)`}
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-emerald-400 cursor-not-allowed"
                />
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Account, Updates, Diagnostics, Privacy */}
        <div className="space-y-6">
          {/* Cloud Account Summary */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-3">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <UserCheck className="w-4 h-4 text-cyan-400" />
              <span>Cloud Account</span>
            </h4>
            {user ? (
              <div className="space-y-3 text-xs">
                <div className="p-3 rounded-xl bg-slate-900/70 border border-slate-800 space-y-1">
                  <p className="font-semibold text-white">{user.display_name}</p>
                  <p className="text-cyan-400 font-mono text-[11px]">{user.email}</p>
                </div>
                <button
                  onClick={handleSignOut}
                  className="w-full py-2 rounded-xl bg-rose-950/40 hover:bg-rose-900/50 border border-rose-800/50 text-rose-300 text-xs font-mono flex items-center justify-center gap-1.5"
                >
                  <LogOut className="w-3.5 h-3.5" />
                  <span>Sign Out</span>
                </button>
              </div>
            ) : (
              <p className="text-xs text-slate-400 leading-relaxed">
                Sign in or create an account in the <strong>Devices</strong> tab to sync cloud conversations and manage your owned devices.
              </p>
            )}
          </div>

          {/* Software Updates */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Download className="w-4 h-4 text-cyan-400" />
                <span>Application Updates</span>
              </h4>
              <span className="text-[10px] font-mono text-cyan-400">v0.4.0</span>
            </div>

            <button
              onClick={handleCheckUpdates}
              disabled={isCheckingUpdate}
              className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-mono text-slate-200 flex items-center justify-center gap-2"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isCheckingUpdate ? 'animate-spin text-cyan-400' : ''}`} />
              <span>{isCheckingUpdate ? 'Checking...' : 'Check for Updates'}</span>
            </button>

            {updateInfo && (
              <div className="p-3 rounded-xl bg-slate-950/80 border border-slate-800 text-[11px] space-y-1.5">
                <p className="font-semibold text-white">
                  {updateInfo.update_available
                    ? `Update Available: v${updateInfo.latest_version}`
                    : `You are on the latest version (v${updateInfo.latest_version})`}
                </p>
                <p className="text-slate-400 font-mono">
                  Verified Asset: {updateInfo.verified ? 'YES (SHA-256)' : 'Pending Public Release'}
                </p>
                {updateInfo.sha256 && (
                  <p className="text-[10px] text-slate-500 font-mono truncate">
                    SHA256: {updateInfo.sha256}
                  </p>
                )}
              </div>
            )}
          </div>

          {/* Diagnostics */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                <span>Diagnostics &amp; Health</span>
              </h4>
              <button
                onClick={onOpenRuntimeModal}
                className="text-xs font-mono text-cyan-400 hover:text-cyan-300 flex items-center gap-1"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>View</span>
              </button>
            </div>

            {runtimeStatus && (
              <div className="grid grid-cols-2 gap-2 text-[11px] font-mono">
                <div className="p-2 rounded bg-slate-900/80 border border-slate-800">
                  <span className="text-slate-500 block text-[10px]">CLOUD API</span>
                  <span className="font-bold text-white capitalize">{runtimeStatus.cloud_status}</span>
                </div>
                <div className="p-2 rounded bg-slate-900/80 border border-slate-800">
                  <span className="text-slate-500 block text-[10px]">LOCAL AGENT</span>
                  <span className="font-bold text-white capitalize">{runtimeStatus.backend}</span>
                </div>
              </div>
            )}

            <button
              onClick={onOpenRuntimeModal}
              className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-mono text-slate-200 flex items-center justify-center gap-2"
            >
              <Terminal className="w-4 h-4 text-cyan-400" />
              <span>Inspect Runtime Diagnostics</span>
            </button>
          </div>

          {/* Privacy Assurances */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-3">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Shield className="w-4 h-4 text-emerald-400" />
              <span>Privacy &amp; Security Boundaries</span>
            </h4>
            <ul className="space-y-2 text-xs text-slate-300 font-sans">
              <li className="flex items-start gap-2">
                <Server className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />
                <span>Wake-word &amp; voice transcription run locally on your Windows PC. Continuous mic audio never streams to Groq.</span>
              </li>
              <li className="flex items-start gap-2">
                <Layers className="w-3.5 h-3.5 text-cyan-400 shrink-0 mt-0.5" />
                <span>Windows OS actions remain isolated on your local machine with approval gates &amp; audit logging.</span>
              </li>
            </ul>
          </div>
        </div>
      </div>
    </div>
  );
};
