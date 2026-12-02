import React, { useState, useEffect, useCallback } from 'react';
import {
  Smartphone,
  Shield,
  RefreshCw,
  QrCode,
  CheckCircle,
  XCircle,
  Wifi,
  Trash2,
  Copy,
  AlertTriangle,
  Lock,
  Sparkles,
} from 'lucide-react';
import QRCode from 'qrcode';
import { apiService } from '../services/api';
import { CloudAccountPanel } from '../components/CloudAccountPanel';
import { PairedDeviceItem, PendingPairingRequest, PairingStartResponse, SyncStatusResponse } from '../types';

export const DevicesPage: React.FC = () => {
  const [pairedDevices, setPairedDevices] = useState<PairedDeviceItem[]>([]);
  const [pendingRequests, setPendingRequests] = useState<PendingPairingRequest[]>([]);
  const [syncStatus, setSyncStatus] = useState<SyncStatusResponse | null>(null);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [isPairingModalOpen, setIsPairingModalOpen] = useState<boolean>(false);
  const [pairingSession, setPairingSession] = useState<PairingStartResponse | null>(null);
  const [timeRemaining, setTimeRemaining] = useState<number>(300);
  const [copiedCode, setCopiedCode] = useState<boolean>(false);
  const [actionMessage, setActionMessage] = useState<{ text: string; type: 'success' | 'error' } | null>(null);

  const loadData = useCallback(async () => {
    try {
      const [devices, pending, sync] = await Promise.all([
        apiService.listPairedDevices(),
        apiService.listPendingPairingRequests(),
        apiService.getSyncStatus().catch(() => null),
      ]);
      setPairedDevices(devices);
      setPendingRequests(pending);
      if (sync) setSyncStatus(sync);
    } catch (err) {
      console.error('Failed loading devices:', err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
    const interval = setInterval(() => {
      if (typeof document !== 'undefined' && document.hidden) return;
      loadData();
    }, 10000);
    const onVis = () => {
      if (typeof document !== 'undefined' && !document.hidden) loadData();
    };
    if (typeof document !== 'undefined') document.addEventListener('visibilitychange', onVis);
    return () => {
      clearInterval(interval);
      if (typeof document !== 'undefined') document.removeEventListener('visibilitychange', onVis);
    };
  }, [loadData]);

  // Pairing session timer
  useEffect(() => {
    if (!isPairingModalOpen || !pairingSession) return;
    const timer = setInterval(() => {
      setTimeRemaining((prev) => {
        if (prev <= 1) {
          clearInterval(timer);
          return 0;
        }
        return prev - 1;
      });
    }, 1000);
    return () => clearInterval(timer);
  }, [isPairingModalOpen, pairingSession]);

  const handleStartPairing = async () => {
    try {
      setIsLoading(true);
      const session = await apiService.startPairingCeremony();
      setPairingSession(session);
      setTimeRemaining(300);
      setIsPairingModalOpen(true);
      setActionMessage(null);
    } catch (err) {
      setActionMessage({ text: 'Failed to start pairing ceremony: ' + String(err), type: 'error' });
    } finally {
      setIsLoading(false);
    }
  };

  const handleDecidePairing = async (sessionId: string, approved: boolean) => {
    try {
      await apiService.decidePairing(sessionId, approved);
      setActionMessage({
        text: approved ? 'Device paired and authorized successfully!' : 'Pairing request rejected.',
        type: approved ? 'success' : 'error',
      });
      setIsPairingModalOpen(false);
      setPairingSession(null);
      await loadData();
    } catch (err) {
      setActionMessage({ text: 'Failed processing decision: ' + String(err), type: 'error' });
    }
  };

  const handleRevokeDevice = async (deviceId: string, name: string) => {
    if (!window.confirm(`Are you sure you want to revoke access for "${name}"? This device will immediately lose all synchronization and remote control access.`)) {
      return;
    }
    try {
      await apiService.revokePairedDevice(deviceId);
      setActionMessage({ text: `Revoked access for ${name}.`, type: 'success' });
      await loadData();
    } catch (err) {
      setActionMessage({ text: 'Failed to revoke device: ' + String(err), type: 'error' });
    }
  };

  const copyPairingCode = () => {
    if (!pairingSession) return;
    navigator.clipboard.writeText(pairingSession.session_code);
    setCopiedCode(true);
    setTimeout(() => setCopiedCode(false), 2000);
  };

  // Render a genuine, scannable ISO/IEC 18004 QR SVG directly from the cryptographic payload
  const renderAuthenticQrCode = (payload: string) => {
    try {
      const qr = QRCode.create(payload, { errorCorrectionLevel: 'M' });
      const size = qr.modules.size;
      const data = qr.modules.data;
      const quietZone = 2;
      const totalSize = size + quietZone * 2;
      const rects: React.ReactNode[] = [];
      for (let r = 0; r < size; r += 1) {
        for (let c = 0; c < size; c += 1) {
          if (data[r * size + c]) {
            rects.push(
              <rect
                key={`${r}-${c}`}
                x={c + quietZone}
                y={r + quietZone}
                width={1}
                height={1}
                fill="#0f172a"
              />
            );
          }
        }
      }
      return (
        <div className="relative p-3 bg-white rounded-xl shadow-xl border border-slate-700 flex flex-col items-center justify-center">
          <svg viewBox={`0 0 ${totalSize} ${totalSize}`} className="w-48 h-48" shapeRendering="crispEdges">
            <rect x={0} y={0} width={totalSize} height={totalSize} fill="#ffffff" />
            {rects}
          </svg>
          <span className="text-[10px] text-slate-600 font-mono mt-1 font-semibold">
            HEVIKA CRYPTOGRAPHIC QR
          </span>
        </div>
      );
    } catch {
      return (
        <div className="p-4 rounded-xl bg-rose-950/40 border border-rose-700 text-xs text-rose-300 font-mono">
          Unable to encode QR payload. Use the 6-digit linking code below.
        </div>
      );
    }
  };

  const handleCancelPairingModal = async () => {
    if (pairingSession) {
      try {
        await apiService.cancelPairingCeremony(pairingSession.session_id);
      } catch {
        // Session may already be approved or expired
      }
    }
    setIsPairingModalOpen(false);
    setPairingSession(null);
    await loadData();
  };

  return (
    <div className="flex-1 overflow-y-auto p-8 space-y-8 bg-[#07090e] text-slate-200">
      {/* Top Header */}
      <div className="flex flex-col md:flex-row justify-between items-start md:items-center gap-4 border-b border-slate-800/80 pb-6">
        <div>
          <div className="flex items-center gap-3">
            <div className="p-2.5 rounded-xl bg-cyan-950/40 border border-cyan-800/60 text-cyan-400">
              <Smartphone className="w-6 h-6" />
            </div>
            <div>
              <h1 className="text-2xl font-bold tracking-tight text-white flex items-center gap-2">
                Companion Devices & Mobile
                <span className="text-xs font-mono px-2 py-0.5 rounded bg-cyan-950/60 border border-cyan-800/50 text-cyan-400 font-normal">
                  Phase 9 Ecosystem
                </span>
              </h1>
              <p className="text-sm text-slate-400 mt-0.5">
                Manage authorized Android devices, delta synchronization, and remote workflow control.
              </p>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-3">
          <button
            onClick={loadData}
            disabled={isLoading}
            className="p-2.5 rounded-xl bg-slate-900 border border-slate-800 text-slate-300 hover:text-white hover:border-slate-700 transition"
            title="Refresh devices"
          >
            <RefreshCw className={`w-4 h-4 ${isLoading ? 'animate-spin' : ''}`} />
          </button>
          <button
            onClick={handleStartPairing}
            className="flex items-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 text-white font-medium text-sm hover:from-cyan-400 hover:to-blue-500 shadow-lg shadow-cyan-950/50 transition border border-cyan-400/30"
          >
            <QrCode className="w-4 h-4" />
            <span>Pair Android Device</span>
          </button>
        </div>
      </div>

      {/* Action Notification Message */}
      {actionMessage && (
        <div
          className={`p-4 rounded-xl border flex items-center justify-between ${
            actionMessage.type === 'success'
              ? 'bg-emerald-950/30 border-emerald-800/60 text-emerald-300'
              : 'bg-rose-950/30 border-rose-800/60 text-rose-300'
          }`}
        >
          <div className="flex items-center gap-2.5 text-sm font-medium">
            {actionMessage.type === 'success' ? <CheckCircle className="w-5 h-5" /> : <AlertTriangle className="w-5 h-5" />}
            <span>{actionMessage.text}</span>
          </div>
          <button
            onClick={() => setActionMessage(null)}
            className="text-xs text-slate-400 hover:text-white transition"
          >
            Dismiss
          </button>
        </div>
      )}

      {/* Cloud Account & Owned Devices Panel */}
      <CloudAccountPanel />

      {/* Pending Incoming Approval Banner */}
      {pendingRequests.length > 0 && (
        <div className="p-6 rounded-2xl bg-gradient-to-r from-amber-950/40 via-purple-950/30 to-slate-900 border border-amber-600/40 shadow-xl space-y-4">
          <div className="flex items-center gap-2 text-amber-400 font-semibold text-base">
            <AlertTriangle className="w-5 h-5 animate-pulse" />
            <span>Incoming Mobile Connection Request</span>
          </div>
          {pendingRequests.map((req) => (
            <div
              key={req.session_id}
              className="flex flex-col md:flex-row justify-between items-start md:items-center p-4 rounded-xl bg-slate-900/90 border border-slate-800 gap-4"
            >
              <div className="flex items-center gap-3">
                <div className="p-3 rounded-lg bg-amber-500/10 text-amber-400 border border-amber-500/20">
                  <Smartphone className="w-6 h-6" />
                </div>
                <div>
                  <div className="text-white font-medium text-sm flex items-center gap-2">
                    {req.device_name}
                    <span className="text-[11px] font-mono px-1.5 py-0.2 bg-slate-800 text-slate-300 rounded">
                      {req.device_model || 'Android'}
                    </span>
                  </div>
                  <div className="text-xs text-slate-400 mt-0.5">
                    IP: <span className="font-mono text-slate-300">{req.ip_address || 'Local LAN'}</span> • Session Code:{' '}
                    <span className="font-mono text-amber-400 font-bold">{req.session_code}</span>
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-2.5 w-full md:w-auto justify-end">
                <button
                  onClick={() => handleDecidePairing(req.session_id, false)}
                  className="px-4 py-2 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white text-xs font-medium border border-slate-700 transition"
                >
                  Deny
                </button>
                <button
                  onClick={() => handleDecidePairing(req.session_id, true)}
                  className="px-4 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-500 text-white text-xs font-semibold shadow-lg shadow-emerald-950/50 transition flex items-center gap-1.5"
                >
                  <CheckCircle className="w-4 h-4" />
                  <span>Approve & Pair</span>
                </button>
              </div>
            </div>
          ))}
        </div>
      )}

      {/* KPI Overview Grid */}
      <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-xl space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Paired Devices</span>
            <Smartphone className="w-4 h-4 text-cyan-400" />
          </div>
          <div className="text-2xl font-bold text-white tracking-tight">
            {pairedDevices.filter((d) => d.status === 'active').length}
          </div>
          <div className="text-xs text-slate-500">
            Total registered: {pairedDevices.length}
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-xl space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Sync Architecture</span>
            <Wifi className="w-4 h-4 text-blue-400" />
          </div>
          <div className="text-sm font-semibold text-white tracking-tight">
            {syncStatus?.desktop_node || 'Windows 11 Master Hub'}
          </div>
          <div className="text-xs text-slate-500">
            Local LAN Zero-Trust Transport
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-xl space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Security Engine</span>
            <Lock className="w-4 h-4 text-emerald-400" />
          </div>
          <div className="text-sm font-semibold text-emerald-400 tracking-tight flex items-center gap-1.5">
            <Shield className="w-3.5 h-3.5" />
            SHA-256 Bearer Tokens
          </div>
          <div className="text-xs text-slate-500">
            Single-Use PIN & QR Challenge
          </div>
        </div>

        <div className="p-5 rounded-2xl bg-slate-900/60 border border-slate-800/80 backdrop-blur-xl space-y-2">
          <div className="flex items-center justify-between text-xs font-medium text-slate-400">
            <span>Delta Ledger</span>
            <Sparkles className="w-4 h-4 text-purple-400" />
          </div>
          <div className="text-sm font-semibold text-white tracking-tight">
            Incremental Push / Pull
          </div>
          <div className="text-xs text-slate-500">
            Last-Write-Wins Conflict Safe
          </div>
        </div>
      </div>

      {/* Paired Companion Devices List */}
      <div className="space-y-4">
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold text-white tracking-tight flex items-center gap-2">
            <span>Authorized Mobile Devices</span>
            <span className="text-xs font-mono px-2 py-0.5 rounded-full bg-slate-800 text-slate-300">
              {pairedDevices.length}
            </span>
          </h2>
        </div>

        {pairedDevices.length === 0 ? (
          <div className="p-12 rounded-2xl bg-slate-900/40 border border-slate-800/80 text-center space-y-4">
            <div className="w-16 h-16 mx-auto rounded-2xl bg-cyan-950/30 border border-cyan-800/40 flex items-center justify-center text-cyan-400">
              <Smartphone className="w-8 h-8" />
            </div>
            <div className="max-w-md mx-auto space-y-1">
              <h3 className="text-base font-semibold text-white">No Mobile Devices Paired Yet</h3>
              <p className="text-xs text-slate-400">
                Pair your Android companion phone to synchronize chat conversations, personal tasks, memories, and approve autonomous workflows on the go.
              </p>
            </div>
            <button
              onClick={handleStartPairing}
              className="inline-flex items-center gap-2 px-5 py-2.5 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-semibold text-sm transition"
            >
              <QrCode className="w-4 h-4" />
              <span>Generate Pairing Code</span>
            </button>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {pairedDevices.map((device) => {
              const isActive = device.status === 'active';
              return (
                <div
                  key={device.id}
                  className={`p-6 rounded-2xl bg-slate-900/70 border transition flex flex-col justify-between space-y-4 ${
                    isActive ? 'border-slate-800/80 hover:border-slate-700' : 'border-rose-900/30 opacity-70'
                  }`}
                >
                  <div className="flex items-start justify-between">
                    <div className="flex items-center gap-3">
                      <div
                        className={`p-3 rounded-xl border ${
                          isActive
                            ? 'bg-cyan-950/40 border-cyan-800/50 text-cyan-400'
                            : 'bg-rose-950/30 border-rose-800/40 text-rose-400'
                        }`}
                      >
                        <Smartphone className="w-6 h-6" />
                      </div>
                      <div>
                        <div className="flex items-center gap-2">
                          <h3 className="text-white font-semibold text-sm">{device.device_name}</h3>
                          <span
                            className={`text-[10px] font-mono px-2 py-0.2 rounded-full border ${
                              isActive
                                ? 'bg-emerald-950/60 border-emerald-800/60 text-emerald-400'
                                : 'bg-rose-950/60 border-rose-800/60 text-rose-400'
                            }`}
                          >
                            {isActive ? 'ACTIVE' : 'REVOKED'}
                          </span>
                        </div>
                        <div className="text-xs text-slate-400 mt-0.5">
                          {device.device_model || 'Android Phone'} • {device.os_version || 'Android'}
                        </div>
                      </div>
                    </div>

                    {isActive && (
                      <button
                        onClick={() => handleRevokeDevice(device.id, device.device_name)}
                        className="p-2 rounded-lg bg-slate-800/60 hover:bg-rose-950/60 text-slate-400 hover:text-rose-300 border border-slate-700/60 hover:border-rose-700/60 transition"
                        title="Revoke device access"
                      >
                        <Trash2 className="w-4 h-4" />
                      </button>
                    )}
                  </div>

                  <div className="grid grid-cols-2 gap-2 text-xs text-slate-400 py-2 border-y border-slate-800/60 font-mono">
                    <div>
                      <span className="text-slate-500">Paired:</span>{' '}
                      {new Date(device.paired_at).toLocaleDateString()}
                    </div>
                    <div>
                      <span className="text-slate-500">Last Seen:</span>{' '}
                      {new Date(device.last_seen_at).toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                    </div>
                    <div>
                      <span className="text-slate-500">IP:</span> {device.ip_address || 'Local LAN'}
                    </div>
                    <div>
                      <span className="text-slate-500">ID:</span> {device.id.slice(0, 8)}...
                    </div>
                  </div>

                  {/* Granted Permissions Badges */}
                  <div className="flex flex-wrap gap-1.5">
                    {Object.entries(device.permissions).map(([permKey, isGranted]) => (
                      <span
                        key={permKey}
                        className={`text-[10px] font-mono px-2 py-0.5 rounded border ${
                          isGranted
                            ? 'bg-slate-800/80 border-slate-700 text-slate-300'
                            : 'bg-slate-900 border-slate-800/60 text-slate-600 line-through'
                        }`}
                      >
                        {permKey}
                      </span>
                    ))}
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>

      {/* Pairing Modal */}
      {isPairingModalOpen && pairingSession && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/80 backdrop-blur-md">
          <div className="w-full max-w-lg p-6 rounded-3xl bg-[#0c101a] border border-cyan-800/50 shadow-2xl space-y-6">
            <div className="flex items-center justify-between pb-4 border-b border-slate-800">
              <div className="flex items-center gap-2.5">
                <div className="p-2 rounded-lg bg-cyan-950/80 border border-cyan-700/60 text-cyan-400">
                  <QrCode className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-white tracking-tight">Pair Android Companion</h3>
                  <p className="text-xs text-slate-400">Scan QR code or enter PIN in the mobile app</p>
                </div>
              </div>
              <button
                onClick={handleCancelPairingModal}
                className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-slate-800 transition"
              >
                <XCircle className="w-5 h-5" />
              </button>
            </div>

            {/* QR Section */}
            <div className="flex flex-col items-center justify-center space-y-4">
              {renderAuthenticQrCode(pairingSession.qr_payload)}

              <div className="text-center space-y-1">
                <span className="text-xs text-slate-400 font-medium">Or enter manual 6-Digit PIN:</span>
                <div className="flex items-center justify-center gap-2">
                  <div className="px-5 py-2 rounded-xl bg-slate-900 border border-cyan-800/60 font-mono text-2xl font-bold tracking-widest text-cyan-400">
                    {pairingSession.session_code}
                  </div>
                  <button
                    onClick={copyPairingCode}
                    className="p-2.5 rounded-xl bg-slate-900 hover:bg-slate-800 border border-slate-700 text-slate-300 hover:text-white transition"
                    title="Copy PIN"
                  >
                    {copiedCode ? <CheckCircle className="w-5 h-5 text-emerald-400" /> : <Copy className="w-5 h-5" />}
                  </button>
                </div>
              </div>
            </div>

            {/* Endpoints & Security info */}
            <div className="p-4 rounded-xl bg-slate-900/80 border border-slate-800/80 space-y-2 text-xs">
              <div className="flex items-center justify-between text-slate-400 font-mono">
                <span>LAN Endpoint:</span>
                <span className="text-slate-200">{pairingSession.server_urls[0] || 'http://127.0.0.1:8000'}</span>
              </div>
              <div className="flex items-center justify-between text-slate-400 font-mono">
                <span>Session Expires In:</span>
                <span className={`font-bold ${timeRemaining < 60 ? 'text-rose-400 animate-pulse' : 'text-amber-400'}`}>
                  {Math.floor(timeRemaining / 60)}:{(timeRemaining % 60).toString().padStart(2, '0')}
                </span>
              </div>
            </div>

            <div className="flex items-center justify-between pt-2">
              <span className="text-xs text-slate-500 flex items-center gap-1.5">
                <Lock className="w-3.5 h-3.5 text-cyan-400" />
                Zero-Trust Cryptographic Pairing Ceremony
              </span>
              <button
                onClick={handleCancelPairingModal}
                className="px-4 py-2 rounded-xl bg-rose-950/60 hover:bg-rose-900/70 border border-rose-800/50 text-rose-200 text-xs font-semibold transition"
              >
                Cancel Request
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
