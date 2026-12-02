import React, { useState, useEffect, useCallback } from 'react';
import {
  Cloud,
  KeyRound,
  LogOut,
  Trash2,
  UserPlus,
  Laptop,
  Smartphone,
  Globe,
  CheckCircle,
  AlertTriangle,
} from 'lucide-react';
import { apiService, CloudUserProfile } from '../services/api';
import { tauriService } from '../services/tauri';

interface OwnedDevice {
  id: string;
  user_id: string;
  device_name: string;
  device_type: string;
  platform?: string;
  app_version?: string;
  created_at: string;
  last_seen_at: string;
}

export const CloudAccountPanel: React.FC = () => {
  const [user, setUser] = useState<CloudUserProfile | null>(apiService.getStoredUser());
  const [devices, setDevices] = useState<OwnedDevice[]>([]);
  const [entitlements, setEntitlements] = useState<any[]>([]);
  const [activeTiers, setActiveTiers] = useState<string[]>([]);
  const [redeemCodeInput, setRedeemCodeInput] = useState('');
  const [redeeming, setRedeeming] = useState(false);
  const [mode, setMode] = useState<'login' | 'register'>('login');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [registrationCode, setRegistrationCode] = useState('');
  const [deviceName, setDeviceName] = useState(
    tauriService.isTauri() ? 'HEVIKA Windows PC' : 'HEVIKA Web Client'
  );
  const [loading, setLoading] = useState(false);
  const [message, setMessage] = useState<{ text: string; type: 'ok' | 'err' } | null>(null);

  const refreshAccount = useCallback(async () => {
    if (!apiService.getStoredToken()) {
      setUser(null);
      setDevices([]);
      setEntitlements([]);
      setActiveTiers([]);
      return;
    }
    try {
      const me = await apiService.authMe();
      setUser(me.user);
      const list = await apiService.authListDevices();
      setDevices(list);
      const ent = await apiService.getMyEntitlements();
      setEntitlements(ent.entitlements || []);
      setActiveTiers(ent.active_tiers || []);
    } catch {
      setUser(null);
      setDevices([]);
      setEntitlements([]);
      setActiveTiers([]);
    }
  }, []);

  useEffect(() => {
    refreshAccount();
    const syncAuth = () => {
      refreshAccount();
    };
    window.addEventListener('hevika-auth-changed', syncAuth);
    window.addEventListener('storage', syncAuth);
    return () => {
      window.removeEventListener('hevika-auth-changed', syncAuth);
      window.removeEventListener('storage', syncAuth);
    };
  }, [refreshAccount]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setMessage(null);
    const isDesktop = tauriService.isTauri();
    try {
      if (mode === 'register') {
        const cleanRegCode = registrationCode.trim();
        if (!cleanRegCode) {
          setMessage({
            text: 'A valid admin-generated registration access code is required to create an account.',
            type: 'err',
          });
          setLoading(false);
          return;
        }
        const res = await apiService.authRegister({
          email,
          password,
          display_name: displayName || email.split('@')[0],
          access_code: cleanRegCode,
          device_name: deviceName,
          device_type: isDesktop ? 'windows' : 'web',
          platform: isDesktop ? 'Windows 10/11' : 'Browser',
          app_version: '0.4.0',
        });
        setUser(res.user);
        setRegistrationCode('');
        setMessage({ text: 'Account created and device registered!', type: 'ok' });
      } else {
        const res = await apiService.authLogin({
          email,
          password,
          device_name: deviceName,
          device_type: isDesktop ? 'windows' : 'web',
          platform: isDesktop ? 'Windows 10/11' : 'Browser',
          app_version: '0.4.0',
        });
        setUser(res.user);
        setMessage({ text: 'Signed in and device authenticated.', type: 'ok' });
      }
      setPassword('');
      await refreshAccount();
    } catch (err: unknown) {
      setMessage({
        text: err instanceof Error ? err.message : 'Authentication failed.',
        type: 'err',
      });
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = async () => {
    await apiService.authLogout();
    setUser(null);
    setDevices([]);
    setEntitlements([]);
    setActiveTiers([]);
    setMessage({ text: 'Signed out and session token revoked.', type: 'ok' });
  };

  const handleRedeemCode = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!redeemCodeInput.trim()) return;
    setRedeeming(true);
    setMessage(null);
    try {
      const res = await apiService.redeemAccessCode(redeemCodeInput.trim());
      setRedeemCodeInput('');
      setMessage({ text: res.message || 'Access code redeemed!', type: 'ok' });
      await refreshAccount();
    } catch (err: unknown) {
      setMessage({
        text: err instanceof Error ? err.message : 'Failed to redeem access code.',
        type: 'err',
      });
    } finally {
      setRedeeming(false);
    }
  };

  const handleRemoveDevice = async (deviceId: string, name: string) => {
    if (!window.confirm(`Remove device "${name}" and revoke all its cloud tokens?`)) return;
    try {
      await apiService.authRemoveDevice(deviceId);
      setMessage({ text: `Device "${name}" removed and revoked.`, type: 'ok' });
      await refreshAccount();
    } catch (err: unknown) {
      setMessage({
        text: err instanceof Error ? err.message : 'Failed to remove device.',
        type: 'err',
      });
    }
  };

  const renderDeviceIcon = (type: string) => {
    if (type === 'android') return <Smartphone className="w-4 h-4 text-cyan-400" />;
    if (type === 'windows') return <Laptop className="w-4 h-4 text-cyan-400" />;
    return <Globe className="w-4 h-4 text-cyan-400" />;
  };

  return (
    <div className="p-6 rounded-2xl bg-slate-900/70 border border-cyan-900/50 space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-800 pb-4">
        <div className="flex items-center gap-3">
          <div className="p-2 rounded-xl bg-cyan-950/60 border border-cyan-800/50 text-cyan-400">
            <Cloud className="w-5 h-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-white">HEVIKA Cloud Account &amp; Registered Devices</h2>
            <p className="text-xs text-slate-400 font-mono">
              {apiService.getCloudBaseUrl()} • Scoped strictly to your account
            </p>
          </div>
        </div>
        {user && (
          <button
            onClick={handleLogout}
            className="px-3 py-1.5 rounded-xl bg-rose-950/50 hover:bg-rose-900/60 border border-rose-800/60 text-rose-300 text-xs font-mono flex items-center gap-1.5"
          >
            <LogOut className="w-3.5 h-3.5" />
            <span>Sign Out</span>
          </button>
        )}
      </div>

      {message && (
        <div
          className={`p-3 rounded-xl border text-xs font-mono flex items-center gap-2 ${
            message.type === 'ok'
              ? 'bg-emerald-950/40 border-emerald-800 text-emerald-300'
              : 'bg-rose-950/40 border-rose-800 text-rose-300'
          }`}
        >
          {message.type === 'ok' ? (
            <CheckCircle className="w-4 h-4 shrink-0" />
          ) : (
            <AlertTriangle className="w-4 h-4 shrink-0" />
          )}
          <span>{message.text}</span>
        </div>
      )}

      {!user ? (
        <form onSubmit={handleSubmit} className="space-y-4 max-w-xl">
          <div className="flex gap-2">
            <button
              type="button"
              onClick={() => {
                setMode('login');
                setMessage(null);
              }}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-mono border transition ${
                mode === 'login'
                  ? 'bg-cyan-950 text-cyan-300 border-cyan-700'
                  : 'bg-slate-950 text-slate-400 border-slate-800'
              }`}
            >
              Sign In
            </button>
            <button
              type="button"
              onClick={() => {
                setMode('register');
                setMessage(null);
              }}
              className={`px-3.5 py-1.5 rounded-lg text-xs font-mono border transition ${
                mode === 'register'
                  ? 'bg-cyan-950 text-cyan-300 border-cyan-700'
                  : 'bg-slate-950 text-slate-400 border-slate-800'
              }`}
            >
              Create Account
            </button>
          </div>

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            {mode === 'register' && (
              <>
                <div>
                  <label className="text-slate-400 font-mono block mb-1">Display Name</label>
                  <input
                    type="text"
                    required
                    value={displayName}
                    onChange={(e) => setDisplayName(e.target.value)}
                    placeholder="Your Name"
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 focus:border-cyan-500 text-white outline-none"
                  />
                </div>
                <div>
                  <label className="text-slate-400 font-mono block mb-1">
                    Registration Access Code <span className="text-cyan-400">*</span>
                  </label>
                  <input
                    type="text"
                    required
                    value={registrationCode}
                    onChange={(e) => setRegistrationCode(e.target.value.toUpperCase())}
                    placeholder="HVK-XXXX-XXXX-XXXX"
                    autoComplete="off"
                    spellCheck={false}
                    className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-cyan-900/70 focus:border-cyan-500 text-white font-mono outline-none"
                  />
                </div>
              </>
            )}
            <div>
              <label className="text-slate-400 font-mono block mb-1">Email Address</label>
              <input
                type="email"
                required
                value={email}
                onChange={(e) => setEmail(e.target.value)}
                placeholder="you@example.com"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 focus:border-cyan-500 text-white outline-none"
              />
            </div>
            <div>
              <label className="text-slate-400 font-mono block mb-1">Password</label>
              <input
                type="password"
                required
                minLength={8}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="Min 8 characters"
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 focus:border-cyan-500 text-white outline-none"
              />
            </div>
            <div>
              <label className="text-slate-400 font-mono block mb-1">This Device Name</label>
              <input
                type="text"
                value={deviceName}
                onChange={(e) => setDeviceName(e.target.value)}
                className="w-full px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 focus:border-cyan-500 text-white outline-none"
              />
            </div>
          </div>

          <button
            type="submit"
            disabled={loading}
            className="px-5 py-2.5 rounded-xl bg-gradient-to-r from-cyan-500 to-blue-600 hover:from-cyan-400 hover:to-blue-500 text-slate-950 font-bold text-xs flex items-center gap-2 disabled:opacity-50"
          >
            {mode === 'register' ? <UserPlus className="w-4 h-4" /> : <KeyRound className="w-4 h-4" />}
            <span>{loading ? 'Authenticating...' : mode === 'register' ? 'Create Account & Register Device' : 'Sign In'}</span>
          </button>
        </form>
      ) : (
        <div className="space-y-4">
          <div className="p-3.5 rounded-xl bg-slate-950/70 border border-slate-800 flex flex-wrap items-center justify-between gap-2 text-xs font-mono">
            <div>
              <span className="text-slate-400">Signed in as: </span>
              <span className="text-white font-bold">{user.display_name}</span>{' '}
              <span className="text-cyan-400">({user.email})</span>
            </div>
            <div className="flex items-center gap-3">
              <span className="px-2 py-0.5 rounded-full bg-cyan-950/70 border border-cyan-700/60 text-cyan-300">
                Tier: {activeTiers.length ? activeTiers.join(', ') : 'standard'}
              </span>
              <span className="text-emerald-400">{devices.length} Active Owned Device(s)</span>
            </div>
          </div>

          <form onSubmit={handleRedeemCode} className="p-3.5 rounded-xl bg-slate-950/50 border border-slate-800 space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-slate-300 font-semibold">Redeem Subscription Access Code</span>
              {entitlements.length > 0 && (
                <span className="text-[11px] font-mono text-emerald-300">
                  {entitlements.filter((e) => e.status === 'active').length} Active Entitlement(s)
                </span>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              <input
                type="text"
                value={redeemCodeInput}
                onChange={(e) => setRedeemCodeInput(e.target.value)}
                placeholder="HVK-XXXX-XXXX-XXXX"
                className="flex-1 min-w-[200px] px-3 py-2 rounded-xl bg-slate-950 border border-slate-800 text-white font-mono outline-none focus:border-cyan-500"
              />
              <button
                type="submit"
                disabled={redeeming || !redeemCodeInput.trim()}
                className="px-4 py-2 rounded-xl bg-cyan-500 hover:bg-cyan-400 text-slate-950 font-bold disabled:opacity-50"
              >
                {redeeming ? 'Redeeming...' : 'Redeem Code'}
              </button>
            </div>
          </form>

          {devices.length > 0 && (
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              {devices.map((dev) => (
                <div
                  key={dev.id}
                  className="p-3.5 rounded-xl bg-slate-950/60 border border-slate-800 flex items-center justify-between gap-3 text-xs"
                >
                  <div className="flex items-center gap-3 min-w-0">
                    {renderDeviceIcon(dev.device_type)}
                    <div className="min-w-0">
                      <p className="font-semibold text-white truncate">{dev.device_name}</p>
                      <p className="text-[10px] font-mono text-slate-400 truncate">
                        {dev.device_type.toUpperCase()} • v{dev.app_version || '0.4.0'} • {dev.id}
                      </p>
                    </div>
                  </div>
                  <button
                    onClick={() => handleRemoveDevice(dev.id, dev.device_name)}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-400 hover:bg-rose-950/40 transition-colors"
                    title="Remove device & revoke token"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
};
