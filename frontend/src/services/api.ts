import {
  AIStatusResponse,
  AssistantStatus,
  AssistantState,
  ChatResponse,
  Conversation,
  ConversationWithMessages,
  HealthResponse,
  ModelInfo,
  RootResponse,
  SystemInfoResponse,
  VoiceSystemStatus,
  AudioDevicesResponse,
  STTTranscriptionResponse,
  TTSVoicesResponse,
  TTSResponse,
  WakeWordStatus,
  SpeakerStatusResponse,
  SpeakerProfile,
  SpeakerVerifyResponse,
  DefaultModelDetails,
  ModelPullProgress,
  AppItem,
  ProcessItem,
  AppCloseConfirmResponse,
  PermissionItem,
  ApprovedDirectoryItem,
  FileItem,
  ReadDocumentResponse,
  SystemTelemetryResponse,
  DetailedHardwareMetrics,
  NotificationItem,
  CreateNotificationRequest,
  SystemNotificationListenerStatus,
  ActionAuditItem,
  ActionExecutionResult,
  WorkflowStepRequest,
  WorkflowExecutionResult,
  MemoryItem,
  CreateMemoryRequest,
  UpdateMemoryRequest,
  PersonalProfileData,
  UpdateProfileRequest,
  TaskItem,
  CreateTaskRequest,
  UpdateTaskRequest,
  ScheduledReminderItem,
  CreateReminderRequest,
  CalendarEventItem,
  CreateCalendarEventRequest,
  UpdateCalendarEventRequest,
  ConflictDetectionResult,
  ConnectedServiceItem,
  PersonalOverviewSummary,
  WorkflowModel,
  WorkflowCreateRequest,
  WorkflowApprovalItem,
  WorkflowApprovalDecisionRequest,
  WorkflowScheduleItem,
  WorkflowScheduleCreateRequest,
  WorkflowTemplateItem,
  ToolDefinitionModel,
  WorkflowOverviewSummary,
  HardwareSpecsResponse,
  LiveTelemetryResponse,
  PerformanceSettingsModel,
  ModeUpdateRequest,
  HardwareAdaptabilityResponse,
  AIPerformanceMetrics,
  VoicePerformanceMetrics,
  BenchmarkSuiteResponse,
  PairingStartResponse,
  PendingPairingRequest,
  PairedDeviceItem,
  SyncStatusResponse,
} from '../types';

export const PRODUCTION_CLOUD_API_URL = 'https://hevika-ai.onrender.com';
export const LOCAL_WINDOWS_AGENT_URL = 'http://127.0.0.1:8000';

export const isTauriDesktop = (): boolean => {
  return (
    typeof window !== 'undefined' &&
    ('__TAURI_INTERNALS__' in window || '__TAURI__' in window)
  );
};

export const resolveCloudApiBaseUrl = (): string => {
  const envUrl = typeof import.meta !== 'undefined' && (import.meta as any).env?.VITE_API_URL;
  if (envUrl && typeof envUrl === 'string' && envUrl.trim()) {
    const cleaned = envUrl.trim().replace(/\/+$/, '');
    const lower = cleaned.toLowerCase();
    // Guard against obsolete or unrelated domains ever overriding the active HEVIKA Cloud backend
    if (
      lower.includes('api.hevikafunds.in') ||
      lower.includes('hevika-backend.onrender.com') ||
      lower.includes('hevika-bacend.onrender.com')
    ) {
      return PRODUCTION_CLOUD_API_URL;
    }
    return cleaned;
  }

  return PRODUCTION_CLOUD_API_URL;
};

export const resolveDefaultApiBaseUrl = (): string => {
  if (isTauriDesktop()) {
    return LOCAL_WINDOWS_AGENT_URL;
  }
  if (typeof window !== 'undefined' && window.location) {
    const hostname = window.location.hostname.toLowerCase();
    if (hostname === 'localhost' || hostname === '127.0.0.1') {
      return LOCAL_WINDOWS_AGENT_URL;
    }
  }
  return resolveCloudApiBaseUrl();
};

const API_BASE_URL = resolveDefaultApiBaseUrl();
const CLOUD_API_URL = resolveCloudApiBaseUrl();

function extractApiErrorMessage(errData: unknown, fallback: string): string {
  if (!errData || typeof errData !== 'object') {
    return fallback;
  }
  const obj = errData as {
    error?: { message?: unknown };
    detail?: unknown;
    message?: unknown;
  };
  if (obj.error && typeof obj.error.message === 'string' && obj.error.message.trim()) {
    return obj.error.message;
  }
  if (typeof obj.detail === 'string' && obj.detail.trim()) {
    return obj.detail;
  }
  if (typeof obj.message === 'string' && obj.message.trim()) {
    return obj.message;
  }
  return fallback;
}

export function resolveAudioUploadFilename(blob: Blob): string {
  const mime = (blob.type || '').split(';')[0].trim().toLowerCase();
  if (mime === 'audio/wav' || mime === 'audio/x-wav' || mime === 'audio/wave' || mime === 'audio/vnd.wave') {
    return 'recording.wav';
  }
  if (mime === 'audio/ogg' || mime === 'audio/opus') {
    return 'recording.ogg';
  }
  if (mime === 'audio/mp4' || mime === 'audio/x-m4a' || mime === 'audio/m4a' || mime === 'audio/aac') {
    return 'recording.m4a';
  }
  if (mime === 'audio/mpeg' || mime === 'audio/mp3') {
    return 'recording.mp3';
  }
  if (mime === 'audio/flac') {
    return 'recording.flac';
  }
  if (mime === 'audio/webm' || mime === 'video/webm' || !mime) {
    return 'recording.webm';
  }
  return 'recording.bin';
}

export type CloudErrorCategory =
  | 'offline'
  | 'timeout'
  | 'cors_or_network'
  | 'auth'
  | 'rate_limit'
  | 'provider'
  | 'http';

export class CloudRequestError extends Error {
  public readonly category: CloudErrorCategory;
  public readonly status?: number;
  public readonly retryable: boolean;

  constructor(
    message: string,
    category: CloudErrorCategory,
    status?: number,
    retryable: boolean = false
  ) {
    super(message);
    this.name = 'CloudRequestError';
    this.category = category;
    this.status = status;
    this.retryable = retryable;
  }
}

