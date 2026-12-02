export type NavSectionId =
  | 'home'
  | 'chat'
  | 'voice'
  | 'system'
  | 'performance'
  | 'workflows'
  | 'automation'
  | 'applications'
  | 'files'
  | 'email'
  | 'browser'
  | 'memory'
  | 'permissions'
  | 'activity'
  | 'devices'
  | 'settings';

export type AppViewMode = 'portal' | 'overlay' | 'dashboard' | 'admin';

export type AssistantState = 'idle' | 'listening' | 'thinking' | 'speaking';

export interface AssistantStatus {
  state: AssistantState;
  overlay_visible: boolean;
  wake_word_active: boolean;
  wake_event_id?: number;
  wake_phrase?: string;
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
  provider?: string;
  provider_ready?: boolean;
  database_ready?: boolean;
  auth_valid?: boolean;
  auth_status?: 'authenticated' | 'anonymous' | 'invalid' | string;
  error_code?: string | null;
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
  database_ready?: boolean;
  ai_provider?: string;
  ai_configured?: boolean;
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

export interface DefaultModelDetails {
  default_model: string;
  display_name: string;
  approx_size_bytes: number;
  approx_size_display: string;
  is_installed: boolean;
  description: string;
}

export interface ModelPullProgress {
  type: 'start' | 'progress' | 'done' | 'error';
  status: string;
  completed?: number;
  total?: number;
  percentage?: number;
  model?: string;
  message?: string;
}

export interface UnifiedRuntimeStatus {
  desktop: string;
  cloud_connected: boolean;
  cloud_status: string;
  cloud_api_url: string;
  backend: string;
  backend_pid?: number | null;
  model_name: string;
  ai_ready: boolean;
  status_message: string;
  error_details?: string | null;
  can_retry: boolean;
  ai_provider?: string;
  database_ready?: boolean;
  groq_ready?: boolean;
  model_available?: boolean;
  auth_valid?: boolean;
  auth_status?: 'authenticated' | 'anonymous' | 'invalid' | string;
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

export interface WakeWordModelInfo {
  id: string;
  display_name: string;
  phrase: string;
  is_custom: boolean;
  is_available: boolean;
  file_path?: string | null;
  description: string;
}

export interface WakeWordStatus {
  is_active: boolean;
  wake_phrase: string;
  active_model: string;
  custom_model_path?: string | null;
  threshold: number;
  debounce_seconds: number;
  engine: string;
  microphone_active: boolean;
  microphone_status?: string;
  microphone_error?: string | null;
  device_index?: number | null;
  model_loaded?: boolean;
  last_confidence?: number;
  available_models: string[];
  supported_models?: WakeWordModelInfo[];
  custom_phrase_limitation?: string;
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

// Phase 5: Windows System Intelligence Types
export interface AppItem {
  name: string;
  display_name: string;
  executable_path?: string | null;
  icon_path?: string | null;
  publisher?: string | null;
  is_running: boolean;
  pid?: number | null;
  memory_mb?: number | null;
  source: 'registry' | 'start_menu' | 'builtin' | string;
}

export interface ProcessItem {
  pid: number;
  name: string;
  memory_mb: number;
  cpu_percent?: number | null;
  exe_path?: string | null;
  is_protected: boolean;
}

export interface AppCloseConfirmResponse {
  status: 'PENDING_CONFIRMATION' | 'EXECUTED' | 'REJECTED' | 'GRACEFUL_CLOSE_FAILED' | 'FAILED';
  message: string;
  requires_confirmation: boolean;
  confirmation_token?: string | null;
  requires_force_confirmation?: boolean;
  force_confirmation_token?: string | null;
  app_name: string;
  pid: number;
}

export interface PermissionItem {
  permission_key: string;
  display_name: string;
  description: string;
  is_enabled: boolean;
  updated_at: string;
}

// Module 3: File Intelligence Types
export interface ApprovedDirectoryItem {
  id: string;
  path: string;
  label: string;
  is_default: boolean;
  added_at: string;
}

export interface FileItem {
  name: string;
  path: string;
  extension: string;
  size_bytes: number;
  size_formatted: string;
  modified_at: string;
  created_at?: string | null;
  is_directory: boolean;
}

export interface ReadDocumentResponse {
  file_name: string;
  file_path: string;
  extension: string;
  size_bytes: number;
  content: string;
  is_truncated: boolean;
  total_characters: number;
}

// Module 4: System Intelligence & Hardware Telemetry Types
export interface SystemTelemetryResponse {
  cpu_percent: number;
  ram_total_gb: number;
  ram_used_gb: number;
  ram_free_gb: number;
  ram_percent: number;
  disk_total_gb: number;
  disk_used_gb: number;
  disk_free_gb: number;
  disk_percent: number;
  has_battery: boolean;
  battery_percent?: number | null;
  battery_charging?: boolean | null;
  os_name: string;
  os_version: string;
  computer_name: string;
  user_name: string;
  uptime_seconds: number;
  timestamp: string;
}

export interface DiskDriveInfo {
  drive: string;
  path: string;
  total_gb: number;
  used_gb: number;
  free_gb: number;
  percent: number;
  is_fixed: boolean;
}

export interface NetworkStatusInfo {
  status: string;
  hostname: string;
  ip_address: string;
  gateway_connected: boolean;
  loopback_ready: boolean;
}

export interface DetailedHardwareMetrics {
  telemetry: SystemTelemetryResponse;
  cpu_model: string;
  logical_processors: number;
  drives: DiskDriveInfo[];
  network: NetworkStatusInfo;
}

// Module 5: Windows Notification Types
export interface NotificationItem {
  id: string;
  title: string;
  message: string;
  source: string;
  type: 'info' | 'warning' | 'error' | 'success';
  is_read: boolean;
  created_at: string;
  metadata_json?: string | null;
}

export interface CreateNotificationRequest {
  title: string;
  message: string;
  type?: 'info' | 'warning' | 'error' | 'success';
  source?: string;
}

export interface SystemNotificationListenerStatus {
  is_supported: boolean;
  is_authorized: boolean;
  status_message: string;
  last_polled_at?: string | null;
}

// Module 6: Controlled Desktop Automation & Workflow Types
export interface ActionAuditItem {
  id: string;
  action_type: string;
  parameters_json: string;
  status: 'PENDING' | 'EXECUTED' | 'FAILED' | 'REJECTED' | 'PENDING_CONFIRMATION';
  result_json?: string | null;
  error_details?: string | null;
  requires_confirmation: boolean;
  is_confirmed: boolean;
  created_at: string;
}

export interface ActionExecutionResult {
  action_id: string;
  action_type: string;
  status: 'PENDING' | 'EXECUTED' | 'FAILED' | 'REJECTED' | 'PENDING_CONFIRMATION';
  success: boolean;
  summary: string;
  requires_confirmation: boolean;
  confirmation_token?: string | null;
  data?: Record<string, any> | null;
  error?: string | null;
}

export interface ExecuteActionRequest {
  action_type: string;
  parameters?: Record<string, any>;
  confirmation_token?: string | null;
}

export interface WorkflowStepRequest {
  step_id: string;
  name: string;
  action_type: string;
  parameters: Record<string, any>;
}

export interface WorkflowStepResult {
  step_id: string;
  name: string;
  action_type: string;
  status: string;
  success: boolean;
  summary: string;
  data?: Record<string, any> | null;
  error?: string | null;
}

export interface WorkflowExecuteRequest {
  workflow_name: string;
  steps: WorkflowStepRequest[];
}

export interface WorkflowExecutionResult {
  workflow_name: string;
  status: 'COMPLETED' | 'FAILED' | 'HALTED' | 'PENDING_CONFIRMATION';
  success: boolean;
  total_steps: number;
  completed_steps: number;
  failed_step_index?: number | null;
  step_results: WorkflowStepResult[];
  summary: string;
}

// ==========================================
// Phase 6: Personal Intelligence Types
// ==========================================

export type MemoryCategory =
  | 'personal_facts'
  | 'preferences'
  | 'education'
  | 'interests'
  | 'projects'
  | 'context'
  | 'custom';

export type MemorySource = 'user_explicit' | 'ai_suggested' | 'profile_sync' | 'conversation';
export type MemoryApprovalStatus = 'approved' | 'pending_approval' | 'rejected';
export type MemoryStatus = 'active' | 'archived' | 'deleted';

export interface MemoryItem {
  id: string;
  category: MemoryCategory;
  content: string;
  created_at: string;
  updated_at: string;
  source: MemorySource;
  approval_status: MemoryApprovalStatus;
  expires_at?: string | null;
  status: MemoryStatus;
  tags: string[];
  confidence: number;
}

export interface CreateMemoryRequest {
  category: MemoryCategory;
  content: string;
  source?: MemorySource;
  approval_status?: MemoryApprovalStatus;
  tags?: string[];
}

export interface UpdateMemoryRequest {
  category?: MemoryCategory;
  content?: string;
  approval_status?: MemoryApprovalStatus;
  status?: MemoryStatus;
  tags?: string[];
}

export interface PersonalProfileData {
  preferred_name: string;
  language: string;
  response_style: string;
  communication_format: string;
  learning_preferences: string;
  frequently_used_apps: string[];
  work_study_preferences: string;
  project_context: string;
  notification_preferences: {
    task_reminders: boolean;
    calendar_alerts: boolean;
    daily_agenda: boolean;
    quiet_hours_start: string;
    quiet_hours_end: string;
  };
  personalization_enabled: boolean;
  memory_retrieval_enabled: boolean;
  active_memory_categories: string[];
  updated_at: string;
}

export interface UpdateProfileRequest {
  preferred_name?: string;
  language?: string;
  response_style?: string;
  communication_format?: string;
  learning_preferences?: string;
  frequently_used_apps?: string[];
  work_study_preferences?: string;
  project_context?: string;
  notification_preferences?: Record<string, any>;
  personalization_enabled?: boolean;
  memory_retrieval_enabled?: boolean;
  active_memory_categories?: string[];
}

export type TaskPriority = 'low' | 'medium' | 'high' | 'urgent';
export type TaskStatus = 'todo' | 'in_progress' | 'completed' | 'cancelled';

export interface TaskItem {
  id: string;
  title: string;
  description?: string | null;
  category: string;
  priority: TaskPriority;
  status: TaskStatus;
  created_at: string;
  due_date?: string | null;
  reminder_date?: string | null;
  completed_at?: string | null;
  project_id?: string | null;
  project_name?: string | null;
  recurrence_rule?: string | null;
}

export interface CreateTaskRequest {
  title: string;
  description?: string;
  category?: string;
  priority?: TaskPriority;
  due_date?: string;
  reminder_date?: string;
  project_id?: string;
  project_name?: string;
  recurrence_rule?: string;
}

export interface UpdateTaskRequest {
  title?: string;
  description?: string;
  category?: string;
  priority?: TaskPriority;
  status?: TaskStatus;
  due_date?: string;
  reminder_date?: string;
  project_id?: string;
  project_name?: string;
  recurrence_rule?: string;
}

export interface ScheduledReminderItem {
  id: string;
  task_id?: string | null;
  event_id?: string | null;
  title: string;
  message: string;
  remind_at: string;
  status: 'pending' | 'dispatched' | 'snoozed' | 'dismissed';
  recurrence_rule?: string | null;
  dispatched_at?: string | null;
  created_at: string;
}

export interface CreateReminderRequest {
  title: string;
  message: string;
  remind_at: string;
  task_id?: string;
  event_id?: string;
  recurrence_rule?: string;
}

export type EventCategory = 'meeting' | 'work' | 'personal' | 'study' | 'deadline' | 'event';

export interface CalendarEventItem {
  id: string;
  title: string;
  description?: string | null;
  start_time: string;
  end_time: string;
  is_all_day: boolean;
  location?: string | null;
  category: EventCategory;
  recurrence_rule?: string | null;
  reminder_minutes_before?: number | null;
  task_id?: string | null;
  created_at: string;
  updated_at: string;
}

export interface CreateCalendarEventRequest {
  title: string;
  description?: string;
  start_time: string;
  end_time: string;
  is_all_day?: boolean;
  location?: string;
  category?: EventCategory;
  recurrence_rule?: string;
  reminder_minutes_before?: number;
  task_id?: string;
}

export interface UpdateCalendarEventRequest {
  title?: string;
  description?: string;
  start_time?: string;
  end_time?: string;
  is_all_day?: boolean;
  location?: string;
  category?: EventCategory;
  recurrence_rule?: string;
  reminder_minutes_before?: number;
  task_id?: string;
}

export interface ConflictDetectionResult {
  has_conflict: boolean;
  conflicting_events: CalendarEventItem[];
}

export interface ConnectedServiceItem {
  id: string;
  provider: string;
  service_type: string;
  display_name: string;
  connection_status: 'disconnected' | 'connected' | 'error' | 'pending_auth';
  account_email?: string | null;
  scopes: string[];
  last_synced_at?: string | null;
  error_details?: string | null;
  created_at: string;
  updated_at: string;
}

export interface PersonalOverviewSummary {
  greeting: string;
  current_time: string;
  today_agenda: CalendarEventItem[];
  upcoming_events: CalendarEventItem[];
  pending_tasks: TaskItem[];
  overdue_tasks: TaskItem[];
  recently_completed_tasks: TaskItem[];
  memory_count_by_category: Record<string, number>;
  pending_memory_approvals: MemoryItem[];
  connected_services_status: ConnectedServiceItem[];
  personalization_enabled: boolean;
}

// ======================================================================
// Phase 7: Autonomous Workflows Types
// ======================================================================

export type WorkflowStatus =
  | 'Created'
  | 'Planning'
  | 'Awaiting Approval'
  | 'Ready'
  | 'Running'
  | 'Paused'
  | 'Completed'
  | 'Failed'
  | 'Cancelled';

export type StepStatus =
  | 'pending'
  | 'ready'
  | 'awaiting_approval'
  | 'running'
  | 'completed'
  | 'failed'
  | 'skipped'
  | 'cancelled';

export type RiskLevel = 'low' | 'medium' | 'high' | 'critical';
export type ApprovalStatus = 'pending' | 'approved' | 'rejected' | 'expired' | 'cancelled';
export type ScheduleType = 'once' | 'daily' | 'weekly' | 'custom';
export type VerificationStatus = 'unverified' | 'verified' | 'partial' | 'failed' | 'skipped';

export interface WorkflowStepModel {
  id: string;
  workflow_id: string;
  step_number: number;
  title: string;
  description?: string | null;
  tool_name: string;
  parameters: Record<string, any>;
  dependencies: number[];
  is_sensitive: boolean;
  status: StepStatus;
  retry_count: number;
  max_retries: number;
  result?: Record<string, any> | null;
  verification_status: VerificationStatus;
  verification_details?: string | null;
  started_at?: string | null;
  completed_at?: string | null;
  error_message?: string | null;
}

export interface WorkflowModel {
  id: string;
  title: string;
  goal: string;
  status: WorkflowStatus;
  plan?: WorkflowStepModel[] | null;
  context: Record<string, any>;
  total_steps: number;
  completed_steps: number;
  failed_steps: number;
  requires_approval: boolean;
  created_at: string;
  updated_at: string;
  completed_at?: string | null;
  error_message?: string | null;
  final_report?: string | null;
}

export interface WorkflowCreateRequest {
  goal: string;
  title?: string;
  auto_start?: boolean;
  template_id?: string;
  parameters?: Record<string, any>;
}

export interface WorkflowApprovalItem {
  id: string;
  workflow_id: string;
  step_id: string;
  action_type: string;
  action_summary: string;
  parameters: Record<string, any>;
  risk_level: RiskLevel;
  status: ApprovalStatus;
  confirmation_token: string;
  expires_at: string;
  decision_by?: string | null;
  decision_reason?: string | null;
  created_at: string;
  decided_at?: string | null;
}

export interface WorkflowApprovalDecisionRequest {
  confirmation_token: string;
  decision: 'approve' | 'reject' | 'cancel' | string;
  reason?: string;
}

export interface WorkflowScheduleItem {
  id: string;
  workflow_id?: string | null;
  title: string;
  goal: string;
  template_id?: string | null;
  schedule_type: ScheduleType;
  cron_expression?: string | null;
  next_run_at: string;
  last_run_at?: string | null;
  is_active: boolean;
  required_permissions: string[];
  created_at: string;
  updated_at: string;
}

export interface WorkflowScheduleCreateRequest {
  title: string;
  goal: string;
  schedule_type?: ScheduleType;
  cron_expression?: string;
  next_run_at?: string;
  template_id?: string;
  auto_start?: boolean;
}

export interface WorkflowTemplateItem {
  id: string;
  title: string;
  description: string;
  category: string;
  goal_template: string;
  default_params: Record<string, any>;
  is_builtin: boolean;
  created_at: string;
}

export interface ToolDefinitionModel {
  name: string;
  display_name: string;
  category: 'windows' | 'files' | 'personal' | 'notifications' | 'workflow' | string;
  description: string;
  parameters_schema: Record<string, any>;
  is_sensitive: boolean;
  required_permissions: string[];
  timeout_seconds: number;
  confirmation_policy: string;
}

export interface WorkflowOverviewSummary {
  active_workflows_count: number;
  pending_approvals_count: number;
  completed_today_count: number;
  scheduled_workflows_count: number;
  recent_workflows: WorkflowModel[];
  pending_approvals: WorkflowApprovalItem[];
  templates: WorkflowTemplateItem[];
  available_tools_count: number;
}

// ==========================================
// Phase 8: Performance & Hardware Types
// ==========================================

export type PerformanceMode = 'efficiency' | 'balanced' | 'performance' | 'automatic';
export type HardwareTier = 'low_end' | 'mid_range' | 'high_performance';
export type SystemPressureLevel = 'low' | 'moderate' | 'high' | 'critical';

export interface CPUInfo {
  manufacturer: string;
  model: string;
  physical_cores: number;
  logical_processors: number;
  base_frequency_mhz?: number | null;
  architecture: string;
}

export interface RAMInfo {
  total_gb: number;
  available_gb: number;
  used_gb: number;
  percent_used: number;
}

export interface GPUInfo {
  name: string;
  vendor: string;
  is_dedicated: boolean;
  dedicated_vram_mb: number;
  shared_memory_mb: number;
  driver_version?: string | null;
}

export interface DriveInfo {
  drive_letter: string;
  path: string;
  total_gb: number;
  free_gb: number;
  used_gb: number;
  percent_used: number;
  storage_type: string;
  is_system_drive: boolean;
}

export interface BatteryInfo {
  has_battery: boolean;
  is_charging?: boolean | null;
  percent?: number | null;
  power_source: string;
  battery_saver_active: boolean;
  estimated_runtime_minutes?: number | null;
}

export interface HardwareSpecsResponse {
  cpu: CPUInfo;
  ram: RAMInfo;
  gpus: GPUInfo[];
  storage_drives: DriveInfo[];
  os_edition: string;
  os_version: string;
  os_build: string;
  battery: BatteryInfo;
  hardware_tier: HardwareTier;
  thermal_status: string;
}

export interface LiveTelemetryResponse {
  hevika_cpu_percent: number;
  hevika_memory_mb: number;
  system_cpu_percent: number;
  system_memory_percent: number;
  system_memory_available_gb: number;
  system_pressure: SystemPressureLevel;
  battery_percent?: number | null;
  is_on_battery: boolean;
  battery_saver_active: boolean;
  active_demanding_workloads: string[];
  effective_mode: PerformanceMode;
  protection_active: boolean;
  protection_reason?: string | null;
  timestamp: string;
}

export interface PerformanceSettingsModel {
  id: string;
  mode: PerformanceMode;
  effective_mode: PerformanceMode;
  automatic_adaptation: boolean;
  battery_saver_aware: boolean;
  max_background_cpu_percent: number;
  max_background_ram_mb: number;
  resource_protection_enabled: boolean;
  adaptation_reason?: string | null;
  updated_at: string;
}

export interface ModeUpdateRequest {
  mode: PerformanceMode;
  automatic_adaptation?: boolean;
  battery_saver_aware?: boolean;
  resource_protection_enabled?: boolean;
}

export interface HardwareAdaptabilityResponse {
  detected_tier: HardwareTier;
  recommended_mode: PerformanceMode;
  recommended_models: Array<{
    model_id: string;
    display_name: string;
    parameter_size: string;
    quantization: string;
    disk_size_gb: number;
    ram_required_gb: number;
    recommended_for: string;
    is_compact: boolean;
  }>;
  supported_features: string[];
  constrained_features: string[];
  active_optimizations: string[];
  explanation: string;
}

export interface AIPerformanceMetrics {
  active_model: string;
  is_ready: boolean;
  time_to_first_token_ms?: number | null;
  tokens_per_second?: number | null;
  prompt_eval_duration_ms?: number | null;
  total_response_duration_ms?: number | null;
  context_tokens?: number | null;
  loaded_ram_mb?: number | null;
  loaded_vram_mb?: number | null;
  sample_count: number;
}

export interface VoicePerformanceMetrics {
  stt_latency_ms: number;
  intent_latency_ms: number;
  ai_latency_ms: number;
  tts_latency_ms: number;
  total_pipeline_ms: number;
  is_optimized: boolean;
}

export interface BenchmarkComparisonItem {
  category: string;
  metric_name: string;
  baseline_value: number;
  optimized_value: number;
  unit: string;
  improvement_percent: number;
  status: string;
  notes?: string | null;
}

export interface BenchmarkSuiteResponse {
  timestamp: string;
  hardware_tier: string;
  power_source: string;
  overall_status: string;
  items: BenchmarkComparisonItem[];
}

export interface PairingStartResponse {
  session_id: string;
  session_code: string;
  qr_token: string;
  qr_payload: string;
  expires_at: string;
  server_urls: string[];
}

export interface PendingPairingRequest {
  session_id: string;
  session_code: string;
  device_name: string;
  device_type: string;
  device_model?: string | null;
  os_version?: string | null;
  ip_address?: string | null;
  created_at: string;
  expires_at: string;
}

export interface PairedDeviceItem {
  id: string;
  device_name: string;
  device_type: string;
  device_model?: string | null;
  os_version?: string | null;
  ip_address?: string | null;
  status: 'active' | 'revoked' | 'pending';
  paired_at: string;
  last_seen_at: string;
  permissions: Record<string, boolean>;
}

export interface SyncStatusResponse {
  status: string;
  desktop_node: string;
  paired_devices_count: number;
  active_devices_count: number;
}




