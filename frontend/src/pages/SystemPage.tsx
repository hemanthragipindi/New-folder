import React, { useState, useEffect, useCallback, useRef } from 'react';
import {
  Cpu,
  HardDrive,
  Zap,
  Battery,
  BatteryCharging,
  Wifi,
  Monitor,
  Server,
  RefreshCw,
  Play,
  Pause,
  AlertTriangle,
  Shield,
  Clock,
  ArrowUpRight,
  Database,
  Activity,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import { DetailedHardwareMetrics, ProcessItem } from '../types';

export const SystemPage: React.FC = () => {
  const [metrics, setMetrics] = useState<DetailedHardwareMetrics | null>(null);
  const [topProcesses, setTopProcesses] = useState<ProcessItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isRefreshing, setIsRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);

  // Auto-refresh controls
  const [isAutoRefreshActive, setIsAutoRefreshActive] = useState<boolean>(true);
  const [refreshIntervalSec, setRefreshIntervalSec] = useState<number>(5);
  const [lastRefreshedAt, setLastRefreshedAt] = useState<Date | null>(null);

  const timerRef = useRef<ReturnType<typeof setInterval> | null>(null);

  // Fetch telemetry
  const fetchTelemetry = useCallback(async (isManual: boolean = false) => {
    if (isManual) setIsRefreshing(true);
    setError(null);
    try {
      const [hardwareData, procsData] = await Promise.all([
        apiService.getDetailedHardwareMetrics(),
        apiService.getRunningProcesses(true).catch(() => []),
      ]);

      setMetrics(hardwareData);
      // Top 5 non-protected processes by RAM
      const sortedProcs = [...procsData]
        .sort((a, b) => b.memory_mb - a.memory_mb)
        .slice(0, 6);
      setTopProcesses(sortedProcs);
      setLastRefreshedAt(new Date());
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(msg);
    } finally {
      setIsLoading(false);
      if (isManual) setIsRefreshing(false);
    }
  }, []);

  // Initial load
  useEffect(() => {
    fetchTelemetry(false);
  }, [fetchTelemetry]);

  // Interval polling
  useEffect(() => {
    if (timerRef.current) {
      clearInterval(timerRef.current);
      timerRef.current = null;
    }

    if (isAutoRefreshActive) {
      timerRef.current = setInterval(() => {
        if (typeof document !== 'undefined' && document.hidden) return;
        fetchTelemetry(false);
      }, refreshIntervalSec * 1000);
    }

    return () => {
      if (timerRef.current) {
        clearInterval(timerRef.current);
      }
    };
  }, [isAutoRefreshActive, refreshIntervalSec, fetchTelemetry]);

  const getUsageBarColor = (percent: number) => {
    if (percent >= 90) return 'bg-rose-500';
    if (percent >= 75) return 'bg-amber-400';
    return 'bg-cyan-400';
  };

  const formatUptime = (seconds: number) => {
    const hrs = Math.floor(seconds / 3600);
    const mins = Math.floor((seconds % 3600) / 60);
    const secs = Math.floor(seconds % 60);
    if (hrs > 0) return `${hrs}h ${mins}m ${secs}s`;
    if (mins > 0) return `${mins}m ${secs}s`;
    return `${secs}s`;
  };

  const telemetry = metrics?.telemetry;

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={Cpu}
        title="System Monitor"
        subtitle="Real-time Windows hardware telemetry, process watchdog, and thermal performance monitoring"
      />

      {/* Control Bar: Monitoring State, Interval, and Manual Refresh */}
      <div className="hevika-glass rounded-2xl p-4 border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
        <div className="flex items-center gap-3">
          <button
            onClick={() => setIsAutoRefreshActive((prev) => !prev)}
            className={`flex items-center gap-2 px-3.5 py-1.5 rounded-xl text-xs font-mono font-semibold transition-colors border ${
              isAutoRefreshActive
                ? 'bg-emerald-950/60 border-emerald-700/80 text-emerald-300'
                : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-white'
            }`}
          >
            {isAutoRefreshActive ? (
              <>
                <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                <Pause className="w-3.5 h-3.5" />
                <span>Monitoring Active</span>
              </>
            ) : (
              <>
                <Play className="w-3.5 h-3.5 text-cyan-400" />
                <span>Monitoring Paused</span>
              </>
            )}
          </button>

          <div className="flex items-center gap-2 text-xs font-mono text-slate-400">
            <span>Interval:</span>
            <select
              value={refreshIntervalSec}
              onChange={(e) => setRefreshIntervalSec(Number(e.target.value))}
              aria-label="Telemetry refresh interval"
              className="py-1 px-2.5 bg-slate-900 border border-slate-800 rounded-lg text-slate-200 text-xs font-mono focus:outline-none focus:border-cyan-500/50"
            >
              <option value={2}>2s (Fast)</option>
              <option value={3}>3s (Standard)</option>
              <option value={5}>5s (Low CPU)</option>
              <option value={10}>10s (Eco)</option>
            </select>
          </div>
        </div>

        <div className="flex items-center gap-3">
          {lastRefreshedAt && (
            <span className="text-[11px] font-mono text-slate-500 flex items-center gap-1">
              <Clock className="w-3 h-3" />
              <span>Updated: {lastRefreshedAt.toLocaleTimeString()}</span>
            </span>
          )}
          <button
            onClick={() => fetchTelemetry(true)}
            disabled={isRefreshing}
            className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-300 text-xs font-mono transition-colors disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${isRefreshing ? 'animate-spin text-cyan-400' : ''}`} />
            <span>Refresh</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-800 text-rose-200 text-xs font-mono flex items-center gap-3">
          <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
          <span>Error loading system telemetry: {error}</span>
        </div>
      )}

      {isLoading && !metrics ? (
        <div className="p-16 text-center space-y-3">
          <RefreshCw className="w-8 h-8 text-cyan-400 animate-spin mx-auto" />
          <p className="text-sm font-mono text-slate-400">Querying Windows kernel telemetry...</p>
        </div>
      ) : telemetry ? (
        <div className="space-y-6">
          {/* Top 4 Core Metrics Cards */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
            {/* 1. CPU Usage */}
            <div className="hevika-glass rounded-2xl p-5 border-slate-800 space-y-3">
              <div className="flex items-center justify-between text-slate-400">
                <span className="text-xs font-mono uppercase tracking-wider flex items-center gap-1.5">
                  <Cpu className="w-4 h-4 text-cyan-400" /> CPU Usage
                </span>
                <span className="text-[11px] font-mono text-slate-500">
                  {metrics?.logical_processors} Cores
                </span>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-bold font-mono text-white">
                  {telemetry.cpu_percent}%
                </span>
                <span className="text-xs font-mono text-slate-400">Load</span>
              </div>
              <div className="w-full bg-slate-800/80 h-2 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-500 ${getUsageBarColor(telemetry.cpu_percent)}`}
                  style={{ width: `${Math.min(100, telemetry.cpu_percent)}%` }}
                />
              </div>
              <p className="text-[10px] font-mono text-slate-400 truncate" title={metrics?.cpu_model}>
                {metrics?.cpu_model}
              </p>
            </div>

            {/* 2. RAM Usage */}
            <div className="hevika-glass rounded-2xl p-5 border-slate-800 space-y-3">
              <div className="flex items-center justify-between text-slate-400">
                <span className="text-xs font-mono uppercase tracking-wider flex items-center gap-1.5">
                  <Activity className="w-4 h-4 text-sky-400" /> Memory (RAM)
                </span>
                <span className="text-[11px] font-mono text-slate-500">
                  {telemetry.ram_free_gb} GB Free
                </span>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-bold font-mono text-white">
                  {telemetry.ram_percent}%
                </span>
                <span className="text-xs font-mono text-slate-400">
                  {telemetry.ram_used_gb} / {telemetry.ram_total_gb} GB
                </span>
              </div>
              <div className="w-full bg-slate-800/80 h-2 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-500 ${getUsageBarColor(telemetry.ram_percent)}`}
                  style={{ width: `${Math.min(100, telemetry.ram_percent)}%` }}
                />
              </div>
              <p className="text-[10px] font-mono text-slate-400">
                Physical RAM: {telemetry.ram_used_gb} GB Allocated
              </p>
            </div>

            {/* 3. Primary Disk Space */}
            <div className="hevika-glass rounded-2xl p-5 border-slate-800 space-y-3">
              <div className="flex items-center justify-between text-slate-400">
                <span className="text-xs font-mono uppercase tracking-wider flex items-center gap-1.5">
                  <HardDrive className="w-4 h-4 text-blue-400" /> Primary Drive
                </span>
                <span className="text-[11px] font-mono text-slate-500">
                  {telemetry.disk_free_gb} GB Free
                </span>
              </div>
              <div className="flex items-baseline gap-2">
                <span className="text-3xl font-bold font-mono text-white">
                  {telemetry.disk_percent}%
                </span>
                <span className="text-xs font-mono text-slate-400">
                  {telemetry.disk_used_gb} / {telemetry.disk_total_gb} GB
                </span>
              </div>
              <div className="w-full bg-slate-800/80 h-2 rounded-full overflow-hidden">
                <div
                  className={`h-full transition-all duration-500 ${getUsageBarColor(telemetry.disk_percent)}`}
                  style={{ width: `${Math.min(100, telemetry.disk_percent)}%` }}
                />
              </div>
              <p className="text-[10px] font-mono text-slate-400">
                Workspace / OS Storage Partition
              </p>
            </div>

            {/* 4. Power & Battery */}
            <div className="hevika-glass rounded-2xl p-5 border-slate-800 space-y-3">
              <div className="flex items-center justify-between text-slate-400">
                <span className="text-xs font-mono uppercase tracking-wider flex items-center gap-1.5">
                  {telemetry.has_battery ? (
                    telemetry.battery_charging ? (
                      <BatteryCharging className="w-4 h-4 text-emerald-400" />
                    ) : (
                      <Battery className="w-4 h-4 text-cyan-400" />
                    )
                  ) : (
                    <Zap className="w-4 h-4 text-amber-400" />
                  )}
                  Power Source
                </span>
              </div>
              <div className="flex items-baseline gap-2">
                {telemetry.has_battery && telemetry.battery_percent !== null ? (
                  <>
                    <span className="text-3xl font-bold font-mono text-white">
                      {telemetry.battery_percent}%
                    </span>
                    <span className="text-xs font-mono text-slate-400">
                      {telemetry.battery_charging ? 'Charging ⚡' : 'Battery'}
                    </span>
                  </>
                ) : (
                  <>
                    <span className="text-2xl font-bold font-mono text-emerald-400">AC Power</span>
                    <span className="text-xs font-mono text-slate-400">Mains</span>
                  </>
                )}
              </div>
              <div className="w-full bg-slate-800/80 h-2 rounded-full overflow-hidden">
                <div
                  className="h-full bg-emerald-400 transition-all duration-500"
                  style={{ width: `${telemetry.battery_percent ?? 100}%` }}
                />
              </div>
              <p className="text-[10px] font-mono text-slate-400">
                {telemetry.has_battery
                  ? telemetry.battery_charging
                    ? 'Connected to power adapter'
                    : 'Running on internal battery'
                  : 'Desktop workstation power delivery'}
              </p>
            </div>
          </div>

          {/* Machine & Hardware Specifications Details */}
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
            {/* System Overview Specs */}
            <div className="lg:col-span-2 space-y-6">
              {/* Storage Partitions Table */}
              <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
                <h4 className="text-sm font-semibold text-white mb-4 flex items-center justify-between">
                  <span className="flex items-center gap-2">
                    <Database className="w-4 h-4 text-cyan-400" /> Fixed Windows Drives
                  </span>
                  <span className="text-xs font-mono text-slate-500">
                    {metrics?.drives?.length ?? 0} Partition(s) Detected
                  </span>
                </h4>

                <div className="space-y-4 font-mono">
                  {metrics?.drives?.map((drive) => (
                    <div
                      key={drive.drive}
                      className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 space-y-2"
                    >
                      <div className="flex items-center justify-between text-xs">
                        <div className="flex items-center gap-2.5">
                          <HardDrive className="w-4 h-4 text-cyan-400" />
                          <span className="font-bold text-white">{drive.drive}</span>
                          <span className="text-slate-500 text-[11px]">(Fixed Storage)</span>
                        </div>
                        <div className="text-slate-300">
                          <strong>{drive.free_gb} GB Free</strong> / {drive.total_gb} GB ({drive.percent}% used)
                        </div>
                      </div>
                      <div className="w-full bg-slate-800 h-2 rounded-full overflow-hidden">
                        <div
                          className={`h-full transition-all duration-500 ${getUsageBarColor(drive.percent)}`}
                          style={{ width: `${Math.min(100, drive.percent)}%` }}
                        />
                      </div>
                    </div>
                  ))}
                </div>
              </div>

              {/* Top Processes Watchdog */}
              <div className="hevika-glass rounded-2xl p-6 border-slate-800/80">
                <div className="flex items-center justify-between mb-4">
                  <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                    <Server className="w-4 h-4 text-cyan-400" /> Top Active Processes by Memory
                  </h4>
                  <a
                    href="#/applications"
                    className="text-xs font-mono text-cyan-400 hover:text-cyan-300 flex items-center gap-1 transition-colors"
                  >
                    <span>View all in Applications</span>
                    <ArrowUpRight className="w-3.5 h-3.5" />
                  </a>
                </div>

                <div className="overflow-x-auto">
                  <table className="w-full text-left text-xs font-mono">
                    <thead>
                      <tr className="border-b border-slate-800 text-slate-400 bg-slate-900/30">
                        <th className="py-2.5 px-3">Process Name</th>
                        <th className="py-2.5 px-3">PID</th>
                        <th className="py-2.5 px-3">Memory</th>
                        <th className="py-2.5 px-3">Type</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/60 text-slate-300">
                      {topProcesses.map((p) => (
                        <tr key={p.pid} className="hover:bg-slate-900/30">
                          <td className="py-2 px-3 font-semibold text-white">{p.name}</td>
                          <td className="py-2 px-3 text-slate-400">{p.pid}</td>
                          <td className="py-2 px-3 text-cyan-300 font-bold">{p.memory_mb} MB</td>
                          <td className="py-2 px-3 text-slate-400">
                            {p.is_protected ? 'Protected Service' : 'User Process'}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            </div>

            {/* OS & Host Hardware Sidebar */}
            <div className="space-y-6">
              <div className="hevika-glass rounded-2xl p-6 border-slate-800 space-y-4">
                <h4 className="text-sm font-semibold text-white flex items-center gap-2 pb-3 border-b border-slate-800">
                  <Monitor className="w-4 h-4 text-cyan-400" /> Host Machine Details
                </h4>

                <div className="space-y-3 font-mono text-xs">
                  <div>
                    <span className="text-slate-500 block text-[10px]">OPERATING SYSTEM</span>
                    <span className="text-white font-semibold">{telemetry.os_name}</span>
                    <span className="text-slate-400 block text-[10px]">Build: {telemetry.os_version}</span>
                  </div>

                  <div>
                    <span className="text-slate-500 block text-[10px]">COMPUTER HOSTNAME</span>
                    <span className="text-white font-semibold">{telemetry.computer_name}</span>
                  </div>

                  <div>
                    <span className="text-slate-500 block text-[10px]">LOGGED IN USER</span>
                    <span className="text-white font-semibold">{telemetry.user_name}</span>
                  </div>

                  <div>
                    <span className="text-slate-500 block text-[10px]">HEVIKA UPTIME</span>
                    <span className="text-cyan-300 font-semibold">{formatUptime(telemetry.uptime_seconds)}</span>
                  </div>

                  <div>
                    <span className="text-slate-500 block text-[10px]">NETWORK ADAPTER</span>
                    <div className="flex items-center gap-1.5 mt-0.5">
                      <Wifi className="w-3.5 h-3.5 text-emerald-400" />
                      <span className="text-slate-200">
                        {metrics?.network?.ip_address || '127.0.0.1'} ({metrics?.network?.status || 'Active'})
                      </span>
                    </div>
                  </div>
                </div>

                <div className="pt-3 border-t border-slate-800 flex items-center gap-2 text-[11px] text-slate-500 font-mono">
                  <Shield className="w-3.5 h-3.5 text-emerald-400" />
                  <span>Win32 Native Telemetry (Zero WMI Overhead)</span>
                </div>
              </div>
            </div>
          </div>
        </div>
      ) : null}
    </div>
  );
};
