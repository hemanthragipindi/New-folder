import React from 'react';
import { Mic, Sparkles, Volume2 } from 'lucide-react';
import { AssistantState } from '../types';

interface VoiceOrbProps {
  state: AssistantState;
  onClick?: () => void;
  className?: string;
  compact?: boolean;
  labelOverride?: string;
}

export const VoiceOrb: React.FC<VoiceOrbProps> = ({
  state,
  onClick,
  className = '',
  compact = false,
  labelOverride,
}) => {
  const outerSize = compact ? 'w-32 h-32' : 'w-44 h-44 md:w-52 md:h-52';
  const coreSize = compact ? 'w-24 h-24' : 'w-32 h-32 md:w-36 md:h-36';

  return (
    <div
      onClick={onClick}
      role="button"
      tabIndex={0}
      title="Click to speak or interrupt HEVIKA"
      className={`relative ${outerSize} flex items-center justify-center cursor-pointer group select-none transition-transform duration-500 hover:scale-105 ${className}`}
    >
      {/* 1. Deep Atmospheric Outer Aura (Cyan, Blue, Violet) */}
      <div
        className={`absolute inset-0 rounded-full blur-2xl transition-all duration-700 pointer-events-none ${
          state === 'listening'
            ? 'bg-gradient-to-tr from-cyan-500/45 via-blue-500/35 to-violet-500/35 scale-125'
            : state === 'thinking'
            ? 'bg-gradient-to-tr from-violet-600/45 via-blue-600/40 to-cyan-400/30 scale-115 animate-pulse'
            : state === 'speaking'
            ? 'bg-gradient-to-tr from-cyan-400/45 via-blue-500/40 to-violet-500/40 scale-125'
            : 'bg-gradient-to-tr from-cyan-500/20 via-blue-700/20 to-violet-600/20 scale-95 group-hover:opacity-90'
        }`}
      />

      {/* 2. Outer Rotating Orbital Ring */}
      <div
        className={`absolute inset-1.5 rounded-full border border-dashed transition-all duration-700 pointer-events-none ${
          state === 'listening'
            ? 'border-cyan-400/70 animate-[spin_5s_linear_infinite] scale-105'
            : state === 'thinking'
            ? 'border-violet-400/85 animate-[spin_2.5s_linear_infinite]'
            : state === 'speaking'
            ? 'border-blue-400/75 animate-[spin_6s_linear_infinite] scale-110'
            : 'border-cyan-500/30 animate-[spin_18s_linear_infinite] group-hover:border-cyan-400/50'
        }`}
      />

      {/* 3. Counter-Rotating Violet/Blue Ring */}
      <div
        className={`absolute inset-3.5 rounded-full border transition-all duration-700 pointer-events-none ${
          state === 'listening'
            ? 'border-blue-400/50 animate-[spin_7s_linear_infinite_reverse]'
            : state === 'thinking'
            ? 'border-cyan-400/60 animate-[spin_3.5s_linear_infinite_reverse]'
            : state === 'speaking'
            ? 'border-violet-400/60 animate-[spin_5s_linear_infinite_reverse]'
            : 'border-violet-500/25 animate-[spin_24s_linear_infinite_reverse]'
        }`}
      />

      {/* 4. Acoustic Expansion Ripple Rings */}
      {(state === 'listening' || state === 'speaking') && (
        <>
          <div className="absolute inset-0 rounded-full border-2 border-cyan-400/35 animate-ping pointer-events-none" />
          <div className="absolute inset-2 rounded-full border border-violet-400/40 animate-[ping_1.5s_cubic-bezier(0,0,0.2,1)_infinite] pointer-events-none" />
        </>
      )}

      {/* 5. Dark Navy Fluid Sphere Core */}
      <div
        className={`relative ${coreSize} rounded-full flex items-center justify-center shadow-2xl transition-all duration-500 overflow-hidden ${
          state === 'listening'
            ? 'bg-gradient-to-tr from-[#060b1f] via-[#0c234d] to-cyan-500 shadow-[0_0_40px_rgba(6,182,212,0.65)] border border-cyan-300/60'
            : state === 'thinking'
            ? 'bg-gradient-to-tr from-[#07081c] via-[#1b1452] to-violet-500 shadow-[0_0_40px_rgba(139,92,246,0.6)] border border-violet-400/60'
            : state === 'speaking'
            ? 'bg-gradient-to-tr from-[#050d24] via-blue-900 to-cyan-400 shadow-[0_0_45px_rgba(59,130,246,0.65)] border border-cyan-300/60'
            : 'bg-gradient-to-tr from-[#050816] via-[#0b1332] to-violet-950/90 border border-cyan-400/40 shadow-[0_0_28px_rgba(14,165,233,0.3)]'
        }`}
      >
        {/* Internal Chromatic Energy Swirl */}
        <div
          className={`absolute -inset-4 opacity-80 blur-md mix-blend-screen transition-opacity duration-500 pointer-events-none ${
            state === 'thinking'
              ? 'bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-violet-400 via-blue-500 to-transparent animate-spin'
              : state === 'speaking'
              ? 'bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-cyan-300 via-violet-500 to-transparent animate-pulse'
              : 'bg-[radial-gradient(ellipse_at_center,_var(--tw-gradient-stops))] from-cyan-400/55 via-blue-600/40 to-transparent'
          }`}
        />

        {/* Center State Indicator */}
        <div className="relative z-10 flex flex-col items-center justify-center text-white">
          {state === 'idle' && (
            <div className="flex flex-col items-center gap-0.5">
              <span className="font-mono font-bold text-base tracking-wider text-cyan-300 drop-shadow-[0_0_10px_rgba(34,211,238,0.8)]">
                HEVIKA
              </span>
              <span className="text-[9px] font-mono tracking-widest text-violet-300/90 uppercase">
                {labelOverride || 'Standby'}
              </span>
            </div>
          )}

          {state === 'listening' && (
            <div className="flex flex-col items-center gap-0.5 animate-pulse">
              <Mic className="w-6 h-6 text-cyan-200 drop-shadow-[0_0_12px_#22d3ee]" />
              <span className="text-[9px] font-mono tracking-widest text-cyan-100 uppercase font-semibold">
                {labelOverride || 'Listening'}
              </span>
            </div>
          )}

          {state === 'thinking' && (
            <div className="flex flex-col items-center gap-0.5">
              <Sparkles className="w-6 h-6 text-violet-200 animate-spin drop-shadow-[0_0_12px_#a78bfa]" />
              <span className="text-[9px] font-mono tracking-widest text-violet-100 uppercase font-semibold">
                {labelOverride || 'Thinking'}
              </span>
            </div>
          )}

          {state === 'speaking' && (
            <div className="flex flex-col items-center gap-0.5 animate-pulse">
              <Volume2 className="w-6 h-6 text-cyan-100 drop-shadow-[0_0_12px_#38bdf8]" />
              <span className="text-[9px] font-mono tracking-widest text-cyan-100 uppercase font-semibold">
                {labelOverride || 'Speaking'}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
