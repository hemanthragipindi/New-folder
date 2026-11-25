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

export interface ModelInfo {
  name: string;
  size: number;
  modified_at: string;
  parameter_size?: string | null;
  quantization_level?: string | null;
}

export interface AIStatusResponse {
  is_connected: boolean;
  ollama_host: string;
  selected_model: string;
  model_available: boolean;
  installed_models: string[];
  ollama_version?: string | null;
  guidance?: string | null;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: 'system' | 'user' | 'assistant';
  content: string;
  created_at: string;
  tokens?: number | null;
}

export interface Conversation {
  id: string;
  title: string;
  model: string;
  created_at: string;
  updated_at: string;
  message_count: number;
}

export interface ConversationWithMessages extends Conversation {
  messages: ChatMessage[];
}

export interface ChatResponse {
  response: string;
  conversation_id: string;
  model: string;
  done: boolean;
  created_at: string;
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
