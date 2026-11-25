import React from 'react';
import { FolderTree, HardDrive } from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { PlaceholderCard } from '../components/PlaceholderCard';

export const FilesPage: React.FC = () => {
  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={FolderTree}
        title="Files & Folders"
        subtitle="Semantic file indexing, local document intelligence, and workspace hygiene"
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
            <h4 className="text-sm font-semibold text-white mb-4">Indexed Workspaces (Mock)</h4>
            <div className="space-y-3 text-xs font-mono">
              <div className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <HardDrive className="w-4 h-4 text-cyan-400" />
                  <div>
                    <span className="font-semibold text-slate-200">A:\New folder (HEVIKA-AI Project)</span>
                    <p className="text-slate-500 text-[10px] mt-0.5">Scanned files: 0 | Semantic vectors: 0</p>
                  </div>
                </div>
                <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 text-[10px]">
                  Pending Indexer (Phase 5)
                </span>
              </div>
            </div>
          </div>
        </div>

        <div>
          <PlaceholderCard
            moduleName="File & Folder Management"
            plannedPhase="Phase 5"
            description="Zero-cloud semantic search over local documents (PDF, Markdown, Source Code), automatic folder organization, and file summary synthesis."
            capabilities={[
              'Local content-addressed file hashing and indexing',
              'Safe file operations with explicit user confirmation',
              'Semantic embedding generation using local models',
              'Trash / quarantine safety net to prevent data loss',
            ]}
          />
        </div>
      </div>
    </div>
  );
};
