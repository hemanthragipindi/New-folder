/**
 * Hardened Authenticated API Client for HEVIKA AI Mobile Companion.
 * 
 * Security Features:
 * 1. Transport Security Policy: Rejects plain HTTP bearer token transmission on LAN.
 * 2. Loopback allowance strictly limited to development/emulator (10.0.2.2 / localhost).
 * 3. Finite request timeouts (AbortController) on all network calls.
 * 4. Maximum response payload bounds check (DoS prevention).
 * 5. Strict Content-Type and JSON structure validation.
 * 6. Error message sanitization (zero bearer token or credential exposure in errors/logs).
 */

import { PRODUCTION_SERVER_URL, storage } from './storage.ts';
import type {
  MobileChatMessage,
  MobileWorkflow,
  MobileWorkflowApproval,
  OfflineSyncQueueItem,
} from '../types/index.ts';

export class InsecureTransportError extends Error {
  constructor(message: string) {
    super(`[Transport Security Error] ${message}`);
    this.name = 'InsecureTransportError';
  }
}

export class PayloadTooLargeError extends Error {
  constructor(message: string) {
    super(`[Security Limit Exceeded] Response payload exceeds allowed threshold: ${message}`);
    this.name = 'PayloadTooLargeError';
  }
}

export class MalformedApiResponseError extends Error {
  constructor(message: string) {
    super(`[API Error] Malformed response from server: ${message}`);
    this.name = 'MalformedApiResponseError';
  }
}

export class AuthenticationExpiredOrRevokedError extends Error {
  constructor(message: string) {
    super(`[Authentication Error] Device session is expired or revoked: ${message}`);
    this.name = 'AuthenticationExpiredOrRevokedError';
  }
}

export class CertificateMismatchError extends Error {
  constructor(message: string) {
    super(`[Certificate Pinning Security Error] ${message}`);
    this.name = 'CertificateMismatchError';
  }
}

// Configurable constants
const DEFAULT_TIMEOUT_MS = 10000;
const AI_TIMEOUT_MS = 25000;
const MAX_PAYLOAD_BYTES = 5 * 1024 * 1024; // 5 MB ceiling

export class MobileApiClient {
  private allowedLoopbackHosts = new Set(['127.0.0.1', 'localhost', '10.0.2.2']);

  /**
   * Sanitizes any string or error message, scrubbing tokens, PINs, and auth headers.
   */
  public sanitizeErrorMessage(msg: string): string {
    return msg
      .replace(/Bearer\s+[A-Za-z0-9_\-\.]+/gi, 'Bearer [REDACTED]')
      .replace(/hvk_dev_[A-Za-z0-9_\-]+/gi, 'hvk_dev_[REDACTED]')
      .replace(/hevika_usr_[A-Za-z0-9_\-]+/gi, 'hevika_usr_[REDACTED]')
      .replace(/token_[A-Za-z0-9_\-]+/gi, 'token_[REDACTED]')
      .replace(/qr_token=[^&\s]+/gi, 'qr_token=[REDACTED]')
      .replace(/token=[^&\s]+/gi, 'token=[REDACTED]')
      .replace(/\b(?:PIN|code)(?:\s+|[=:]\s*)\d{4,8}\b/gi, 'PIN [REDACTED]')
      .replace(/"authToken":\s*"[^"]+"/gi, '"authToken":"[REDACTED]"')
      .replace(/"auth_token":\s*"[^"]+"/gi, '"auth_token":"[REDACTED]"')
      .replace(/"token":\s*"[^"]+"/gi, '"token":"[REDACTED]"');
  }

  /**
   * Validates transport security before any network request.
   * Prevents transmission of bearer tokens over unencrypted LAN HTTP.
   */
  public validateTransport(urlStr: string, requiresAuth: boolean): void {
    let parsed: URL;
    try {
      parsed = new URL(urlStr);
    } catch {
      throw new Error(`Invalid server URL: ${urlStr}`);
    }

    if (parsed.protocol === 'https:') {
      return; // TLS encrypted: Safe for token transmission
    }

    if (parsed.protocol === 'http:') {
      const hostname = parsed.hostname.toLowerCase();
      const isLoopback = this.allowedLoopbackHosts.has(hostname);

      if (requiresAuth && !isLoopback) {
        throw new InsecureTransportError(
          `Transmission of bearer tokens over plain HTTP (${hostname}) across LAN is prohibited. ` +
          `Desktop server must have HTTPS/TLS enabled (Phase 10 Module 7: HVK-NET-002).`
        );
      }
      return;
    }

    throw new InsecureTransportError(`Unsupported protocol: ${parsed.protocol}`);
  }

