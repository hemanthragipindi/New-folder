/**
 * Admin Portal & Access Code Management API client.
 * Stores admin session tokens exclusively in sessionStorage (cleared on tab close, logout, or 401).
 */

import { resolveCloudApiBaseUrl } from './api';

const ADMIN_TOKEN_KEY = 'hevika_admin_session_token';
const ADMIN_PROFILE_KEY = 'hevika_admin_profile';

export type AdminRole = 'super_admin' | 'admin' | 'support' | 'viewer';

export interface AdminUserContext {
  admin_id: string;
  user_id: string;
  email: string;
  display_name: string;
  role: AdminRole;
  permissions: string[];
  session_id?: string;
  expires_at?: string;
}

export interface RbacMatrixRow {
  capability: string;
  super_admin: string;
  admin: string;
  support: string;
  viewer: string;
}

export interface AdminDashboardData {
  users: { total: number; active: number; disabled_or_suspended: number };
  devices: {
    total: number;
    active: number;
    cloud_registered: number;
    cloud_active: number;
    lan_paired: number;
    lan_active: number;
  };
  access_codes: {
    total: number;
    redeemed: number;
    unused: number;
    expired: number;
    revoked: number;
    total_redemptions: number;
    active_entitlements: number;
  };
  recent_activity: AdminAuditLogItem[];
  service_health: {
    database_ready: boolean;
    cloud_mode: boolean;
    ai_provider: string;
    primary_model: string;
    groq_configured: boolean;
    environment: string;
    checked_at: string;
  };
}

export interface AdminUserSummary {
  id: string;
  email: string;
  display_name: string;
  status: 'active' | 'suspended' | 'disabled';
  created_at: string;
  updated_at: string;
  admin_role?: AdminRole | null;
  active_devices_count: number;
  active_tiers: string[];
}

export interface AdminDeviceItem {
  id: string;
  source: 'cloud' | 'paired';
  user_id: string;
  user_email?: string | null;
  user_name?: string | null;
  device_name: string;
  device_type: string;
  platform?: string | null;
  app_version?: string | null;
  status: string;
  created_at: string;
  last_seen_at: string;
  revoked_at?: string | null;
}

export type AccessCodePurpose = 'subscription' | 'registration';

export interface AdminAccessCodeItem {
  id: string;
  code_prefix: string;
  masked_code: string;
  batch_id?: string | null;
  purpose?: AccessCodePurpose;
  tier: string;
  entitlements: string[];
  description?: string | null;
  max_uses: number;
  uses_count: number;
  remaining_uses: number;
  computed_status: string;
  expires_at?: string | null;
  revoked_at?: string | null;
  revoked_by?: string | null;
  revoked_reason?: string | null;
  created_by: string;
  created_at: string;
  updated_at: string;
}

export interface CreatedPlaintextAccessCode {
  id: string;
  code_prefix: string;
  plaintext_code: string;
  batch_id?: string | null;
  purpose?: AccessCodePurpose;
  tier: string;
  entitlements: string[];
  description?: string | null;
  max_uses: number;
  uses_count: number;
  expires_at?: string | null;
  created_at: string;
}

export interface AdminRedemptionItem {
  id: string;
  code_id: string;
  code_prefix: string;
  user_id: string;
  user_email: string;
  user_name: string;
  tier: string;
  status: string;
  ip_address?: string | null;
  redeemed_at: string;
}

export interface AdminEntitlementItem {
  id: string;
  user_id: string;
  user_email: string;
  user_name: string;
  tier: string;
  features: string[];
  source_type: string;
  source_code_id?: string | null;
  status: string;
  granted_at: string;
  expires_at?: string | null;
  revoked_at?: string | null;
}

export interface AdminAuditLogItem {
  id: string;
  actor_admin_id?: string | null;
  actor_email?: string | null;
  actor_role?: string | null;
  action: string;
  target_type: string;
  target_id?: string | null;
  success: boolean;
  details: Record<string, unknown>;
  ip_address?: string | null;
  created_at: string;
}

export interface AdminAccountRow {
  admin_id: string;
  user_id: string;
  email: string;
  display_name: string;
  user_status: string;
  role: AdminRole;
  is_active: boolean;
  granted_by?: string | null;
  notes?: string | null;
  created_at: string;
  updated_at: string;
}

