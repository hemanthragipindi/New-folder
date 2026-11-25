import React from 'react';
import { AlertCircle, Clock } from 'lucide-react';

interface PlaceholderCardProps {
  moduleName: string;
  plannedPhase: string;
  description: string;
  capabilities: string[];
}

export const PlaceholderCard: React.FC<PlaceholderCardProps> = ({
  moduleName,
  plannedPhase,
  description,
  capabilities,
}) => {
  return (
    <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 hover:border-cyan-500/30 transition-all duration-300">
      <div className="flex items-start justify-between gap-4 mb-4">
        <div>
          <div className="flex items-center gap-2 mb-1.5">
            <Clock className="w-4 h-4 text-cyan-400" />
            <span className="text-xs font-mono uppercase tracking-wider text-cyan-400 font-semibold">
              Planned Capability Roadmap
            </span>
          </div>
          <h3 className="text-lg font-semibold text-white">{moduleName} Architecture Ready</h3>
        </div>
        <span className="px-2.5 py-1 text-xs font-mono rounded-md bg-slate-800/80 text-slate-300 border border-slate-700/80">
          Target: {plannedPhase}
        </span>
      </div>

      <p className="text-sm text-slate-300 mb-5 leading-relaxed">{description}</p>

      <div className="space-y-2 mb-6">
        <h4 className="text-xs font-mono uppercase tracking-wider text-slate-400">
          Planned Feature Specifications:
        </h4>
        <ul className="grid grid-cols-1 md:grid-cols-2 gap-2 text-xs">
          {capabilities.map((cap, idx) => (
            <li
              key={idx}
              className="flex items-center gap-2 px-3 py-2 rounded-lg bg-slate-900/60 border border-slate-800/60 text-slate-300"
            >
              <span className="w-1.5 h-1.5 rounded-full bg-cyan-400" />
              <span>{cap}</span>
            </li>
          ))}
        </ul>
      </div>

      <div className="flex items-center gap-2.5 p-3 rounded-xl bg-slate-950/60 border border-slate-800 text-xs text-slate-400">
        <AlertCircle className="w-4 h-4 text-cyan-400 flex-shrink-0" />
        <span>
          <strong>Phase 1 Notice:</strong> This section is a non-functional UI representation
          designed to outline the module structure. No hardware or automated actions will trigger.
        </span>
      </div>
    </div>
  );
};
