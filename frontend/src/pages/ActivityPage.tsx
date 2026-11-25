import React from 'react';
import { History, CheckCircle2 } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const ActivityPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={History}
        title="Activity Log"
        subtitle="Immutable audit trail of system events, API requests, and automated tasks"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4">Audit Trail</h4>
            <div className="space-y-3 text-xs font-mono">
              {[
                { time: 'System Start', event: 'FastAPI Backend Lifespan Initialized', status: 'SUCCESS' },
                { time: 'CORS Check', event: 'Allowed Origin Verified (localhost:5173)', status: 'PASSED' },
                { time: 'Security Scan', event: 'Non-Admin Privilege Verification', status: 'COMPLIANT' },
                { time: 'Health Probe', event: 'GET /health responded status healthy', status: 'OK' },
              ].map((log, i) => (
                <div key={i} className="p-3 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                  <div className="flex items-center gap-3">
                    <CheckCircle2 className="w-3.5 h-3.5 text-cyan-400" />
                    <div>
                      <span className="text-slate-300 font-semibold">{log.event}</span>
                      <p className="text-[10px] text-slate-500">{log.time}</p>
                    </div>
                  </div>
                  <span className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-cyan-300">
                    {log.status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Security & Activity Audit"
            plannedPhase="Phase 8"
            description="Tamper-evident local event ledger recording every action HEVIKA performs, allowing users to inspect what happened, when, and by what trigger."
            capabilities={[
              'Structured JSON logging with cryptographic integrity',
              'Exportable compliance audit reports',
              'Instant kill-switch and rollback commands',
              'Configurable retention policies',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
