import React from 'react';
import { Terminal, Shield, Cpu, HardDrive } from 'lucide-react';
import { BackendStatusState } from '../types';

interface StatusBarProps {
  status: BackendStatusState;
}

export const StatusBar: React.FC<StatusBarProps> = ({ status }) => {
  return (
    <footer className="h-8 px-4 bg-[#05070d] border-t border-slate-800/80 text-[11px] font-mono text-slate-400 flex items-center justify-between z-20 select-none">
      <div className="flex items-center gap-4 overflow-hidden">
        <div className="flex items-center gap-1.5 text-cyan-400">
          <Terminal className="w-3 h-3" />
          <span>HEVIKA-DESKTOP</span>
        </div>

        <span className="text-slate-700">|</span>

        <div className="hidden sm:flex items-center gap-1.5">
          <HardDrive className="w-3 h-3 text-slate-500" />
          <span>Platform: {status.info?.platform || 'Windows 10/11'}</span>
        </div>

        <span className="hidden sm:inline text-slate-700">|</span>

        <div className="hidden md:flex items-center gap-1.5">
          <Cpu className="w-3 h-3 text-slate-500" />
          <span>Backend: {status.info?.host || '127.0.0.1'}:{status.info?.port || 8000}</span>
        </div>

        <span className="hidden md:inline text-slate-700">|</span>

        <div className="hidden lg:flex items-center gap-1.5 text-slate-400">
          <span>Env: {status.info?.environment || 'development'}</span>
        </div>
      </div>

      <div className="flex items-center gap-3">
        <div className="flex items-center gap-1.5 text-slate-400">
          <Shield className="w-3 h-3 text-cyan-400" />
          <span>Security: Localhost Only</span>
        </div>

        <span className="text-slate-700">|</span>

        <span className="text-cyan-400 font-semibold">
          v{status.info?.version || '0.1.0'}
        </span>
      </div>
    </footer>
  );
};
