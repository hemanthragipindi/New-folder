import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

import {
  PRODUCTION_CLOUD_API_URL,
  resolveAudioUploadFilename,
  resolveCloudApiBaseUrl,
  classifyCloudFetchError,
  classifyCloudHttpError,
  fetchCloudWithRetry,
  CloudRequestError,
} from '../src/services/api';
import { reconcileRuntimeStatus } from '../src/hooks/useRuntimeStatus';
import { formatProviderModelLabel, deriveOverallAILabel } from '../src/components/StatusBar';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const FRONTEND_SRC = process.env.HEVIKA_FRONTEND_SRC || path.resolve(__dirname, '..', 'src');

test('H-018: resolveAudioUploadFilename selects accurate container filenames from MIME', () => {
  assert.equal(resolveAudioUploadFilename(new Blob(['a'], { type: 'audio/webm;codecs=opus' })), 'recording.webm');
  assert.equal(resolveAudioUploadFilename(new Blob(['a'], { type: 'audio/ogg;codecs=opus' })), 'recording.ogg');
  assert.equal(resolveAudioUploadFilename(new Blob(['a'], { type: 'audio/mp4' })), 'recording.m4a');
  assert.equal(resolveAudioUploadFilename(new Blob(['a'], { type: 'audio/wav' })), 'recording.wav');
  assert.equal(resolveAudioUploadFilename(new Blob(['a'], { type: '' })), 'recording.webm');
});

test('H-019: Cloud URL resolution defaults cleanly and classifies errors distinctly', () => {
  assert.equal(PRODUCTION_CLOUD_API_URL, 'https://hevika-ai.onrender.com');
  assert.equal(resolveCloudApiBaseUrl(), 'https://hevika-ai.onrender.com');

  const timeoutErr = classifyCloudFetchError(new Error('Aborted'), PRODUCTION_CLOUD_API_URL, true);
  assert.equal(timeoutErr.category, 'timeout');
  assert.equal(timeoutErr.retryable, true);

  const corsNetErr = classifyCloudFetchError(new TypeError('Failed to fetch'), PRODUCTION_CLOUD_API_URL, false);
  assert.equal(corsNetErr.category, 'cors_or_network');
  assert.equal(corsNetErr.retryable, true);

  const err401 = classifyCloudHttpError(401, { error: { message: 'Session expired' } }, 'Unauthorized', PRODUCTION_CLOUD_API_URL);
  assert.equal(err401.category, 'auth');
  assert.equal(err401.retryable, false);

  const err429 = classifyCloudHttpError(429, null, 'Too Many Requests', PRODUCTION_CLOUD_API_URL);
  assert.equal(err429.category, 'rate_limit');
  assert.equal(err429.retryable, true);

  const err503 = classifyCloudHttpError(503, null, 'Service Unavailable', PRODUCTION_CLOUD_API_URL);
  assert.equal(err503.category, 'provider');
  assert.equal(err503.retryable, true);
});

test('H-019: fetchCloudWithRetry enforces bounded exponential retries on 503 and never retries 401/abort', async () => {
  const originalFetch = globalThis.fetch;
  try {
    let calls = 0;
    globalThis.fetch = async () => {
      calls += 1;
      if (calls < 3) {
        return new Response(JSON.stringify({ detail: 'Cold start warming up' }), { status: 503 });
      }
      return new Response(JSON.stringify({ ok: true }), { status: 200 });
    };
    const res = await fetchCloudWithRetry(
      'https://hevika-ai.onrender.com/health',
      { method: 'GET' },
      PRODUCTION_CLOUD_API_URL,
      { maxRetries: 2, baseDelayMs: 10, timeoutMs: 2000 }
    );
    assert.equal(res.status, 200);
    assert.equal(calls, 3);

    let capCalls = 0;
    globalThis.fetch = async () => {
      capCalls += 1;
      return new Response(null, { status: 503, statusText: 'Service Unavailable' });
    };
    await assert.rejects(
      () =>
        fetchCloudWithRetry(
          'https://hevika-ai.onrender.com/health',
          { method: 'GET' },
          PRODUCTION_CLOUD_API_URL,
          { maxRetries: 2, baseDelayMs: 5, timeoutMs: 2000 }
        ),
      (err: unknown) => err instanceof CloudRequestError && err.category === 'provider'
    );
    assert.equal(capCalls, 3);

    let authCalls = 0;
    globalThis.fetch = async () => {
      authCalls += 1;
      return new Response(JSON.stringify({ error: { message: 'Invalid token' } }), { status: 401 });
    };
    await assert.rejects(
      () =>
        fetchCloudWithRetry(
          'https://hevika-ai.onrender.com/api/v1/ai/status',
          { method: 'GET' },
          PRODUCTION_CLOUD_API_URL,
          { maxRetries: 2, baseDelayMs: 5, timeoutMs: 2000 }
        ),
      (err: unknown) => err instanceof CloudRequestError && err.category === 'auth'
    );
    assert.equal(authCalls, 1);

    let abortCalls = 0;
    const ac = new AbortController();
    ac.abort();
    globalThis.fetch = async () => {
      abortCalls += 1;
      return new Response(null, { status: 200 });
    };
    await assert.rejects(
      () =>
        fetchCloudWithRetry(
          'https://hevika-ai.onrender.com/health',
          { method: 'GET', signal: ac.signal },
          PRODUCTION_CLOUD_API_URL,
          { maxRetries: 2, baseDelayMs: 5, timeoutMs: 2000 }
        ),
      (err: unknown) => err instanceof DOMException && err.name === 'AbortError'
    );
    assert.equal(abortCalls, 0);
  } finally {
    globalThis.fetch = originalFetch;
  }
});

