import React from 'react';
import { Minus, Square, X, Move } from 'lucide-react';
import { HPLogo } from './HPLogo';
import { tauriService } from '../services/tauri';

interface DesktopTitleBarProps {
  title?: string;
  isFloatingAssistant?: boolean;
}

export const DesktopTitleBar: React.FC<DesktopTitleBarProps> = ({
  title = 'HEVIKA AI',
  isFloatingAssistant = false,
}) => {
  const isTauri = tauriService.isTauri();

  return (
    <div
      data-tauri-drag-region
      className={`relative z-40 select-none flex items-center justify-between px-3 py-1.5 bg-slate-950/80 border-b border-slate-800/60 backdrop-blur-md ${
        isFloatingAssistant ? 'cursor-move' : ''
      }`}
    >
      {/* Left: Monogram and Title with drag region */}
      <div data-tauri-drag-region className="flex items-center gap-2 pointer-events-none">
        <HPLogo size="sm" className="w-5 h-5 text-[10px]" />
        <span className="text-[11px] font-mono font-bold tracking-tight text-slate-300">
          {title}
        </span>
        {isFloatingAssistant && (
          <span className="text-[9px] font-mono px-1.5 py-0.2 rounded bg-cyan-950/80 text-cyan-400 border border-cyan-700/50 flex items-center gap-1">
            <Move className="w-2.5 h-2.5" />
            <span>Draggable Overlay</span>
          </span>
        )}
      </div>

      {/* Right: Window Controls */}
      <div className="flex items-center gap-1">
        <button
          type="button"
          onClick={() => tauriService.minimizeCurrent()}
          className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white transition-colors"
          title="Minimize Window"
        >
          <Minus className="w-3.5 h-3.5" />
        </button>

        {!isFloatingAssistant && (
          <button
            type="button"
            onClick={() => tauriService.toggleMaximizeCurrent()}
            className="p-1.5 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white transition-colors"
            title="Maximize / Restore Window"
          >
            <Square className="w-3 h-3" />
          </button>
        )}

        <button
          type="button"
          onClick={() => (isFloatingAssistant ? tauriService.hideCurrent() : tauriService.closeCurrent())}
          className="p-1.5 rounded-lg hover:bg-rose-900/80 text-slate-400 hover:text-rose-200 transition-colors"
          title={isFloatingAssistant ? 'Hide Assistant to Tray' : 'Close Dashboard'}
        >
          <X className="w-3.5 h-3.5" />
        </button>
      </div>
    </div>
  );
};

