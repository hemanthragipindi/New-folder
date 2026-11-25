import React, { useState } from 'react';
import { FloatingAssistantOverlay } from './components/FloatingAssistantOverlay';
import { DashboardLayout } from './layouts/DashboardLayout';
import { useBackendStatus } from './hooks/useBackendStatus';
import { NavSectionId, AppViewMode } from './types';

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
  // Primary mode is the Floating Assistant (Siri-first experience)
  const [viewMode, setViewMode] = useState<AppViewMode>('overlay');
  const [currentSection, setCurrentSection] = useState<NavSectionId>('home');
  const backendStatus = useBackendStatus(8000);

  // If in primary floating overlay mode:
  if (viewMode === 'overlay') {
    return (
      <FloatingAssistantOverlay
        backendStatus={backendStatus}
        onOpenDashboard={() => setViewMode('dashboard')}
      />
    );
  }

  // If user requests the management dashboard:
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
    <DashboardLayout
      currentSection={currentSection}
      onSelectSection={setCurrentSection}
      status={backendStatus}
      onRefreshStatus={backendStatus.refetch}
      onReturnToAssistant={() => setViewMode('overlay')}
    >
      {renderSection()}
    </DashboardLayout>
  );
};

export default App;
