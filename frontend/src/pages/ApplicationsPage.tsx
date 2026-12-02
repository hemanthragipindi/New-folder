import React, { useState, useEffect, useMemo } from 'react';
import {
  AppWindow,
  Search,
  RefreshCw,
  Play,
  XSquare,
  AlertTriangle,
  Cpu,
  Layers,
  Shield,
  CheckCircle2,
  AlertCircle,
  X,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import { AppItem, ProcessItem, AppCloseConfirmResponse } from '../types';

export const ApplicationsPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'installed' | 'processes'>('installed');
  const [apps, setApps] = useState<AppItem[]>([]);
  const [processes, setProcesses] = useState<ProcessItem[]>([]);
  const [searchQuery, setSearchQuery] = useState('');
  const [isLoading, setIsLoading] = useState(true);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [actionNotice, setActionNotice] = useState<{ type: 'success' | 'error'; text: string } | null>(null);

  // Close Confirmation Modal State
  const [closeTarget, setCloseTarget] = useState<ProcessItem | null>(null);
  const [confirmData, setConfirmData] = useState<AppCloseConfirmResponse | null>(null);
  const [isTerminating, setIsTerminating] = useState(false);

  // Load apps and processes
  const loadData = async (forceRefresh: boolean = false) => {
    try {
      if (forceRefresh) setIsRefreshing(true);
      else setIsLoading(true);
      setError(null);

      const [loadedApps, loadedProcesses] = await Promise.all([
        apiService.getInstalledApps(undefined, forceRefresh),
        apiService.getRunningProcesses(),
      ]);

      setApps(loadedApps);
      setProcesses(loadedProcesses);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(`Failed to load applications: ${msg}`);
    } finally {
      setIsLoading(false);
      setIsRefreshing(false);
    }
  };

  useEffect(() => {
    loadData();
    // Auto-refresh running processes every 20 seconds when tab/window is visible
    const interval = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      apiService
        .getRunningProcesses()
        .then((p) => setProcesses(p))
        .catch(() => {});
    }, 20000);
    return () => clearInterval(interval);
  }, []);

  // Filtered views
  const filteredApps = useMemo(() => {
    if (!searchQuery.trim()) return apps;
    const q = searchQuery.toLowerCase();
    return apps.filter(
      (a) =>
        a.display_name.toLowerCase().includes(q) ||
        a.name.toLowerCase().includes(q) ||
        (a.publisher && a.publisher.toLowerCase().includes(q))
    );
  }, [apps, searchQuery]);

  const filteredProcesses = useMemo(() => {
    if (!searchQuery.trim()) return processes;
    const q = searchQuery.toLowerCase();
    return processes.filter(
      (p) => p.name.toLowerCase().includes(q) || p.pid.toString().includes(q)
    );
  }, [processes, searchQuery]);

  // Launch application
  const handleLaunchApp = async (app: AppItem) => {
    try {
      setActionNotice(null);
      const res = await apiService.launchApp(app.name, app.executable_path || undefined);
      setActionNotice({ type: 'success', text: res.message });
      // Update app status locally
      setApps((prev) =>
        prev.map((a) => (a.name === app.name ? { ...a, is_running: true } : a))
      );
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', text: msg });
    }
  };

  // Step 1: Initiate Close Confirmation Flow
  const handleInitiateClose = async (proc: ProcessItem) => {
    setCloseTarget(proc);
    setActionNotice(null);
    try {
      const res = await apiService.requestCloseApp(proc.pid, proc.name);
      setConfirmData(res);
      if (res.status === 'REJECTED') {
        setActionNotice({ type: 'error', text: res.message });
        setCloseTarget(null);
        setConfirmData(null);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', text: msg });
      setCloseTarget(null);
      setConfirmData(null);
    }
  };

  // Step 2: Confirm Graceful Close
  const handleConfirmClose = async () => {
    if (!closeTarget || !confirmData?.confirmation_token) return;
    setIsTerminating(true);
    try {
      const res = await apiService.confirmCloseApp(
        closeTarget.pid,
        closeTarget.name,
        confirmData.confirmation_token
      );

      if (res.status === 'EXECUTED') {
        setActionNotice({ type: 'success', text: res.message });
        setProcesses((prev) => prev.filter((p) => p.pid !== closeTarget.pid));
        setApps((prev) =>
          prev.map((a) =>
            a.name.toLowerCase() === closeTarget.name.toLowerCase()
              ? { ...a, is_running: false }
              : a
          )
        );
        setCloseTarget(null);
        setConfirmData(null);
      } else if (res.status === 'GRACEFUL_CLOSE_FAILED' && res.requires_force_confirmation) {
        // Transition modal to secondary force-termination step
        setConfirmData(res);
      } else {
        setActionNotice({ type: 'error', text: res.message });
        setCloseTarget(null);
        setConfirmData(null);
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', text: msg });
    } finally {
      setIsTerminating(false);
    }
  };

  // Step 3: Authorize Force Termination (Only after graceful close failed)
  const handleForceClose = async () => {
    if (!closeTarget || !confirmData?.force_confirmation_token) return;
    setIsTerminating(true);
    try {
      const res = await apiService.forceCloseApp(
        closeTarget.pid,
        closeTarget.name,
        confirmData.force_confirmation_token
      );
      setActionNotice({ type: 'success', text: res.message });
      setProcesses((prev) => prev.filter((p) => p.pid !== closeTarget.pid));
      setApps((prev) =>
        prev.map((a) =>
          a.name.toLowerCase() === closeTarget.name.toLowerCase()
            ? { ...a, is_running: false }
            : a
        )
      );
      setCloseTarget(null);
      setConfirmData(null);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setActionNotice({ type: 'error', text: msg });
    } finally {
      setIsTerminating(false);
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={AppWindow}
        title="Application Intelligence"
        subtitle="Native Windows software discovery, live process monitoring, and safe execution"
      />

      {/* Action Notification Alert */}
      {actionNotice && (
        <div
          className={`p-4 rounded-xl border flex items-center justify-between text-xs animate-slideDown ${
            actionNotice.type === 'success'
              ? 'bg-cyan-950/40 border-cyan-500/40 text-cyan-300'
              : 'bg-rose-950/40 border-rose-500/40 text-rose-300'
          }`}
        >
          <div className="flex items-center gap-2.5">
            {actionNotice.type === 'success' ? (
              <CheckCircle2 className="w-4 h-4 text-cyan-400 shrink-0" />
            ) : (
              <AlertCircle className="w-4 h-4 text-rose-400 shrink-0" />
            )}
            <span>{actionNotice.text}</span>
          </div>
          <button
            onClick={() => setActionNotice(null)}
            className="p-1 hover:bg-white/10 rounded transition-colors"
          >
            <X className="w-3.5 h-3.5" />
          </button>
        </div>
      )}

      {/* Control Bar & Tabs */}
      <div className="flex flex-col sm:flex-row items-stretch sm:items-center justify-between gap-4">
        {/* Tabs */}
        <div className="flex items-center gap-2 p-1 bg-slate-900/80 border border-slate-800 rounded-xl">
          <button
            onClick={() => setActiveTab('installed')}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-medium transition-all ${
              activeTab === 'installed'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Layers className="w-3.5 h-3.5" />
            <span>Installed Software</span>
            <span className="ml-1 px-1.5 py-0.2 rounded-full bg-slate-800 text-[10px] text-slate-300">
              {apps.length}
            </span>
          </button>

          <button
            onClick={() => setActiveTab('processes')}
            className={`flex items-center gap-2 px-4 py-2 rounded-lg text-xs font-medium transition-all ${
              activeTab === 'processes'
                ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/30'
                : 'text-slate-400 hover:text-slate-200'
            }`}
          >
            <Cpu className="w-3.5 h-3.5" />
            <span>Active Processes</span>
            <span className="ml-1 px-1.5 py-0.2 rounded-full bg-slate-800 text-[10px] text-slate-300">
              {processes.length}
            </span>
          </button>
        </div>

        {/* Search & Refresh */}
        <div className="flex items-center gap-3">
          <div className="relative flex-1 sm:w-64">
            <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-500" />
            <input
              type="text"
              placeholder={
                activeTab === 'installed'
                  ? 'Search installed software...'
                  : 'Filter by process name or PID...'
              }
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="w-full pl-9 pr-3 py-2 bg-slate-900/80 border border-slate-800 rounded-xl text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-cyan-500/50"
            />
            {searchQuery && (
              <button
                onClick={() => setSearchQuery('')}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-500 hover:text-slate-300"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <button
            onClick={() => loadData(true)}
            disabled={isRefreshing || isLoading}
            title="Rescan Windows Registry and Processes"
            className="flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900/80 border border-slate-800 hover:border-slate-700 text-xs text-slate-300 disabled:opacity-50 transition-colors"
          >
            <RefreshCw
              className={`w-3.5 h-3.5 text-cyan-400 ${
                isRefreshing ? 'animate-spin' : ''
              }`}
            />
            <span className="hidden sm:inline">Refresh</span>
          </button>
        </div>
      </div>

      {/* Main Content Area */}
      {isLoading ? (
        <div className="hevika-glass rounded-2xl p-12 text-center border-slate-800/80">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin mx-auto mb-3" />
          <p className="text-sm font-medium text-slate-300">
            Scanning Windows Registry & Active Processes...
          </p>
          <p className="text-xs text-slate-500 mt-1">
            Discovering native software catalog and verifying application targets
          </p>
        </div>
      ) : error ? (
        <div className="hevika-glass rounded-2xl p-8 border-rose-900/40 text-center">
          <AlertCircle className="w-8 h-8 text-rose-400 mx-auto mb-2" />
          <p className="text-sm font-medium text-rose-300">{error}</p>
          <button
            onClick={() => loadData(true)}
            className="mt-4 px-4 py-2 bg-slate-800 hover:bg-slate-700 text-xs text-slate-200 rounded-lg transition-colors"
          >
            Retry Scan
          </button>
        </div>
      ) : activeTab === 'installed' ? (
        /* Installed Applications Grid */
        <div className="space-y-4">
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {filteredApps.map((app) => (
              <div
                key={app.name}
                className="p-4 rounded-xl bg-slate-900/60 border border-slate-800/80 hover:border-slate-700/80 flex flex-col justify-between gap-3 transition-all group"
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-3">
                    <div className="w-9 h-9 rounded-lg bg-gradient-to-br from-cyan-950 to-slate-900 border border-cyan-800/30 flex items-center justify-center font-bold text-xs text-cyan-300">
                      {app.display_name.slice(0, 2).toUpperCase()}
                    </div>
                    <div className="min-w-0">
                      <p className="font-semibold text-xs text-slate-200 truncate max-w-[170px]" title={app.display_name}>
                        {app.display_name}
                      </p>
                      <p className="text-[10px] text-slate-500 truncate max-w-[170px]">
                        {app.publisher || 'Native Windows Component'}
                      </p>
                    </div>
                  </div>

                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-mono shrink-0 ${
                      app.is_running
                        ? 'bg-emerald-950/60 text-emerald-400 border border-emerald-800/40'
                        : 'bg-slate-800 text-slate-400'
                    }`}
                  >
                    {app.is_running ? 'Running' : 'Installed'}
                  </span>
                </div>

                <div className="flex items-center justify-between pt-2 border-t border-slate-800/60 text-[10px] text-slate-500">
                  <span className="font-mono uppercase">{app.source}</span>
                  <button
                    onClick={() => handleLaunchApp(app)}
                    className="flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-cyan-500/10 hover:bg-cyan-500/20 text-cyan-300 border border-cyan-500/30 text-xs font-medium transition-all group-hover:scale-105"
                  >
                    <Play className="w-3 h-3 fill-cyan-400 text-cyan-400" />
                    <span>Launch</span>
                  </button>
                </div>
              </div>
            ))}
          </div>

          {filteredApps.length === 0 && (
            <div className="hevika-glass rounded-2xl p-12 text-center border-slate-800/80">
              <Search className="w-8 h-8 text-slate-600 mx-auto mb-2" />
              <p className="text-sm font-medium text-slate-400">
                No applications matching "{searchQuery}"
              </p>
              <button
                onClick={() => setSearchQuery('')}
                className="mt-3 text-xs text-cyan-400 hover:underline"
              >
                Clear Search Filter
              </button>
            </div>
          )}
        </div>
      ) : (
        /* Active Processes Table */
        <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
          <div className="flex items-center justify-between text-xs text-slate-400">
            <span>
              Showing <strong className="text-slate-200">{filteredProcesses.length}</strong> active processes
            </span>
            <span className="font-mono text-[11px] text-slate-500">
              Protected system components are safeguarded
            </span>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs font-mono">
              <thead>
                <tr className="border-b border-slate-800 text-slate-500">
                  <th className="pb-3 font-medium">Process Name</th>
                  <th className="pb-3 font-medium">PID</th>
                  <th className="pb-3 font-medium">Working Set (RAM)</th>
                  <th className="pb-3 font-medium">Protection</th>
                  <th className="pb-3 font-medium text-right">Actions</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-800/50">
                {filteredProcesses.map((proc) => (
                  <tr key={proc.pid} className="hover:bg-slate-900/40 transition-colors">
                    <td className="py-3">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-slate-200">{proc.name}</span>
                        {proc.exe_path && (
                          <span
                            className="text-[10px] text-slate-600 truncate max-w-[200px]"
                            title={proc.exe_path}
                          >
                            {proc.exe_path}
                          </span>
                        )}
                      </div>
                    </td>
                    <td className="py-3 text-slate-400">{proc.pid}</td>
                    <td className="py-3 text-cyan-400 font-semibold">{proc.memory_mb} MB</td>
                    <td className="py-3">
                      {proc.is_protected ? (
                        <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-amber-950/40 text-amber-400 border border-amber-800/30 text-[10px]">
                          <Shield className="w-2.5 h-2.5" />
                          <span>Protected</span>
                        </span>
                      ) : (
                        <span className="text-slate-500 text-[10px]">User App</span>
                      )}
                    </td>
                    <td className="py-3 text-right">
                      {proc.is_protected ? (
                        <span className="text-[10px] text-slate-600 italic">Guarded</span>
                      ) : (
                        <button
                          onClick={() => handleInitiateClose(proc)}
                          className="px-2.5 py-1 rounded bg-rose-500/10 hover:bg-rose-500/20 text-rose-300 border border-rose-500/30 text-[11px] transition-colors"
                        >
                          Close App
                        </button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* Confirmation Modal for Closing Application */}
      {closeTarget && (
        <div className="fixed inset-0 z-50 bg-black/80 backdrop-blur-sm flex items-center justify-center p-4 animate-fadeIn">
          <div className="hevika-glass rounded-2xl max-w-md w-full p-6 border-slate-700 shadow-2xl space-y-5 animate-scaleUp">
            <div className="flex items-start gap-3">
              <div
                className={`w-10 h-10 rounded-xl flex items-center justify-center shrink-0 ${
                  confirmData?.requires_force_confirmation
                    ? 'bg-rose-950/80 border border-rose-600/60 text-rose-400'
                    : 'bg-amber-950/60 border border-amber-800/40 text-amber-400'
                }`}
              >
                <AlertTriangle className="w-5 h-5" />
              </div>
              <div className="flex-1">
                <h3 className="text-base font-bold text-white">
                  {confirmData?.requires_force_confirmation
                    ? 'Graceful Close Failed — Authorize Force Termination'
                    : 'Confirm Application Closure'}
                </h3>
                <p className="text-xs text-slate-400 mt-1">
                  Target process: <strong className="text-slate-200">{closeTarget.name}</strong> (PID: {closeTarget.pid}).
                </p>
              </div>
            </div>

            <div className="p-3.5 rounded-xl bg-slate-900/80 border border-slate-800 text-xs text-slate-300 space-y-1.5 font-mono">
              <div className="flex justify-between">
                <span className="text-slate-500">Target Process:</span>
                <span className="text-slate-200 font-semibold">{closeTarget.name}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Process ID:</span>
                <span className="text-slate-200">{closeTarget.pid}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-500">Memory Footprint:</span>
                <span className="text-cyan-400">{closeTarget.memory_mb} MB</span>
              </div>
              {confirmData?.requires_force_confirmation && (
                <div className="flex justify-between pt-1 border-t border-slate-800">
                  <span className="text-amber-500">Status:</span>
                  <span className="text-rose-400 font-semibold">WM_CLOSE Ignored</span>
                </div>
              )}
            </div>

            {confirmData?.requires_force_confirmation ? (
              <p className="text-[11px] text-rose-300 bg-rose-950/40 p-3 rounded-lg border border-rose-800/40">
                ⚠️ <strong>Force Termination Warning</strong>: The application did not exit after receiving a window close request (it may have unsaved files or a blocking dialog). Force terminating will immediately kill the process. Unsaved data will be lost.
              </p>
            ) : (
              <p className="text-[11px] text-amber-400/90 bg-amber-950/30 p-2.5 rounded-lg border border-amber-800/30">
                HEVIKA will first send a graceful window close signal (<code className="font-mono text-cyan-300">WM_CLOSE</code>) to allow the app to save state.
              </p>
            )}

            <div className="flex items-center justify-end gap-3 pt-2">
              <button
                onClick={() => {
                  setCloseTarget(null);
                  setConfirmData(null);
                }}
                disabled={isTerminating}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-xs text-slate-300 transition-colors"
              >
                Cancel
              </button>

              {confirmData?.requires_force_confirmation ? (
                <button
                  onClick={handleForceClose}
                  disabled={isTerminating || !confirmData?.force_confirmation_token}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-rose-700 hover:bg-rose-600 text-xs font-semibold text-white shadow-lg shadow-rose-950/50 transition-all disabled:opacity-50"
                >
                  {isTerminating ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Terminating...</span>
                    </>
                  ) : (
                    <>
                      <XSquare className="w-3.5 h-3.5" />
                      <span>Authorize Force Termination</span>
                    </>
                  )}
                </button>
              ) : (
                <button
                  onClick={handleConfirmClose}
                  disabled={isTerminating || !confirmData?.confirmation_token}
                  className="flex items-center gap-1.5 px-4 py-2 rounded-xl bg-amber-600 hover:bg-amber-500 text-xs font-semibold text-white shadow-lg shadow-amber-950/30 transition-all disabled:opacity-50"
                >
                  {isTerminating ? (
                    <>
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      <span>Closing Gracefully...</span>
                    </>
                  ) : (
                    <>
                      <XSquare className="w-3.5 h-3.5" />
                      <span>Close Gracefully</span>
                    </>
                  )}
                </button>
              )}
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
