import React, { useState } from 'react';
import {
  LayoutDashboard,
  Mic,
  Pause,
  Play,
  Settings,
  X,
  Volume2,
  Wifi,
  ChevronUp,
} from 'lucide-react';
import { HPLogo } from './HPLogo';

interface SystemTrayWidgetProps {
  onOpenDashboard: () => void;
  onSummonOrb: () => void;
  isPaused: boolean;
  onTogglePause: () => void;
}

export const SystemTrayWidget: React.FC<SystemTrayWidgetProps> = ({
  onOpenDashboard,
  onSummonOrb,
  isPaused,
  onTogglePause,
}) => {
  const [isOpen, setIsOpen] = useState(false);
  const currentTime = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

  return (
    <div className="fixed bottom-0 right-0 z-50 select-none">
      {/* Context Menu Popup */}
      {isOpen && (
        <div className="absolute bottom-12 right-3 w-64 rounded-2xl bg-slate-950/95 border border-cyan-500/30 p-2.5 shadow-[0_0_30px_rgba(0,0,0,0.8)] backdrop-blur-2xl text-xs space-y-1 animate-fadeIn">
          <div className="px-3 py-2 border-b border-slate-800/80 flex items-center justify-between">
            <div className="flex items-center gap-2">
              <HPLogo size="sm" />
              <div>
                <p className="font-semibold text-white">HEVIKA Desktop</p>
                <p className="text-[10px] text-cyan-400 font-mono">
                  {isPaused ? 'System Paused' : 'Background Engine Active'}
                </p>
              </div>
            </div>
            <button
              onClick={() => setIsOpen(false)}
              className="p-1 rounded text-slate-400 hover:text-white"
            >
              <X className="w-3.5 h-3.5" />
            </button>
          </div>

          <div className="pt-1 space-y-0.5">
            <button
              onClick={() => {
                onSummonOrb();
                setIsOpen(false);
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-slate-200 hover:text-cyan-300 hover:bg-slate-900/80 transition-colors text-left"
            >
              <Mic className="w-3.5 h-3.5 text-cyan-400" />
              <span>Summon Voice Orb (Alt + Space)</span>
            </button>

            <button
              onClick={() => {
                onOpenDashboard();
                setIsOpen(false);
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-slate-200 hover:text-cyan-300 hover:bg-slate-900/80 transition-colors text-left"
            >
              <LayoutDashboard className="w-3.5 h-3.5 text-cyan-400" />
              <span>Open Management Dashboard</span>
            </button>

            <button
              onClick={() => {
                onTogglePause();
                setIsOpen(false);
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-slate-200 hover:text-cyan-300 hover:bg-slate-900/80 transition-colors text-left"
            >
              {isPaused ? (
                <>
                  <Play className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Resume Voice Listening</span>
                </>
              ) : (
                <>
                  <Pause className="w-3.5 h-3.5 text-amber-400" />
                  <span>Pause Wake-Word Engine</span>
                </>
              )}
            </button>

            <button
              onClick={() => {
                onOpenDashboard();
                setIsOpen(false);
              }}
              className="w-full flex items-center gap-2.5 px-3 py-2 rounded-lg text-slate-400 hover:text-slate-200 hover:bg-slate-900/60 transition-colors text-left"
            >
              <Settings className="w-3.5 h-3.5" />
              <span>Assistant Settings</span>
            </button>
          </div>

          <div className="pt-1.5 border-t border-slate-800/80 px-3 py-1 text-[10px] text-slate-500 font-mono text-center">
            Windows Background Service
          </div>
        </div>
      )}

      {/* Simulated Windows Taskbar Tray Bar */}
      <div className="h-10 px-4 bg-[#05070d]/90 backdrop-blur-xl border-t border-l border-slate-800/90 rounded-tl-xl flex items-center gap-3 text-slate-400 text-xs shadow-lg">
        <ChevronUp className="w-3.5 h-3.5 text-slate-500 hover:text-slate-300 cursor-pointer" />

        {/* HEVIKA Tray Icon */}
        <button
          onClick={() => setIsOpen(!isOpen)}
          className={`relative p-1 rounded-lg transition-all ${
            isOpen
              ? 'bg-cyan-950 border border-cyan-500/50 shadow-glow-subtle'
              : 'hover:bg-slate-900 hover:border-slate-800 border border-transparent'
          }`}
          title="HEVIKA AI Desktop Assistant (Click for Tray Menu)"
        >
          <HPLogo size="sm" />
          <span
            className={`absolute -top-0.5 -right-0.5 w-2 h-2 rounded-full ${
              isPaused ? 'bg-amber-400' : 'bg-cyan-400 animate-pulse'
            }`}
          />
        </button>

        <span className="text-slate-700">|</span>

        {/* System icons */}
        <Wifi className="w-3.5 h-3.5 text-slate-400" />
        <Volume2 className="w-3.5 h-3.5 text-slate-400" />

        <span className="font-mono text-[11px] text-slate-300 pl-1">{currentTime}</span>
      </div>
    </div>
  );
};
