import React, { useState, useEffect } from 'react';
import {
  Settings,
  Monitor,
  Command,
  Shield,
  HardDrive,
  Cpu,
  Layers,
  Sparkles,
  CheckCircle,
  ExternalLink,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { tauriService } from '../services/tauri';

export const SettingsPage: React.FC = () => {
  const isTauri = tauriService.isTauri();
  const [autostartEnabled, setAutostartEnabled] = useState<boolean>(false);
  const [alwaysOnTop, setAlwaysOnTop] = useState<boolean>(true);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);

  useEffect(() => {
    if (isTauri) {
      tauriService.isAutostartEnabled().then(setAutostartEnabled);
    }
  }, [isTauri]);

  const handleToggleAutostart = async () => {
    const next = !autostartEnabled;
    const res = await tauriService.toggleAutostart(next);
    setAutostartEnabled(res);
    setStatusMessage(
      res
        ? 'HEVIKA will now automatically launch at Windows startup.'
        : 'Windows autostart has been disabled.'
    );
    setTimeout(() => setStatusMessage(null), 3000);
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

  return (
    <div className="space-y-6 animate-fadeIn pb-12">
      <SectionHeader
        icon={Settings}
        title="Settings & Desktop Configuration"
        subtitle="Native Windows desktop shell parameters, autostart, hotkeys, and local engine endpoints"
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
                    Launch HEVIKA silently in the system tray when logging into Windows
                  </p>
                </div>
                <button
                  type="button"
                  onClick={handleToggleAutostart}
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors ${autostartEnabled ? 'bg-cyan-600' : 'bg-slate-800'
                    }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${autostartEnabled ? 'translate-x-5' : 'translate-x-0'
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
                  className={`w-11 h-6 flex items-center rounded-full p-1 transition-colors ${alwaysOnTop ? 'bg-cyan-600' : 'bg-slate-800'
                    }`}
                >
                  <div
                    className={`bg-white w-4 h-4 rounded-full shadow-md transform transition-transform ${alwaysOnTop ? 'translate-x-5' : 'translate-x-0'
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

              {/* Single Instance & Tray Policy */}
              <div className="grid grid-cols-2 gap-3 pt-1">
                <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800">
                  <p className="text-slate-400 text-[11px]">Instance Policy</p>
                  <p className="text-white font-medium text-xs mt-0.5">Single-Instance Guard Active</p>
                </div>
                <div className="p-3 rounded-xl bg-slate-900/40 border border-slate-800">
                  <p className="text-slate-400 text-[11px]">System Tray Integration</p>
                  <p className="text-white font-medium text-xs mt-0.5">Native Windows Notification Area</p>
                </div>
              </div>
            </div>
          </div>

          {/* 2. LOCAL ENGINE & DATA STORAGE PARAMETERS */}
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
            <h4 className="text-sm font-semibold text-white flex items-center gap-2">
              <Layers className="w-4 h-4 text-cyan-400" />
              <span>Desktop Shell Features</span>
            </h4>

            <ul className="space-y-2.5 text-xs text-slate-300 font-sans">
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>Independent Windows:</strong> Floating assistant and management dashboard operate as distinct native windows.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>Frameless & Draggable:</strong> Modern translucent acrylic styling with custom titlebar drag regions.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>Zero Browser Dependency:</strong> HEVIKA launches as an autonomous native Windows executable.</span>
              </li>
              <li className="flex items-start gap-2">
                <CheckCircle className="w-4 h-4 text-cyan-400 flex-shrink-0 mt-0.5" />
                <span><strong>No Orphaned Processes:</strong> Child process tracking terminates the Python backend cleanly upon app exit.</span>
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
