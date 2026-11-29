import React, { useState, useEffect } from 'react';
import {
  Settings,
  Monitor,
  Shield,
  Cpu,
  Layers,
  CheckCircle,
  FileText,
  Power,
  Activity,
  Terminal,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { tauriService } from '../services/tauri';
import { UnifiedRuntimeStatus } from '../types';

interface SettingsPageProps {
  runtimeStatus?: UnifiedRuntimeStatus;
  onSetStopOllamaOnExit?: (stop: boolean) => void;
  onOpenRuntimeModal?: () => void;
}

export const SettingsPage: React.FC<SettingsPageProps> = ({
  runtimeStatus,
  onSetStopOllamaOnExit,
  onOpenRuntimeModal,
}) => {
  const isTauri = tauriService.isTauri();
  const [autostartEnabled, setAutostartEnabled] = useState<boolean>(false);
  const [alwaysOnTop, setAlwaysOnTop] = useState<boolean>(true);
  const [stopOllamaOnExit, setStopOllamaOnExit] = useState<boolean>(
    runtimeStatus?.stop_ollama_on_exit || false
  );
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useEffect(() => {
    if (isTauri) {
      tauriService.isAutostartEnabled().then(setAutostartEnabled);
    }
  }, [isTauri]);

  useEffect(() => {
    if (runtimeStatus) {
      setStopOllamaOnExit(runtimeStatus.stop_ollama_on_exit);
    }
  }, [runtimeStatus]);

  const handleToggleAutostart = async () => {
    const next = !autostartEnabled;
    const res = await tauriService.toggleAutostart(next);
    setAutostartEnabled(res);
    setStatusMessage(
      res
        ? 'HEVIKA will now automatically launch at Windows startup (minimized to system tray).'
        : 'Windows autostart has been disabled.'
    );
    setTimeout(() => setStatusMessage(null), 3500);
  };

  const handleToggleAlwaysOnTop = async () => {
    const next = !alwaysOnTop;
    setAlwaysOnTop(next);
    await tauriService.setAlwaysOnTop(next);
    setStatusMessage(
      next
        ? 'Floating Assistant set to Always-on-Top.'
        : 'Floating Assistant Always-on-Top disabled.'
    );
    setTimeout(() => setStatusMessage(null), 3000);
  };

  const handleToggleStopOllama = (e: React.ChangeEvent<HTMLInputElement>) => {
    const next = e.target.checked;
    setStopOllamaOnExit(next);
    if (onSetStopOllamaOnExit) {
      onSetStopOllamaOnExit(next);
    }
    setStatusMessage(
      next
        ? 'HEVIKA will terminate its managed Ollama process when exiting.'
        : 'Ollama will remain running when exiting HEVIKA for other applications.'
    );
    setTimeout(() => setStatusMessage(null), 3500);
  };

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      <SectionHeader
        icon={Settings}
        title="Settings & Desktop Configuration"
        subtitle="Native Windows desktop shell parameters, autostart, runtime process ownership, and local engine endpoints"
      />

      {statusMessage && (
        <div className="p-3.5 rounded-xl bg-cyan-950/60 border border-cyan-800 text-cyan-300 text-xs font-mono flex items-center gap-2 animate-fadeIn">
          <CheckCircle className="w-4 h-4 text-emerald-400" />
          <span>{statusMessage}</span>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* 1. NATIVE WINDOWS DESKTOP INTEGRATION */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Monitor className="w-4 h-4 text-cyan-400" />
                <span>Native Windows Desktop Integration (Tauri 2)</span>
              </h4>
              <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-cyan-950 text-cyan-300 border border-cyan-800">
                {isTauri ? 'Native Shell Active' : 'Web Shell Fallback'}
              </span>
            </div>

            <div className="space-y-3 text-xs font-mono">
              {/* Autostart Toggle */}
              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Start with Windows (Launch at Login)</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Launch HEVIKA automatically minimized to the system tray when logging into Windows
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

              {/* Always on Top Toggle */}
              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Always on Top (Floating Assistant)</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Keep the floating voice assistant above other active Windows applications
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

              {/* Global Hotkey */}
              <div className="flex items-center justify-between p-3.5 rounded-xl bg-slate-900/60 border border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Global Activation Shortcut</p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Summon or toggle the floating assistant anywhere across Windows
                  </p>
                </div>
                <div className="flex items-center gap-2">
                  <kbd className="px-2.5 py-1 rounded-lg bg-slate-950 border border-slate-700 text-cyan-400 font-mono font-bold text-xs shadow-inner">
                    Alt + Space
                  </kbd>
                  <button
                    onClick={() => tauriService.toggleAssistant()}
                    className="px-2.5 py-1 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 text-[11px] transition-colors"
                  >
                    Test
                  </button>
                </div>
              </div>
            </div>
          </div>

          {/* 2. AUTOMATIC RUNTIME & PROCESS OWNERSHIP POLICY */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between border-b border-slate-800 pb-3">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Power className="w-4 h-4 text-cyan-400" />
                <span>Automatic Runtime & Process Ownership Policy</span>
              </h4>
              <button
                onClick={onOpenRuntimeModal}
                className="px-2.5 py-1 rounded-lg bg-cyan-950 hover:bg-cyan-900 text-cyan-300 border border-cyan-800 text-[11px] font-mono flex items-center gap-1.5 transition-colors"
              >
                <Terminal className="w-3 h-3" />
                <span>Runtime Manager Panel</span>
              </button>
            </div>

            <div className="space-y-4 text-xs font-mono">
              {/* Ollama Shutdown Policy */}
              <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 flex items-start gap-3">
                <input
                  type="checkbox"
                  id="stopOllamaCheck"
                  checked={stopOllamaOnExit}
                  onChange={handleToggleStopOllama}
                  className="mt-1 rounded border-slate-700 bg-slate-950 text-cyan-500 focus:ring-0 cursor-pointer"
                />
                <label htmlFor="stopOllamaCheck" className="cursor-pointer space-y-1">
                  <p className="font-semibold text-slate-200">
                    Stop HEVIKA-started Ollama when exiting HEVIKA
                  </p>
                  <p className="text-[11px] text-slate-400 font-sans">
                    Disabled by default. If HEVIKA automatically launched Ollama, it will keep running in the background so other applications or future HEVIKA launches stay responsive. If checked, HEVIKA will terminate its started Ollama instance upon application exit. Pre-existing Ollama instances are never terminated.
                  </p>
                </label>
              </div>

              {/* Active Runtime Health Table */}
              {runtimeStatus && (
                <div className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 space-y-2">
                  <p className="text-[11px] font-semibold text-slate-300">Live Service Ownership Telemetry</p>
                  <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 pt-1 text-[11px]">
                    <div className="p-2 rounded bg-slate-900/80 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">OLLAMA</span>
                      <span className="font-bold text-white capitalize">{runtimeStatus.ollama}</span>
                      <span className="text-[9px] text-slate-400 block">
                        {runtimeStatus.ollama_managed ? 'HEVIKA Managed' : 'Pre-existing / System'}
                      </span>
                    </div>

                    <div className="p-2 rounded bg-slate-900/80 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">BACKEND</span>
                      <span className="font-bold text-white capitalize">{runtimeStatus.backend}</span>
                      <span className="text-[9px] text-slate-400 block">
                        Job Object Protected
                      </span>
                    </div>

                    <div className="p-2 rounded bg-slate-900/80 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">MODEL</span>
                      <span className="font-bold text-white truncate block">{runtimeStatus.model_name}</span>
                      <span className="text-[9px] text-slate-400 block capitalize">
                        {runtimeStatus.model}
                      </span>
                    </div>

                    <div className="p-2 rounded bg-slate-900/80 border border-slate-800">
                      <span className="text-slate-500 block text-[10px]">AI READINESS</span>
                      <span className={`font-bold block ${runtimeStatus.ai_ready ? 'text-emerald-400' : 'text-amber-400'}`}>
                        {runtimeStatus.ai_ready ? 'Full Ready' : 'Initializing'}
                      </span>
                      <span className="text-[9px] text-slate-400 block">
                        Private Inference
                      </span>
                    </div>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* 3. LOCAL ENGINE & DATA STORAGE PARAMETERS */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Cpu className="w-4 h-4 text-emerald-400" />
              <span>Local Engine & Storage Coordinates</span>
            </h4>

            <div className="space-y-3 text-xs font-mono">
              <div className="space-y-1">
                <label className="text-slate-400">FastAPI Asynchronous Backend</label>
                <input
                  type="text"
                  disabled
                  value="http://127.0.0.1:8000 (Bound strictly to localhost)"
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-cyan-400 cursor-not-allowed"
                />
              </div>

              <div className="space-y-1">
                <label className="text-slate-400">Ollama Local AI Daemon</label>
                <input
                  type="text"
                  disabled
                  value="http://127.0.0.1:11434 (On-device neural inference)"
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 cursor-not-allowed"
                />
              </div>

              <div className="space-y-1">
                <label className="text-slate-400">Persistent SQLite Database</label>
                <input
                  type="text"
                  disabled
                  value="%APPDATA%\HEVIKA AI\data\hevika.db (Isolated user app-data)"
                  className="w-full px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 cursor-not-allowed"
                />
              </div>
            </div>
          </div>
        </div>

        {/* RIGHT COLUMN: Desktop Architecture Highlights */}
        <div className="space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Activity className="w-4 h-4 text-cyan-400" />
                <span>Diagnostics & Logs</span>
              </h4>
              <button
                onClick={onOpenRuntimeModal}
                className="text-xs font-mono text-cyan-400 hover:text-cyan-300 flex items-center gap-1"
              >
                <FileText className="w-3.5 h-3.5" />
                <span>View</span>
              </button>
            </div>

            <p className="text-xs text-slate-400 font-sans leading-relaxed">
              HEVIKA records native process lifecycles, health checks, and service startup diagnostics under <code className="text-cyan-300">%APPDATA%\HEVIKA\logs</code>.
            </p>

            <button
              onClick={onOpenRuntimeModal}
              className="w-full py-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-xs font-mono text-slate-200 flex items-center justify-center gap-2 transition-colors"
            >
              <Terminal className="w-4 h-4 text-cyan-400" />
              <span>Inspect Runtime Diagnostics</span>
            </button>
          </div>

          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              <span>Desktop Shell Features</span>
            </h4>

            <ul className="space-y-2.5 text-xs text-slate-300 font-sans">
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>Automatic Runtime:</strong> Ollama, Llama 3.2, and FastAPI are orchestrated automatically without manual terminals.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>Independent Windows:</strong> Floating assistant and management dashboard operate as distinct native windows.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>No Orphaned Processes:</strong> Windows Job Object process tracking terminates the Python backend tree cleanly on exit.</span>
              </li>
            </ul>
          </div>

          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-3">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Shield className="w-4 h-4 text-emerald-400" />
              <span>Privacy & Security Assurances</span>
            </h4>
            <p className="text-xs text-slate-400 leading-relaxed font-sans">
              HEVIKA AI operates under a zero-cloud-telemetry standard. All voice recognition (faster-whisper), text-to-speech (SAPI5/Piper), and LLM reasoning (Ollama) remain strictly on your local hardware.
            </p>
          </div>
        </div>
      </div>
    </div>
  );
};
