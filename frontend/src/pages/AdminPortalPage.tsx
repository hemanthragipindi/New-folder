import React, { useCallback, useEffect, useMemo, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  ArrowLeft,
  CheckCircle2,
  Copy,
  Download,
  KeyRound,
  Laptop,
  LayoutDashboard,
  Lock,
  LogOut,
  RefreshCw,
  Search,
  Settings,
  Shield,
  ShieldAlert,
  ShieldCheck,
  Smartphone,
  Sparkles,
  Ticket,
  Trash2,
  UserCheck,
  Users,
} from 'lucide-react';
import {
  AccessCodePurpose,
  AdminAccessCodeItem,
  AdminAccountRow,
  adminApi,
  AdminApiError,
  AdminAuditLogItem,
  AdminDashboardData,
  AdminDeviceItem,
  AdminEntitlementItem,
  AdminRedemptionItem,
  AdminRole,
  AdminUserContext,
  AdminUserSummary,
  CreatedPlaintextAccessCode,
  hasAdminPermission,
  RbacMatrixRow,
} from '../services/adminApi';
import { resolveCloudApiBaseUrl } from '../services/api';

type AdminTab =
  | 'overview'
  | 'users'
  | 'devices'
  | 'codes'
  | 'redemptions'
  | 'entitlements'
  | 'audit'
  | 'health'
  | 'settings';

interface AdminPortalPageProps {
  onExitToPortal?: () => void;
}

const ADMIN_NAV_TABS: Array<{
  id: AdminTab;
  label: string;
  permission: string;
  icon: React.ComponentType<{ className?: string }>;
}> = [
  { id: 'overview', label: 'Overview', permission: 'dashboard:view', icon: LayoutDashboard },
  { id: 'users', label: 'Users', permission: 'users:view', icon: Users },
  { id: 'devices', label: 'Devices', permission: 'devices:view', icon: Laptop },
  { id: 'codes', label: 'Access Codes', permission: 'codes:view', icon: Ticket },
  { id: 'redemptions', label: 'Redemptions', permission: 'codes:view', icon: CheckCircle2 },
  { id: 'entitlements', label: 'Entitlements', permission: 'users:view', icon: Sparkles },
  { id: 'audit', label: 'Audit Logs', permission: 'audit:view', icon: Activity },
  { id: 'health', label: 'System Health', permission: 'dashboard:view', icon: ShieldCheck },
  { id: 'settings', label: 'Settings', permission: 'dashboard:view', icon: Settings },
];

export function filterVisibleAdminTabs(admin: AdminUserContext | null) {
  return ADMIN_NAV_TABS.filter((tab) => hasAdminPermission(admin, tab.permission));
}

function StatusBadge({ status }: { status: string }) {
  const s = (status || '').toLowerCase();
  const cls =
    s === 'active' || s === 'redeemed' || s === 'unused'
      ? 'bg-emerald-950/60 text-emerald-300 border-emerald-700/50'
      : s === 'active_partial'
      ? 'bg-cyan-950/60 text-cyan-300 border-cyan-700/50'
      : s === 'suspended' || s === 'expired'
      ? 'bg-amber-950/60 text-amber-300 border-amber-700/50'
      : 'bg-rose-950/60 text-rose-300 border-rose-700/50';
  return (
    <span className={`px-2 py-0.5 rounded-full text-[11px] font-mono border ${cls}`}>
      {status}
    </span>
  );
}

