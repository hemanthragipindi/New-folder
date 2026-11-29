import React, { useState, useEffect, useCallback } from 'react';
import {
  Bell,
  History,
  CheckCircle2,
  AlertTriangle,
  Clock,
  Shield,
  Trash2,
  CheckCheck,
  Send,
  Eye,
  X,
  RefreshCw,
  Filter,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import { ActionAuditItem, NotificationItem, SystemNotificationListenerStatus } from '../types';

export const ActivityPage: React.FC = () => {
  const [activeTab, setActiveTab] = useState<'notifications' | 'audit'>('notifications');

  // Notifications State
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadOnly, setUnreadOnly] = useState<boolean>(false);
  const [listenerStatus, setListenerStatus] = useState<SystemNotificationListenerStatus | null>(null);
  const [isLoadingNotifs, setIsLoadingNotifs] = useState<boolean>(true);

  // Send Test Notification Modal
  const [showSendModal, setShowSendModal] = useState<boolean>(false);
  const [testTitle, setTestTitle] = useState<string>('HEVIKA Desktop Alert');
  const [testMessage, setTestMessage] = useState<string>('Native Windows toast intelligence is active.');
  const [testType, setTestType] = useState<'info' | 'warning' | 'error' | 'success'>('info');
  const [isSending, setIsSending] = useState<boolean>(false);

  // Audit History State
  const [auditLogs, setAuditLogs] = useState<ActionAuditItem[]>([]);
  const [statusFilter, setStatusFilter] = useState<string>('');
  const [isLoadingAudit, setIsLoadingAudit] = useState<boolean>(true);
  const [selectedAuditLog, setSelectedAuditLog] = useState<ActionAuditItem | null>(null);

  // Feedback Banner
  const [banner, setBanner] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  // Load Notifications
  const loadNotifications = useCallback(async () => {
    setIsLoadingNotifs(true);
    try {
      const [notifs, listener] = await Promise.all([
        apiService.getNotifications(60, unreadOnly),
        apiService.getListenerStatus().catch(() => null),
      ]);
      setNotifications(notifs);
      setListenerStatus(listener);
    } catch (err: unknown) {
      console.error('Failed to load notifications:', err);
    } finally {
      setIsLoadingNotifs(false);
    }
  }, [unreadOnly]);

  // Load Audit Trail
  const loadAuditHistory = useCallback(async () => {
    setIsLoadingAudit(true);
    try {
      const logs = await apiService.getActionHistory(60, statusFilter || undefined);
      setAuditLogs(logs);
    } catch (err: unknown) {
      console.error('Failed to load action audit history:', err);
    } finally {
      setIsLoadingAudit(false);
    }
  }, [statusFilter]);

  useEffect(() => {
    if (activeTab === 'notifications') {
      loadNotifications();
    } else {
      loadAuditHistory();
    }
  }, [activeTab, loadNotifications, loadAuditHistory]);

  const handleSendTestNotification = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!testTitle.trim() || !testMessage.trim()) return;

    setIsSending(true);
    setBanner(null);
    try {
      const res = await apiService.sendNotification({
        title: testTitle.trim(),
        message: testMessage.trim(),
        type: testType,
        source: 'ActivityConsole',
      });
      setBanner({ type: 'success', message: res.message });
      setShowSendModal(false);
      loadNotifications();
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setBanner({ type: 'error', message: `Failed to dispatch notification: ${msg}` });
    } finally {
      setIsSending(false);
    }
  };

  const handleMarkRead = async (id: string) => {
    try {
      await apiService.markNotificationRead(id);
      setNotifications((prev) =>
        prev.map((n) => (n.id === id ? { ...n, is_read: true } : n))
      );
    } catch (err) {
      console.error('Failed to mark read:', err);
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await apiService.markAllNotificationsRead();
      setNotifications((prev) => prev.map((n) => ({ ...n, is_read: true })));
      setBanner({ type: 'success', message: 'All notifications marked as read.' });
    } catch (err) {
      console.error('Failed to mark all read:', err);
    }
  };

  const handleDeleteNotification = async (id: string) => {
    try {
      await apiService.deleteNotification(id);
      setNotifications((prev) => prev.filter((n) => n.id !== id));
    } catch (err) {
      console.error('Failed to delete notification:', err);
    }
  };

  const handleClearAllNotifications = async () => {
    if (!window.confirm('Clear all stored notification history?')) return;
    try {
      await apiService.clearAllNotifications();
      setNotifications([]);
      setBanner({ type: 'success', message: 'Notification history cleared.' });
    } catch (err) {
      console.error('Failed to clear notifications:', err);
    }
  };

  const getStatusBadge = (status: string) => {
    switch (status) {
      case 'EXECUTED':
        return <span className="px-2 py-0.5 rounded bg-emerald-950/80 border border-emerald-800 text-emerald-300 text-[10px] font-bold">EXECUTED</span>;
      case 'FAILED':
        return <span className="px-2 py-0.5 rounded bg-rose-950/80 border border-rose-800 text-rose-300 text-[10px] font-bold">FAILED</span>;
      case 'REJECTED':
        return <span className="px-2 py-0.5 rounded bg-amber-950/80 border border-amber-800 text-amber-300 text-[10px] font-bold">REJECTED</span>;
      case 'PENDING_CONFIRMATION':
        return <span className="px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-800 text-cyan-300 text-[10px] font-bold">AWAITING CONFIRMATION</span>;
      default:
        return <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-400 text-[10px] font-bold">{status}</span>;
    }
  };

  const getNotifTypeBadge = (type: string) => {
    switch (type) {
      case 'error':
        return <span className="px-2 py-0.5 rounded bg-rose-950/80 border border-rose-800 text-rose-300 text-[10px] uppercase font-bold">ERROR</span>;
      case 'warning':
        return <span className="px-2 py-0.5 rounded bg-amber-950/80 border border-amber-800 text-amber-300 text-[10px] uppercase font-bold">WARNING</span>;
      case 'success':
        return <span className="px-2 py-0.5 rounded bg-emerald-950/80 border border-emerald-800 text-emerald-300 text-[10px] uppercase font-bold">SUCCESS</span>;
      default:
        return <span className="px-2 py-0.5 rounded bg-cyan-950/80 border border-cyan-800 text-cyan-300 text-[10px] uppercase font-bold">INFO</span>;
    }
  };

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={History}
        title="Activity & Notification Center"
        subtitle="Persistent Windows notifications, desktop action audit trail, and security event logs"
      />

      {/* Banner */}
      {banner && (
        <div
          className={`p-4 rounded-xl flex items-center justify-between border ${
            banner.type === 'success'
              ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
              : 'bg-rose-950/40 border-rose-800 text-rose-200'
          }`}
        >
          <div className="flex items-center gap-3 text-sm">
            {banner.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
            ) : (
              <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
            )}
            <span>{banner.message}</span>
          </div>
          <button
            onClick={() => setBanner(null)}
            className="p-1 hover:bg-white/10 rounded-lg text-slate-400 hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Primary Tab Switcher */}
      <div className="flex items-center gap-2 border-b border-slate-800 pb-2">
        <button
          onClick={() => setActiveTab('notifications')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono font-semibold transition-colors ${
            activeTab === 'notifications'
              ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
              : 'bg-slate-900/50 text-slate-400 hover:text-white'
          }`}
        >
          <Bell className="w-4 h-4" />
          <span>Notification Center</span>
          {notifications.filter((n) => !n.is_read).length > 0 && (
            <span className="w-2 h-2 rounded-full bg-cyan-400 animate-pulse" />
          )}
        </button>

        <button
          onClick={() => setActiveTab('audit')}
          className={`flex items-center gap-2 px-4 py-2 rounded-xl text-xs font-mono font-semibold transition-colors ${
            activeTab === 'audit'
              ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40'
              : 'bg-slate-900/50 text-slate-400 hover:text-white'
          }`}
        >
          <History className="w-4 h-4" />
          <span>Automation Audit Trail</span>
        </button>
      </div>

      {/* TAB 1: NOTIFICATION CENTER */}
      {activeTab === 'notifications' && (
        <div className="space-y-4">
          {/* Controls Bar */}
          <div className="hevika-glass rounded-2xl p-4 border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <button
                onClick={() => setUnreadOnly((prev) => !prev)}
                className={`px-3 py-1.5 rounded-xl text-xs font-mono font-semibold border transition-colors ${
                  unreadOnly
                    ? 'bg-cyan-600/30 border-cyan-500 text-cyan-300'
                    : 'bg-slate-900 border-slate-800 text-slate-400 hover:text-white'
                }`}
              >
                {unreadOnly ? 'Showing Unread Only' : 'Showing All Notifications'}
              </button>
              <button
                onClick={loadNotifications}
                disabled={isLoadingNotifs}
                className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-white transition-colors"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isLoadingNotifs ? 'animate-spin text-cyan-400' : ''}`} />
              </button>
            </div>

            <div className="flex items-center gap-2">
              <button
                onClick={handleMarkAllRead}
                disabled={notifications.length === 0}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-300 text-xs font-mono transition-colors disabled:opacity-50"
              >
                <CheckCheck className="w-3.5 h-3.5 text-cyan-400" />
                <span>Mark All Read</span>
              </button>
              <button
                onClick={handleClearAllNotifications}
                disabled={notifications.length === 0}
                className="flex items-center gap-1.5 px-3 py-1.5 rounded-xl bg-slate-900 border border-slate-800 hover:bg-rose-950/40 text-slate-400 hover:text-rose-300 text-xs font-mono transition-colors disabled:opacity-50"
              >
                <Trash2 className="w-3.5 h-3.5 text-rose-400" />
                <span>Clear All</span>
              </button>
              <button
                onClick={() => setShowSendModal(true)}
                className="flex items-center gap-1.5 px-3.5 py-1.5 rounded-xl bg-cyan-600/20 border border-cyan-500/40 hover:bg-cyan-600/30 text-cyan-300 text-xs font-mono font-semibold transition-colors"
              >
                <Send className="w-3.5 h-3.5" />
                <span>Send Toast</span>
              </button>
            </div>
          </div>

          {/* Listener Privacy Status Banner */}
          {listenerStatus && (
            <div className="p-3.5 rounded-xl bg-slate-900/60 border border-slate-800 flex items-start gap-3 text-xs font-mono">
              <Shield className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
              <div className="space-y-0.5 text-slate-300">
                <span className="font-semibold text-white">Windows Notification Listener: </span>
                <span>{listenerStatus.status_message}</span>
              </div>
            </div>
          )}

          {/* Notifications List */}
          <div className="hevika-glass rounded-2xl border-slate-800/80 overflow-hidden">
            {isLoadingNotifs ? (
              <div className="p-12 text-center space-y-3 font-mono text-xs text-slate-400">
                <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto" />
                <p>Loading notification history from SQLite...</p>
              </div>
            ) : notifications.length === 0 ? (
              <div className="p-12 text-center space-y-2">
                <Bell className="w-8 h-8 text-slate-600 mx-auto" />
                <p className="text-sm font-semibold text-slate-300">No notifications found</p>
                <p className="text-xs text-slate-500">
                  {unreadOnly ? 'All notifications have been marked as read.' : 'Your notification log is clear.'}
                </p>
              </div>
            ) : (
              <div className="divide-y divide-slate-800/60">
                {notifications.map((notif) => (
                  <div
                    key={notif.id}
                    className={`p-4 flex items-start justify-between gap-4 transition-colors ${
                      notif.is_read ? 'hover:bg-slate-900/30 opacity-75' : 'bg-cyan-950/10 hover:bg-cyan-950/20'
                    }`}
                  >
                    <div className="space-y-1.5 flex-1 min-w-0">
                      <div className="flex items-center gap-2 flex-wrap">
                        {!notif.is_read && (
                          <span className="w-2 h-2 rounded-full bg-cyan-400 shrink-0" />
                        )}
                        <span className="text-sm font-semibold text-white truncate">{notif.title}</span>
                        {getNotifTypeBadge(notif.type)}
                        <span className="text-[11px] font-mono text-slate-500">
                          via {notif.source}
                        </span>
                      </div>
                      <p className="text-xs text-slate-300 whitespace-pre-wrap leading-relaxed">
                        {notif.message}
                      </p>
                      <div className="flex items-center gap-1.5 text-[10px] font-mono text-slate-500 pt-1">
                        <Clock className="w-3 h-3" />
                        <span>{new Date(notif.created_at).toLocaleString()}</span>
                      </div>
                    </div>

                    <div className="flex items-center gap-1.5 shrink-0">
                      {!notif.is_read && (
                        <button
                          onClick={() => handleMarkRead(notif.id)}
                          title="Mark Read"
                          className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:bg-slate-800 text-slate-400 hover:text-cyan-300 text-xs transition-colors"
                        >
                          <CheckCircle2 className="w-3.5 h-3.5" />
                        </button>
                      )}
                      <button
                        onClick={() => handleDeleteNotification(notif.id)}
                        title="Delete"
                        className="p-1.5 rounded-lg bg-slate-900 border border-slate-800 hover:bg-rose-950/50 text-slate-400 hover:text-rose-300 text-xs transition-colors"
                      >
                        <Trash2 className="w-3.5 h-3.5" />
                      </button>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {/* TAB 2: AUTOMATION AUDIT TRAIL */}
      {activeTab === 'audit' && (
        <div className="space-y-4">
          {/* Controls Bar */}
          <div className="hevika-glass rounded-2xl p-4 border-slate-800/80 flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-2">
              <span className="text-xs font-mono text-slate-400 flex items-center gap-1">
                <Filter className="w-3.5 h-3.5 text-slate-400" /> Status:
              </span>
              {['', 'EXECUTED', 'FAILED', 'REJECTED', 'PENDING_CONFIRMATION'].map((st) => (
                <button
                  key={st}
                  onClick={() => setStatusFilter(st)}
                  className={`px-2.5 py-1 rounded-lg text-xs font-mono transition-colors ${
                    statusFilter === st
                      ? 'bg-cyan-500/20 text-cyan-300 border border-cyan-500/40 font-semibold'
                      : 'bg-slate-900 text-slate-400 border border-slate-800 hover:text-white'
                  }`}
                >
                  {st || 'All Actions'}
                </button>
              ))}
            </div>

            <button
              onClick={loadAuditHistory}
              disabled={isLoadingAudit}
              className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-white transition-colors"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isLoadingAudit ? 'animate-spin text-cyan-400' : ''}`} />
            </button>
          </div>

          {/* Audit Trail Table */}
          <div className="hevika-glass rounded-2xl border-slate-800/80 overflow-hidden">
            {isLoadingAudit ? (
              <div className="p-12 text-center space-y-3 font-mono text-xs text-slate-400">
                <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto" />
                <p>Loading immutable action audit log from SQLite...</p>
              </div>
            ) : auditLogs.length === 0 ? (
              <div className="p-12 text-center space-y-2">
                <History className="w-8 h-8 text-slate-600 mx-auto" />
                <p className="text-sm font-semibold text-slate-300">No audit records found</p>
                <p className="text-xs text-slate-500">Every executed desktop action is permanently logged here.</p>
              </div>
            ) : (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-xs font-mono">
                  <thead>
                    <tr className="border-b border-slate-800 text-slate-400 bg-slate-900/40">
                      <th className="py-3 px-4">Action</th>
                      <th className="py-3 px-4">Status</th>
                      <th className="py-3 px-4">Gated / Confirmed</th>
                      <th className="py-3 px-4">Parameters</th>
                      <th className="py-3 px-4">Timestamp</th>
                      <th className="py-3 px-4 text-right">Inspect</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/60 text-slate-300">
                    {auditLogs.map((log) => (
                      <tr key={log.id} className="hover:bg-slate-900/40 transition-colors">
                        <td className="py-3 px-4">
                          <span className="font-bold text-white uppercase">{log.action_type}</span>
                          <span className="block text-[10px] text-slate-500 truncate max-w-xs">{log.id}</span>
                        </td>
                        <td className="py-3 px-4">{getStatusBadge(log.status)}</td>
                        <td className="py-3 px-4">
                          {log.requires_confirmation ? (
                            log.is_confirmed ? (
                              <span className="text-emerald-400 text-[10px] flex items-center gap-1">
                                <CheckCircle2 className="w-3 h-3" /> Confirmed
                              </span>
                            ) : (
                              <span className="text-amber-400 text-[10px] flex items-center gap-1">
                                <AlertTriangle className="w-3 h-3" /> Required
                              </span>
                            )
                          ) : (
                            <span className="text-slate-500 text-[10px]">Direct</span>
                          )}
                        </td>
                        <td className="py-3 px-4 text-slate-400 max-w-xs truncate" title={log.parameters_json}>
                          {log.parameters_json}
                        </td>
                        <td className="py-3 px-4 text-slate-400 whitespace-nowrap">
                          {new Date(log.created_at).toLocaleTimeString()}
                        </td>
                        <td className="py-3 px-4 text-right">
                          <button
                            onClick={() => setSelectedAuditLog(log)}
                            className="p-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-300 hover:text-white transition-colors"
                          >
                            <Eye className="w-3.5 h-3.5 text-cyan-400" />
                          </button>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Send Test Notification Modal */}
      {showSendModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/70 backdrop-blur-sm animate-fadeIn">
          <div className="hevika-glass border-slate-800 rounded-2xl max-w-md w-full p-6 shadow-2xl space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <div className="flex items-center gap-2">
                <Bell className="w-5 h-5 text-cyan-400" />
                <h3 className="text-base font-semibold text-white">Send Windows Toast Alert</h3>
              </div>
              <button
                onClick={() => setShowSendModal(false)}
                className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
              >
                <X className="w-4 h-4" />
              </button>
            </div>

            <form onSubmit={handleSendTestNotification} className="space-y-4">
              <div>
                <label className="block text-xs font-mono text-slate-400 mb-1.5">Notification Title</label>
                <input
                  type="text"
                  value={testTitle}
                  onChange={(e) => setTestTitle(e.target.value)}
                  maxLength={120}
                  required
                  className="w-full py-2 px-3 bg-slate-900 border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50 font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-400 mb-1.5">Message Body</label>
                <textarea
                  value={testMessage}
                  onChange={(e) => setTestMessage(e.target.value)}
                  maxLength={1000}
                  rows={3}
                  required
                  className="w-full py-2 px-3 bg-slate-900 border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50 font-mono"
                />
              </div>

              <div>
                <label className="block text-xs font-mono text-slate-400 mb-1.5">Severity Type</label>
                <select
                  value={testType}
                  onChange={(e) => setTestType(e.target.value as any)}
                  className="w-full py-2 px-3 bg-slate-900 border border-slate-800 rounded-xl text-sm text-slate-200 focus:outline-none focus:border-cyan-500/50 font-mono"
                >
                  <option value="info">Info</option>
                  <option value="success">Success</option>
                  <option value="warning">Warning</option>
                  <option value="error">Error</option>
                </select>
              </div>

              <div className="flex items-center justify-end gap-3 pt-2">
                <button
                  type="button"
                  onClick={() => setShowSendModal(false)}
                  disabled={isSending}
                  className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold"
                >
                  Cancel
                </button>
                <button
                  type="submit"
                  disabled={isSending}
                  className="px-4 py-2 rounded-xl bg-cyan-600 hover:bg-cyan-500 text-white text-xs font-semibold flex items-center gap-1.5"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>{isSending ? 'Dispatching...' : 'Dispatch Toast'}</span>
                </button>
              </div>
            </form>
          </div>
        </div>
      )}

      {/* Inspect Audit Log Modal */}
      {selectedAuditLog && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-black/75 backdrop-blur-sm animate-fadeIn">
          <div className="hevika-glass border-slate-800 rounded-2xl max-w-2xl w-full p-6 shadow-2xl space-y-4 max-h-[85vh] flex flex-col">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800 shrink-0">
              <div className="flex items-center gap-2">
                <History className="w-5 h-5 text-cyan-400" />
                <div>
                  <h3 className="text-base font-semibold text-white">
                    Audit Log: {selectedAuditLog.action_type.toUpperCase()}
                  </h3>
                  <span className="text-[10px] text-slate-400 font-mono">{selectedAuditLog.id}</span>
                </div>
              </div>
              <button
                onClick={() => setSelectedAuditLog(null)}
                className="text-slate-400 hover:text-white p-1 rounded-lg hover:bg-slate-800"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            <div className="space-y-3 flex-1 overflow-y-auto font-mono text-xs">
              <div className="flex items-center justify-between p-3 rounded-xl bg-slate-900 border border-slate-800">
                <span className="text-slate-400">Execution Status:</span>
                {getStatusBadge(selectedAuditLog.status)}
              </div>

              <div>
                <span className="text-slate-400 block mb-1">Parameters (JSON):</span>
                <pre className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-slate-200 overflow-x-auto">
                  {selectedAuditLog.parameters_json}
                </pre>
              </div>

              {selectedAuditLog.result_json && (
                <div>
                  <span className="text-slate-400 block mb-1">Execution Result:</span>
                  <pre className="p-3 rounded-xl bg-slate-950 border border-slate-800 text-emerald-300 overflow-x-auto">
                    {selectedAuditLog.result_json}
                  </pre>
                </div>
              )}

              {selectedAuditLog.error_details && (
                <div>
                  <span className="text-slate-400 block mb-1">Error / Rejection Details:</span>
                  <div className="p-3 rounded-xl bg-rose-950/40 border border-rose-800 text-rose-300">
                    {selectedAuditLog.error_details}
                  </div>
                </div>
              )}
            </div>

            <div className="pt-3 border-t border-slate-800 flex justify-end shrink-0">
              <button
                onClick={() => setSelectedAuditLog(null)}
                className="px-4 py-2 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold"
              >
                Close
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