export function hasAdminPermission(admin: AdminUserContext | null, permission: string): boolean {
  if (!admin || !Array.isArray(admin.permissions)) {
    return false;
  }
  return admin.permissions.includes(permission);
}

class AdminApiError extends Error {
  public readonly status: number;
  constructor(message: string, status: number) {
    super(message);
    this.name = 'AdminApiError';
    this.status = status;
  }
}

export { AdminApiError };

class AdminApiClient {
  private get baseUrl(): string {
    return resolveCloudApiBaseUrl();
  }

  public getStoredToken(): string | null {
    try {
      return typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(ADMIN_TOKEN_KEY) : null;
    } catch {
      return null;
    }
  }

  public getStoredAdmin(): AdminUserContext | null {
    try {
      const raw = typeof sessionStorage !== 'undefined' ? sessionStorage.getItem(ADMIN_PROFILE_KEY) : null;
      return raw ? (JSON.parse(raw) as AdminUserContext) : null;
    } catch {
      return null;
    }
  }

  public persistSession(token: string, admin: AdminUserContext): void {
    try {
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.setItem(ADMIN_TOKEN_KEY, token);
        sessionStorage.setItem(ADMIN_PROFILE_KEY, JSON.stringify(admin));
      }
    } catch {
      // Ignore storage quota failures
    }
  }

  public clearSession(): void {
    try {
      if (typeof sessionStorage !== 'undefined') {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY);
        sessionStorage.removeItem(ADMIN_PROFILE_KEY);
      }
    } catch {
      // Ignore storage errors
    }
  }

  private async request<T>(path: string, init: RequestInit = {}, auth: boolean = true): Promise<T> {
    const headers: Record<string, string> = {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      ...((init.headers as Record<string, string>) || {}),
    };
    if (auth) {
      const tok = this.getStoredToken();
      if (!tok) {
        throw new AdminApiError('Administrator session required.', 401);
      }
      headers.Authorization = `Bearer ${tok}`;
    }

    const res = await fetch(`${this.baseUrl}${path}`, {
      ...init,
      headers,
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (auth && res.status === 401) {
        this.clearSession();
      }
      const msg =
        (json?.error && typeof json.error.message === 'string' && json.error.message) ||
        (typeof json?.detail === 'string' && json.detail) ||
        `Request failed (${res.status})`;
      throw new AdminApiError(msg, res.status);
    }
    return json as T;
  }

  async getBootstrapStatus(): Promise<{ initialized: boolean }> {
    return this.request('/api/v1/admin/bootstrap/status', { method: 'GET' }, false);
  }

  async bootstrapSuperAdmin(params: {
    email: string;
    password: string;
    display_name: string;
    bootstrap_token: string;
  }): Promise<any> {
    return this.request(
      '/api/v1/admin/bootstrap',
      { method: 'POST', body: JSON.stringify(params) },
      false
    );
  }

  async login(email: string, password: string): Promise<{ admin: AdminUserContext; access_token: string; expires_at: string }> {
    const data = await this.request<{ access_token: string; expires_at: string; admin: AdminUserContext }>(
      '/api/v1/admin/auth/login',
      { method: 'POST', body: JSON.stringify({ email, password }) },
      false
    );
    this.persistSession(data.access_token, data.admin);
    return data;
  }

  async me(): Promise<{ admin: AdminUserContext; rbac_matrix: RbacMatrixRow[] }> {
    const data = await this.request<{ admin: AdminUserContext; rbac_matrix: RbacMatrixRow[] }>(
      '/api/v1/admin/auth/me',
      { method: 'GET' },
      true
    );
    const tok = this.getStoredToken();
    if (tok && data.admin) {
      this.persistSession(tok, data.admin);
    }
    return data;
  }

  async logout(): Promise<void> {
    try {
      if (this.getStoredToken()) {
        await this.request('/api/v1/admin/auth/logout', { method: 'POST' }, true);
      }
    } finally {
      this.clearSession();
    }
  }

  async getDashboard(): Promise<AdminDashboardData> {
    const res = await this.request<{ data: AdminDashboardData }>('/api/v1/admin/dashboard');
    return res.data;
  }

  async listUsers(search?: string, statusFilter?: string): Promise<{ users: AdminUserSummary[]; total: number }> {
    const q = new URLSearchParams();
    if (search) q.set('search', search);
    if (statusFilter) q.set('status_filter', statusFilter);
    const suffix = q.toString() ? `?${q.toString()}` : '';
    return this.request(`/api/v1/admin/users${suffix}`);
  }

  async getUserDetails(userId: string): Promise<any> {
    const res = await this.request<{ user: any }>(`/api/v1/admin/users/${encodeURIComponent(userId)}`);
    return res.user;
  }

  async updateUserStatus(userId: string, status: 'active' | 'suspended' | 'disabled', reason?: string): Promise<any> {
    return this.request(`/api/v1/admin/users/${encodeURIComponent(userId)}/status`, {
      method: 'PATCH',
      body: JSON.stringify({ status, reason }),
    });
  }

  async listDevices(search?: string): Promise<{ devices: AdminDeviceItem[]; total: number }> {
    const q = search ? `?search=${encodeURIComponent(search)}` : '';
    return this.request(`/api/v1/admin/devices${q}`);
  }

  async revokeDevice(deviceId: string, source: 'cloud' | 'paired', reason?: string): Promise<any> {
    return this.request(`/api/v1/admin/devices/${encodeURIComponent(deviceId)}/revoke`, {
      method: 'POST',
      body: JSON.stringify({ source, reason }),
    });
  }

  async createAccessCodes(payload: {
    count: number;
    max_uses: number;
    purpose?: AccessCodePurpose;
    tier: string;
    entitlements: string[];
    expires_in_hours?: number;
    description?: string;
  }): Promise<{ batch_id?: string | null; count: number; codes: CreatedPlaintextAccessCode[] }> {
    return this.request('/api/v1/admin/access-codes', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async listAccessCodes(
    statusFilter?: string,
    tier?: string,
    purpose?: AccessCodePurpose | ''
  ): Promise<{ codes: AdminAccessCodeItem[]; total: number }> {
    const q = new URLSearchParams();
    if (statusFilter) q.set('status_filter', statusFilter);
    if (tier) q.set('tier', tier);
    if (purpose) q.set('purpose', purpose);
    const suffix = q.toString() ? `?${q.toString()}` : '';
    return this.request(`/api/v1/admin/access-codes${suffix}`);
  }

  async revokeAccessCode(codeId: string, reason?: string): Promise<any> {
    return this.request(`/api/v1/admin/access-codes/${encodeURIComponent(codeId)}/revoke`, {
      method: 'POST',
      body: JSON.stringify({ reason }),
    });
  }

  async regenerateAccessCode(codeId: string): Promise<{ replaced_code_id: string; new_code: CreatedPlaintextAccessCode }> {
    return this.request(`/api/v1/admin/access-codes/${encodeURIComponent(codeId)}/regenerate`, {
      method: 'POST',
      body: JSON.stringify({}),
    });
  }

  async getCodeRedemptions(codeId: string): Promise<{ redemptions: AdminRedemptionItem[]; total: number }> {
    return this.request(`/api/v1/admin/access-codes/${encodeURIComponent(codeId)}/redemptions`);
  }

  async listAllRedemptions(): Promise<{ redemptions: AdminRedemptionItem[]; total: number }> {
    return this.request('/api/v1/admin/redemptions');
  }

  async listAllEntitlements(): Promise<{ entitlements: AdminEntitlementItem[]; total: number }> {
    return this.request('/api/v1/admin/entitlements');
  }

  async listAuditLogs(action?: string): Promise<{ logs: AdminAuditLogItem[]; count: number }> {
    const q = action ? `?action=${encodeURIComponent(action)}` : '';
    return this.request(`/api/v1/admin/audit-logs${q}`);
  }

  async getSystemHealth(): Promise<{ health: any }> {
    return this.request('/api/v1/admin/system/health');
  }

  async listAdministrators(): Promise<{ administrators: AdminAccountRow[] }> {
    return this.request('/api/v1/admin/administrators');
  }

  async upsertAdministrator(payload: { email: string; role: AdminRole; is_active: boolean; notes?: string }): Promise<any> {
    return this.request('/api/v1/admin/administrators', {
      method: 'POST',
      body: JSON.stringify(payload),
    });
  }

  async updatePolicyThreshold(payload: {
    platform: 'windows' | 'android';
    minimum_supported_version?: string;
    grace_period_hours?: number;
    critical_security_update?: boolean;
  }): Promise<any> {
    return this.request('/api/v1/admin/settings/update-policy', {
      method: 'PUT',
      body: JSON.stringify(payload),
    });
  }
}

export const adminApi = new AdminApiClient();
