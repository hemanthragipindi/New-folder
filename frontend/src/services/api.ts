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
} from '../types';

const API_BASE_URL = 'http://127.0.0.1:8000';

class ApiService {
  private baseUrl: string;

  constructor(baseUrl: string = API_BASE_URL) {
    this.baseUrl = baseUrl;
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
  // Phase 2: Local AI Intelligence (Ollama)
  // ==========================================

  async getAIStatus(model?: string): Promise<AIStatusResponse> {
    const url = model
      ? `${this.baseUrl}/api/v1/ai/status?model=${encodeURIComponent(model)}`
      : `${this.baseUrl}/api/v1/ai/status`;
    const res = await fetch(url, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch AI status: ${res.statusText}`);
    }
    return res.json();
  }

  async getAIModels(): Promise<{ models: ModelInfo[]; count: number }> {
    const res = await fetch(`${this.baseUrl}/api/v1/ai/models`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch local models: ${res.statusText}`);
    }
    return res.json();
  }

  async listConversations(): Promise<Conversation[]> {
    const res = await fetch(`${this.baseUrl}/api/v1/ai/conversations`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to list conversations: ${res.statusText}`);
    }
    return res.json();
  }

  async getConversation(id: string): Promise<ConversationWithMessages> {
    const res = await fetch(`${this.baseUrl}/api/v1/ai/conversations/${encodeURIComponent(id)}`, {
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to fetch conversation: ${res.statusText}`);
    }
    return res.json();
  }

  async createConversation(title?: string, model?: string): Promise<Conversation> {
    const res = await fetch(`${this.baseUrl}/api/v1/ai/conversations`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ title, model }),
    });
    if (!res.ok) {
      throw new Error(`Failed to create conversation: ${res.statusText}`);
    }
    return res.json();
  }

  async deleteConversation(id: string): Promise<{ success: boolean; message: string }> {
    const res = await fetch(`${this.baseUrl}/api/v1/ai/conversations/${encodeURIComponent(id)}`, {
      method: 'DELETE',
      headers: { Accept: 'application/json' },
    });
    if (!res.ok) {
      throw new Error(`Failed to delete conversation: ${res.statusText}`);
    }
    return res.json();
  }

  async sendChatMessage(
    message: string,
    conversationId?: string,
    model?: string
  ): Promise<ChatResponse> {
    const res = await fetch(`${this.baseUrl}/api/v1/ai/chat`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', Accept: 'application/json' },
      body: JSON.stringify({ message, conversation_id: conversationId, model }),
    });
    if (!res.ok) {
      const errData = await res.json().catch(() => null);
      throw new Error(errData?.error?.message || `Chat request failed: ${res.statusText}`);
    }
    return res.json();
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
      const res = await fetch(`${this.baseUrl}/api/v1/ai/chat/stream`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json', Accept: 'text/event-stream' },
        body: JSON.stringify({ message, conversation_id: conversationId, model }),
        signal,
      });

      if (!res.ok) {
        const errData = await res.json().catch(() => null);
        throw new Error(errData?.error?.message || `Stream request failed: ${res.statusText}`);
      }

      const reader = res.body?.getReader();
      if (!reader) {
        throw new Error('Response body is not readable.');
      }

      const decoder = new TextDecoder('utf-8');
      let buffer = '';
      let accumulated = '';
      let finalConvId = conversationId || '';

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
              onDone(data.full_content || accumulated, data.conversation_id || finalConvId);
            } else if (data.type === 'error') {
              onError(data.message || 'Stream processing error');
              return;
            }
          } catch {
            // Ignore malformed SSE lines
          }
        }
      }
    } catch (err: unknown) {
      if (err instanceof DOMException && err.name === 'AbortError') {
        onError('Generation stopped by user.');
      } else {
        const msg = err instanceof Error ? err.message : 'Unknown streaming error';
        onError(msg);
      }
    }
  }
}

export const apiService = new ApiService();