export const AdminPortalPage: React.FC<AdminPortalPageProps> = ({ onExitToPortal }) => {
  const [admin, setAdmin] = useState<AdminUserContext | null>(adminApi.getStoredAdmin());
  const [rbacMatrix, setRbacMatrix] = useState<RbacMatrixRow[]>([]);
  const [bootstrapInitialized, setBootstrapInitialized] = useState<boolean>(true);
  const [authView, setAuthView] = useState<'login' | 'bootstrap'>('login');
  const [authEmail, setAuthEmail] = useState('');
  const [authPassword, setAuthPassword] = useState('');
  const [bootstrapName, setBootstrapName] = useState('HEVIKA Super Admin');
  const [bootstrapToken, setBootstrapToken] = useState('');
  const [authLoading, setAuthLoading] = useState(false);

  const [activeTab, setActiveTab] = useState<AdminTab>('overview');
  const [banner, setBanner] = useState<{ type: 'ok' | 'err'; text: string } | null>(null);
  const [loadingTab, setLoadingTab] = useState(false);

  // Dashboard & section data
  const [dashboard, setDashboard] = useState<AdminDashboardData | null>(null);
  const [users, setUsers] = useState<AdminUserSummary[]>([]);
  const [userSearch, setUserSearch] = useState('');
  const [selectedUser, setSelectedUser] = useState<any | null>(null);

  const [devices, setDevices] = useState<AdminDeviceItem[]>([]);
  const [deviceSearch, setDeviceSearch] = useState('');

  const [codes, setCodes] = useState<AdminAccessCodeItem[]>([]);
  const [codeStatusFilter, setCodeStatusFilter] = useState('');
  const [codePurposeFilter, setCodePurposeFilter] = useState<AccessCodePurpose | ''>('');
  const [revealedCodes, setRevealedCodes] = useState<CreatedPlaintextAccessCode[]>([]);
  const [selectedCodeRedemptions, setSelectedCodeRedemptions] = useState<{
    codePrefix: string;
    items: AdminRedemptionItem[];
  } | null>(null);

  // Code generator form state
  const [genPurpose, setGenPurpose] = useState<AccessCodePurpose>('registration');
  const [genCount, setGenCount] = useState(1);
  const [genMaxUses, setGenMaxUses] = useState(1);
  const [genTier, setGenTier] = useState('standard');
  const [genFeatures, setGenFeatures] = useState('cloud_sync, priority_ai');
  const [genExpiresHours, setGenExpiresHours] = useState('720');
  const [genDescription, setGenDescription] = useState('');

  const [redemptions, setRedemptions] = useState<AdminRedemptionItem[]>([]);
  const [entitlements, setEntitlements] = useState<AdminEntitlementItem[]>([]);
  const [auditLogs, setAuditLogs] = useState<AdminAuditLogItem[]>([]);
  const [auditActionFilter, setAuditActionFilter] = useState('');
  const [systemHealth, setSystemHealth] = useState<any | null>(null);
  const [adminsList, setAdminsList] = useState<AdminAccountRow[]>([]);

  // Settings / Admins forms
  const [newAdminEmail, setNewAdminEmail] = useState('');
  const [newAdminRole, setNewAdminRole] = useState<AdminRole>('support');
  const [newAdminNotes, setNewAdminNotes] = useState('');
  const [policyPlatform, setPolicyPlatform] = useState<'windows' | 'android'>('windows');
  const [policyMinVer, setPolicyMinVer] = useState('0.4.0');
  const [policyGraceHrs, setPolicyGraceHrs] = useState('48');

  const visibleTabs = useMemo(() => filterVisibleAdminTabs(admin), [admin]);

  const handleApiError = useCallback((err: unknown, fallback: string) => {
    if (err instanceof AdminApiError && err.status === 401) {
      adminApi.clearSession();
      setAdmin(null);
      setBanner({ type: 'err', text: 'Your administrator session has expired or been revoked. Please sign in again.' });
      return;
    }
    setBanner({ type: 'err', text: err instanceof Error ? err.message : fallback });
  }, []);

  const verifySessionOrBootstrap = useCallback(async () => {
    try {
      const boot = await adminApi.getBootstrapStatus();
      setBootstrapInitialized(boot.initialized);
    } catch {
      // Fail-closed: remain in login view cleanly
    }

    if (!adminApi.getStoredToken()) {
      setAdmin(null);
      return;
    }
    try {
      const res = await adminApi.me();
      setAdmin(res.admin);
      setRbacMatrix(res.rbac_matrix || []);
    } catch (err) {
      handleApiError(err, 'Session verification failed.');
    }
  }, [handleApiError]);

  useEffect(() => {
    verifySessionOrBootstrap();
  }, [verifySessionOrBootstrap]);

  const loadActiveTab = useCallback(async () => {
    if (!admin) return;
    setLoadingTab(true);
    try {
      if (activeTab === 'overview') {
        setDashboard(await adminApi.getDashboard());
      } else if (activeTab === 'users') {
        const res = await adminApi.listUsers(userSearch);
        setUsers(res.users);
      } else if (activeTab === 'devices') {
        const res = await adminApi.listDevices(deviceSearch);
        setDevices(res.devices);
      } else if (activeTab === 'codes') {
        const res = await adminApi.listAccessCodes(codeStatusFilter, undefined, codePurposeFilter);
        setCodes(res.codes);
      } else if (activeTab === 'redemptions') {
        const res = await adminApi.listAllRedemptions();
        setRedemptions(res.redemptions);
      } else if (activeTab === 'entitlements') {
        const res = await adminApi.listAllEntitlements();
        setEntitlements(res.entitlements);
      } else if (activeTab === 'audit') {
        const res = await adminApi.listAuditLogs(auditActionFilter);
        setAuditLogs(res.logs);
      } else if (activeTab === 'health' || activeTab === 'settings') {
        const res = await adminApi.getSystemHealth();
        setSystemHealth(res.health);
        if (hasAdminPermission(admin, 'admins:manage')) {
          const adm = await adminApi.listAdministrators();
          setAdminsList(adm.administrators);
        }
      }
    } catch (err) {
      handleApiError(err, 'Failed to load admin section data.');
    } finally {
      setLoadingTab(false);
    }
  }, [admin, activeTab, userSearch, deviceSearch, codeStatusFilter, codePurposeFilter, auditActionFilter, handleApiError]);

  useEffect(() => {
    loadActiveTab();
  }, [loadActiveTab]);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setBanner(null);
    try {
      const res = await adminApi.login(authEmail, authPassword);
      setAdmin(res.admin);
      setAuthPassword('');
      const meRes = await adminApi.me();
      setRbacMatrix(meRes.rbac_matrix || []);
    } catch (err) {
      setBanner({ type: 'err', text: err instanceof Error ? err.message : 'Sign in failed.' });
    } finally {
      setAuthLoading(false);
    }
  };

  const handleBootstrap = async (e: React.FormEvent) => {
    e.preventDefault();
    setAuthLoading(true);
    setBanner(null);
    try {
      await adminApi.bootstrapSuperAdmin({
        email: authEmail,
        password: authPassword,
        display_name: bootstrapName,
        bootstrap_token: bootstrapToken,
      });
      setBootstrapToken('');
      setAuthView('login');
      setBootstrapInitialized(true);
      setBanner({ type: 'ok', text: 'Initial Super Admin created. Sign in with your administrator credentials.' });
    } catch (err) {
      setBanner({ type: 'err', text: err instanceof Error ? err.message : 'Bootstrap failed.' });
    } finally {
      setAuthLoading(false);
    }
  };

  const handleLogout = async () => {
    await adminApi.logout();
    setAdmin(null);
    setRevealedCodes([]);
    setDashboard(null);
    setBanner({ type: 'ok', text: 'Administrator session terminated cleanly.' });
  };

  const handleUserStatus = async (userId: string, targetStatus: 'active' | 'suspended' | 'disabled', email: string) => {
    if (!window.confirm(`Change status for ${email} to "${targetStatus}"? Suspended accounts immediately lose active sessions.`)) {
      return;
    }
    const reason = window.prompt('Optional audit reason for this status change:') || undefined;
    try {
      const res = await adminApi.updateUserStatus(userId, targetStatus, reason);
      setBanner({ type: 'ok', text: res.message || 'User status updated.' });
      await loadActiveTab();
      if (selectedUser?.id === userId) {
        setSelectedUser(await adminApi.getUserDetails(userId));
      }
    } catch (err) {
      handleApiError(err, 'Failed to update user status.');
    }
  };

  const handleRevokeDevice = async (dev: AdminDeviceItem) => {
    if (!window.confirm(`Revoke device "${dev.device_name}" (${dev.id}) and invalidate all sessions?`)) {
      return;
    }
    try {
      const res = await adminApi.revokeDevice(dev.id, dev.source, 'Revoked via Admin Portal');
      setBanner({ type: 'ok', text: res.message || 'Device revoked.' });
      await loadActiveTab();
    } catch (err) {
      handleApiError(err, 'Failed to revoke device.');
    }
  };

  const handleGenerateCodes = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const parsedFeatures = genFeatures
        .split(',')
        .map((s) => s.trim())
        .filter(Boolean);
      const hrs = genExpiresHours.trim() ? parseInt(genExpiresHours.trim(), 10) : undefined;
      const res = await adminApi.createAccessCodes({
        count: Number(genCount) || 1,
        max_uses: Number(genMaxUses) || 1,
        purpose: genPurpose,
        tier: genTier.trim() || (genPurpose === 'registration' ? 'standard' : 'pro'),
        entitlements: genPurpose === 'registration' && (genTier.trim() || 'standard') === 'standard' ? [] : parsedFeatures,
        expires_in_hours: Number.isFinite(hrs) ? hrs : undefined,
        description: genDescription.trim() || undefined,
      });
      setRevealedCodes(res.codes || []);
      setBanner({
        type: 'ok',
        text: `Generated ${res.count} access code(s). Copy or export them now — plaintext cannot be retrieved again.`,
      });
      await loadActiveTab();
    } catch (err) {
      handleApiError(err, 'Failed to create access codes.');
    }
  };

  const handleRevokeCode = async (code: AdminAccessCodeItem) => {
    if (!window.confirm(`Revoke access code ${code.masked_code}? Existing redemptions remain recorded, future uses are blocked.`)) {
      return;
    }
    try {
      const res = await adminApi.revokeAccessCode(code.id, 'Revoked by admin');
      setBanner({ type: 'ok', text: res.message || 'Code revoked.' });
      await loadActiveTab();
    } catch (err) {
      handleApiError(err, 'Failed to revoke access code.');
    }
  };

  const handleRegenerateCode = async (code: AdminAccessCodeItem) => {
    if (!window.confirm(`Revoke ${code.masked_code} and issue a fresh replacement code?`)) {
      return;
    }
    try {
      const res = await adminApi.regenerateAccessCode(code.id);
      setRevealedCodes([res.new_code]);
      setBanner({ type: 'ok', text: 'Replacement code generated and old code revoked.' });
      await loadActiveTab();
    } catch (err) {
      handleApiError(err, 'Failed to regenerate code.');
    }
  };

  const handleDownloadCodesCsv = () => {
    if (revealedCodes.length === 0) return;
    const header = 'id,plaintext_code,purpose,tier,max_uses,expires_at,description\n';
    const body = revealedCodes
      .map((c) => `${c.id},${c.plaintext_code},${c.purpose || 'subscription'},${c.tier},${c.max_uses},${c.expires_at || ''},"${(c.description || '').replace(/"/g, '""')}"`)
      .join('\n');
    const blob = new Blob([header + body], { type: 'text/csv;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `hevika-access-codes-${new Date().toISOString().slice(0, 10)}.csv`;
    a.click();
    URL.revokeObjectURL(url);
  };

  const handleUpsertAdmin = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      const res = await adminApi.upsertAdministrator({
        email: newAdminEmail,
        role: newAdminRole,
        is_active: true,
        notes: newAdminNotes || undefined,
      });
      setBanner({ type: 'ok', text: res.message || 'Administrator updated.' });
      setNewAdminEmail('');
      setNewAdminNotes('');
      await loadActiveTab();
    } catch (err) {
      handleApiError(err, 'Failed to update administrator role.');
    }
  };

  const handleUpdatePolicy = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await adminApi.updatePolicyThreshold({
        platform: policyPlatform,
        minimum_supported_version: policyMinVer,
        grace_period_hours: Number(policyGraceHrs) || 48,
      });
      setBanner({ type: 'ok', text: `Updated ${policyPlatform} minimum supported version policy.` });
      await loadActiveTab();
    } catch (err) {
      handleApiError(err, 'Failed to update policy.');
    }
  };

  // Unauthenticated / Sign-In Gate
  if (!admin) {
    return (
      <div className="min-h-screen bg-[#040814] text-slate-100 flex flex-col justify-center items-center p-6">
        <div className="w-full max-w-md rounded-2xl bg-[#081024]/95 border border-cyan-500/25 p-7 shadow-2xl space-y-6">
          <div className="flex items-center justify-between">
            <div className="flex items-center gap-3">
              <div className="p-2.5 rounded-xl bg-cyan-950/60 border border-cyan-500/30 text-cyan-300">
                <Shield className="w-5 h-5" />
              </div>
              <div>
                <h1 className="text-lg font-bold text-white">HEVIKA Admin Portal</h1>
                <p className="text-xs font-mono text-slate-400">{resolveCloudApiBaseUrl()}</p>
              </div>
            </div>
            {onExitToPortal && (
              <button
                onClick={onExitToPortal}
                className="text-xs text-slate-400 hover:text-cyan-300 inline-flex items-center gap-1"
              >
                <ArrowLeft className="w-3.5 h-3.5" />
                <span>Portal</span>
              </button>
            )}
          </div>

          {banner && (
            <div
              className={`p-3 rounded-xl border text-xs font-mono flex items-start gap-2 ${
                banner.type === 'ok'
                  ? 'bg-emerald-950/50 border-emerald-700 text-emerald-300'
                  : 'bg-rose-950/50 border-rose-700 text-rose-300'
              }`}
            >
              {banner.type === 'ok' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
              <span>{banner.text}</span>
            </div>
          )}

          {!bootstrapInitialized && (
            <div className="flex gap-2">
              <button
                type="button"
                onClick={() => setAuthView('login')}
                className={`flex-1 py-2 rounded-lg text-xs font-mono border ${
                  authView === 'login' ? 'bg-cyan-950 border-cyan-600 text-cyan-300' : 'bg-slate-950 border-slate-800 text-slate-400'
                }`}
              >
                Admin Sign In
              </button>
              <button
                type="button"
                onClick={() => setAuthView('bootstrap')}
                className={`flex-1 py-2 rounded-lg text-xs font-mono border ${
                  authView === 'bootstrap' ? 'bg-cyan-950 border-cyan-600 text-cyan-300' : 'bg-slate-950 border-slate-800 text-slate-400'
                }`}
              >
                Initial Bootstrap
              </button>
            </div>
          )}

          {authView === 'bootstrap' && !bootstrapInitialized ? (
            <form onSubmit={handleBootstrap} className="space-y-3.5 text-xs">
              <div className="p-3 rounded-xl bg-amber-950/30 border border-amber-700/40 text-amber-200 leading-relaxed">
                First-time setup requires server-configured <code className="font-mono">ADMIN_BOOTSTRAP_TOKEN</code> and creates a single initial <code className="font-mono">super_admin</code>.
              </div>
              <div>
                <label className="text-slate-400 font-mono block mb-1">Display Name</label>
                <input
                  type="text"
                  required
                  value={bootstrapName}
                  onChange={(e) => setBootstrapName(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="text-slate-400 font-mono block mb-1">Administrator Email</label>
                <input
                  type="email"
                  required
                  value={authEmail}
                  onChange={(e) => setAuthEmail(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="text-slate-400 font-mono block mb-1">Password (min 12 chars, mixed)</label>
                <input
                  type="password"
                  required
                  minLength={12}
                  value={authPassword}
                  onChange={(e) => setAuthPassword(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="text-slate-400 font-mono block mb-1">Deployment Bootstrap Token</label>
                <input
                  type="password"
                  required
                  minLength={24}
                  value={bootstrapToken}
                  onChange={(e) => setBootstrapToken(e.target.value)}
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white outline-none focus:border-cyan-500"
                />
              </div>
              <button
                type="submit"
                disabled={authLoading}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-slate-950 font-bold text-xs disabled:opacity-50"
              >
                {authLoading ? 'Configuring...' : 'Configure Initial Super Admin'}
              </button>
            </form>
          ) : (
            <form onSubmit={handleLogin} className="space-y-4 text-xs">
              <div>
                <label className="text-slate-400 font-mono block mb-1">Administrator Email</label>
                <input
                  type="email"
                  required
                  value={authEmail}
                  onChange={(e) => setAuthEmail(e.target.value)}
                  placeholder="admin@hevikafunds.in"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white outline-none focus:border-cyan-500"
                />
              </div>
              <div>
                <label className="text-slate-400 font-mono block mb-1">Password</label>
                <input
                  type="password"
                  required
                  value={authPassword}
                  onChange={(e) => setAuthPassword(e.target.value)}
                  placeholder="Enter password"
                  className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white outline-none focus:border-cyan-500"
                />
              </div>
              <button
                type="submit"
                disabled={authLoading}
                className="w-full py-2.5 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-slate-950 font-bold text-xs flex items-center justify-center gap-2 disabled:opacity-50"
              >
                <Lock className="w-3.5 h-3.5" />
                <span>{authLoading ? 'Verifying RBAC...' : 'Sign In to Admin Portal'}</span>
              </button>
            </form>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen bg-[#040814] text-slate-100 flex flex-col">
      {/* Header */}
      <header className="sticky top-0 z-20 border-b border-slate-800/90 bg-[#040814]/90 backdrop-blur-md px-5 py-3 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-xl bg-cyan-950/60 border border-cyan-500/30 text-cyan-300">
            <ShieldCheck className="w-5 h-5" />
          </div>
          <div>
            <div className="font-bold text-sm text-white flex items-center gap-2">
              <span>HEVIKA AI Control Console</span>
              <span className="px-2 py-0.5 rounded-full text-[10px] font-mono bg-cyan-950/80 border border-cyan-700/60 text-cyan-300 uppercase">
                {admin.role}
              </span>
            </div>
            <div className="text-[11px] font-mono text-slate-400">
              {admin.email} • Session expires {admin.expires_at ? new Date(admin.expires_at).toLocaleTimeString() : '8h'}
            </div>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={loadActiveTab}
            className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:border-cyan-600/50 text-xs font-mono inline-flex items-center gap-1.5"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingTab ? 'animate-spin' : ''}`} />
            <span>Refresh</span>
          </button>
          {onExitToPortal && (
            <button
              onClick={onExitToPortal}
              className="px-3 py-1.5 rounded-lg bg-slate-900 border border-slate-800 text-slate-300 hover:border-slate-600 text-xs font-mono"
            >
              Public Portal
            </button>
          )}
          <button
            onClick={handleLogout}
            className="px-3 py-1.5 rounded-lg bg-rose-950/50 border border-rose-800/60 text-rose-300 hover:bg-rose-900/60 text-xs font-mono inline-flex items-center gap-1.5"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        </div>
      </header>

      <div className="flex-1 flex flex-col lg:flex-row">
        {/* Sidebar Navigation */}
        <aside className="lg:w-60 border-b lg:border-b-0 lg:border-r border-slate-800/80 bg-[#060c1d] p-3 flex lg:flex-col gap-1 overflow-x-auto">
          {visibleTabs.map((tab) => {
            const Icon = tab.icon;
            const active = activeTab === tab.id;
            return (
              <button
                key={tab.id}
                onClick={() => setActiveTab(tab.id)}
                className={`px-3 py-2 rounded-xl text-xs font-medium flex items-center gap-2.5 whitespace-nowrap transition ${
                  active
                    ? 'bg-cyan-950/70 border border-cyan-500/40 text-cyan-200'
                    : 'text-slate-400 hover:bg-slate-900/70 hover:text-slate-200 border border-transparent'
                }`}
              >
                <Icon className="w-4 h-4 shrink-0" />
                <span>{tab.label}</span>
              </button>
            );
          })}
        </aside>

        {/* Main Workspace */}
        <main className="flex-1 p-5 sm:p-7 max-w-7xl w-full space-y-6 overflow-y-auto">
          {banner && (
            <div
              className={`p-3.5 rounded-xl border text-xs font-mono flex items-center justify-between gap-2 ${
                banner.type === 'ok'
                  ? 'bg-emerald-950/40 border-emerald-700 text-emerald-300'
                  : 'bg-rose-950/40 border-rose-700 text-rose-300'
              }`}
            >
              <div className="flex items-center gap-2">
                {banner.type === 'ok' ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
                <span>{banner.text}</span>
              </div>
              <button onClick={() => setBanner(null)} className="text-slate-400 hover:text-white">×</button>
            </div>
          )}

          {/* 1. OVERVIEW */}
          {activeTab === 'overview' && dashboard && (
            <div className="space-y-6">
              <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3.5">
                {[
                  { label: 'Total Users', value: dashboard.users.total, sub: `${dashboard.users.active} active / ${dashboard.users.disabled_or_suspended} suspended` },
                  { label: 'Total Devices', value: dashboard.devices.total, sub: `${dashboard.devices.active} active across clients` },
                  { label: 'Access Codes', value: dashboard.access_codes.total, sub: `${dashboard.access_codes.unused} unused` },
                  { label: 'Redeemed Codes', value: dashboard.access_codes.redeemed, sub: `${dashboard.access_codes.total_redemptions} total redemptions` },
                  { label: 'Expired / Revoked', value: dashboard.access_codes.expired + dashboard.access_codes.revoked, sub: `${dashboard.access_codes.expired} exp / ${dashboard.access_codes.revoked} rev` },
                ].map((kpi) => (
                  <div key={kpi.label} className="p-4 rounded-2xl bg-[#081024] border border-slate-800 space-y-1">
                    <div className="text-[11px] font-mono text-slate-400">{kpi.label}</div>
                    <div className="text-2xl font-bold text-white">{kpi.value}</div>
                    <div className="text-[11px] text-slate-400">{kpi.sub}</div>
                  </div>
                ))}
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                <div className="lg:col-span-2 rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-3">
                  <h2 className="text-sm font-bold text-white">Recent Administrative &amp; Security Activity</h2>
                  {dashboard.recent_activity.length === 0 ? (
                    <p className="text-xs text-slate-400">No audit activity recorded yet.</p>
                  ) : (
                    <div className="overflow-x-auto">
                      <table className="w-full text-left text-xs">
                        <thead className="text-slate-400 font-mono border-b border-slate-800">
                          <tr>
                            <th className="py-2 pr-3">Action</th>
                            <th className="py-2 pr-3">Actor</th>
                            <th className="py-2 pr-3">Target</th>
                            <th className="py-2">Time</th>
                          </tr>
                        </thead>
                        <tbody className="divide-y divide-slate-800/70">
                          {dashboard.recent_activity.map((item) => (
                            <tr key={item.id}>
                              <td className="py-2 pr-3 font-mono text-cyan-300">{item.action}</td>
                              <td className="py-2 pr-3 text-slate-300">{item.actor_email || 'system'}</td>
                              <td className="py-2 pr-3 text-slate-400 font-mono">{item.target_type}{item.target_id ? `:${item.target_id.slice(0, 12)}` : ''}</td>
                              <td className="py-2 text-slate-400">{new Date(item.created_at).toLocaleString()}</td>
                            </tr>
                          ))}
                        </tbody>
                      </table>
                    </div>
                  )}
                </div>

                <div className="rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-3 text-xs">
                  <h2 className="text-sm font-bold text-white">Backend Service Health</h2>
                  <div className="space-y-2 font-mono">
                    <div className="flex justify-between"><span className="text-slate-400">Database:</span><span className={dashboard.service_health.database_ready ? 'text-emerald-400' : 'text-rose-400'}>{dashboard.service_health.database_ready ? 'CONNECTED' : 'ERROR'}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Cloud Mode:</span><span className="text-slate-200">{dashboard.service_health.cloud_mode ? 'ENABLED' : 'LOCAL'}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">AI Provider:</span><span className="text-cyan-300">{dashboard.service_health.ai_provider}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Groq Key Set:</span><span className="text-slate-200">{dashboard.service_health.groq_configured ? 'YES' : 'NO'}</span></div>
                    <div className="flex justify-between"><span className="text-slate-400">Primary Model:</span><span className="text-slate-200">{dashboard.service_health.primary_model}</span></div>
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* 2. USERS */}
          {activeTab === 'users' && (
            <div className="space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-base font-bold text-white">Registered Users ({users.length})</h2>
                <div className="flex items-center gap-2">
                  <div className="relative">
                    <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-2.5" />
                    <input
                      type="text"
                      value={userSearch}
                      onChange={(e) => setUserSearch(e.target.value)}
                      placeholder="Search email or usr_id..."
                      className="pl-8 pr-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white outline-none focus:border-cyan-500"
                    />
                  </div>
                </div>
              </div>

              <div className="rounded-2xl bg-[#081024] border border-slate-800 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 font-mono border-b border-slate-800 bg-slate-950/50">
                    <tr>
                      <th className="p-3">User</th>
                      <th className="p-3">Status</th>
                      <th className="p-3">Devices</th>
                      <th className="p-3">Tiers</th>
                      <th className="p-3">Registered</th>
                      <th className="p-3 text-right">Actions</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {users.map((u) => (
                      <tr key={u.id} className="hover:bg-slate-900/40">
                        <td className="p-3">
                          <div className="font-semibold text-white">{u.display_name} {u.admin_role && <span className="text-[10px] font-mono text-cyan-400">({u.admin_role})</span>}</div>
                          <div className="text-slate-400 font-mono">{u.email} • {u.id}</div>
                        </td>
                        <td className="p-3"><StatusBadge status={u.status} /></td>
                        <td className="p-3 font-mono">{u.active_devices_count}</td>
                        <td className="p-3 font-mono text-cyan-300">{u.active_tiers.join(', ') || 'free'}</td>
                        <td className="p-3 text-slate-400">{new Date(u.created_at).toLocaleDateString()}</td>
                        <td className="p-3 text-right space-x-2">
                          <button
                            onClick={async () => setSelectedUser(await adminApi.getUserDetails(u.id))}
                            className="px-2.5 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-200 hover:border-cyan-500/40"
                          >
                            Details
                          </button>
                          {hasAdminPermission(admin, 'users:suspend') && u.status === 'active' && (
                            <button
                              onClick={() => handleUserStatus(u.id, 'suspended', u.email)}
                              className="px-2.5 py-1 rounded-lg bg-amber-950/60 border border-amber-700/50 text-amber-300"
                            >
                              Suspend
                            </button>
                          )}
                          {hasAdminPermission(admin, 'users:suspend') && u.status !== 'active' && (
                            <button
                              onClick={() => handleUserStatus(u.id, 'active', u.email)}
                              className="px-2.5 py-1 rounded-lg bg-emerald-950/60 border border-emerald-700/50 text-emerald-300"
                            >
                              Reactivate
                            </button>
                          )}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              {selectedUser && (
                <div className="rounded-2xl bg-[#081024] border border-cyan-500/30 p-5 space-y-4 text-xs">
                  <div className="flex justify-between items-center">
                    <div>
                      <h3 className="text-sm font-bold text-white">{selectedUser.display_name} ({selectedUser.email})</h3>
                      <p className="font-mono text-slate-400">{selectedUser.id} • Active Sessions: {selectedUser.active_sessions_count}</p>
                    </div>
                    <button onClick={() => setSelectedUser(null)} className="text-slate-400 hover:text-white">Close</button>
                  </div>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                    <div>
                      <h4 className="font-mono text-slate-400 mb-2">Devices ({selectedUser.devices?.length || 0})</h4>
                      <div className="space-y-1.5">
                        {(selectedUser.devices || []).map((d: any) => (
                          <div key={d.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 flex justify-between">
                            <span>{d.device_name} ({d.device_type})</span>
                            <StatusBadge status={d.revoked_at ? 'revoked' : 'active'} />
                          </div>
                        ))}
                      </div>
                    </div>
                    <div>
                      <h4 className="font-mono text-slate-400 mb-2">Entitlements ({selectedUser.entitlements?.length || 0})</h4>
                      <div className="space-y-1.5">
                        {(selectedUser.entitlements || []).map((ent: any) => (
                          <div key={ent.id} className="p-2.5 rounded-lg bg-slate-950 border border-slate-800 flex justify-between">
                            <span className="font-mono text-cyan-300">{ent.tier} ({(ent.features || []).join(', ')})</span>
                            <StatusBadge status={ent.status} />
                          </div>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* 3. DEVICES */}
          {activeTab === 'devices' && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <h2 className="text-base font-bold text-white">Registered Devices ({devices.length})</h2>
                <input
                  type="text"
                  value={deviceSearch}
                  onChange={(e) => setDeviceSearch(e.target.value)}
                  placeholder="Search device or owner email..."
                  className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white outline-none focus:border-cyan-500"
                />
              </div>

              <div className="rounded-2xl bg-[#081024] border border-slate-800 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 font-mono border-b border-slate-800 bg-slate-950/50">
                    <tr>
                      <th className="p-3">Device</th>
                      <th className="p-3">Owner</th>
                      <th className="p-3">Source</th>
                      <th className="p-3">Last Seen</th>
                      <th className="p-3">Status</th>
                      <th className="p-3 text-right">Action</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {devices.map((d) => (
                      <tr key={`${d.source}-${d.id}`}>
                        <td className="p-3">
                          <div className="flex items-center gap-2 text-white font-semibold">
                            {d.device_type === 'android' ? <Smartphone className="w-3.5 h-3.5 text-cyan-400" /> : <Laptop className="w-3.5 h-3.5 text-cyan-400" />}
                            <span>{d.device_name}</span>
                          </div>
                          <div className="font-mono text-slate-400">{d.id} • {d.platform || d.device_type}</div>
                        </td>
                        <td className="p-3 text-slate-300 font-mono">{d.user_email || d.user_id}</td>
                        <td className="p-3 font-mono">{d.source}</td>
                        <td className="p-3 text-slate-400">{new Date(d.last_seen_at).toLocaleString()}</td>
                        <td className="p-3"><StatusBadge status={d.status} /></td>
                        <td className="p-3 text-right">
                          {hasAdminPermission(admin, 'devices:revoke') && d.status === 'active' && (
                            <button
                              onClick={() => handleRevokeDevice(d)}
                              className="px-2.5 py-1 rounded-lg bg-rose-950/60 border border-rose-700/50 text-rose-300 inline-flex items-center gap-1"
                            >
                              <Trash2 className="w-3 h-3" />
                              <span>Revoke</span>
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

          {/* 4. ACCESS CODES */}
          {activeTab === 'codes' && (
            <div className="space-y-6">
              {revealedCodes.length > 0 && (
                <div className="rounded-2xl bg-emerald-950/35 border border-emerald-600/50 p-5 space-y-3">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2 text-emerald-300 font-bold text-sm">
                      <KeyRound className="w-4 h-4" />
                      <span>One-Time Access Code Display ({revealedCodes.length})</span>
                    </div>
                    <div className="flex gap-2">
                      <button
                        onClick={handleDownloadCodesCsv}
                        className="px-3 py-1 rounded-lg bg-emerald-900/50 border border-emerald-600/50 text-emerald-200 text-xs font-mono inline-flex items-center gap-1"
                      >
                        <Download className="w-3.5 h-3.5" />
                        <span>Export CSV</span>
                      </button>
                      <button
                        onClick={() => setRevealedCodes([])}
                        className="px-3 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-300 text-xs font-mono"
                      >
                        Clear From Screen
                      </button>
                    </div>
                  </div>
                  <p className="text-xs text-amber-200">
                    Plaintext codes are hashed server-side and can never be retrieved after leaving this screen. Use Regenerate if lost.
                  </p>
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-2">
                    {revealedCodes.map((c) => (
                      <div key={c.id} className="p-2.5 rounded-xl bg-slate-950 border border-emerald-800/60 flex items-center justify-between font-mono text-xs">
                        <span className="text-emerald-300 font-bold">{c.plaintext_code}</span>
                        <button
                          onClick={() => navigator.clipboard.writeText(c.plaintext_code)}
                          className="text-slate-400 hover:text-white inline-flex items-center gap-1"
                        >
                          <Copy className="w-3.5 h-3.5" />
                          <span>Copy</span>
                        </button>
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {hasAdminPermission(admin, 'codes:create') && (
                <form onSubmit={handleGenerateCodes} className="rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-4 text-xs">
                  <h2 className="text-sm font-bold text-white">Generate Cryptographic Access Codes</h2>
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
                    <div>
                      <label className="text-slate-400 font-mono block mb-1">Code Purpose</label>
                      <select
                        value={genPurpose}
                        onChange={(e) => {
                          const next = e.target.value as AccessCodePurpose;
                          setGenPurpose(next);
                          if (next === 'registration') {
                            setGenMaxUses(1);
                            setGenTier('standard');
                          } else {
                            setGenTier('pro');
                          }
                        }}
                        className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-cyan-800/70 text-white"
                      >
                        <option value="registration">Registration (New Account Signup)</option>
                        <option value="subscription">Subscription / Tier Upgrade</option>
                      </select>
                    </div>
                    <div>
                      <label className="text-slate-400 font-mono block mb-1">Batch Count (1–100)</label>
                      <input type="number" min={1} max={100} value={genCount} onChange={(e) => setGenCount(Number(e.target.value))} className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white" />
                    </div>
                    <div>
                      <label className="text-slate-400 font-mono block mb-1">Max Uses Per Code</label>
                      <input type="number" min={1} max={10000} value={genMaxUses} onChange={(e) => setGenMaxUses(Number(e.target.value))} className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white" />
                    </div>
                    <div>
                      <label className="text-slate-400 font-mono block mb-1">Tier ({genPurpose === 'registration' ? 'standard or upgrade' : 'entitlement'})</label>
                      <input type="text" required value={genTier} onChange={(e) => setGenTier(e.target.value)} className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white" />
                    </div>
                    <div>
                      <label className="text-slate-400 font-mono block mb-1">Expires In Hours (blank = never)</label>
                      <input type="number" min={1} value={genExpiresHours} onChange={(e) => setGenExpiresHours(e.target.value)} className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white" />
                    </div>
                    <div>
                      <label className="text-slate-400 font-mono block mb-1">Internal Description</label>
                      <input type="text" value={genDescription} onChange={(e) => setGenDescription(e.target.value)} placeholder="e.g. Windows Desktop Invite Batch" className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white" />
                    </div>
                    {genPurpose === 'subscription' && (
                      <div className="sm:col-span-2 lg:col-span-3">
                        <label className="text-slate-400 font-mono block mb-1">Features (comma-separated)</label>
                        <input type="text" value={genFeatures} onChange={(e) => setGenFeatures(e.target.value)} className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white" />
                      </div>
                    )}
                  </div>
                  <button type="submit" className="px-4 py-2 rounded-xl bg-gradient-to-r from-cyan-400 to-blue-600 text-slate-950 font-bold">
                    Generate Access Code(s)
                  </button>
                </form>
              )}

              <div className="space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-bold text-white">Issued Access Codes ({codes.length})</h3>
                  <div className="flex flex-wrap gap-2">
                    <select
                      value={codePurposeFilter}
                      onChange={(e) => setCodePurposeFilter(e.target.value as AccessCodePurpose | '')}
                      className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-200"
                    >
                      <option value="">All Purposes</option>
                      <option value="registration">Registration</option>
                      <option value="subscription">Subscription</option>
                    </select>
                    <select
                      value={codeStatusFilter}
                      onChange={(e) => setCodeStatusFilter(e.target.value)}
                      className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-slate-200"
                    >
                      <option value="">All Statuses</option>
                      <option value="unused">Unused</option>
                      <option value="active_partial">Partially Used</option>
                      <option value="exhausted">Exhausted</option>
                      <option value="expired">Expired</option>
                      <option value="revoked">Revoked</option>
                    </select>
                  </div>
                </div>

                <div className="rounded-2xl bg-[#081024] border border-slate-800 overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="text-slate-400 font-mono border-b border-slate-800 bg-slate-950/50">
                      <tr>
                        <th className="p-3">Masked Code</th>
                        <th className="p-3">Purpose</th>
                        <th className="p-3">Tier &amp; Note</th>
                        <th className="p-3">Usage</th>
                        <th className="p-3">Status</th>
                        <th className="p-3">Expires</th>
                        <th className="p-3 text-right">Actions</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-800/70">
                      {codes.map((c) => (
                        <tr key={c.id}>
                          <td className="p-3 font-mono text-cyan-300">{c.masked_code}</td>
                          <td className="p-3">
                            <span
                              className={`px-2 py-0.5 rounded-full text-[11px] font-mono border ${
                                c.purpose === 'registration'
                                  ? 'bg-cyan-950/60 text-cyan-300 border-cyan-700/50'
                                  : 'bg-slate-900 text-slate-300 border-slate-700'
                              }`}
                            >
                              {c.purpose || 'subscription'}
                            </span>
                          </td>
                          <td className="p-3">
                            <div className="font-mono text-white">{c.tier}</div>
                            <div className="text-slate-400">{c.description || '—'}</div>
                          </td>
                          <td className="p-3 font-mono">{c.uses_count} / {c.max_uses}</td>
                          <td className="p-3"><StatusBadge status={c.computed_status} /></td>
                          <td className="p-3 text-slate-400">{c.expires_at ? new Date(c.expires_at).toLocaleDateString() : 'Never'}</td>
                          <td className="p-3 text-right space-x-1.5">
                            <button
                              onClick={async () => {
                                const res = await adminApi.getCodeRedemptions(c.id);
                                setSelectedCodeRedemptions({ codePrefix: c.masked_code, items: res.redemptions });
                              }}
                              className="px-2 py-1 rounded-lg bg-slate-900 border border-slate-700 text-slate-200"
                            >
                              History
                            </button>
                            {hasAdminPermission(admin, 'codes:create') && c.computed_status !== 'revoked' && (
                              <button
                                onClick={() => handleRegenerateCode(c)}
                                className="px-2 py-1 rounded-lg bg-cyan-950/60 border border-cyan-700/50 text-cyan-300"
                              >
                                Regenerate
                              </button>
                            )}
                            {hasAdminPermission(admin, 'codes:revoke') && c.computed_status !== 'revoked' && (
                              <button
                                onClick={() => handleRevokeCode(c)}
                                className="px-2 py-1 rounded-lg bg-rose-950/60 border border-rose-700/50 text-rose-300"
                              >
                                Revoke
                              </button>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {selectedCodeRedemptions && (
                  <div className="rounded-2xl bg-[#081024] border border-cyan-500/30 p-4 text-xs space-y-2">
                    <div className="flex justify-between">
                      <span className="font-bold text-white">Redemptions for {selectedCodeRedemptions.codePrefix}</span>
                      <button onClick={() => setSelectedCodeRedemptions(null)} className="text-slate-400">Close</button>
                    </div>
                    {selectedCodeRedemptions.items.length === 0 ? (
                      <p className="text-slate-400">No redemptions recorded for this code.</p>
                    ) : (
                      selectedCodeRedemptions.items.map((r) => (
                        <div key={r.id} className="p-2 rounded-lg bg-slate-950 border border-slate-800 flex justify-between font-mono">
                          <span>{r.user_email} ({r.tier})</span>
                          <span className="text-slate-400">{new Date(r.redeemed_at).toLocaleString()}</span>
                        </div>
                      ))
                    )}
                  </div>
                )}
              </div>
            </div>
          )}

          {/* 5. REDEMPTIONS */}
          {activeTab === 'redemptions' && (
            <div className="rounded-2xl bg-[#081024] border border-slate-800 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 font-mono border-b border-slate-800 bg-slate-950/50">
                  <tr>
                    <th className="p-3">Prefix</th>
                    <th className="p-3">User</th>
                    <th className="p-3">Tier</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Redeemed At</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {redemptions.map((r) => (
                    <tr key={r.id}>
                      <td className="p-3 font-mono text-cyan-300">{r.code_prefix}-****</td>
                      <td className="p-3">{r.user_email}</td>
                      <td className="p-3 font-mono">{r.tier}</td>
                      <td className="p-3"><StatusBadge status={r.status} /></td>
                      <td className="p-3 text-slate-400">{new Date(r.redeemed_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* 6. ENTITLEMENTS */}
          {activeTab === 'entitlements' && (
            <div className="rounded-2xl bg-[#081024] border border-slate-800 overflow-x-auto">
              <table className="w-full text-left text-xs">
                <thead className="text-slate-400 font-mono border-b border-slate-800 bg-slate-950/50">
                  <tr>
                    <th className="p-3">User</th>
                    <th className="p-3">Tier</th>
                    <th className="p-3">Features</th>
                    <th className="p-3">Status</th>
                    <th className="p-3">Granted</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-800/70">
                  {entitlements.map((e) => (
                    <tr key={e.id}>
                      <td className="p-3">{e.user_email}</td>
                      <td className="p-3 font-mono text-cyan-300">{e.tier}</td>
                      <td className="p-3 font-mono text-slate-300">{e.features.join(', ')}</td>
                      <td className="p-3"><StatusBadge status={e.status} /></td>
                      <td className="p-3 text-slate-400">{new Date(e.granted_at).toLocaleString()}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {/* 7. AUDIT LOGS */}
          {activeTab === 'audit' && (
            <div className="space-y-3">
              <div className="flex justify-between items-center">
                <h2 className="text-base font-bold text-white">Security &amp; Administrative Audit Trail</h2>
                <input
                  type="text"
                  value={auditActionFilter}
                  onChange={(e) => setAuditActionFilter(e.target.value)}
                  placeholder="Exact action filter..."
                  className="px-3 py-1.5 rounded-xl bg-slate-950 border border-slate-800 text-xs text-white"
                />
              </div>
              <div className="rounded-2xl bg-[#081024] border border-slate-800 overflow-x-auto">
                <table className="w-full text-left text-xs">
                  <thead className="text-slate-400 font-mono border-b border-slate-800 bg-slate-950/50">
                    <tr>
                      <th className="p-3">Timestamp</th>
                      <th className="p-3">Actor</th>
                      <th className="p-3">Action</th>
                      <th className="p-3">Target</th>
                      <th className="p-3">Result</th>
                      <th className="p-3">Metadata</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {auditLogs.map((log) => (
                      <tr key={log.id}>
                        <td className="p-3 text-slate-400 whitespace-nowrap">{new Date(log.created_at).toLocaleString()}</td>
                        <td className="p-3 font-mono">{log.actor_email || '—'} <span className="text-slate-500">({log.actor_role || 'user'})</span></td>
                        <td className="p-3 font-mono text-cyan-300">{log.action}</td>
                        <td className="p-3 font-mono text-slate-300">{log.target_type}{log.target_id ? `:${log.target_id}` : ''}</td>
                        <td className="p-3">{log.success ? <span className="text-emerald-400 font-mono">OK</span> : <span className="text-rose-400 font-mono">DENIED</span>}</td>
                        <td className="p-3 font-mono text-[11px] text-slate-400 max-w-xs truncate">{JSON.stringify(log.details)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 8. SYSTEM HEALTH & RBAC MATRIX */}
          {activeTab === 'health' && systemHealth && (
            <div className="space-y-6 text-xs">
              <div className="rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-2 font-mono">
                <h2 className="text-sm font-bold text-white font-sans">Cloud Service &amp; Database Telemetry</h2>
                <div>Database Ready: {String(systemHealth.database_ready)}</div>
                <div>Environment: {systemHealth.environment} (Cloud Mode: {String(systemHealth.cloud_mode)})</div>
                <div>AI Provider: {systemHealth.ai_provider} (Primary: {systemHealth.primary_model}, Backup: {systemHealth.backup_model})</div>
              </div>

              <div className="rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-3">
                <h2 className="text-sm font-bold text-white">Server-Side RBAC Permission Matrix</h2>
                <table className="w-full text-left">
                  <thead className="text-slate-400 font-mono border-b border-slate-800">
                    <tr>
                      <th className="py-2">Capability</th>
                      <th className="py-2">super_admin</th>
                      <th className="py-2">admin</th>
                      <th className="py-2">support</th>
                      <th className="py-2">viewer</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-800/70">
                    {(rbacMatrix.length ? rbacMatrix : systemHealth.rbac_matrix || []).map((row: RbacMatrixRow) => (
                      <tr key={row.capability}>
                        <td className="py-2 text-white">{row.capability}</td>
                        <td className="py-2 font-mono text-emerald-300">{row.super_admin}</td>
                        <td className="py-2 font-mono text-cyan-300">{row.admin}</td>
                        <td className="py-2 font-mono text-amber-300">{row.support}</td>
                        <td className="py-2 font-mono text-slate-400">{row.viewer}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {/* 9. SETTINGS & ADMINISTRATORS */}
          {activeTab === 'settings' && (
            <div className="space-y-6 text-xs">
              {!hasAdminPermission(admin, 'admins:manage') && !hasAdminPermission(admin, 'settings:manage') && (
                <div className="p-4 rounded-2xl bg-amber-950/30 border border-amber-700/50 text-amber-200 flex items-center gap-2">
                  <ShieldAlert className="w-4 h-4 shrink-0" />
                  <span>Only <code className="font-mono">super_admin</code> can modify system update policies or manage administrator accounts.</span>
                </div>
              )}

              {hasAdminPermission(admin, 'admins:manage') && (
                <div className="rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-4">
                  <h2 className="text-sm font-bold text-white flex items-center gap-2">
                    <UserCheck className="w-4 h-4 text-cyan-400" />
                    <span>Administrator Role Management (Super Admin)</span>
                  </h2>
                  <form onSubmit={handleUpsertAdmin} className="grid grid-cols-1 sm:grid-cols-4 gap-3">
                    <input
                      type="email"
                      required
                      value={newAdminEmail}
                      onChange={(e) => setNewAdminEmail(e.target.value)}
                      placeholder="Registered user email"
                      className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                    />
                    <select
                      value={newAdminRole}
                      onChange={(e) => setNewAdminRole(e.target.value as AdminRole)}
                      className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                    >
                      <option value="viewer">viewer</option>
                      <option value="support">support</option>
                      <option value="admin">admin</option>
                      <option value="super_admin">super_admin</option>
                    </select>
                    <input
                      type="text"
                      value={newAdminNotes}
                      onChange={(e) => setNewAdminNotes(e.target.value)}
                      placeholder="Notes"
                      className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                    />
                    <button type="submit" className="px-4 py-2 rounded-xl bg-cyan-500 text-slate-950 font-bold">
                      Save Admin Role
                    </button>
                  </form>

                  <div className="space-y-2">
                    {adminsList.map((a) => (
                      <div key={a.admin_id} className="p-3 rounded-xl bg-slate-950 border border-slate-800 flex flex-wrap justify-between gap-2 font-mono">
                        <div>
                          <span className="text-white">{a.email}</span>{' '}
                          <span className="text-cyan-400">[{a.role}]</span>{' '}
                          <span className="text-slate-500">granted by {a.granted_by || 'bootstrap'}</span>
                        </div>
                        <StatusBadge status={a.is_active ? 'active' : 'disabled'} />
                      </div>
                    ))}
                  </div>
                </div>
              )}

              {hasAdminPermission(admin, 'settings:manage') && (
                <form onSubmit={handleUpdatePolicy} className="rounded-2xl bg-[#081024] border border-slate-800 p-5 space-y-4">
                  <h2 className="text-sm font-bold text-white">Client Mandatory Update Threshold Settings</h2>
                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <select
                      value={policyPlatform}
                      onChange={(e) => setPolicyPlatform(e.target.value as 'windows' | 'android')}
                      className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                    >
                      <option value="windows">Windows</option>
                      <option value="android">Android</option>
                    </select>
                    <input
                      type="text"
                      value={policyMinVer}
                      onChange={(e) => setPolicyMinVer(e.target.value)}
                      placeholder="Minimum version e.g. 0.4.0"
                      className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                    />
                    <input
                      type="number"
                      min={0}
                      max={720}
                      value={policyGraceHrs}
                      onChange={(e) => setPolicyGraceHrs(e.target.value)}
                      placeholder="Grace period hours"
                      className="px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white"
                    />
                  </div>
                  <button type="submit" className="px-4 py-2 rounded-xl bg-cyan-500 text-slate-950 font-bold">
                    Update Release Policy Thresholds
                  </button>
                </form>
              )}
            </div>
          )}
        </main>
      </div>
    </div>
  );
};
