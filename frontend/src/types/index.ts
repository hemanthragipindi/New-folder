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

// --- Voice Intelligence Types (Phase 3) ---

export interface AudioDevice {
  id: number;
  name: string;
  channels: number;
  is_input: boolean;
  is_output: boolean;
  is_default: boolean;
  default_sample_rate: number;
}

export interface AudioDevicesResponse {
  devices: AudioDevice[];
  default_input_device_id?: number | null;
  default_output_device_id?: number | null;
  device_count: number;
}

export interface STTStatusResponse {
  engine: string;
  model_size: string;
  device: string;
  compute_type: string;
  is_model_loaded: boolean;
  supported_models: string[];
  sample_rate: number;
}

export interface STTTranscriptionResponse {
  text: string;
  language: string;
  confidence: number;
  duration_seconds: number;
  segments_count: number;
  processing_time_seconds: number;
}

export interface TTSVoice {
  id: string;
  name: string;
  engine: string;
  language: string;
  gender?: string | null;
}

export interface TTSVoicesResponse {
  voices: TTSVoice[];
  selected_voice_id: string;
  active_engine: string;
  piper_available: boolean;
  pyttsx3_available: boolean;
}

export interface TTSResponse {
  audio_base64: string;
  audio_format: string;
  duration_seconds: number;
  engine_used: string;
  voice_used: string;
  sample_rate: number;
}

export interface WakeWordStatus {
  is_active: boolean;
  wake_phrase: string;
  active_model: string;
  threshold: number;
  debounce_seconds: number;
  engine: string;
  microphone_active: boolean;
  available_models: string[];
}

export interface WakeWordDetectResponse {
  detected: boolean;
  wake_word?: string | null;
  confidence: number;
  is_debounced: boolean;
}

export interface SpeakerProfile {
  profile_id: string;
  speaker_name: string;
  enrolled_at: string;
  samples_count: number;
  is_active: boolean;
  security_notice: string;
}

export interface SpeakerStatusResponse {
  enabled: boolean;
  enrolled_profiles_count: number;
  active_profile?: SpeakerProfile | null;
  technology: string;
  research_evaluation: string;
  profiles: SpeakerProfile[];
}

export interface SpeakerVerifyResponse {
  matched: boolean;
  similarity_score: number;
  threshold: number;
  speaker_name?: string | null;
  verification_method: string;
  notice: string;
}

export interface VoiceSystemStatus {
  is_ready: boolean;
  stt_status: STTStatusResponse;
  tts_status: TTSVoicesResponse;
  wake_word_status: WakeWordStatus;
  speaker_status: SpeakerStatusResponse;
  active_input_device?: string | null;
  microphone_listening: boolean;
}