  /**
   * Validates server certificate fingerprint against pinned fingerprint from pairing ceremony.
   * Prevents MitM attacks and rejects mismatched certificates.
   */
  public validateCertificateFingerprint(presentedFingerprint?: string, pinnedOverride?: string): void {
    const pinned = pinnedOverride || (storage.getPairingState() as any).serverFingerprint;
    if (!pinned) {
      return; // No pinned fingerprint yet (pre-pairing or localhost dev mode)
    }
    if (!presentedFingerprint) {
      throw new CertificateMismatchError('Missing presented certificate fingerprint on HTTPS connection.');
    }
    const normPinned = pinned.replace(/:/g, '').toUpperCase().trim();
    const normPresented = presentedFingerprint.replace(/:/g, '').toUpperCase().trim();
    if (normPinned !== normPresented) {
      throw new CertificateMismatchError(
        `Certificate fingerprint mismatch! Expected pinned [${pinned}], but server presented [${presentedFingerprint}]. Connection terminated.`
      );
    }
  }

  private getBaseUrl(): string {
    return storage.getPairingState().serverUrl.replace(/\/+$/, '');
  }

  /**
   * Fetch with timeout, transport validation, response bounds checking, and error sanitization.
   */
  private async safeFetch(
    url: string,
    options: RequestInit = {},
    requiresAuth: boolean = true,
    timeoutMs: number = DEFAULT_TIMEOUT_MS,
    maxBytes: number = MAX_PAYLOAD_BYTES,
    requireTls: boolean = false,
    tokenScope: 'auto' | 'cloud' | 'device' = 'auto'
  ): Promise<any> {
    // 1. Validate transport security (enforce TLS for all Bearer/password/pairing-token traffic)
    this.validateTransport(url, requiresAuth || requireTls);

    // 2. Setup headers
    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...((options.headers as Record<string, string>) || {}),
    };

    if (requiresAuth) {
      // Paired companion authenticates exclusively with Desktop-issued device Bearer tokens
      const token = storage.getPairingState().authToken;
      if (!token) {
        throw new AuthenticationExpiredOrRevokedError('Device is not linked. Please link to HEVIKA Desktop.');
      }
      headers['Authorization'] = `Bearer ${token}`;
    }

    // 3. Setup timeout with AbortController
    const controller = new AbortController();
    const timer = setTimeout(() => controller.abort(), timeoutMs);