test('H-020: reconcileRuntimeStatus & StatusBar never show stale READY or hardcoded GROQ: 120B', () => {
  const base = {
    desktop: 'running',
    cloud_connected: false,
    cloud_status: 'checking',
    cloud_api_url: 'https://hevika-ai.onrender.com',
    backend: 'ready',
    backend_pid: 1234,
    model_name: 'Checking...',
    ai_ready: false,
    status_message: 'Checking...',
    error_details: null,
    can_retry: false,
    ai_provider: 'groq',
    database_ready: false,
    groq_ready: false,
    model_available: false,
    auth_valid: false,
    auth_status: 'anonymous',
  };

  const degraded = reconcileRuntimeStatus(
    base,
    {
      status: 'fulfilled',
      value: {
        status: 'healthy',
        uptime_seconds: 12,
        timestamp: '2026-12-02T00:00:00Z',
        version: '0.4.0',
        environment: 'production',
        platform: 'Linux',
        database_ready: true,
        ai_provider: 'groq',
        ai_configured: true,
      },
    },
    {
      status: 'fulfilled',
      value: {
        is_connected: false,
        ollama_host: 'https://api.groq.com/openai/v1',
        selected_model: 'openai/gpt-oss-20b',
        model_available: false,
        installed_models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b'],
        provider: 'groq',
        provider_ready: false,
        database_ready: true,
        auth_valid: false,
        auth_status: 'anonymous',
      },
    }
  );
  assert.equal(degraded.cloud_status, 'degraded');
  assert.equal(degraded.ai_ready, false);
  assert.equal(formatProviderModelLabel(degraded), 'GROQ: UNAVAILABLE');
  assert.equal(deriveOverallAILabel(degraded), 'DEGRADED');

  const ready20b = reconcileRuntimeStatus(
    base,
    {
      status: 'fulfilled',
      value: {
        status: 'healthy',
        uptime_seconds: 20,
        timestamp: '2026-12-02T00:00:00Z',
        version: '0.4.0',
        environment: 'production',
        platform: 'Linux',
        database_ready: true,
        ai_provider: 'groq',
        ai_configured: true,
      },
    },
    {
      status: 'fulfilled',
      value: {
        is_connected: true,
        ollama_host: 'https://api.groq.com/openai/v1',
        selected_model: 'openai/gpt-oss-20b',
        model_available: true,
        installed_models: ['openai/gpt-oss-120b', 'openai/gpt-oss-20b'],
        provider: 'groq',
        provider_ready: true,
        database_ready: true,
        auth_valid: true,
        auth_status: 'authenticated',
      },
    }
  );
  assert.equal(ready20b.ai_ready, true);
  assert.equal(ready20b.auth_valid, true);
  assert.equal(formatProviderModelLabel(ready20b), 'GROQ: gpt-oss-20b');
  assert.equal(deriveOverallAILabel(ready20b), 'READY');

  // Even when Rust-side health/status previously marked ready20b as READY, if WebView2 Cloud API
  // probe fails (e.g. CORS/network/proxy), dashboard status must NEVER remain falsely READY.
  const webviewCorsRejected = reconcileRuntimeStatus(
    ready20b,
    {
      status: 'fulfilled',
      value: {
        status: 'healthy',
        uptime_seconds: 25,
        timestamp: '2026-12-03T00:00:00Z',
        version: '0.4.0',
        environment: 'production',
        platform: 'Windows',
        database_ready: true,
        ai_provider: 'groq',
        ai_configured: true,
      },
    },
    {
      status: 'rejected',
      reason: new CloudRequestError(
        'Unable to reach HEVIKA Cloud (https://hevika-ai.onrender.com) due to a network, TLS, or CORS/proxy error.',
        'cors_or_network',
        undefined,
        true
      ),
    }
  );
  assert.equal(webviewCorsRejected.cloud_status, 'degraded');
  assert.equal(webviewCorsRejected.ai_ready, false);
  assert.equal(webviewCorsRejected.groq_ready, false);
  assert.equal(deriveOverallAILabel(webviewCorsRejected), 'DEGRADED');
  assert.match(webviewCorsRejected.error_details || '', /CORS/i);
});

test('H-022: SectionHeader & functional pages contain no UI Placeholder default while Browser/Email remain marked incomplete', () => {
  const sectionHeaderSrc = fs.readFileSync(path.join(FRONTEND_SRC, 'components', 'SectionHeader.tsx'), 'utf-8');
  assert.equal(sectionHeaderSrc.includes('UI Placeholder'), false);

  const browserSrc = fs.readFileSync(path.join(FRONTEND_SRC, 'pages', 'BrowserPage.tsx'), 'utf-8');
  assert.match(browserSrc, /Incomplete/i);
  assert.match(browserSrc, /PlaceholderCard/);

  const emailSrc = fs.readFileSync(path.join(FRONTEND_SRC, 'pages', 'EmailPage.tsx'), 'utf-8');
  assert.match(emailSrc, /Incomplete/i);
  assert.match(emailSrc, /PlaceholderCard/);
});
