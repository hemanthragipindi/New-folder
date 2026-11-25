import React from 'react';
import { Cpu } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const SystemPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Cpu}
        title="System Monitor"
        subtitle="Real-time Windows performance metrics, processes, and thermal telemetry"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* Mock Metrics Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
            <div className="hevika-glass rounded-2xl p-5 border-slate-800">
              <span className="text-xs font-mono text-slate-400 uppercase">CPU Usage</span>
              <div className="text-2xl font-bold text-cyan-400 font-mono mt-1">12%</div>
              <div className="w-full bg-slate-800 h-1.5 rounded-full mt-3 overflow-hidden">
                <div className="bg-cyan-400 h-full w-[12%]" />
              </div>
            </div>

            <div className="hevika-glass rounded-2xl p-5 border-slate-800">
              <span className="text-xs font-mono text-slate-400 uppercase">RAM Usage</span>
              <div className="text-2xl font-bold text-sky-400 font-mono mt-1">4.2 / 16 GB</div>
              <div className="w-full bg-slate-800 h-1.5 rounded-full mt-3 overflow-hidden">
                <div className="bg-sky-400 h-full w-[26%]" />
              </div>
            </div>

            <div className="hevika-glass rounded-2xl p-5 border-slate-800">
              <span className="text-xs font-mono text-slate-400 uppercase">Disk I/O</span>
              <div className="text-2xl font-bold text-blue-400 font-mono mt-1">0.8 MB/s</div>
              <div className="w-full bg-slate-800 h-1.5 rounded-full mt-3 overflow-hidden">
                <div className="bg-blue-400 h-full w-[8%]" />
              </div>
            </div>
          </div>

          {/* Windows Process Telemetry Placeholder */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4 flex items-center justify-between">
              <span>Windows Process Watchdog</span>
              <span className="text-xs font-mono text-slate-400">Mock Data</span>
            </h4>

            <div className="overflow-x-auto">
              <table className="w-full text-left text-xs font-mono">
                <thead>
                  <tr className="border-b border-slate-800 text-slate-500">
                    <th className="pb-2">Process Name</th>
                    <th className="pb-2">PID</th>
                    <th className="pb-2">CPU</th>
                    <th className="pb-2">Memory</th>
                    <th className="pb-2">Status</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-900 text-slate-300">
                  <tr>
                    <td className="py-2.5 font-semibold text-white">hevika-backend.exe</td>
                    <td className="py-2.5 text-slate-400">4192</td>
                    <td className="py-2.5 text-cyan-400">0.4%</td>
                    <td className="py-2.5">42 MB</td>
                    <td className="py-2.5 text-emerald-400">Running</td>
                  </tr>
                  <tr>
                    <td className="py-2.5 font-semibold text-white">ollama-runner.exe</td>
                    <td className="py-2.5 text-slate-400">--</td>
                    <td className="py-2.5 text-slate-500">--</td>
                    <td className="py-2.5 text-slate-500">--</td>
                    <td className="py-2.5 text-slate-500">Phase 2 Target</td>
                  </tr>
                </tbody>
              </table>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="System Performance & Automation"
            plannedPhase="Phase 4"
            description="Continuous low-overhead Windows performance monitoring, thermal throttling safeguards, battery-aware execution modes, and automatic startup lifecycle control."
            capabilities={[
              'Windows Management Instrumentation (WMI) integration',
              'Non-blocking background thread polling',
              'Configurable hardware alert thresholds',
              'Energy-efficient sleep and idle detection',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
