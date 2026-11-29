import React, { useState } from 'react';
import { Sidebar } from '../components/Sidebar';
import { Header } from '../components/Header';
import { StatusBar } from '../components/StatusBar';
import { NavSectionId, BackendStatusState, UnifiedRuntimeStatus } from '../types';

interface DashboardLayoutProps {
  currentSection: NavSectionId;
  onSelectSection: (section: NavSectionId) => void;
  status: BackendStatusState;
  runtimeStatus?: UnifiedRuntimeStatus;
  onOpenRuntimeModal?: () => void;
  onRefreshStatus: () => void;
  onReturnToAssistant?: () => void;
  children: React.ReactNode;
}

export const DashboardLayout: React.FC<DashboardLayoutProps> = ({
  currentSection,
  onSelectSection,
  status,
  runtimeStatus,
  onOpenRuntimeModal,
  onRefreshStatus,
  onReturnToAssistant,
  children,
}) => {
  const [isCollapsed, setIsCollapsed] = useState(false);

  return (
    <div className="flex h-screen w-screen overflow-hidden bg-[#07090e] text-slate-100 font-sans">
      <Sidebar
        currentSection={currentSection}
        onSelectSection={onSelectSection}
        isCollapsed={isCollapsed}
        onToggleCollapse={() => setIsCollapsed(!isCollapsed)}
      />

      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        <Header
          status={status}
          onRefresh={onRefreshStatus}
          isCollapsed={isCollapsed}
          onToggleCollapse={() => setIsCollapsed(!isCollapsed)}
          onReturnToAssistant={onReturnToAssistant}
        />

        <main className="flex-1 overflow-y-auto p-4 md:p-8 bg-[radial-gradient(ellipse_at_top,_var(--tw-gradient-stops))] from-slate-950/40 via-[#07090e] to-[#07090e]">
          <div className="max-w-7xl mx-auto">{children}</div>
        </main>

        <StatusBar
          status={status}
          runtimeStatus={runtimeStatus}
          onOpenRuntimeModal={onOpenRuntimeModal}
        />
      </div>
    </div>
  );
};
