import React from 'react';
import { AppWindow, Search } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const ApplicationsPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={AppWindow}
        title="Applications"
        subtitle="Intelligent Windows application detection, automation, and UI interaction"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <div className="flex items-center justify-between mb-4">
              <h4 className="text-sm font-semibold text-white">Registered Windows Applications (Mock)</h4>
              <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-xs text-slate-400">
                <Search className="w-3.5 h-3.5" />
                <span>Filter registered apps...</span>
              </div>
            </div>

            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              {[
                { name: 'Visual Studio Code', path: 'C:\\Program Files\\VSCode', status: 'Detected' },
                { name: 'Google Chrome', path: 'C:\\Program Files\\Google\\Chrome', status: 'Detected' },
                { name: 'Slack', path: 'C:\\Users\\AppData\\Slack', status: 'Detected' },
                { name: 'Terminal / PowerShell', path: 'C:\\Windows\\System32\\powershell.exe', status: 'Detected' },
              ].map((app, i) => (
                <div key={i} className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                  <div>
                    <p className="font-semibold text-slate-200">{app.name}</p>
                    <p className="text-[10px] font-mono text-slate-500 truncate max-w-[180px]">{app.path}</p>
                  </div>
                  <span className="px-2 py-0.5 rounded bg-cyan-950/60 text-cyan-400 border border-cyan-800/40 font-mono text-[10px]">
                    {app.status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Windows Application Automation"
            plannedPhase="Phase 5"
            description="Deep Windows integration via accessibility APIs (UI Automation), window focus control, simulated keystrokes, and application-specific plugins."
            capabilities={[
              'Windows UI Automation tree traversal',
              'Window positioning and multi-monitor management',
              'Safe sandboxed keystroke and click injection',
              'Whitelist-only executable invocation',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
