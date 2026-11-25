import {
  AssistantStatus,
  AssistantState,
  HealthResponse,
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
}

export const apiService = new ApiService();
