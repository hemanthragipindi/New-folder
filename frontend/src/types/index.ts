export type NavSectionId =
  | 'home'
  | 'chat'
  | 'voice'
  | 'system'
  | 'automation'
  | 'applications'
  | 'files'
  | 'email'
  | 'browser'
  | 'memory'
  | 'permissions'
  | 'activity'
  | 'settings';

export type AppViewMode = 'overlay' | 'dashboard';

export type AssistantState = 'idle' | 'listening' | 'thinking' | 'speaking';

export interface AssistantStatus {
  state: AssistantState;
  overlay_visible: boolean;
  wake_word_active: boolean;
  current_transcript?: string | null;
  last_response?: string | null;
  updated_at: string;
}

export interface RootResponse {
  success: boolean;
  message: string;
  product: string;
  application: string;
  tagline: string;
  version: string;
  environment: string;
  docs_url: string;
  health_url: string;
  api_info_url: string;
}

export interface HealthResponse {
  status: string;
  uptime_seconds: number;
  timestamp: string;
  version: string;
  environment: string;
  platform: string;
}

export interface SystemInfoResponse {
  product: string;
  application: string;
  tagline: string;
  version: string;
  api_version: string;
  platform: string;
  environment: string;
  host: string;
  port: number;
  features_enabled: string[];
  capabilities_preview: string[];
  timestamp: string;
}

export interface BackendStatusState {
  isConnected: boolean;
  isLoading: boolean;
  error: string | null;
  lastChecked: Date | null;
  latencyMs: number | null;
  health: HealthResponse | null;
  info: SystemInfoResponse | null;
}