export function classifyCloudFetchError(err: unknown, baseUrl: string, timedOut: boolean = false): CloudRequestError {
  if (err instanceof CloudRequestError) {
    return err;
  }
  if (timedOut) {
    return new CloudRequestError(
      `HEVIKA Cloud (${baseUrl}) timed out while waking up or responding. Please retry in a few seconds.`,
      'timeout',
      504,
      true
    );
  }
  if (typeof navigator !== 'undefined' && navigator.onLine === false) {
    return new CloudRequestError(
      'No internet connection detected. Check your network connection; local Windows controls remain available.',
      'offline',
      undefined,
      false
    );
  }
  const rawMsg = err instanceof Error ? err.message : String(err);
  const lower = rawMsg.toLowerCase();
  if (
    lower.includes('failed to fetch') ||
    lower.includes('networkerror') ||
    lower.includes('load failed') ||
    lower.includes('connection refused')
  ) {
    return new CloudRequestError(
      `Unable to reach HEVIKA Cloud (${baseUrl}) due to a network, TLS, or CORS/proxy error.`,
      'cors_or_network',
      undefined,
      true
    );
  }
  return new CloudRequestError(rawMsg || 'Unknown cloud request error.', 'http', undefined, false);
}

export function classifyCloudHttpError(
  statusCode: number,
  errBody: unknown,
  statusText: string,
  baseUrl: string
): CloudRequestError {
  const serverMsg = extractApiErrorMessage(errBody, '');
  if (statusCode === 401 || statusCode === 403) {
    return new CloudRequestError(
      serverMsg || 'Cloud authentication failed or session expired. Please sign in again.',
      'auth',
      statusCode,
      false
    );
  }
  if (statusCode === 429) {
    return new CloudRequestError(
      serverMsg || 'HEVIKA Cloud AI rate limit reached (HTTP 429). Please wait briefly and try again.',
      'rate_limit',
      429,
      true
    );
  }
  if (statusCode === 503) {
    return new CloudRequestError(
      serverMsg || 'HEVIKA Cloud API is reachable, but the Groq AI provider is temporarily unavailable (HTTP 503).',
      'provider',
      503,
      true
    );
  }
  if (statusCode === 502 || statusCode === 504) {
    return new CloudRequestError(
      serverMsg || `HEVIKA Cloud (${baseUrl}) is waking up from cold start or overloaded (HTTP ${statusCode}).`,
      'timeout',
      statusCode,
      true
    );
  }
  return new CloudRequestError(
    serverMsg || `Cloud request failed (HTTP ${statusCode}): ${statusText}`,
    'http',
    statusCode,
    false
  );
}

export async function fetchCloudWithRetry(
  url: string,
  init: RequestInit,
  cloudBaseUrl: string,
  options: { maxRetries?: number; timeoutMs?: number; baseDelayMs?: number } = {}
): Promise<Response> {
  const maxRetries = options.maxRetries ?? 2;
  const timeoutMs = options.timeoutMs ?? 25000;
  const baseDelayMs = options.baseDelayMs ?? 900;
  const externalSignal = init.signal ?? undefined;

  let lastError: CloudRequestError | null = null;

  for (let attempt = 0; attempt <= maxRetries; attempt++) {
    if (externalSignal?.aborted) {
      throw new DOMException('Generation stopped by user.', 'AbortError');
    }

    const attemptController = new AbortController();
    let timedOut = false;
    const timeoutHandle = setTimeout(() => {
      timedOut = true;
      attemptController.abort();
    }, timeoutMs);

    const onExternalAbort = () => attemptController.abort();
    externalSignal?.addEventListener('abort', onExternalAbort, { once: true });

    try {
      const res = await fetch(url, {
        ...init,
        signal: attemptController.signal,
      });

      if (res.ok) {
        return res;
      }

      const body = await res.clone().json().catch(() => null);
      const httpErr = classifyCloudHttpError(res.status, body, res.statusText, cloudBaseUrl);

      if (!httpErr.retryable || attempt >= maxRetries) {
        throw httpErr;
      }

      lastError = httpErr;
      const retryAfterHeader = res.headers.get('Retry-After');
      const retryAfterSec = retryAfterHeader ? Number(retryAfterHeader) : NaN;
      const backoffMs =
        Number.isFinite(retryAfterSec) && retryAfterSec > 0
          ? Math.min(3500, retryAfterSec * 1000)
          : Math.min(3600, baseDelayMs * Math.pow(2, attempt));

      await new Promise((resolve) => setTimeout(resolve, backoffMs));
    } catch (err: unknown) {
      if (externalSignal?.aborted) {
        throw new DOMException('Generation stopped by user.', 'AbortError');
      }
      const classified = classifyCloudFetchError(err, cloudBaseUrl, timedOut);
      if (!classified.retryable || attempt >= maxRetries) {
        throw classified;
      }
      lastError = classified;
      const backoffMs = Math.min(3600, baseDelayMs * Math.pow(2, attempt));
      await new Promise((resolve) => setTimeout(resolve, backoffMs));
    } finally {
      clearTimeout(timeoutHandle);
      externalSignal?.removeEventListener('abort', onExternalAbort);
    }
  }

  throw lastError || new CloudRequestError('HEVIKA Cloud request failed.', 'http', undefined, false);
}

function formatNetworkError(err: unknown, baseUrl: string): string {
  if (err instanceof DOMException && err.name === 'AbortError') {
    return 'Generation stopped by user.';
  }
  if (err instanceof CloudRequestError) {
    return err.message;
  }
  if (baseUrl.includes('hevikafunds.in') || baseUrl.includes('onrender.com')) {
    return classifyCloudFetchError(err, baseUrl, false).message;
  }
  const rawMsg = err instanceof Error ? err.message : String(err);
  if (
    rawMsg.toLowerCase().includes('failed to fetch') ||
    rawMsg.toLowerCase().includes('networkerror') ||
    rawMsg.toLowerCase().includes('connection refused')
  ) {
    return `Unable to connect to HEVIKA Local Windows Agent on ${baseUrl}.`;
  }
  return rawMsg;
}

const CLOUD_TOKEN_KEY = 'hevika_cloud_access_token';
const CLOUD_USER_KEY = 'hevika_cloud_user';
const CLOUD_DEVICE_KEY = 'hevika_cloud_device_id';

export interface CloudUserProfile {
  id: string;
  email: string;
  display_name: string;
  created_at: string;
}

export interface AuthSessionPayload {
  access_token: string;
  token_type: string;
  expires_at: string;
  session_id: string;
  device_id: string;
  user: CloudUserProfile;
}

class ApiService {
  private baseUrl: string;
  private cloudUrl: string;

  constructor(baseUrl: string = API_BASE_URL, cloudUrl: string = CLOUD_API_URL) {
    this.baseUrl = baseUrl;
    this.cloudUrl = cloudUrl;
  }

  public setBaseUrl(newUrl: string): void {
    this.baseUrl = newUrl.replace(/\/+$/, '');
  }

