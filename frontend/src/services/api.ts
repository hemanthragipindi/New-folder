import { HealthResponse, RootResponse, SystemInfoResponse } from '../types';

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
}

export const apiService = new ApiService();
