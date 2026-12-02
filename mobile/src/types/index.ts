/**
 * Data and Navigation Types for HEVIKA AI Mobile Companion.
 */

export type AIOrbState = 'idle' | 'listening' | 'thinking' | 'speaking' | 'offline' | 'error';

export type MobileTab = 'home' | 'chat' | 'tasks' | 'workflows' | 'settings';

export interface MobileChatMessage {
  id: string;
  conversation_id?: string;
  role: 'user' | 'assistant' | 'system';
  content: string;
  created_at: string;
  synced?: boolean;
  pendingRetry?: boolean;
}

export interface MobileTask {
  id: string;
  title: string;
  description?: string | null;
  priority: 'low' | 'medium' | 'high';
  status: 'todo' | 'in_progress' | 'done';
  due_date?: string | null;
  created_at: string;
  updated_at?: string;
  synced?: boolean;
}

export interface MobileWorkflow {
  id: string;
  title: string;
  goal: string;
  status: string;
  total_steps: number;
  completed_steps: number;
  failed_steps: number;
  requires_approval: boolean;
  created_at: string;
  updated_at: string;
}

export interface MobileWorkflowApproval {
  id: string;
  workflow_id: string;
  step_id: string;
  action_type: string;
  action_summary: string;
  parameters: Record<string, any>;
  risk_level: string;
  confirmation_token: string;
  expires_at: string;
  created_at: string;
}

export interface MobilePairingState {
  isPaired: boolean;
  deviceId: string | null;
  deviceName: string;
  authToken: string | null;
  serverUrl: string;
  lastSyncAt: string | null;
  isTransportSecure?: boolean;
  serverFingerprint?: string | null;
}

export interface OfflineSyncQueueItem {
  id: string;
  idempotencyKey: string;
  entityType: 'task' | 'conversation' | 'message' | 'personal_memory';
  entityId: string;
  operation: 'insert' | 'update' | 'delete';
  data: Record<string, any>;
  timestamp: string;
  deviceId: string;
  serverFingerprint?: string;
  status?: 'pending' | 'quarantined' | 'synced';
  quarantineReason?: string;
}

export interface ClearCredentialsOptions {
  preservePendingData?: boolean;
  reason?: 'unpair' | 'logout' | 'token_revoked' | 'user_reset';
}

export interface SecurityAuditEntry {
  timestamp: string;
  eventType: 'pairing_attempt' | 'auth_failure' | 'token_refresh' | 'revocation' | 'insecure_transport_blocked';
  details: string;
}
