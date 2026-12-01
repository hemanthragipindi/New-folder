import React, { useState, useEffect } from 'react';
import { FloatingAssistantOverlay } from './components/FloatingAssistantOverlay';
import { DashboardLayout } from './layouts/DashboardLayout';
import { DesktopTitleBar } from './components/DesktopTitleBar';
import { RuntimeStatusModal } from './components/RuntimeStatusModal';
import { PortalPage } from './pages/PortalPage';
import { useBackendStatus } from './hooks/useBackendStatus';
import { useRuntimeStatus } from './hooks/useRuntimeStatus';
import { NavSectionId, AppViewMode } from './types';
import { tauriService } from './services/tauri';

// 13 Module Pages (Dashboard Experience)
import { HomePage } from './pages/HomePage';
import { ChatPage } from './pages/ChatPage';
import { VoicePage } from './pages/VoicePage';
import { SystemPage } from './pages/SystemPage';
import { AutomationPage } from './pages/AutomationPage';
import { ApplicationsPage } from './pages/ApplicationsPage';
import { FilesPage } from './pages/FilesPage';
import { EmailPage } from './pages/EmailPage';
import { BrowserPage } from './pages/BrowserPage';
import { MemoryPage } from './pages/MemoryPage';
import { WorkflowsPage } from './pages/WorkflowsPage';
import { PerformancePage } from './pages/PerformancePage';
import { PermissionsPage } from './pages/PermissionsPage';
import { ActivityPage } from './pages/ActivityPage';
import { DevicesPage } from './pages/DevicesPage';
import { SettingsPage } from './pages/SettingsPage';

export const App: React.FC = () => {
  const initialMode = tauriService.getInitialWindowMode();
  const [viewMode, setViewMode] = useState<AppViewMode>(
    initialMode === 'dashboard' ? 'dashboard' : initialMode === 'assistant' ? 'overlay' : 'portal'
  );
  const [currentSection, setCurrentSection] = useState<NavSectionId>('home');
  const [isRuntimeModalOpen, setIsRuntimeModalOpen] = useState<boolean>(false);

  const backendStatus = useBackendStatus(8000);
  const {
    status: runtimeStatus,
    isRetrying,
    retryStartup,
  } = useRuntimeStatus();

  useEffect(() => {
    const root = document.documentElement;
    const body = document.body;
    if (viewMode === 'overlay') {
      root.classList.add('hevika-overlay-transparent');
      body.classList.add('hevika-overlay-transparent');
    } else {
      root.classList.remove('hevika-overlay-transparent');
      body.classList.remove('hevika-overlay-transparent');
    }
  }, [viewMode]);

  // Synchronize hash changes (e.g. from native tray menu shortcuts like #/settings or #/voice)
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.replace('#/', '').toLowerCase();
      const validSections: NavSectionId[] = [
        'home',
        'chat',
        'voice',
        'system',
        'workflows',
        'automation',
        'applications',
        'files',
        'email',
        'browser',
        'memory',
        'permissions',
        'activity',
        'devices',
        'settings',
      ];
      if (validSections.includes(hash as NavSectionId)) {
        setCurrentSection(hash as NavSectionId);
        setViewMode('dashboard');
      }
    };

    window.addEventListener('hashchange', handleHashChange);
    handleHashChange();
    return () => window.removeEventListener('hashchange', handleHashChange);
  }, []);

  const handleOpenDashboard = () => {
    if (tauriService.isTauri()) {
      tauriService.openDashboard();
    } else {
      setViewMode('dashboard');
    }
  };

  const handleReturnToAssistant = () => {
    if (tauriService.isTauri()) {
      tauriService.toggleAssistant();
    } else {
      setViewMode('overlay');
    }
  };

  // If in web portal mode (ai.hevikafunds.in):
  if (viewMode === 'portal') {
    return <PortalPage onOpenWebDashboard={() => setViewMode('dashboard')} />;
  }

  // If in primary floating overlay mode (transparent Siri-style orb):
  if (viewMode === 'overlay') {
    return (
      <div className="h-screen w-screen overflow-hidden bg-transparent">
        <FloatingAssistantOverlay
          backendStatus={backendStatus}
          runtimeStatus={runtimeStatus}
          onOpenDashboard={handleOpenDashboard}
          onOpenRuntimeModal={() => setIsRuntimeModalOpen(true)}
        />
        <RuntimeStatusModal
          isOpen={isRuntimeModalOpen}
          onClose={() => setIsRuntimeModalOpen(false)}
          status={runtimeStatus}
          onRetry={retryStartup}
          isRetrying={isRetrying}
        />
      </div>
    );
  }

  // If in management dashboard mode:
  const renderSection = () => {
    switch (currentSection) {
      case 'home':
        return (
          <HomePage
            status={backendStatus}
            runtimeStatus={runtimeStatus}
            onNavigate={setCurrentSection}
            onOpenRuntimeModal={() => setIsRuntimeModalOpen(true)}
          />
        );
      case 'chat':
        return <ChatPage />;
      case 'voice':
        return <VoicePage />;
      case 'system':
        return <SystemPage />;
      case 'performance':
        return <PerformancePage />;
      case 'workflows':
        return <WorkflowsPage />;
      case 'automation':
        return <AutomationPage />;
      case 'applications':
        return <ApplicationsPage />;
      case 'files':
        return <FilesPage />;
      case 'email':
        return <EmailPage />;
      case 'browser':
        return <BrowserPage />;
      case 'memory':
        return <MemoryPage />;
      case 'permissions':
        return <PermissionsPage />;
      case 'activity':
        return <ActivityPage />;
      case 'devices':
        return <DevicesPage />;
      case 'settings':
        return (
          <SettingsPage
            runtimeStatus={runtimeStatus}
            onOpenRuntimeModal={() => setIsRuntimeModalOpen(true)}
          />
        );
      default:
        return (
          <HomePage
            status={backendStatus}
            runtimeStatus={runtimeStatus}
            onNavigate={setCurrentSection}
            onOpenRuntimeModal={() => setIsRuntimeModalOpen(true)}
          />
        );
    }
  };

  return (
    <div className="flex flex-col h-screen w-screen overflow-hidden bg-[#07090e]">
      <DesktopTitleBar title="HEVIKA AI — Control Dashboard" isFloatingAssistant={false} />
      <div className="flex-1 overflow-hidden">
        <DashboardLayout
          currentSection={currentSection}
          onSelectSection={setCurrentSection}
          status={backendStatus}
          runtimeStatus={runtimeStatus}
          onOpenRuntimeModal={() => setIsRuntimeModalOpen(true)}
          onRefreshStatus={backendStatus.refetch}
          onReturnToAssistant={handleReturnToAssistant}
        >
          {renderSection()}
        </DashboardLayout>
      </div>
      <RuntimeStatusModal
        isOpen={isRuntimeModalOpen}
        onClose={() => setIsRuntimeModalOpen(false)}
        status={runtimeStatus}
        onRetry={retryStartup}
        isRetrying={isRetrying}
      />
    </div>
  );
};

export default App;
