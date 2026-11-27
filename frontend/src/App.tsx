import React, { useState, useEffect } from 'react';
import { FloatingAssistantOverlay } from './components/FloatingAssistantOverlay';
import { DashboardLayout } from './layouts/DashboardLayout';
import { DesktopTitleBar } from './components/DesktopTitleBar';
import { useBackendStatus } from './hooks/useBackendStatus';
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
import { PermissionsPage } from './pages/PermissionsPage';
import { ActivityPage } from './pages/ActivityPage';
import { SettingsPage } from './pages/SettingsPage';

export const App: React.FC = () => {
  const initialMode = tauriService.getInitialWindowMode();
  const [viewMode, setViewMode] = useState<AppViewMode>(initialMode === 'dashboard' ? 'dashboard' : 'overlay');
  const [currentSection, setCurrentSection] = useState<NavSectionId>('home');
  const backendStatus = useBackendStatus(8000);

  // Synchronize hash changes (e.g. from native tray menu shortcuts like #/settings or #/voice)
  useEffect(() => {
    const handleHashChange = () => {
      const hash = window.location.hash.replace('#/', '').toLowerCase();
      const validSections: NavSectionId[] = [
        'home',
        'chat',
        'voice',
        'system',
        'automation',
        'applications',
        'files',
        'email',
        'browser',
        'memory',
        'permissions',
        'activity',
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

  // If in primary floating overlay mode:
  if (viewMode === 'overlay') {
    return (
      <div className="flex flex-col h-screen w-screen overflow-hidden bg-transparent">
        <DesktopTitleBar title="HEVIKA Assistant" isFloatingAssistant={true} />
        <div className="flex-1 overflow-hidden">
          <FloatingAssistantOverlay
            backendStatus={backendStatus}
            onOpenDashboard={handleOpenDashboard}
          />
        </div>
      </div>
    );
  }

  // If in management dashboard mode:
  const renderSection = () => {
    switch (currentSection) {
      case 'home':
        return <HomePage status={backendStatus} onNavigate={setCurrentSection} />;
      case 'chat':
        return <ChatPage />;
      case 'voice':
        return <VoicePage />;
      case 'system':
        return <SystemPage />;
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
      case 'settings':
        return <SettingsPage />;
      default:
        return <HomePage status={backendStatus} onNavigate={setCurrentSection} />;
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
          onRefreshStatus={backendStatus.refetch}
          onReturnToAssistant={handleReturnToAssistant}
        >
          {renderSection()}
        </DashboardLayout>
      </div>
    </div>
  );
};

export default App;
