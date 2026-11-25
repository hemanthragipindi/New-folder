import React from 'react';
import { Workflow, Plus } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const AutomationPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Workflow}
        title="Automation"
        subtitle="Multi-step declarative workflows, trigger pipelines, and desktop scripting"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          {/* Workflows List Mock */}
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <div className="flex items-center justify-between mb-4">
              <h4 className="text-sm font-semibold text-white">Configured Pipelines (Mock)</h4>
              <button
                disabled
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-800 text-slate-500 text-xs font-mono cursor-not-allowed"
              >
                <Plus className="w-3.5 h-3.5" />
                <span>New Workflow</span>
              </button>
            </div>

            <div className="space-y-3">
              {[
                {
                  title: 'Morning Briefing & Workspace Preparation',
                  trigger: 'Scheduled 08:30 AM Weekdays',
                  steps: 'Fetch weather -> Check calendar -> Launch IDE -> Open Slack',
                  status: 'Inactive (Phase 4)',
                },
                {
                  title: 'Nightly Repository & Memory Synchronization',
                  trigger: 'System Idle > 30 mins after 11:00 PM',
                  steps: 'Compact vector index -> Back up SQLite -> Check updates',
                  status: 'Inactive (Phase 4)',
                },
              ].map((wf, idx) => (
                <div
                  key={idx}
                  className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex flex-col sm:flex-row sm:items-center justify-between gap-3"
                >
                  <div>
                    <h5 className="font-semibold text-sm text-slate-200">{wf.title}</h5>
                    <p className="text-xs text-cyan-400 font-mono mt-0.5">{wf.trigger}</p>
                    <p className="text-[11px] text-slate-400 mt-1">{wf.steps}</p>
                  </div>
                  <span className="self-start sm:self-center px-2.5 py-1 text-[11px] font-mono rounded bg-slate-800 text-slate-400">
                    {wf.status}
                  </span>
                </div>
              ))}
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Multi-Step Task Execution"
            plannedPhase="Phase 4"
            description="Autonomous multi-step task execution engine capable of evaluating branching logic, handling failures gracefully, and asking for user authorization before sensitive steps."
            capabilities={[
              'Deterministic YAML/JSON workflow schemas',
              'Event triggers: cron, window focus, hotkeys, webhooks',
              'Human-in-the-loop authorization gates',
              'Rollback and retry state machines',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
