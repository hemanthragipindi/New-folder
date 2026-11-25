import React from 'react';
import { Settings } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const SettingsPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Settings}
        title="Settings"
        subtitle="Application configuration, theme preferences, and local AI endpoints"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-5">
            <h4 className="text-sm font-semibold text-white">Application Parameters (Mock)</h4>

            <div className="space-y-4 text-xs">
              <div className="space-y-1.5">
                <label className="text-slate-300 font-medium">FastAPI Backend URL</label>
                <input
                  type="text"
                  disabled
                  value="http://127.0.0.1:8000"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-800 font-mono text-cyan-400 cursor-not-allowed"
                />
              </div>

              <div className="space-y-1.5">
                <label className="text-slate-300 font-medium">Ollama Endpoint (Planned Phase 2)</label>
                <input
                  type="text"
                  disabled
                  value="http://127.0.0.1:11434"
                  className="w-full px-3.5 py-2.5 rounded-xl bg-slate-900 border border-slate-800 font-mono text-slate-500 cursor-not-allowed"
                />
              </div>

              <div className="pt-2 flex items-center justify-between border-t border-slate-800">
                <div>
                  <p className="font-semibold text-slate-200">Start with Windows</p>
                  <p className="text-[11px] text-slate-400">Launch HEVIKA silently in system tray</p>
                </div>
                <div className="w-10 h-5 bg-slate-800 rounded-full flex items-center p-0.5 cursor-not-allowed">
                  <div className="w-4 h-4 bg-slate-600 rounded-full" />
                </div>
              </div>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Desktop Settings & Profiles"
            plannedPhase="Phase 8"
            description="User preferences, hotkey shortcuts, theme personalization, and background startup behavior saved to local SQLite configuration."
            capabilities={[
              'Windows Registry run-key integration for auto-start',
              'System tray minimize and notification badge',
              'Ollama and external API key vault',
              'Custom hotkeys for instant assistant summoning',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