  public getBaseUrl(): string {
    return this.baseUrl;
  }

  public getCloudBaseUrl(): string {
    return this.cloudUrl;
  }

  public getStoredToken(): string | null {
    try {
      return typeof localStorage !== 'undefined' ? localStorage.getItem(CLOUD_TOKEN_KEY) : null;
    } catch {
      return null;
    }
  }

  public getStoredUser(): CloudUserProfile | null {
    try {
      const raw = typeof localStorage !== 'undefined' ? localStorage.getItem(CLOUD_USER_KEY) : null;
      return raw ? JSON.parse(raw) : null;
    } catch {
      return null;
    }
  }

  public getStoredDeviceId(): string | null {
    try {
      return typeof localStorage !== 'undefined' ? localStorage.getItem(CLOUD_DEVICE_KEY) : null;
    } catch {
      return null;
    }
  }

  public persistAuthSession(payload: AuthSessionPayload): void {
    try {
      if (typeof localStorage !== 'undefined') {
        localStorage.setItem(CLOUD_TOKEN_KEY, payload.access_token);
        localStorage.setItem(CLOUD_USER_KEY, JSON.stringify(payload.user));
        localStorage.setItem(CLOUD_DEVICE_KEY, payload.device_id);
      }
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event('hevika-auth-changed'));
      }
    } catch {
      // ignore storage errors
    }
  }

  public clearAuthSession(): void {
    try {
      if (typeof localStorage !== 'undefined') {
        localStorage.removeItem(CLOUD_TOKEN_KEY);
        localStorage.removeItem(CLOUD_USER_KEY);
        localStorage.removeItem(CLOUD_DEVICE_KEY);
      }
      if (typeof window !== 'undefined') {
        window.dispatchEvent(new Event('hevika-auth-changed'));
      }
    } catch {
      // ignore
    }
  }

  public isSafeHttpsUrl(url?: string | null): boolean {
    if (!url || !url.trim()) return false;
    try {
      const parsed = new URL(url.trim());
      return parsed.protocol === 'https:';
    } catch {
      return false;
    }
  }

  private getCloudHeaders(extra: Record<string, string> = {}): Record<string, string> {
    const headers: Record<string, string> = {
      Accept: 'application/json',
      ...extra,
    };
    const token = this.getStoredToken();
    if (token) {
      headers['Authorization'] = `Bearer ${token}`;
    }
    return headers;
  }

  async getCloudHealth(): Promise<HealthResponse> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/health`,
      { headers: { Accept: 'application/json' } },
      this.cloudUrl,
      { maxRetries: 1, timeoutMs: 12000, baseDelayMs: 600 }
    );
    return res.json();
  }

  async evaluateLocalIntent(message: string): Promise<{ matched: boolean; reply?: string | null }> {
    if (!isTauriDesktop()) {
      return { matched: false };
    }
    try {
      const res = await fetch(`${this.baseUrl}/api/v1/system/actions/evaluate`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({ message }),
      });
      if (!res.ok) return { matched: false };
      return res.json();
    } catch {
      return { matched: false };
    }
  }

  async getRoot(): Promise<RootResponse> {
    const res = await fetch(`${this.baseUrl}/`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch root: ${res.statusText}`);
    }
    return res.json();
  }

  async getHealth(): Promise<HealthResponse> {
    const res = await fetch(`${this.baseUrl}/health`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch health: ${res.statusText}`);
    }
    return res.json();
  }

  async getInfo(): Promise<SystemInfoResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/info`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch system info: ${res.statusText}`);
    }
    return res.json();
  }

  // Floating Assistant State API
  async getAssistantState(): Promise<AssistantStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/assistant/state`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch assistant state: ${res.statusText}`);
    }
    return res.json();
  }

  async updateAssistantState(update: {
    state?: AssistantState;
    overlay_visible?: boolean;
    wake_word_active?: boolean;
    current_transcript?: string;
    last_response?: string;
  }): Promise<AssistantStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/assistant/state`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(update),
    });
    if (!res.ok) {
      throw new Error(`Failed to update assistant state: ${res.statusText}`);
    }
    return res.json();
  }

  async wakeAssistant(): Promise<AssistantStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/assistant/wake`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to trigger wake word: ${res.statusText}`);
    }
    return res.json();
  }

  async dismissAssistant(): Promise<AssistantStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/assistant/dismiss`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to dismiss assistant: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Cloud AI Intelligence (HEVIKA Cloud -> Groq)
  // ==========================================

  async getAIStatus(model?: string): Promise<AIStatusResponse> {
    const url = model
      ? `${this.cloudUrl}/api/v1/ai/status?model=${encodeURIComponent(model)}`
      : `${this.cloudUrl}/api/v1/ai/status`;
    const res = await fetchCloudWithRetry(
      url,
      { headers: this.getCloudHeaders() },
      this.cloudUrl,
      { maxRetries: 2, timeoutMs: 20000, baseDelayMs: 800 }
    );
    return res.json();
  }

  async getAIModels(): Promise<{ models: ModelInfo[]; count: number }> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/ai/models`,
      { headers: this.getCloudHeaders() },
      this.cloudUrl,
      { maxRetries: 2, timeoutMs: 18000, baseDelayMs: 700 }
    );
    return res.json();
  }

  async getDefaultModelInfo(): Promise<DefaultModelDetails> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/ai/models/info`,
      { headers: this.getCloudHeaders() },
      this.cloudUrl,
      { maxRetries: 1, timeoutMs: 15000 }
    );
    return res.json();
  }

  async pullModelStream(
    model: string,
    onProgress: (chunk: ModelPullProgress) => void,
    onDone: (model: string) => void,
    onError: (errorMsg: string) => void,
    signal?: AbortSignal
  ): Promise<void> {
    try {
      const res = await fetch(`${this.baseUrl}/api/v1/ai/models/pull`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ model }),
        signal,
      });

      if (!res.ok) {
        throw new Error(`Model pull failed with status ${res.status}: ${res.statusText}`);
      }

      const reader = res.body?.getReader();
      if (!reader) {
        throw new Error('ReadableStream not supported on this device.');
      }

      const decoder = new TextDecoder('utf-8');
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          const trimmed = line.trim();
          if (trimmed.startsWith('data: ')) {
            const rawData = trimmed.slice(6);
            try {
              const data = JSON.parse(rawData);
              if (data.type === 'progress') {
                onProgress(data);
              } else if (data.type === 'done') {
                onDone(data.model || model);
              } else if (data.type === 'error') {
                onError(data.message || 'Unknown error during download');
              }
            } catch {
              // ignore parse errors on partial chunks
            }
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        onError('Download cancelled by user.');
        return;
      }
      onError(formatNetworkError(err, this.baseUrl));
    }
  }

  async listConversations(): Promise<Conversation[]> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/ai/conversations`,
      { headers: this.getCloudHeaders() },
      this.cloudUrl
    );
    return res.json();
  }

  async getConversation(id: string): Promise<ConversationWithMessages> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/ai/conversations/${encodeURIComponent(id)}`,
      { headers: this.getCloudHeaders() },
      this.cloudUrl
    );
    return res.json();
  }

  async createConversation(title?: string, model?: string): Promise<Conversation> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/ai/conversations`,
      {
        method: 'POST',
        headers: this.getCloudHeaders({ 'Content-Type': 'application/json' }),
        body: JSON.stringify({ title, model }),
      },
      this.cloudUrl
    );
    return res.json();
  }

  async deleteConversation(id: string): Promise<{ success: boolean; message: string }> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/ai/conversations/${encodeURIComponent(id)}`,
      {
        method: 'DELETE',
        headers: this.getCloudHeaders(),
      },
      this.cloudUrl,
      { maxRetries: 1 }
    );
    return res.json();
  }

  async sendChatMessage(
    message: string,
    conversationId?: string,
    model?: string
  ): Promise<ChatResponse> {
    try {
      // Route approved Windows local action intents exclusively to local agent
      const localIntent = await this.evaluateLocalIntent(message);
      if (localIntent.matched && localIntent.reply) {
        return {
          response: localIntent.reply,
          conversation_id: conversationId || 'local_action',
          model: 'local-windows-agent',
          done: true,
          created_at: new Date().toISOString(),
        };
      }

      const res = await fetchCloudWithRetry(
        `${this.cloudUrl}/api/v1/ai/chat`,
        {
          method: 'POST',
          headers: this.getCloudHeaders({ 'Content-Type': 'application/json' }),
          body: JSON.stringify({ message, conversation_id: conversationId, model }),
        },
        this.cloudUrl,
        { maxRetries: 2, timeoutMs: 30000 }
      );
      return res.json();
    } catch (err: unknown) {
      throw new Error(formatNetworkError(err, this.cloudUrl));
    }
  }

  async streamChatMessage(
    message: string,
    conversationId: string | undefined,
    model: string | undefined,
    onChunk: (token: string) => void,
    onDone: (fullResponse: string, convId: string) => void,
    onError: (errorMsg: string) => void,
    signal?: AbortSignal
  ): Promise<void> {
    try {
      // First check if prompt is an approved local Windows control action
      const localIntent = await this.evaluateLocalIntent(message);
      if (localIntent.matched && localIntent.reply) {
        onChunk(localIntent.reply);
        onDone(localIntent.reply, conversationId || 'local_action');
        return;
      }

      const clientMessageId = `desk_${Date.now()}_${Math.random().toString(36).slice(2, 8)}`;

      // Bounded retry only covers connection / cold-start handshake before stream chunks arrive
      const res = await fetchCloudWithRetry(
        `${this.cloudUrl}/api/v1/ai/chat/stream`,
        {
          method: 'POST',
          headers: this.getCloudHeaders({
            'Content-Type': 'application/json',
            Accept: 'text/event-stream',
          }),
          body: JSON.stringify({
            message,
            conversation_id: conversationId,
            model,
            client_message_id: clientMessageId,
          }),
          signal,
        },
        this.cloudUrl,
        { maxRetries: 2, timeoutMs: 30000 }
      );

      const reader = res.body?.getReader();
      if (!reader) {
        const syncFallback = await this.sendChatMessage(message, conversationId, model);
        onDone(syncFallback.response, syncFallback.conversation_id);
        return;
      }

      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let accumulated = '';
      let finalConvId = conversationId || '';
      let streamCompleted = false;

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;

        buffer += decoder.decode(value, { stream: true });
        const lines = buffer.split('\n');
        buffer = lines.pop() || '';

        for (const line of lines) {
          const trimmed = line.trim();
          if (!trimmed.startsWith('data:')) continue;

          const jsonStr = trimmed.slice(5).trim();
          if (!jsonStr) continue;

          try {
            const data = JSON.parse(jsonStr);
            if (data.type === 'start') {
              finalConvId = data.conversation_id;
            } else if (data.type === 'chunk') {
              accumulated += data.content;
              onChunk(data.content);
            } else if (data.type === 'done') {
              streamCompleted = true;
              onDone(data.full_content || accumulated, data.conversation_id || finalConvId);
            } else if (data.type === 'error') {
              onError(data.message || 'Cloud AI stream processing failed.');
              return;
            }
          } catch {
            // Ignore malformed SSE lines
          }
        }
      }

      if (!streamCompleted) {
        if (!accumulated) {
          try {
            const syncFallback = await this.sendChatMessage(message, finalConvId || conversationId, model);
            onDone(syncFallback.response, syncFallback.conversation_id);
            return;
          } catch {
            // Fall through to structured error notice
          }
        }
        onError(
          accumulated
            ? 'Cloud AI stream interrupted before completion. Partial response shown above; please retry if needed.'
            : 'Cloud AI stream ended without a response. Please try again.'
        );
      }
    } catch (err: unknown) {
      if (signal?.aborted || (err instanceof DOMException && err.name === 'AbortError')) return;
      onError(formatNetworkError(err, this.cloudUrl));
    }
  }

  // --- Voice Intelligence Methods (Phase 3) ---

  async getVoiceStatus(): Promise<VoiceSystemStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/status`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch voice status: ${res.statusText}`);
    }
    return res.json();
  }

  async getAudioDevices(): Promise<AudioDevicesResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/devices`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch audio devices: ${res.statusText}`);
    }
    return res.json();
  }

  async transcribeAudioBlob(blob: Blob, language: string = 'en'): Promise<STTTranscriptionResponse> {
    if (!blob || blob.size < 32) {
      throw new Error('Recorded audio is empty or too short. Please speak clearly and try again.');
    }

    const filename = resolveAudioUploadFilename(blob);
    const formData = new FormData();
    formData.append('file', blob, filename);
    formData.append('language', language);

    try {
      const res = await fetch(`${this.baseUrl}/api/v1/voice/stt/upload`, {
        method: 'POST',
        body: formData,
      });
      if (!res.ok) {
        const err = await res.json().catch(() => null);
        throw new Error(extractApiErrorMessage(err, `Transcription failed (${res.status}): ${res.statusText}`));
      }
      return res.json();
    } catch (err: unknown) {
      throw new Error(formatNetworkError(err, this.baseUrl));
    }
  }

  async transcribeAudioBase64(audioBase64: string, language: string = 'en'): Promise<STTTranscriptionResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/stt`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ audio_base64: audioBase64, language }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Base64 transcription failed: ${res.statusText}`);
    }
    return res.json();
  }

  async getTTSVoices(): Promise<TTSVoicesResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/tts/voices`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch TTS voices: ${res.statusText}`);
    }
    return res.json();
  }

  async synthesizeSpeech(
    text: string,
    voiceId?: string,
    rate?: number,
    volume?: number
  ): Promise<TTSResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/tts`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ text, voice_id: voiceId, rate, volume }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Speech synthesis failed: ${res.statusText}`);
    }
    return res.json();
  }

  async getWakeWordStatus(): Promise<WakeWordStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/wakeword/status`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch wake-word status: ${res.statusText}`);
    }
    return res.json();
  }

  async controlWakeWord(
    enabled: boolean,
    wakePhrase?: string,
    threshold?: number,
    activeModel?: string,
    deviceIndex?: number | null,
    customModelPath?: string | null
  ): Promise<WakeWordStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/wakeword/control`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        enabled,
        wake_phrase: wakePhrase,
        threshold,
        active_model: activeModel,
        device_index: deviceIndex,
        custom_model_path: customModelPath,
        persist: true,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Wake word control failed: ${res.statusText}`);
    }
    return res.json();
  }

  async importCustomWakeWordModel(
    file: File,
    wakePhrase?: string
  ): Promise<{ success: boolean; message: string; model: any }> {
    const formData = new FormData();
    formData.append('file', file);
    if (wakePhrase) formData.append('wake_phrase', wakePhrase);

    const res = await fetch(`${this.baseUrl}/api/v1/voice/wakeword/import`, {
      method: 'POST',
      body: formData,
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) {
      throw new Error(json?.detail || `Custom model import failed: ${res.statusText}`);
    }
    return json;
  }

  async resetWakeWordDefaults(): Promise<WakeWordStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/wakeword/reset`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Wake word reset failed: ${res.statusText}`);
    }
    return res.json();
  }

  async testWakeWord(): Promise<any> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/wakeword/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Wake word test failed: ${res.statusText}`);
    }
    return res.json();
  }

  async getSpeakerStatus(): Promise<SpeakerStatusResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/speaker/status`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch speaker status: ${res.statusText}`);
    }
    return res.json();
  }

  async enrollSpeaker(speakerName: string, audioBase64: string): Promise<SpeakerProfile> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/speaker/enroll`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ speaker_name: speakerName, audio_base64: audioBase64 }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Speaker enrollment failed: ${res.statusText}`);
    }
    return res.json();
  }

  async verifySpeaker(profileId: string, audioBase64: string): Promise<SpeakerVerifyResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/voice/speaker/verify`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ profile_id: profileId, audio_base64: audioBase64 }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Speaker verification failed: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Phase 5: System Intelligence Methods
  // ==========================================

  async getInstalledApps(query?: string, refresh: boolean = false): Promise<AppItem[]> {
    const params = new URLSearchParams();
    if (query) params.append('query', query);
    if (refresh) params.append('refresh', 'true');
    const queryString = params.toString() ? `?${params.toString()}` : '';

    const res = await fetch(`${this.baseUrl}/api/v1/system/apps${queryString}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to load applications: ${res.statusText}`);
    }
    return res.json();
  }

  async launchApp(appName: string, executablePath?: string): Promise<{ success: boolean; message: string; requires_elevation?: boolean }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/apps/launch`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ app_name: appName, executable_path: executablePath }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(extractApiErrorMessage(err, `Failed to launch application (${res.status}): ${res.statusText}`));
    }
    return res.json();
  }

  async getRunningProcesses(excludeProtected: boolean = false): Promise<ProcessItem[]> {
    const query = excludeProtected ? '?exclude_protected=true' : '';
    const res = await fetch(`${this.baseUrl}/api/v1/system/processes${query}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to load running processes: ${res.statusText}`);
    }
    return res.json();
  }

  async requestCloseApp(pid: number, processName: string): Promise<AppCloseConfirmResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/apps/close/request`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ pid, process_name: processName }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to request close confirmation: ${res.statusText}`);
    }
    return res.json();
  }

  async confirmCloseApp(
    pid: number,
    processName: string,
    confirmationToken: string
  ): Promise<AppCloseConfirmResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/apps/close/confirm`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        pid,
        process_name: processName,
        confirmation_token: confirmationToken,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to process close confirmation: ${res.statusText}`);
    }
    return res.json();
  }

  async forceCloseApp(
    pid: number,
    processName: string,
    forceConfirmationToken: string
  ): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/apps/close/force`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        pid,
        process_name: processName,
        force_confirmation_token: forceConfirmationToken,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to force-terminate process: ${res.statusText}`);
    }
    return res.json();
  }

  async getPermissions(): Promise<PermissionItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/permissions`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to load permissions: ${res.statusText}`);
    }
    return res.json();
  }

  async updatePermission(key: string, isEnabled: boolean): Promise<PermissionItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/permissions/${encodeURIComponent(key)}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ permission_key: key, is_enabled: isEnabled }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to update permission: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Module 3: File Intelligence
  // ==========================================

  async getApprovedDirectories(): Promise<ApprovedDirectoryItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/files/directories`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to load approved directories: ${res.statusText}`);
    }
    return res.json();
  }

  async searchFiles(params?: {
    query?: string;
    extension?: string;
    directoryId?: string;
    maxResults?: number;
  }): Promise<FileItem[]> {
    const queryParams = new URLSearchParams();
    if (params?.query) queryParams.set('query', params.query);
    if (params?.extension) queryParams.set('extension', params.extension);
    if (params?.directoryId) queryParams.set('directory_id', params.directoryId);
    if (params?.maxResults) queryParams.set('max_results', String(params.maxResults));

    const qs = queryParams.toString();
    const url = qs ? `${this.baseUrl}/api/v1/system/files/search?${qs}` : `${this.baseUrl}/api/v1/system/files/search`;

    const res = await fetch(url, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to search files: ${res.statusText}`);
    }
    return res.json();
  }

  async openFile(filePath: string): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/files/open`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ file_path: filePath }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to open file: ${res.statusText}`);
    }
    return res.json();
  }

  async createFolder(
    folderName: string,
    parentDirectoryId?: string
  ): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/files/create_folder`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        folder_name: folderName,
        parent_directory_id: parentDirectoryId || null,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to create folder: ${res.statusText}`);
    }
    return res.json();
  }

  async readDocument(filePath: string, maxLength?: number): Promise<ReadDocumentResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/files/read`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        file_path: filePath,
        max_length: maxLength || 50000,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to read document preview: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Module 4: System Intelligence & Hardware Telemetry
  // ==========================================

  async getSystemTelemetry(refresh: boolean = false): Promise<SystemTelemetryResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/telemetry?refresh=${refresh}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to load system telemetry: ${res.statusText}`);
    }
    return res.json();
  }

  async getDetailedHardwareMetrics(): Promise<DetailedHardwareMetrics> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/telemetry/detailed`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to load detailed hardware metrics: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Module 5: Windows Notifications
  // ==========================================

  async getNotifications(limit: number = 50, unreadOnly: boolean = false): Promise<NotificationItem[]> {
    const res = await fetch(
      `${this.baseUrl}/api/v1/system/notifications?limit=${limit}&unread_only=${unreadOnly}`,
      { headers: { Accept: 'application/json' } }
    );
    if (!res.ok) {
      throw new Error(`Failed to load notifications: ${res.statusText}`);
    }
    return res.json();
  }

  async sendNotification(req: CreateNotificationRequest): Promise<{
    success: boolean;
    message: string;
    notification: NotificationItem;
  }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/notifications`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to send notification: ${res.statusText}`);
    }
    return res.json();
  }

  async markNotificationRead(id: string): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/notifications/${encodeURIComponent(id)}/read`, {
      method: 'PUT',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to mark notification read: ${res.statusText}`);
    }
    return res.json();
  }

  async markAllNotificationsRead(): Promise<{ success: boolean; marked_count: number }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/notifications/read-all`, {
      method: 'PUT',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to mark all notifications read: ${res.statusText}`);
    }
    return res.json();
  }

  async deleteNotification(id: string): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/notifications/${encodeURIComponent(id)}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to delete notification: ${res.statusText}`);
    }
    return res.json();
  }

  async clearAllNotifications(): Promise<{ success: boolean; cleared_count: number }> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/notifications`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to clear notification history: ${res.statusText}`);
    }
    return res.json();
  }

  async getListenerStatus(): Promise<SystemNotificationListenerStatus> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/notifications/listener/status`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to check listener status: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Module 6: Controlled Desktop Automation
  // ==========================================

  async executeAction(
    actionType: string,
    parameters: Record<string, any> = {},
    confirmationToken?: string
  ): Promise<ActionExecutionResult> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/actions/execute`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        action_type: actionType,
        parameters,
        confirmation_token: confirmationToken || null,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to execute action: ${res.statusText}`);
    }
    return res.json();
  }

  async getActionHistory(limit: number = 50, statusFilter?: string): Promise<ActionAuditItem[]> {
    const query = statusFilter ? `?limit=${limit}&status_filter=${statusFilter}` : `?limit=${limit}`;
    const res = await fetch(`${this.baseUrl}/api/v1/system/actions/history${query}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to load action history: ${res.statusText}`);
    }
    return res.json();
  }

  async executeWorkflow(
    workflowName: string,
    steps: WorkflowStepRequest[]
  ): Promise<WorkflowExecutionResult> {
    const res = await fetch(`${this.baseUrl}/api/v1/system/workflows/execute`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({
        workflow_name: workflowName,
        steps,
      }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to execute workflow: ${res.statusText}`);
    }
    return res.json();
  }

  // ==========================================
  // Phase 6: Personal Intelligence API
  // ==========================================

  async getPersonalOverview(): Promise<PersonalOverviewSummary> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/overview`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load personal overview: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // 1. Memories
  async getMemories(params?: {
    query?: string;
    category?: string;
    approval_status?: string;
    status_filter?: string;
  }): Promise<MemoryItem[]> {
    const q = new URLSearchParams();
    if (params?.query) q.set('query', params.query);
    if (params?.category) q.set('category', params.category);
    if (params?.approval_status) q.set('approval_status', params.approval_status);
    if (params?.status_filter) q.set('status_filter', params.status_filter);

    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories?${q.toString()}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load memories: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async createMemory(req: CreateMemoryRequest): Promise<MemoryItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to save memory: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async updateMemory(id: string, req: UpdateMemoryRequest): Promise<MemoryItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to update memory: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async deleteMemory(id: string, permanent: boolean = false): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/${id}?permanent=${permanent}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to delete memory: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async archiveMemory(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/${id}/archive`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to archive memory: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async restoreMemory(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/${id}/restore`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to restore memory: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async approveMemory(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/${id}/approve`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to approve memory: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async rejectMemory(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/${id}/reject`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to reject memory: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getMemoryCounts(): Promise<Record<string, number>> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/memories/stats/counts`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load memory counts: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // 2. Profile
  async getProfile(): Promise<PersonalProfileData> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/profile`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load profile: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async updateProfile(req: UpdateProfileRequest): Promise<PersonalProfileData> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/profile`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) throw new Error(`Failed to update profile: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async resetProfile(): Promise<PersonalProfileData> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/profile/reset`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to reset profile: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async exportPersonalData(): Promise<Record<string, any>> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/profile/export`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to export data: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async wipeMemories(): Promise<number> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/profile/wipe-memories`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to wipe memories: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // 3. Tasks
  async getTasks(params?: {
    query?: string;
    category?: string;
    priority?: string;
    status_filter?: string;
    is_completed?: boolean;
  }): Promise<TaskItem[]> {
    const q = new URLSearchParams();
    if (params?.query) q.set('query', params.query);
    if (params?.category) q.set('category', params.category);
    if (params?.priority) q.set('priority', params.priority);
    if (params?.status_filter) q.set('status_filter', params.status_filter);
    if (params?.is_completed !== undefined) q.set('is_completed', String(params.is_completed));

    const res = await fetch(`${this.baseUrl}/api/v1/personal/tasks?${q.toString()}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load tasks: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async createTask(req: CreateTaskRequest): Promise<TaskItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/tasks`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to create task: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async updateTask(id: string, req: UpdateTaskRequest): Promise<TaskItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/tasks/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) throw new Error(`Failed to update task: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async deleteTask(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/tasks/${id}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to delete task: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async completeTask(id: string): Promise<TaskItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/tasks/${id}/complete`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to complete task: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async reopenTask(id: string): Promise<TaskItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/tasks/${id}/reopen`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to reopen task: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // 4. Reminders
  async getReminders(): Promise<ScheduledReminderItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/reminders`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load reminders: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async createReminder(req: CreateReminderRequest): Promise<ScheduledReminderItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/reminders`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) throw new Error(`Failed to create reminder: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async snoozeReminder(id: string, minutes: number = 10): Promise<ScheduledReminderItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/reminders/${id}/snooze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ snooze_minutes: minutes }),
    });
    if (!res.ok) throw new Error(`Failed to snooze reminder: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async dismissReminder(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/reminders/${id}/dismiss`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to dismiss reminder: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // 5. Calendar
  async getCalendarEvents(startDate: string, endDate: string, category?: string): Promise<CalendarEventItem[]> {
    const q = new URLSearchParams({ start_date: startDate, end_date: endDate });
    if (category) q.set('category', category);
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/events?${q.toString()}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load calendar events: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async createCalendarEvent(req: CreateCalendarEventRequest): Promise<CalendarEventItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/events`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to create event: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async updateCalendarEvent(id: string, req: UpdateCalendarEventRequest): Promise<CalendarEventItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/events/${id}`, {
      method: 'PUT',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) throw new Error(`Failed to update event: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async deleteCalendarEvent(id: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/events/${id}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to delete event: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async checkCalendarConflicts(startTime: string, endTime: string, excludeId?: string): Promise<ConflictDetectionResult> {
    const q = new URLSearchParams({ start_time: startTime, end_time: endTime });
    if (excludeId) q.set('exclude_id', excludeId);
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/conflicts?${q.toString()}`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to check conflicts: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getTodayAgenda(): Promise<CalendarEventItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/today`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load today's agenda: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getUpcomingEvents(days: number = 7): Promise<CalendarEventItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/calendar/upcoming?days=${days}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load upcoming events: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // 6. Connected Services
  async getConnectedServices(): Promise<ConnectedServiceItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/integrations`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load connected services: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async connectService(serviceId: string, email: string, token?: string): Promise<ConnectedServiceItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/integrations/${serviceId}/connect`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ account_email: email, auth_code_or_token: token }),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to connect service: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async disconnectService(serviceId: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/integrations/${serviceId}/disconnect`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to disconnect service: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async syncService(serviceId: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/personal/integrations/${serviceId}/sync`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to sync service: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // ==========================================
  // Phase 7: Autonomous Workflows Methods
  // ==========================================

  async getWorkflowsOverview(): Promise<WorkflowOverviewSummary> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/overview`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load workflows overview: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async listWorkflows(statusFilter?: string): Promise<WorkflowModel[]> {
    const query = statusFilter ? `?status=${encodeURIComponent(statusFilter)}` : '';
    const res = await fetch(`${this.baseUrl}/api/v1/workflows${query}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load workflows: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async createWorkflow(req: WorkflowCreateRequest): Promise<WorkflowModel> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/create`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to create workflow: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async getWorkflow(workflowId: string): Promise<WorkflowModel> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/${workflowId}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load workflow ${workflowId}: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async runWorkflow(workflowId: string): Promise<WorkflowModel> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/${workflowId}/run`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to run workflow: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async pauseWorkflow(workflowId: string): Promise<WorkflowModel> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/${workflowId}/pause`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to pause workflow: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async cancelWorkflow(workflowId: string, reason?: string): Promise<WorkflowModel> {
    const query = reason ? `?reason=${encodeURIComponent(reason)}` : '';
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/${workflowId}/cancel${query}`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to cancel workflow: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async listPendingApprovals(workflowId?: string): Promise<WorkflowApprovalItem[]> {
    const query = workflowId ? `?workflow_id=${encodeURIComponent(workflowId)}` : '';
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/approvals/pending${query}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load pending approvals: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async decideApproval(req: WorkflowApprovalDecisionRequest): Promise<WorkflowApprovalItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/approvals/decide`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to decide approval: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async listTools(): Promise<ToolDefinitionModel[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/tools/list`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load tools: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async listWorkflowTemplates(): Promise<WorkflowTemplateItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/templates/list`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load workflow templates: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async listWorkflowSchedules(): Promise<WorkflowScheduleItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/schedules/list`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to load schedules: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async createWorkflowSchedule(req: WorkflowScheduleCreateRequest): Promise<WorkflowScheduleItem> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/schedules/create`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to create schedule: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async toggleWorkflowSchedule(scheduleId: string, isActive?: boolean): Promise<WorkflowScheduleItem> {
    const query = isActive !== undefined ? `?is_active=${isActive}` : '';
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/schedules/${scheduleId}/toggle${query}`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to toggle schedule: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async deleteWorkflowSchedule(scheduleId: string): Promise<boolean> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/schedules/${scheduleId}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to delete schedule: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async dispatchDueWorkflowSchedules(): Promise<any[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/workflows/schedules/check-due`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to dispatch due schedules: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // --- Phase 8: Performance & Hardware Adaptability API ---
  async getHardwareSpecs(): Promise<HardwareSpecsResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/specs`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch hardware specs: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getLiveTelemetry(): Promise<LiveTelemetryResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/telemetry`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch live telemetry: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getPerformanceSettings(): Promise<PerformanceSettingsModel> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/mode`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch performance settings: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async updatePerformanceMode(req: ModeUpdateRequest): Promise<PerformanceSettingsModel> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/mode`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify(req),
    });
    if (!res.ok) {
      const err = await res.json().catch(() => null);
      throw new Error(err?.detail || `Failed to update performance mode: ${res.statusText}`);
    }
    const json = await res.json();
    return json.data;
  }

  async getHardwareAdaptability(): Promise<HardwareAdaptabilityResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/adaptability`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch adaptability: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getAIPerformanceMetrics(): Promise<AIPerformanceMetrics> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/ai`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch AI metrics: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getVoicePerformanceMetrics(): Promise<VoicePerformanceMetrics> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/voice`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch voice metrics: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getDatabaseStats(): Promise<{ database_size_mb: number; journal_mode: string; synchronous: string; cache_size_kb: number; in_memory_cache_entries: number }> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/database`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch database stats: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async optimizeDatabase(): Promise<{ status: string; freed_bytes: number; duration_ms: number }> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/database/optimize`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to optimize database: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async runBenchmarkSuite(): Promise<BenchmarkSuiteResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/benchmarks/run`, {
      method: 'POST',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to run benchmark suite: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getBenchmarkResults(): Promise<BenchmarkSuiteResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/performance/benchmarks`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to fetch benchmark results: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // ---------------------------------------------------------------------------
  // Phase 9: Cross-Device Ecosystem & Device Pairing API
  // ---------------------------------------------------------------------------

  private getPairingHeaders(): Record<string, string> {
    const base: Record<string, string> = { Accept: 'application/json' };
    if (this.baseUrl === this.cloudUrl) {
      return { ...base, ...this.getCloudHeaders() };
    }
    return base;
  }

  async startPairingCeremony(): Promise<PairingStartResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/pairing/start`, {
      method: 'POST',
      headers: this.getPairingHeaders(),
    });
    if (!res.ok) throw new Error(`Failed to start pairing ceremony: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async listPendingPairingRequests(): Promise<PendingPairingRequest[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/pairing/pending`, {
      headers: this.getPairingHeaders(),
    });
    if (!res.ok) throw new Error(`Failed to list pending pairing requests: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async decidePairing(
    sessionId: string,
    approved: boolean,
    permissions?: Record<string, boolean>
  ): Promise<{ message: string; approved: boolean }> {
    const res = await fetch(`${this.baseUrl}/api/v1/pairing/approve`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', ...this.getPairingHeaders() },
      body: JSON.stringify({ session_id: sessionId, approved, permissions }),
    });
    if (!res.ok) throw new Error(`Failed to decide pairing: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async cancelPairingCeremony(sessionId: string): Promise<{ message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/pairing/cancel/${encodeURIComponent(sessionId)}`, {
      method: 'POST',
      headers: this.getPairingHeaders(),
    });
    if (!res.ok) throw new Error(`Failed to cancel pairing ceremony: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async listPairedDevices(): Promise<PairedDeviceItem[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/pairing/devices`, {
      headers: this.getPairingHeaders(),
    });
    if (!res.ok) throw new Error(`Failed to list paired devices: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async revokePairedDevice(deviceId: string): Promise<{ message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/pairing/devices/${deviceId}`, {
      method: 'DELETE',
      headers: this.getPairingHeaders(),
    });
    if (!res.ok) throw new Error(`Failed to revoke device: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  async getSyncStatus(): Promise<SyncStatusResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/sync/status`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) throw new Error(`Failed to get sync status: ${res.statusText}`);
    const json = await res.json();
    return json.data;
  }

  // ==========================================
  // Cloud Account Auth, Devices & Updates
  // ==========================================

  async authRegister(params: {
    email: string;
    password: string;
    display_name: string;
    access_code: string;
    device_name?: string;
    device_type?: string;
    platform?: string;
    app_version?: string;
  }): Promise<AuthSessionPayload> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/auth/register`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify(params),
      },
      this.cloudUrl,
      { maxRetries: 1, timeoutMs: 25000 }
    );
    const json = await res.json();
    this.persistAuthSession(json);
    return json;
  }

  async authLogin(params: {
    email: string;
    password: string;
    device_id?: string | null;
    device_name?: string;
    device_type?: string;
    platform?: string;
    app_version?: string;
  }): Promise<AuthSessionPayload> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/auth/login`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
        body: JSON.stringify({
          ...params,
          device_id: params.device_id ?? this.getStoredDeviceId(),
        }),
      },
      this.cloudUrl,
      { maxRetries: 1, timeoutMs: 25000 }
    );
    const json = await res.json();
    this.persistAuthSession(json);
    return json;
  }

  async authMe(): Promise<{ user: CloudUserProfile; device_id: string; devices_count: number }> {
    try {
      const res = await fetchCloudWithRetry(
        `${this.cloudUrl}/api/v1/auth/me`,
        { headers: this.getCloudHeaders() },
        this.cloudUrl,
        { maxRetries: 1, timeoutMs: 20000 }
      );
      return res.json();
    } catch (err) {
      if (err instanceof CloudRequestError && err.status === 401) {
        this.clearAuthSession();
      }
      throw err;
    }
  }

  async authLogout(): Promise<void> {
    try {
      await fetch(`${this.cloudUrl}/api/v1/auth/logout`, {
        method: 'POST',
        headers: this.getCloudHeaders(),
      });
    } finally {
      this.clearAuthSession();
    }
  }

  async authListDevices(): Promise<any[]> {
    const res = await fetch(`${this.cloudUrl}/api/v1/auth/devices`, {
      headers: this.getCloudHeaders(),
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401) this.clearAuthSession();
      throw new Error(extractApiErrorMessage(json, 'Failed to fetch registered devices'));
    }
    return json.devices || [];
  }

  async authRemoveDevice(deviceId: string): Promise<void> {
    const res = await fetch(`${this.cloudUrl}/api/v1/auth/devices/${encodeURIComponent(deviceId)}`, {
      method: 'DELETE',
      headers: this.getCloudHeaders(),
    });
    const json = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401) this.clearAuthSession();
      throw new Error(extractApiErrorMessage(json, 'Failed to remove device'));
    }
  }

  async getReleaseManifest(): Promise<any> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/updates/manifest`,
      { headers: { Accept: 'application/json' } },
      this.cloudUrl,
      { maxRetries: 1, timeoutMs: 20000 }
    );
    const json = await res.json();
    return json.manifest;
  }

  async checkForUpdates(platform: 'windows' | 'android' = 'windows', currentVersion: string = '0.4.0'): Promise<any> {
    const res = await fetchCloudWithRetry(
      `${this.cloudUrl}/api/v1/updates/check?platform=${platform}&current_version=${encodeURIComponent(currentVersion)}`,
      { headers: { Accept: 'application/json' } },
      this.cloudUrl,
      { maxRetries: 1, timeoutMs: 20000 }
    );
    return res.json();
  }

  async redeemAccessCode(code: string): Promise<{ message: string; redemption_id: string; entitlement: any }> {
    try {
      const res = await fetchCloudWithRetry(
        `${this.cloudUrl}/api/v1/access-codes/redeem`,
        {
          method: 'POST',
          headers: {
            ...this.getCloudHeaders(),
            'Content-Type': 'application/json',
            Accept: 'application/json',
          },
          body: JSON.stringify({ code }),
        },
        this.cloudUrl,
        { maxRetries: 1, timeoutMs: 20000 }
      );
      return await res.json();
    } catch (err: unknown) {
      if (err instanceof CloudRequestError && err.status === 401) {
        this.clearAuthSession();
      }
      throw err;
    }
  }

  async getMyEntitlements(): Promise<{ active_tiers: string[]; entitlements: any[] }> {
    try {
      const res = await fetchCloudWithRetry(
        `${this.cloudUrl}/api/v1/entitlements/me`,
        { headers: this.getCloudHeaders() },
        this.cloudUrl,
        { maxRetries: 1, timeoutMs: 20000 }
      );
      return await res.json();
    } catch (err: unknown) {
      if (err instanceof CloudRequestError && err.status === 401) {
        this.clearAuthSession();
      }
      throw err;
    }
  }
}

export const apiService = new ApiService();
