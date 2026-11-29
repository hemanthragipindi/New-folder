import React, { useState, useEffect, useCallback } from 'react';
import {
  ShieldCheck,
  Shield,
  Lock,
  AlertTriangle,
  CheckCircle2,
  RefreshCw,
  X,
} from 'lucide-react';
import { SectionHeader } from '../components/SectionHeader';
import { apiService } from '../services/api';
import { PermissionItem } from '../types';

export const PermissionsPage: React.FC = () => {
  const [permissions, setPermissions] = useState<PermissionItem[]>([]);
  const [isLoading, setIsLoading] = useState<boolean>(true);
  const [updatingKey, setUpdatingKey] = useState<string | null>(null);
  const [feedback, setFeedback] = useState<{ type: 'success' | 'error'; message: string } | null>(null);

  const loadPermissions = useCallback(async () => {
    setIsLoading(true);
    try {
      const data = await apiService.getPermissions();
      setPermissions(data);
    } catch (err: unknown) {
      console.error('Failed to load permissions:', err);
    } finally {
      setIsLoading(false);
    }
  }, []);

  useEffect(() => {
    loadPermissions();
  }, [loadPermissions]);

  const handleTogglePermission = async (perm: PermissionItem) => {
    setUpdatingKey(perm.permission_key);
    setFeedback(null);
    try {
      const updated = await apiService.updatePermission(perm.permission_key, !perm.is_enabled);
      setPermissions((prev) =>
        prev.map((p) => (p.permission_key === perm.permission_key ? updated : p))
      );
      setFeedback({
        type: 'success',
        message: `Updated '${perm.display_name}' to ${updated.is_enabled ? 'ENABLED' : 'DISABLED'}.`,
      });
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : String(err);
      setFeedback({ type: 'error', message: `Permission update failed: ${msg}` });
    } finally {
      setUpdatingKey(null);
    }
  };

  const securityInvariants = [
    {
      name: 'Administrator Elevation (UAC)',
      desc: 'Executing commands with Windows administrative privileges',
      status: 'NEVER REQUESTED',
      badge: 'STRICT ZERO ADMIN',
    },
    {
      name: 'Arbitrary Shell Execution',
      desc: 'Executing unvalidated bash or powershell strings',
      status: 'PROHIBITED',
      badge: 'STRICT POLICY',
    },
    {
      name: 'Network Inbound Access',
      desc: 'Listening on public network interfaces (0.0.0.0)',
      status: 'RESTRICTED TO LOCALHOST (127.0.0.1)',
      badge: 'LOCAL ONLY',
    },
    {
      name: 'Symbolic Link Sandbox Traversal',
      desc: 'Accessing paths outside approved user directories via symlinks or junctions',
      status: 'STRICTLY DENIED',
      badge: 'SANDBOXED',
    },
  ];

  return (
    <div className="space-y-6 animate-fadeIn">
      <SectionHeader
        icon={ShieldCheck}
        title="Permissions & Security"
        subtitle="Granular security controls, privilege isolation, and privacy governance"
      />

      {feedback && (
        <div
          className={`p-4 rounded-xl flex items-center justify-between border ${
            feedback.type === 'success'
              ? 'bg-emerald-950/40 border-emerald-800 text-emerald-200'
              : 'bg-rose-950/40 border-rose-800 text-rose-200'
          }`}
        >
          <div className="flex items-center gap-3 text-sm">
            {feedback.type === 'success' ? (
              <CheckCircle2 className="w-5 h-5 text-emerald-400 shrink-0" />
            ) : (
              <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
            )}
            <span>{feedback.message}</span>
          </div>
          <button
            onClick={() => setFeedback(null)}
            className="p-1 hover:bg-white/10 rounded-lg text-slate-400 hover:text-white"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Dynamic Configurable Permissions */}
        <div className="lg:col-span-2 space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800/80 space-y-4">
            <div className="flex items-center justify-between pb-3 border-b border-slate-800">
              <h4 className="text-sm font-semibold text-white flex items-center gap-2">
                <Shield className="w-4 h-4 text-cyan-400" /> User-Configurable System Permissions
              </h4>
              <button
                onClick={loadPermissions}
                disabled={isLoading}
                className="p-2 rounded-xl bg-slate-900 border border-slate-800 text-slate-400 hover:text-white transition-colors"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${isLoading ? 'animate-spin text-cyan-400' : ''}`} />
              </button>
            </div>

            {isLoading ? (
              <div className="p-12 text-center space-y-2 font-mono text-xs text-slate-400">
                <RefreshCw className="w-6 h-6 text-cyan-400 animate-spin mx-auto" />
                <p>Loading security permissions from SQLite...</p>
              </div>
            ) : (
              <div className="space-y-3">
                {permissions.map((perm) => (
                  <div
                    key={perm.permission_key}
                    className="p-4 rounded-xl bg-slate-900/60 border border-slate-800 flex items-start justify-between gap-4 transition-colors"
                  >
                    <div className="space-y-1">
                      <div className="flex items-center gap-2">
                        <span className="font-semibold text-sm text-white">{perm.display_name}</span>
                        <span className="text-[10px] font-mono text-cyan-400 bg-cyan-950/60 border border-cyan-800/60 px-2 py-0.5 rounded">
                          {perm.permission_key}
                        </span>
                      </div>
                      <p className="text-xs text-slate-400 leading-relaxed">{perm.description}</p>
                      <span className="text-[10px] font-mono text-slate-500 block">
                        Last modified: {new Date(perm.updated_at).toLocaleString()}
                      </span>
                    </div>

                    <button
                      onClick={() => handleTogglePermission(perm)}
                      disabled={updatingKey === perm.permission_key}
                      className={`relative inline-flex h-6 w-11 shrink-0 cursor-pointer rounded-full border-2 border-transparent transition-colors duration-200 ease-in-out focus:outline-none ${
                        perm.is_enabled ? 'bg-cyan-500' : 'bg-slate-700'
                      } ${updatingKey === perm.permission_key ? 'opacity-50' : ''}`}
                    >
                      <span
                        className={`pointer-events-none inline-block h-5 w-5 transform rounded-full bg-white shadow-lg ring-0 transition duration-200 ease-in-out ${
                          perm.is_enabled ? 'translate-x-5' : 'translate-x-0'
                        }`}
                      />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>

        {/* Security Invariants & Policy Sidebar */}
        <div className="space-y-6">
          <div className="hevika-glass rounded-2xl p-6 border-slate-800 space-y-4">
            <h4 className="text-sm font-semibold text-white flex items-center gap-2 pb-3 border-b border-slate-800">
              <Lock className="w-4 h-4 text-cyan-400" /> Non-Negotiable Security Invariants
            </h4>

            <div className="space-y-3">
              {securityInvariants.map((item, idx) => (
                <div key={idx} className="p-3 rounded-xl bg-slate-900/40 border border-slate-800/80 space-y-1">
                  <div className="flex items-center justify-between">
                    <span className="font-semibold text-xs text-slate-200">{item.name}</span>
                    <span className="px-1.5 py-0.5 rounded bg-emerald-950/80 border border-emerald-800 text-emerald-300 text-[9px] font-mono font-bold">
                      {item.badge}
                    </span>
                  </div>
                  <p className="text-[11px] text-slate-400">{item.desc}</p>
                  <span className="text-[10px] font-mono text-cyan-400 block pt-0.5">{item.status}</span>
                </div>
              ))}
            </div>

            <div className="pt-3 border-t border-slate-800 text-[11px] font-mono text-slate-500 flex items-center gap-2">
              <Shield className="w-4 h-4 text-emerald-400 shrink-0" />
              <span>Security rules enforced at kernel and database layers.</span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
};
