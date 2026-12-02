import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

import { apiService } from '../src/services/api.ts';

function ensureStorageMocks() {
  const sStore = new Map<string, string>();
  const lStore = new Map<string, string>();
  (globalThis as any).sessionStorage = {
    getItem: (k: string) => sStore.get(k) ?? null,
    setItem: (k: string, v: string) => sStore.set(k, v),
    removeItem: (k: string) => sStore.delete(k),
  };
  (globalThis as any).localStorage = {
    getItem: (k: string) => lStore.get(k) ?? null,
    setItem: (k: string, v: string) => lStore.set(k, v),
    removeItem: (k: string) => lStore.delete(k),
  };
  if (typeof (globalThis as any).window === 'undefined') {
    (globalThis as any).window = {
      location: { pathname: '/', hash: '', search: '', hostname: 'ai.hevikafunds.in' },
      dispatchEvent: () => true,
      addEventListener: () => {},
      removeEventListener: () => {},
    };
  }
}

test('authRegister forwards admin registration access_code while authLogin omits access codes', async () => {
  ensureStorageMocks();
  const origFetch = globalThis.fetch;
  const captured: Array<{ url: string; body: Record<string, any> }> = [];

  globalThis.fetch = (async (url: string | URL | Request, init?: RequestInit) => {
    const parsedBody = init?.body ? JSON.parse(String(init.body)) : {};
    captured.push({ url: String(url), body: parsedBody });
    return new Response(
      JSON.stringify({
        success: true,
        access_token: 'hevika_usr_test_token_123',
        token_type: 'bearer',
        expires_at: new Date(Date.now() + 3600000).toISOString(),
        session_id: 'sess_1',
        device_id: 'dev_1',
        user: {
          id: 'usr_1',
          email: parsedBody.email,
          display_name: parsedBody.display_name || 'Tester',
          created_at: new Date().toISOString(),
        },
      }),
      { status: 201, headers: { 'Content-Type': 'application/json' } }
    );
  }) as typeof fetch;

  try {
    await apiService.authRegister({
      email: 'newuser@example.com',
      password: 'StrongPassword!123',
      display_name: 'New User',
      access_code: 'HVK-2345-ABCD-6789',
      device_name: 'Windows PC',
      device_type: 'windows',
    });

    await apiService.authLogin({
      email: 'newuser@example.com',
      password: 'StrongPassword!123',
      device_name: 'Windows PC',
      device_type: 'windows',
    });

    assert.equal(captured.length, 2);
    assert.match(captured[0].url, /\/api\/v1\/auth\/register$/);
    assert.equal(captured[0].body.access_code, 'HVK-2345-ABCD-6789');

    assert.match(captured[1].url, /\/api\/v1\/auth\/login$/);
    assert.equal('access_code' in captured[1].body, false);
    assert.equal('registration_code' in captured[1].body, false);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test('CloudAccountPanel & AdminPortalPage enforce registration access code UX & admin purpose isolation', () => {
  const srcRoot = process.env.HEVIKA_FRONTEND_SRC || path.resolve(process.cwd(), 'src');
  const panelSrc = fs.readFileSync(path.join(srcRoot, 'components', 'CloudAccountPanel.tsx'), 'utf8');
  const adminPageSrc = fs.readFileSync(path.join(srcRoot, 'pages', 'AdminPortalPage.tsx'), 'utf8');

  // Registration form asks for Registration Access Code strictly when mode === 'register'
  assert.match(panelSrc, /Registration Access Code/);
  assert.match(panelSrc, /access_code:\s*cleanRegCode/);
  // Login form still signs in normally without access_code
  assert.match(panelSrc, /apiService\.authLogin\(/);

  // Admin portal supports creating & filtering registration vs subscription codes
  assert.match(adminPageSrc, /Registration \(New Account Signup\)/);
  assert.match(adminPageSrc, /Subscription \/ Tier Upgrade/);
  assert.match(adminPageSrc, /purpose:\s*genPurpose/);
  assert.match(adminPageSrc, /codePurposeFilter/);
});
