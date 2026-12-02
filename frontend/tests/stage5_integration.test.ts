import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

const frontendSrc = process.env.HEVIKA_FRONTEND_SRC || path.resolve(process.cwd(), 'src');

test('Stage 5: ChatPage and FloatingAssistantOverlay enforce synchronous duplicate-send locks & auth sync', () => {
  const chatSrc = fs.readFileSync(path.join(frontendSrc, 'pages', 'ChatPage.tsx'), 'utf8');
  assert.match(chatSrc, /isSendingRef\.current/);
  assert.match(chatSrc, /hevika-auth-changed/);
  assert.doesNotMatch(chatSrc, /Storage:\s*data\/hevika\.db/);
  assert.doesNotMatch(chatSrc, /local Ollama inference/);

  const overlaySrc = fs.readFileSync(path.join(frontendSrc, 'components', 'FloatingAssistantOverlay.tsx'), 'utf8');
  assert.match(overlaySrc, /isProcessingRef\.current/);
  assert.match(overlaySrc, /!tauriService\.isTauri\(\) && e\.altKey && e\.code === 'Space'/);
  assert.match(overlaySrc, /hevika-auth-changed/);
});

test('Stage 5: Performance, System, Automation, Workflows & Voice UI use real backend contracts', () => {
  const perfSrc = fs.readFileSync(path.join(frontendSrc, 'pages', 'PerformancePage.tsx'), 'utf8');
  assert.match(perfSrc, /total_size_kb/);
  assert.match(perfSrc, /cached_items_count/);
  assert.doesNotMatch(perfSrc, /'0\.12 MB'/);

  const sysSrc = fs.readFileSync(path.join(frontendSrc, 'pages', 'SystemPage.tsx'), 'utf8');
  assert.match(sysSrc, /href="#\/applications"/);
  assert.doesNotMatch(sysSrc, /href="#\/apps"/);

  const autoSrc = fs.readFileSync(path.join(frontendSrc, 'pages', 'AutomationPage.tsx'), 'utf8');
  assert.match(autoSrc, /directory_id:\s*'workspace_project'/);

  const wfSrc = fs.readFileSync(path.join(frontendSrc, 'pages', 'WorkflowsPage.tsx'), 'utf8');
  assert.match(wfSrc, /Tokens valid for 60 seconds/);

  const voiceSrc = fs.readFileSync(path.join(frontendSrc, 'pages', 'VoicePage.tsx'), 'utf8');
  assert.match(voiceSrc, /enrollRecorder\s*=\s*useVoiceRecorder\(\)/);

  const recSrc = fs.readFileSync(path.join(frontendSrc, 'hooks', 'useVoiceRecorder.ts'), 'utf8');
  assert.match(recSrc, /cancelRecording[\s\S]*audioContextRef\.current\.close/);
});

test('Stage 5: apiService falls back to sync chat on empty SSE and broadcasts auth session changes', () => {
  const apiSrc = fs.readFileSync(path.join(frontendSrc, 'services', 'api.ts'), 'utf8');
  assert.match(apiSrc, /hevika-auth-changed/);
  assert.match(apiSrc, /client_message_id:\s*clientMessageId/);
  assert.match(apiSrc, /sendChatMessage\(message,\s*finalConvId \|\| conversationId,\s*model\)/);
});
