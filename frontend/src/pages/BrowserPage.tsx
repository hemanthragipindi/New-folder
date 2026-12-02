import React from 'react';
import { Globe, Lock } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const BrowserPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Globe}
        title="Browser Automation"
        subtitle="Web research agents, form autofill, and headless session orchestration"
        badge="Incomplete • Planned"
        phase="Roadmap Preview"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4">Browser Session Sandbox (Mock)</h4>
            <div className="p-8 text-center border border-dashed border-slate-800 rounded-xl space-y-2">
              <Lock className="w-8 h-8 text-cyan-500/60 mx-auto" />
              <p className="text-sm font-semibold text-slate-300">Automated Browsing Disabled in Phase 1</p>
              <p className="text-xs text-slate-500 max-w-md mx-auto">
                No web scraping, browser controllers, or headless browser instances are active.
                Playwright/CDP automation is scheduled for Phase 6.
              </p>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Browser Automation Agent"
            plannedPhase="Phase 6"
            description="Autonomous web research, automated ticket filing, price monitoring, and form entry within an isolated browser context."
            capabilities={[
              'Dedicated Chromium profile with cookie partitioning',
              'Domain whitelist and content security boundaries',
              'Visual snapshot and selector fallback algorithms',
              'Zero automated financial transactions without 2FA confirmation',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
