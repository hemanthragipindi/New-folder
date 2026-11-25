import React from 'react';
import { Brain } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const MemoryPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Brain}
        title="Long-Term Memory"
        subtitle="Vectorized episodic recall, user preference graph, and local knowledge base"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4">Memory Store Status (Mock)</h4>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs font-mono">
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500">Vector Embeddings</span>
                <p className="text-lg font-bold text-cyan-400 mt-1">0 vectors</p>
                <p className="text-[10px] text-slate-500 mt-0.5">SQLite / sqlite-vss prepared</p>
              </div>
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800">
                <span className="text-slate-500">Episodic Entries</span>
                <p className="text-lg font-bold text-sky-400 mt-1">0 records</p>
                <p className="text-[10px] text-slate-500 mt-0.5">Encrypted at rest (Phase 7)</p>
              </div>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="Long-Term Memory Engine"
            plannedPhase="Phase 7"
            description="Persistent personalized intelligence that remembers your working context, preferences, project guidelines, and conversation history across restarts."
            capabilities={[
              'Local SQLite vector store with cosine similarity',
              'User-controlled memory inspection and deletion',
              'Zero telemetry transmission to third parties',
              'Automatic decay of ephemeral or outdated context',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
