import React, { useState, useEffect, useCallback, Suspense, lazy } from 'react';
import { FloatingAssistantOverlay } from './components/FloatingAssistantOverlay';
import { DashboardLayout } from './layouts/DashboardLayout';
import { DesktopTitleBar } from './components/DesktopTitleBar';
import { RuntimeStatusModal } from './components/RuntimeStatusModal';
import { UpdateGateOverlay } from './components/UpdateGateOverlay';
import { PortalPage } from './pages/PortalPage';
import { useBackendStatus } from './hooks/useBackendStatus';
import { useRuntimeStatus } from './hooks/useRuntimeStatus';
import { NavSectionId, AppViewMode } from './types';
import { tauriService } from './services/tauri';
import { apiService } from './services/api';
import {
  evaluateClientUpdateGate,
  EvaluatedClientUpdateGate,
  ServerUpdateCheckResponse,
} from './services/updatePolicy';

// Lazy-loaded Dashboard Module Pages so hidden Assistant Orb WebView2 never hydrates dashboard bundles
const HomePage = lazy(() => import('./pages/HomePage').then((m) => ({ default: m.HomePage })));
const ChatPage = lazy(() => import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })));
const VoicePage = lazy(() => import('./pages/VoicePage').then((m) => ({ default: m.VoicePage })));
const SystemPage = lazy(() => import('./pages/SystemPage').then((m) => ({ default: m.SystemPage })));
const AutomationPage = lazy(() => import('./pages/AutomationPage').then((m) => ({ default: m.AutomationPage })));
const ApplicationsPage = lazy(() => import('./pages/ApplicationsPage').then((m) => ({ default: m.ApplicationsPage })));
const FilesPage = lazy(() => import('./pages/FilesPage').then((m) => ({ default: m.FilesPage })));
const EmailPage = lazy(() => import('./pages/EmailPage').then((m) => ({ default: m.EmailPage })));
const BrowserPage = lazy(() => import('./pages/BrowserPage').then((m) => ({ default: m.BrowserPage })));
const MemoryPage = lazy(() => import('./pages/MemoryPage').then((m) => ({ default: m.MemoryPage })));
const WorkflowsPage = lazy(() => import('./pages/WorkflowsPage').then((m) => ({ default: m.WorkflowsPage })));
const PerformancePage = lazy(() => import('./pages/PerformancePage').then((m) => ({ default: m.PerformancePage })));
const PermissionsPage = lazy(() => import('./pages/PermissionsPage').then((m) => ({ default: m.PermissionsPage })));
const ActivityPage = lazy(() => import('./pages/ActivityPage').then((m) => ({ default: m.ActivityPage })));
const DevicesPage = lazy(() => import('./pages/DevicesPage').then((m) => ({ default: m.DevicesPage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })));
const AdminPortalPage = lazy(() => import('./pages/AdminPortalPage').then((m) => ({ default: m.AdminPortalPage })));