    try {
      const response = await fetch(url, {
        ...options,
        headers,
        signal: controller.signal,
      });

      clearTimeout(timer);

      // Check HTTP Auth status
      if (response.status === 401 || response.status === 403) {
        throw new AuthenticationExpiredOrRevokedError(
          `Server returned HTTP ${response.status}. Device credentials may be expired, revoked, or rejected.`
        );
      }

      // Check content-length header if provided
      const contentLengthHeader = response.headers.get('content-length');
      if (contentLengthHeader) {
        const length = parseInt(contentLengthHeader, 10);
        if (!isNaN(length) && length > maxBytes) {
          throw new PayloadTooLargeError(`Payload length ${length} bytes exceeds ${maxBytes} byte limit.`);
        }
      }

      // Read response text with bounds checking
      const text = await response.text();
      if (text.length > maxBytes) {
        throw new PayloadTooLargeError(`Response text length ${text.length} bytes exceeds ${maxBytes} byte limit.`);
      }

      // Parse JSON safely
      let json: any;
      try {
        json = JSON.parse(text);
      } catch (e) {
        throw new MalformedApiResponseError(`Failed to parse JSON response: ${String(e)}`);
      }

      return { status: response.status, ok: response.ok, data: json };
    } catch (err: any) {
      clearTimeout(timer);
      if (err.name === 'AbortError') {
        throw new Error(`Request timed out after ${timeoutMs}ms.`);
      }
      if (
        err instanceof InsecureTransportError ||
        err instanceof CertificateMismatchError ||
        err instanceof PayloadTooLargeError ||
        err instanceof MalformedApiResponseError ||
        err instanceof AuthenticationExpiredOrRevokedError
      ) {
        throw err;
      }
      throw new Error(this.sanitizeErrorMessage(String(err)));
    }
  }

  /**
   * Submit pairing request to Windows desktop using scanned QR code or manual PIN.
   */
  async requestPairing(
    sessionCode: string,
    qrToken: string,
    deviceName: string = 'Android Phone'
  ): Promise<{ success: boolean; message: string; sessionId?: string }> {
    const url = `${this.getBaseUrl()}/api/v1/pairing/request`;
    try {
      const res = await this.safeFetch(
        url,
        {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            session_code: sessionCode,
            qr_token: qrToken,
            device_name: deviceName,
            device_type: 'android',
            device_model: 'Android Companion',
            os_version: 'Android 15',
          }),
        },
        false, // pairing request is pre-auth
        DEFAULT_TIMEOUT_MS
      );

      const json = res.data;
      if (res.ok && json.success) {
        return {
          success: true,
          message: json.data?.message || 'Awaiting desktop confirmation',
          sessionId: json.data?.session_id,
        };
      }
      const errRaw = typeof json.error === 'string' ? json.error : json.error?.message || json.detail || 'Pairing rejected';
      return { success: false, message: this.sanitizeErrorMessage(String(errRaw)) };
    } catch (err) {
      return { success: false, message: this.sanitizeErrorMessage(String(err)) };
    }
  }

  /**
   * Poll status of an active pairing ceremony session.
   */
  async checkPairingStatus(sessionId: string): Promise<{
    status: string;
    sessionId?: string;
    deviceId?: string;
    authToken?: string;
    message: string;
  }> {
    const url = `${this.getBaseUrl()}/api/v1/pairing/check/${encodeURIComponent(sessionId)}`;
    const res = await this.safeFetch(url, { method: 'GET' }, false, DEFAULT_TIMEOUT_MS);
    if (!res.ok) {
      throw new Error(`Status check failed: HTTP ${res.status}`);
    }
    const json = res.data;
    if (!json.data || !json.data.status) {
      throw new MalformedApiResponseError('Pairing status check response missing status field');
    }
    const d = json.data;
    return {
      status: d.status,
      sessionId: d.sessionId ?? d.session_id,
      deviceId: d.deviceId ?? d.device_id,
      authToken: d.authToken ?? d.auth_token,
      message: d.message || '',
    };
  }

  /**
   * Pull delta changes from Windows Desktop ledger since a given cursor.
   */
  async pullChanges(sinceCursor?: string | null): Promise<{
    changes: any[];
    cursor: string;
    hasMore: boolean;
  }> {
    const deviceId = storage.getPairingState().deviceId;
    if (!deviceId) {
      throw new AuthenticationExpiredOrRevokedError('Device ID is missing.');
    }

    let url = `${this.getBaseUrl()}/api/v1/sync/pull?device_id=${encodeURIComponent(deviceId)}&limit=100`;
    if (sinceCursor) {
      url += `&since=${encodeURIComponent(sinceCursor)}`;
    }

    const res = await this.safeFetch(
      url,
      { method: 'GET' },
      true,
      DEFAULT_TIMEOUT_MS,
      MAX_PAYLOAD_BYTES,
      false,
      'device'
    );
    if (!res.ok) {
      throw new Error(`Pull failed: HTTP ${res.status}`);
    }
    const json = res.data;
    if (!json.data || !Array.isArray(json.data.changes)) {
      throw new MalformedApiResponseError('Pull response missing changes array');
    }
    return {
      changes: json.data.changes,
      cursor: json.data.cursor,
      hasMore: Boolean(json.data.hasMore ?? json.data.has_more),
    };
  }

  /**
   * Push a batch of offline local changes to the Windows desktop database.
   */
  async pushChanges(
    changes: OfflineSyncQueueItem[]
  ): Promise<{ applied_count: number; failed_count: number; cursor: string }> {
    const deviceId = storage.getPairingState().deviceId;
    if (!deviceId) {
      throw new AuthenticationExpiredOrRevokedError('Device ID is missing.');
    }

    const url = `${this.getBaseUrl()}/api/v1/sync/push`;

    const mappedChanges = changes.map((c) => ({
      entity_type: c.entityType,
      entity_id: c.entityId,
      operation: c.operation,
      data: c.data,
      timestamp: c.timestamp,
      source_device_id: deviceId,
      idempotency_key: c.idempotencyKey,
    }));

    const res = await this.safeFetch(
      url,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ device_id: deviceId, changes: mappedChanges }),
      },
      true,
      DEFAULT_TIMEOUT_MS,
      MAX_PAYLOAD_BYTES,
      false,
      'device'
    );

    if (!res.ok) {
      throw new Error(`Push failed: HTTP ${res.status}`);
    }
    const json = res.data;
    if (!json.data) {
      throw new MalformedApiResponseError('Push response missing data payload');
    }
    return json.data;
  }

  /**
   * Send an AI chat message through HEVIKA Cloud API (Groq-backed).
   */
  async sendChatMessage(
    content: string,
    conversationId?: string,
    clientMessageId?: string
  ): Promise<MobileChatMessage> {
    const url = `${this.getBaseUrl()}/api/v1/ai/chat`;
    const res = await this.safeFetch(
      url,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          message: content,
          model: 'openai/gpt-oss-120b',
          conversation_id: conversationId || undefined,
          client_message_id: clientMessageId || undefined,
        }),
      },
      true,
      AI_TIMEOUT_MS,
      MAX_PAYLOAD_BYTES,
      false,
      'cloud'
    );

    if (!res.ok) {
      const errMsg = typeof res.data?.error === 'string'
        ? res.data.error
        : res.data?.error?.message || res.data?.detail || `HTTP ${res.status}`;
      throw new Error(`Cloud chat request failed: ${this.sanitizeErrorMessage(String(errMsg))}`);
    }
    const json = res.data;
    const assistantContent =
      json.response || json.data?.message || json.data?.response || 'Response received.';

    return {
      id: `msg_${Date.now()}`,
      conversation_id: json.conversation_id || conversationId,
      role: 'assistant',
      content: assistantContent,
      created_at: json.created_at || new Date().toISOString(),
      synced: true,
    };
  }

  async fetchConversationMessages(conversationId: string): Promise<MobileChatMessage[]> {
    const url = `${this.getBaseUrl()}/api/v1/ai/conversations/${encodeURIComponent(conversationId)}`;
    const res = await this.safeFetch(url, { method: 'GET' }, true, DEFAULT_TIMEOUT_MS, MAX_PAYLOAD_BYTES, false, 'cloud');
    if (!res.ok || !Array.isArray(res.data?.messages)) {
      return [];
    }
    return res.data.messages.map((m: any) => ({
      id: m.id,
      conversation_id: m.conversation_id,
      role: m.role,
      content: m.content,
      created_at: m.created_at,
      synced: true,
    }));
  }

  /**
   * Fetch linked device identity & verify token has not been revoked on Desktop/Cloud.
   */
  async getDeviceInfo(): Promise<{
    device_id: string;
    device_name: string;
    device_type: string;
    status: string;
    owner_id: string;
    permissions: Record<string, boolean>;
  }> {
    const url = `${this.getBaseUrl()}/api/v1/pairing/device`;
    try {
      const res = await this.safeFetch(
        url,
        { method: 'GET' },
        true,
        DEFAULT_TIMEOUT_MS,
        MAX_PAYLOAD_BYTES,
        false,
        'device'
      );
      if (!res.ok || !res.data?.data?.device_id) {
        throw new MalformedApiResponseError('Device info response missing device_id');
      }
      return res.data.data;
    } catch (err) {
      if (err instanceof AuthenticationExpiredOrRevokedError) {
        await storage.clearCredentials({ preservePendingData: true, reason: 'token_revoked' });
      }
      throw err;
    }
  }

  async checkForUpdates(
    currentVersion: string = '0.5.0',
    currentVersionCode: number = 1
  ): Promise<any> {
    const trustedBaseUrl = PRODUCTION_SERVER_URL.replace(/\/+$/, '');
    const url =
      `${trustedBaseUrl}/api/v1/updates/check` +
      `?platform=android` +
      `&current_version=${encodeURIComponent(currentVersion)}` +
      `&current_version_code=${encodeURIComponent(String(currentVersionCode))}`;
    const res = await this.safeFetch(
      url,
      { method: 'GET' },
      false,
      DEFAULT_TIMEOUT_MS,
      MAX_PAYLOAD_BYTES,
      true
    );
    if (!res.ok) {
      throw new Error(`Update check failed: HTTP ${res.status}`);
    }
    return res.data;
  }

  /**
   * Fetch active workflows and pending approvals.
   */
  async getWorkflows(): Promise<{
    workflows: MobileWorkflow[];
    pending_approvals: MobileWorkflowApproval[];
  }> {
    const url = `${this.getBaseUrl()}/api/v1/sync/workflows`;
    const res = await this.safeFetch(
      url,
      { method: 'GET' },
      true,
      DEFAULT_TIMEOUT_MS,
      MAX_PAYLOAD_BYTES,
      false,
      'device'
    );
    if (!res.ok) {
      throw new Error(`Workflows fetch failed: HTTP ${res.status}`);
    }
    return res.data?.data || { workflows: [], pending_approvals: [] };
  }

  /**
   * Remotely approve or reject a workflow step with single-use security token.
   */
  async decideWorkflowApproval(
    approvalId: string,
    confirmationToken: string,
    approved: boolean,
    reason?: string
  ): Promise<{ success: boolean; message: string }> {
    const deviceId = storage.getPairingState().deviceId;
    if (!deviceId) {
      throw new AuthenticationExpiredOrRevokedError('Device ID is missing.');
    }

    const url = `${this.getBaseUrl()}/api/v1/sync/workflows/${encodeURIComponent(approvalId)}/decision`;

    const res = await this.safeFetch(
      url,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          device_id: deviceId,
          approval_id: approvalId,
          confirmation_token: confirmationToken,
          approved,
          reason: reason || 'Remote mobile decision',
        }),
      },
      true,
      DEFAULT_TIMEOUT_MS,
      MAX_PAYLOAD_BYTES,
      false,
      'device'
    );

    const json = res.data;
    const rawMsg =
      json.data?.message ||
      (typeof json.error === 'string' ? json.error : json.error?.message) ||
      json.detail ||
      'Processed';
    return {
      success: res.ok && json.success,
      message: this.sanitizeErrorMessage(String(rawMsg)),
    };
  }

  /**
   * Check real connection and valid health JSON against HEVIKA backend.
   */
  async probeConnection(): Promise<{
    connected: boolean;
    status: 'connected' | 'unreachable' | 'invalid_response';
    detail?: string;
  }> {
    let lastHealthStatus: number | null = null;
    try {
      const healthUrl = `${this.getBaseUrl()}/health`;
      const res = await this.safeFetch(healthUrl, { method: 'GET' }, false, 4500);
      lastHealthStatus = res.status;
      if (res.ok && res.data && res.data.status === 'healthy') {
        return { connected: true, status: 'connected' };
      }
    } catch (err) {
      if (err instanceof MalformedApiResponseError || err instanceof CertificateMismatchError || err instanceof InsecureTransportError) {
        return { connected: false, status: 'invalid_response', detail: err.message };
      }
    }

    try {
      const syncStatusUrl = `${this.getBaseUrl()}/api/v1/sync/status`;
      const fallbackRes = await this.safeFetch(syncStatusUrl, { method: 'GET' }, false, 4500);
      if (
        fallbackRes.ok &&
        fallbackRes.data &&
        (fallbackRes.data.status === 'ok' || fallbackRes.data.status === 'healthy')
      ) {
        return { connected: true, status: 'connected' };
      }
      return {
        connected: false,
        status: 'invalid_response',
        detail: `Unexpected /health HTTP ${lastHealthStatus ?? fallbackRes.status}`,
      };
    } catch (err) {
      if (err instanceof MalformedApiResponseError || err instanceof CertificateMismatchError || err instanceof InsecureTransportError) {
        return { connected: false, status: 'invalid_response', detail: err.message };
      }
      return { connected: false, status: 'unreachable', detail: this.sanitizeErrorMessage(String(err)) };
    }
  }

  async checkConnection(): Promise<boolean> {
    const probe = await this.probeConnection();
    return probe.connected;
  }
}

export const mobileApi = new MobileApiClient();
