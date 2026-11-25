import React from 'react';
import { AssistantState } from '../types';

interface AudioWaveVisualizerProps {
  state: AssistantState;
  barCount?: number;
  className?: string;
  liveBars?: number[];
}

export const AudioWaveVisualizer: React.FC<AudioWaveVisualizerProps> = ({
  state,
  barCount = 20,
  className = '',
  liveBars,
}) => {
  const bars = Array.from({ length: barCount }, (_, i) => i);

  const getBarHeight = (i: number) => {
    if (liveBars && liveBars.length > 0 && (state === 'listening' || state === 'speaking')) {
      const idx = Math.floor((i / barCount) * liveBars.length);
      return Math.max(12, Math.min(100, liveBars[idx] || 15));
    }
    if (state === 'idle') return 15;
    if (state === 'thinking') {
      // Gentle rhythmic ripple
      return 25 + Math.sin(i * 0.8) * 15;
    }
    if (state === 'listening') {
      // Dynamic simulated mic reactivity
      const base = 30 + Math.sin((i + 1) * 1.2) * 25;
      return Math.max(15, Math.min(85, base + (i % 3) * 15));
    }
    if (state === 'speaking') {
      // Speech frequency profile
      const middle = barCount / 2;
      const distFromCenter = Math.abs(i - middle) / middle;
      const envelope = 1 - distFromCenter * 0.7;
      const variation = Math.sin(i * 1.5) * 35;
      return Math.max(18, Math.min(95, (50 + variation) * envelope));
    }
    return 20;
  };

  const getBarColor = () => {
    switch (state) {
      case 'listening':
        return 'bg-gradient-to-t from-cyan-600 via-cyan-400 to-sky-200 shadow-[0_0_8px_#00f0ff]';
      case 'thinking':
        return 'bg-gradient-to-t from-indigo-600 via-blue-400 to-cyan-300 shadow-[0_0_8px_#38bdf8]';
      case 'speaking':
        return 'bg-gradient-to-t from-cyan-500 via-sky-300 to-emerald-200 shadow-[0_0_10px_#00f0ff]';
      default:
        return 'bg-slate-700/80';
    }
  };

  return (
    <div className={`flex items-center justify-center gap-1.5 h-14 px-4 ${className}`}>
      {bars.map((bar) => {
        const height = getBarHeight(bar);
        const delay = (bar * 0.06).toFixed(2);
        return (
          <div
            key={bar}
            className={`w-1 rounded-full transition-all duration-300 ${getBarColor()}`}
            style={{
              height: `${height}%`,
              transitionDelay: `${delay}s`,
              animationDuration: state === 'idle' ? '2s' : state === 'speaking' ? '0.6s' : '1s',
            }}
          />
        );
      })}
    </div>
  );
};
