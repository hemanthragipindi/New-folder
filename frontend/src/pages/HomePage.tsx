import React from 'react';
import {
  Activity,
  Cpu,
  Shield,
  ArrowRight,
  Server,
  Zap,
  Clock,
  Sparkles,
} from 'lucide-react';
import { BackendStatusState, NavSectionId, UnifiedRuntimeStatus } from '../types';
import { HPLogo } from '../components/HPLogo';

interface HomePageProps {
  status: BackendStatusState;
  runtimeStatus?: UnifiedRuntimeStatus;
  onNavigate: (section: NavSectionId) => void;
  onOpenRuntimeModal?: () => void;
}

export const HomePage: React.FC<HomePageProps> = ({
  status,
  runtimeStatus,
  onNavigate,
  onOpenRuntimeModal,
}) => {
  return (
    <div className="space-y-8 animate-fadeIn">
      {/* Hero Welcome Card */}
      <div className="relative overflow-hidden rounded-3xl bg-gradient-to-br from-slate-900/90 via-[#0a0f1d] to-[#07090e] border border-cyan-500/20 p-8 md:p-10 shadow-glow-subtle">
        <div className="absolute top-0 right-0 w-96 h-96 bg-cyan-500/5 rounded-full blur-3xl pointer-events-none" />

        <div className="relative z-10 flex flex-col md:flex-row md:items-center justify-between gap-6">
          <div className="space-y-3 max-w-2xl">
            <div className="flex items-center gap-3">
              <HPLogo size="lg" />
              <div>
                <h1 className="text-3xl md:text-4xl font-extrabold tracking-tight text-white flex items-center gap-2">
                  HEVIKA AI
                  <span className="text-xs font-mono font-medium px-2 py-0.5 rounded-full bg-cyan-950 text-cyan-300 border border-cyan-700/60">
                    Phase 1 Active
                  </span>
                </h1>
                <p className="text-sm font-medium text-cyan-400 font-mono">
                  Your Intelligence. Your Control.
                </p>
              </div>
            </div>

            <p className="text-slate-300 text-sm md:text-base leading-relaxed pt-2">
              Welcome to the foundation of your personal AI desktop assistant for Windows 10/11.
              Modular, secure, local-first, and engineered for uncompromising privacy and system control.
            </p>
          </div>

          <div className="flex flex-col gap-2.5 sm:min-w-[200px]">
            <button
              onClick={() => onNavigate('chat')}
              className="px-5 py-3 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-semibold text-sm flex items-center justify-center gap-2 transition-all shadow-[0_0_20px_rgba(0,240,255,0.25)]"
            >
              <span>Explore AI Chat UI</span>
              <ArrowRight className="w-4 h-4" />
            </button>
            <button
              onClick={() => onNavigate('permissions')}
              className="px-5 py-2.5 rounded-xl bg-slate-900/80 hover:bg-slate-800 text-slate-300 text-xs font-mono border border-slate-700 flex items-center justify-center gap-2 transition-colors"
            >
              <Shield className="w-3.5 h-3.5 text-cyan-400" />
              <span>Review Security Matrix</span>
            </button>
            {onOpenRuntimeModal && (
              <button
                onClick={onOpenRuntimeModal}
                className="px-5 py-2 rounded-xl bg-cyan-950/60 hover:bg-cyan-900/60 text-cyan-300 text-xs font-mono border border-cyan-800 flex items-center justify-center gap-2 transition-colors"
              >
                <Cpu className="w-3.5 h-3.5 text-cyan-400" />
                <span>Runtime Manager {runtimeStatus ? `(${runtimeStatus.ai_ready ? 'Ready' : 'Init'})` : ''}</span>
              </button>
            )}
          </div>
        </div>
      </div>

      {/* Live Backend Telemetry Cards */}
      <div>
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-base font-semibold text-white flex items-center gap-2">
            <Activity className="w-4 h-4 text-cyan-400" />
            <span>HEVIKA Cloud &amp; Local Agent Telemetry</span>
          </h2>
          <span className="text-xs font-mono text-slate-400">
            Cloud: https://hevika-ai.onrender.com • Agent: 127.0.0.1:8000
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
          <div className="hevika-glass rounded-2xl p-5 border-slate-800/80">
            <div className="flex items-center justify-between text-slate-400 mb-3">
              <span className="text-xs font-mono uppercase tracking-wider">Server Status</span>
              <Server className="w-4 h-4 text-cyan-400" />
            </div>
            <div className="flex items-baseline gap-2">
              <span className="text-xl font-bold text-white capitalize">
                {status.health?.status || (status.isConnected ? 'Healthy' : 'Disconnected')}
              </span>
              <span className="w-2 h-2 rounded-full bg-emerald-400 animate-ping" />
            </div>
            <p className="text-xs text-slate-400 mt-2 font-mono">
              Latency: {status.latencyMs ?? '--'}ms
            </p>
          </div>

          <div className="hevika-glass rounded-2xl p-5 border-slate-800/80">
            <div className="flex items-center justify-between text-slate-400 mb-3">
              <span className="text-xs font-mono uppercase tracking-wider">Uptime</span>
              <Clock className="w-4 h-4 text-cyan-400" />
            </div>
            <div className="text-xl font-bold text-white font-mono">
              {status.health?.uptime_seconds ? `${status.health.uptime_seconds}s` : '--'}
            </div>
            <p className="text-xs text-slate-400 mt-2 font-mono">
              Service: FastAPI Lifespan
            </p>
          </div>

          <div className="hevika-glass rounded-2xl p-5 border-slate-800/80">
            <div className="flex items-center justify-between text-slate-400 mb-3">
              <span className="text-xs font-mono uppercase tracking-wider">Target OS</span>
              <Cpu className="w-4 h-4 text-cyan-400" />
            </div>
            <div className="text-xl font-bold text-white truncate">
              {status.info?.platform || 'Windows 10/11'}
            </div>
            <p className="text-xs text-slate-400 mt-2 font-mono">
              Arch: Modular / Desktop
            </p>
          </div>

          <div className="hevika-glass rounded-2xl p-5 border-slate-800/80">
            <div className="flex items-center justify-between text-slate-400 mb-3">
              <span className="text-xs font-mono uppercase tracking-wider">Security State</span>
              <Shield className="w-4 h-4 text-emerald-400" />
            </div>
            <div className="text-xl font-bold text-emerald-400">
              Zero Admin / Safe
            </div>
            <p className="text-xs text-slate-400 mt-2 font-mono">
              Localhost CORS Bound
            </p>
          </div>
        </div>
      </div>

      {/* Enabled Phase 1 Modules vs Future Roadmap */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Phase 1 Implemented */}
        <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
          <div className="flex items-center gap-2 mb-4">
            <Zap className="w-5 h-5 text-cyan-400" />
            <h3 className="text-base font-semibold text-white">Active Phase 1 Foundation</h3>
          </div>
          <p className="text-xs text-slate-400 mb-4">
            The following architectural core services are fully implemented and running:
          </p>
          <ul className="space-y-2 text-xs font-mono">
            {[
              'FastAPI Modular Backend (Python 3.12+)',
              'Restricted Localhost CORS & Pydantic Settings',
              'Endpoints: GET /, GET /health, GET /api/v1/info',
              'React + Vite + TypeScript Dashboard with 13 Modules',
              'Deep Navy / Cyan Cybernetic Design Language',
              'Strict Non-Admin & No Arbitrary Execution Boundaries',
            ].map((feat, i) => (
              <li key={i} className="flex items-center gap-2.5 p-2 rounded-lg bg-slate-900/60 text-slate-300">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
                <span>{feat}</span>
              </li>
            ))}
          </ul>
        </div>

        {/* Phase 2+ Long-Term Vision */}
        <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
          <div className="flex items-center gap-2 mb-4">
            <Sparkles className="w-5 h-5 text-blue-400" />
            <h3 className="text-base font-semibold text-white">Future Capability Roadmap</h3>
          </div>
          <p className="text-xs text-slate-400 mb-4">
            Planned for subsequent development phases upon explicit authorization:
          </p>
          <div className="grid grid-cols-2 gap-2 text-xs font-mono text-slate-400">
            {[
              'Ollama Local LLM',
              'Floating Voice UI',
              'Hey HEVIKA Wake Word',
              'Speaker Verification',
              'Windows App Automation',
              'File & Folder Manager',
              'Browser Agent',
              'Email & Calendar Bridge',
              'Vector Long-Term Memory',
              'Tauri Desktop Wrap',
            ].map((cap, i) => (
              <div key={i} className="flex items-center gap-2 p-2 rounded-lg bg-slate-950/60 border border-slate-800/60">
                <span className="w-1.5 h-1.5 rounded-full bg-slate-600" />
                <span className="truncate">{cap}</span>
              </div>
            ))}
          </div>
        </div>
      </div>
    </div>
  );
};
