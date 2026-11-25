import React from 'react';
import { Mic, Sparkles, Volume2 } from 'lucide-react';
import { AssistantState } from '../types';

interface VoiceOrbProps {
  state: AssistantState;
  onClick?: () => void;
  className?: string;
}

export const VoiceOrb: React.FC<VoiceOrbProps> = ({ state, onClick, className = '' }) => {
  return (
    <div
      onClick={onClick}
      role="button"
      tabIndex={0}
      title="Click to interact with HEVIKA"
      className={`relative w-48 h-48 md:w-56 md:h-56 flex items-center justify-center cursor-pointer group select-none transition-transform duration-500 hover:scale-105 ${className}`}
    >
      {/* 1. Deep Atmospheric Outer Aura */}
      <div
        className={`absolute inset-0 rounded-full blur-3xl transition-all duration-700 pointer-events-none ${
          state === 'listening'
            ? 'bg-cyan-500/35 scale-125'
            : state === 'thinking'
            ? 'bg-indigo-500/35 scale-110 animate-pulse'
            : state === 'speaking'
            ? 'bg-sky-400/35 scale-130'
            : 'bg-cyan-500/15 scale-90 group-hover:bg-cyan-500/25'
        }`}
      />

      {/* 2. Outer Rotating Orbital Ring 1 */}
      <div
        className={`absolute inset-2 rounded-full border border-dashed transition-all duration-1000 ${
          state === 'listening'
            ? 'border-cyan-400/60 animate-[spin_6s_linear_infinite] scale-105'
            : state === 'thinking'
            ? 'border-indigo-400/80 animate-[spin_3s_linear_infinite] scale-100'
            : state === 'speaking'
            ? 'border-sky-300/70 animate-[spin_8s_linear_infinite] scale-110'
            : 'border-cyan-500/20 animate-[spin_20s_linear_infinite] group-hover:border-cyan-400/40'
        }`}
      />

      {/* 3. Outer Counter-Rotating Orbital Ring 2 */}
      <div
        className={`absolute inset-6 rounded-full border transition-all duration-700 ${
          state === 'listening'
            ? 'border-cyan-500/40 animate-[spin_8s_linear_infinite_reverse] scale-105'
            : state === 'thinking'
            ? 'border-blue-400/60 animate-[spin_4s_linear_infinite_reverse]'
            : state === 'speaking'
            ? 'border-cyan-300/50 animate-[spin_6s_linear_infinite_reverse]'
            : 'border-slate-700/40 animate-[spin_30s_linear_infinite_reverse]'
        }`}
      />

      {/* 4. Acoustic Expansion Ripple Rings (Visible when Listening / Speaking) */}
      {(state === 'listening' || state === 'speaking') && (
        <>
          <div className="absolute inset-0 rounded-full border-2 border-cyan-400/30 animate-ping pointer-events-none" />
          <div className="absolute inset-4 rounded-full border border-sky-400/40 animate-[ping_1.5s_cubic-bezier(0,0,0.2,1)_infinite] pointer-events-none" />
        </>
      )}

      {/* 5. Fluid Multi-layered Sphere Core */}
      <div
        className={`relative w-32 h-32 md:w-36 md:h-36 rounded-full flex items-center justify-center shadow-2xl transition-all duration-500 overflow-hidden ${
          state === 'listening'
            ? 'bg-gradient-to-tr from-[#021827] via-cyan-900 to-cyan-500 shadow-[0_0_50px_rgba(0,240,255,0.6)]'
            : state === 'thinking'
            ? 'bg-gradient-to-tr from-[#0a0522] via-indigo-950 to-blue-500 shadow-[0_0_50px_rgba(99,102,241,0.5)]'
            : state === 'speaking'
            ? 'bg-gradient-to-tr from-[#031d28] via-sky-950 to-cyan-400 shadow-[0_0_55px_rgba(56,189,248,0.65)]'
            : 'bg-gradient-to-tr from-[#05070e] via-slate-900 to-cyan-950/80 border border-cyan-500/30 shadow-[0_0_30px_rgba(0,240,255,0.2)] group-hover:border-cyan-400/60'
        }`}
      >
        {/* Internal Chromatic Energy Swirl */}
        <div
          className={`absolute -inset-4 opacity-75 blur-md mix-blend-screen transition-opacity duration-500 ${
            state === 'thinking'
              ? 'bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-indigo-400 via-cyan-400 to-transparent animate-spin'
              : state === 'speaking'
              ? 'bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-cyan-300 via-blue-500 to-transparent animate-pulse'
              : 'bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-cyan-400/50 via-sky-600/30 to-transparent'
          }`}
        />

        {/* Center Icon Indicator */}
        <div className="relative z-10 flex flex-col items-center justify-center text-white">
          {state === 'idle' && (
            <div className="flex flex-col items-center gap-1">
              <span className="font-mono font-bold text-lg tracking-wider text-cyan-300 drop-shadow-[0_0_8px_#00f0ff]">
                HP
              </span>
              <span className="text-[9px] font-mono tracking-widest text-cyan-400/80 uppercase">
                Standby
              </span>
            </div>
          )}

          {state === 'listening' && (
            <div className="flex flex-col items-center gap-1 animate-bounce">
              <Mic className="w-8 h-8 text-cyan-200 drop-shadow-[0_0_12px_#00f0ff]" />
              <span className="text-[9px] font-mono tracking-widest text-cyan-200 uppercase font-semibold">
                Listening
              </span>
            </div>
          )}

          {state === 'thinking' && (
            <div className="flex flex-col items-center gap-1">
              <Sparkles className="w-8 h-8 text-indigo-200 animate-spin drop-shadow-[0_0_12px_#818cf8]" />
              <span className="text-[9px] font-mono tracking-widest text-indigo-200 uppercase font-semibold">
                Thinking
              </span>
            </div>
          )}

          {state === 'speaking' && (
            <div className="flex flex-col items-center gap-1 animate-pulse">
              <Volume2 className="w-8 h-8 text-cyan-100 drop-shadow-[0_0_12px_#38bdf8]" />
              <span className="text-[9px] font-mono tracking-widest text-cyan-100 uppercase font-semibold">
                Speaking
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