export const App: React.FC = () => {
  const initialMode = tauriService.getInitialWindowMode();
  const [viewMode, setViewMode] = useState<AppViewMode>(
    initialMode === 'dashboard'
      ? 'dashboard'
      : initialMode === 'assistant'
      ? 'overlay'
      : initialMode === 'admin'
      ? 'admin'
      : 'portal'
  );
  const [currentSection, setCurrentSection] = useState<NavSectionId>('home');
  const [isRuntimeModalOpen, setIsRuntimeModalOpen] = useState<boolean>(false);
  const [installedVersion, setInstalledVersion] = useState<string>('0.4.0');
  const [dismissedUpdateKey, setDismissedUpdateKey] = useState<string | null>(null);
  const [rawUpdatePolicy, setRawUpdatePolicy] = useState<ServerUpdateCheckResponse | null>(null);
  const [updateCheckError, setUpdateCheckError] = useState<string | null>(null);

  const backendStatus = useBackendStatus(20000);
  const {
    status: runtimeStatus,
    isRetrying,
    retryStartup,
  } = useRuntimeStatus();

  const refreshUpdatePolicy = useCallback(async () => {
    try {
      const appVer = await tauriService.getAppVersion();
      setInstalledVersion(appVer);
      const res: ServerUpdateCheckResponse = await apiService.checkForUpdates('windows', appVer);
      setRawUpdatePolicy(res);
      setUpdateCheckError(null);
    } catch (err) {
      setRawUpdatePolicy(null);
      setUpdateCheckError(err instanceof Error ? err.message : String(err));
    }
  }, []);

  useEffect(() => {
    if (viewMode === 'portal') return;
    refreshUpdatePolicy();
    const timer = window.setInterval(refreshUpdatePolicy, 15 * 60 * 1000);
    return () => window.clearInterval(timer);
  }, [viewMode, refreshUpdatePolicy]);

  const updateGate: EvaluatedClientUpdateGate = evaluateClientUpdateGate(
    rawUpdatePolicy,
    installedVersion,
    dismissedUpdateKey,
    updateCheckError
  );

  useEffect(() => {
    if (viewMode === 'portal') return;
    tauriService.setMandatoryUpdateLock(updateGate.shouldBlockApp);
  }, [viewMode, updateGate.shouldBlockApp]);

  const handleDismissUpdateBanner = () => {
    if (rawUpdatePolicy) {
      setDismissedUpdateKey(`${updateGate.status}:${rawUpdatePolicy.latest_version}`);
    } else {
      setUpdateCheckError(null);
    }
  };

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

  // Synchronize hash & browser pathname changes (e.g. /admin route on ai.hevikafunds.in or tray #/settings)
  useEffect(() => {
    const handleRouteSync = () => {
      const path = window.location.pathname.toLowerCase();
      const hash = window.location.hash.replace('#/', '').toLowerCase();
      if (!tauriService.isTauri() && (path === '/admin' || path.startsWith('/admin/') || hash === 'admin' || hash.startsWith('admin/'))) {
        setViewMode('admin');
        return;
      }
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

    window.addEventListener('hashchange', handleRouteSync);
    window.addEventListener('popstate', handleRouteSync);
    handleRouteSync();
    return () => {
      window.removeEventListener('hashchange', handleRouteSync);
      window.removeEventListener('popstate', handleRouteSync);
    };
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

  // If in Admin Portal route (https://ai.hevikafunds.in/admin):
  if (viewMode === 'admin') {
    return (
      <Suspense
        fallback={
          <div className="min-h-screen w-screen bg-[#040814] flex items-center justify-center text-xs font-mono text-slate-400">
            Loading Admin Console...
          </div>
        }
      >
        <AdminPortalPage
          onExitToPortal={() => {
            if (window.location.pathname.toLowerCase().startsWith('/admin')) {
              window.history.pushState({}, '', '/');
            } else if (window.location.hash.toLowerCase().startsWith('#/admin')) {
              window.location.hash = '';
            }
            setViewMode('portal');
          }}
        />
      </Suspense>
    );
  }

  // If in web portal mode (ai.hevikafunds.in):
  if (viewMode === 'portal') {
    return (
      <PortalPage
        onOpenWebDashboard={() => setViewMode('dashboard')}
        onOpenAdminPortal={() => {
          window.history.pushState({}, '', '/admin');
          setViewMode('admin');
        }}
      />
    );
  }

  // If in primary floating overlay mode (transparent Siri-style orb):
  if (viewMode === 'overlay') {
    if (updateGate.shouldBlockApp) {
      return (
        <div className="h-screen w-screen overflow-hidden bg-[#040814]">
          <UpdateGateOverlay
            gate={updateGate}
            installedVersion={installedVersion}
            onRetryCheck={refreshUpdatePolicy}
            onDismissOptional={handleDismissUpdateBanner}
          />
        </div>
      );
    }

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
      <UpdateGateOverlay
        gate={updateGate}
        installedVersion={installedVersion}
        onRetryCheck={refreshUpdatePolicy}
        onDismissOptional={handleDismissUpdateBanner}
      />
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
          <Suspense
            fallback={
              <div className="h-full w-full flex items-center justify-center text-xs font-mono text-slate-400">
                Loading module...
              </div>
            }
          >
            {renderSection()}
          </Suspense>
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
