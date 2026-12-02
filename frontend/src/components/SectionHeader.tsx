import React from 'react';
import { LucideIcon, Sparkles } from 'lucide-react';

interface SectionHeaderProps {
  icon: LucideIcon;
  title: string;
  subtitle: string;
  badge?: string;
  phase?: string;
}

export const SectionHeader: React.FC<SectionHeaderProps> = ({
  icon: Icon,
  title,
  subtitle,
  badge = 'Live Module',
  phase = 'Production Runtime',
}) => {
  const isIncomplete =
    badge.toLowerCase().includes('incomplete') ||
    badge.toLowerCase().includes('placeholder') ||
    badge.toLowerCase().includes('preview');

  return (
    <div className="mb-6 flex flex-col md:flex-row md:items-center md:justify-between gap-4 pb-5 border-b border-slate-800/80">
      <div className="flex items-center gap-3.5">
        <div className="p-2.5 rounded-xl bg-slate-900/90 border border-cyan-500/20 text-cyan-400 shadow-glow-subtle">
          <Icon className="w-6 h-6" />
        </div>
        <div>
          <div className="flex items-center gap-2.5">
            <h1 className="text-xl md:text-2xl font-bold tracking-tight text-white">{title}</h1>
            {badge && (
              <span
                className={`px-2 py-0.5 text-xs font-mono font-medium rounded-full border ${
                  isIncomplete
                    ? 'bg-amber-950/60 text-amber-300 border-amber-700/50'
                    : 'bg-cyan-950/60 text-cyan-300 border-cyan-700/50'
                }`}
              >
                {badge}
              </span>
            )}
          </div>
          <p className="text-sm text-slate-400 mt-0.5">{subtitle}</p>
        </div>
      </div>

      <div className="flex items-center gap-2 text-xs font-mono text-slate-400 bg-slate-900/80 px-3 py-1.5 rounded-lg border border-slate-800 self-start md:self-auto">
        <Sparkles className="w-3.5 h-3.5 text-cyan-400 animate-pulse" />
        <span>{phase}</span>
      </div>
    </div>
  );
};
