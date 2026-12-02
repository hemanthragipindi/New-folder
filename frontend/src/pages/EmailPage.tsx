import React from 'react';
import { Mail, Lock } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const EmailPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Mail}
        title="Email & Calendar"
        subtitle="Secure local mail triage, draft assistance, and schedule coordination"
        badge="Incomplete • Planned"
        phase="Roadmap Preview"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4">Connected Mail & Calendar Accounts</h4>
            <div className="p-8 text-center border border-dashed border-slate-800 rounded-xl">
              <Lock className="w-8 h-8 text-slate-600 mx-auto mb-2" />
              <p className="text-sm font-semibold text-slate-300">No External Accounts Linked</p>
              <p className="text-xs text-slate-500 max-w-md mx-auto mt-1">
                Zero credentials or mail tokens are configured in Phase 1. All email and calendar APIs
                require explicit per-account OAuth approval in Phase 6.
              </p>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Email & Calendar Integration"
            plannedPhase="Phase 6"
            description="Local email summarization, draft generation with custom tone matching, and clash-free meeting scheduling across Outlook and Google Calendar."
            capabilities={[
              'On-device credential vault using Windows DPAPI',
              'Read-only default permissions with write confirmation',
              'Daily morning briefing with agenda highlights',
              'Spam and phishing heuristic analysis',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
