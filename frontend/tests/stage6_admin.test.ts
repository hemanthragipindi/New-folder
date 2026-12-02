import test from 'node:test';
import assert from 'node:assert/strict';
import fs from 'node:fs';
import path from 'node:path';

import { tauriService } from '../src/services/tauri.ts';
import { adminApi, hasAdminPermission } from '../src/services/adminApi.ts';
import { filterVisibleAdminTabs } from '../src/pages/AdminPortalPage.tsx';

function installMockWindowAndSession(pathname: string, hash: string = '', isTauri: boolean = false) {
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
  (globalThis as any).window = {
    location: {
      pathname,
      hash,
      search: '',
      hostname: 'ai.hevikafunds.in',
    },
    ...(isTauri ? { __TAURI_INTERNALS__: {} } : {}),
  };
  (tauriService as any)._isTauri = isTauri;
  return { sStore, lStore };
}

test('Stage 6: /admin route resolves strictly on web portal and stays isolated from Tauri orb', () => {
  installMockWindowAndSession('/admin', '', false);
  assert.equal(tauriService.getInitialWindowMode(), 'admin');

  installMockWindowAndSession('/admin/codes', '', false);
  assert.equal(tauriService.getInitialWindowMode(), 'admin');

  installMockWindowAndSession('/', '#/admin', false);
  assert.equal(tauriService.getInitialWindowMode(), 'admin');

  // Inside native Tauri desktop runtime, path does not hijack assistant orb window
  installMockWindowAndSession('/admin', '', true);
  assert.equal(tauriService.getInitialWindowMode(), 'assistant');
});

test('Stage 6: Role-based navigation gates privileges strictly and handles 401 session expiration cleanly', async () => {
  const { sStore, lStore } = installMockWindowAndSession('/admin', '', false);

  assert.equal(filterVisibleAdminTabs(null).length, 0);

  const viewerTabs = filterVisibleAdminTabs({
    admin_id: 'adm_v',
    user_id: 'usr_v',
    email: 'v@hevikafunds.in',
    display_name: 'Viewer',
    role: 'viewer',
    permissions: ['dashboard:view', 'users:view', 'devices:view', 'audit:view'],
  }).map((t) => t.id);

  assert.ok(viewerTabs.includes('overview'));
  assert.ok(viewerTabs.includes('users'));
  assert.ok(!viewerTabs.includes('codes'));
  assert.ok(!viewerTabs.includes('redemptions'));
  assert.equal(hasAdminPermission({ admin_id: 'a', user_id: 'u', email: 'e', display_name: 'd', role: 'viewer', permissions: ['dashboard:view'] }, 'users:suspend'), false);

  // Admin token persists ONLY in sessionStorage (never localStorage) and auto-wipes on 401 expiry
  adminApi.persistSession('hvk_adm_test_session_123', {
    admin_id: 'adm_1',
    user_id: 'usr_1',
    email: 'admin@hevikafunds.in',
    display_name: 'Admin',
    role: 'admin',
    permissions: ['dashboard:view'],
  });
  assert.equal(sStore.get('hevika_admin_session_token'), 'hvk_adm_test_session_123');
  assert.equal(lStore.size, 0);

  const origFetch = globalThis.fetch;
  globalThis.fetch = (async () =>
    new Response(JSON.stringify({ detail: 'Administrator session expired' }), {
      status: 401,
      headers: { 'Content-Type': 'application/json' },
    })) as any;

  try {
    await assert.rejects(() => adminApi.getDashboard(), /expired/i);
    assert.equal(adminApi.getStoredToken(), null);
  } finally {
    globalThis.fetch = origFetch;
  }
});

test('Stage 6: Admin UI static security scan confirms no unsafe HTML, eval, or token logging', () => {
  const srcRoot = process.env.HEVIKA_FRONTEND_SRC || path.resolve(process.cwd(), 'src');
  for (const rel of ['pages/AdminPortalPage.tsx', 'services/adminApi.ts']) {
    const content = fs.readFileSync(path.join(srcRoot, rel), 'utf-8');
    assert.ok(!content.includes('dangerouslySetInnerHTML'), `${rel} must not use dangerouslySetInnerHTML`);
    assert.ok(!/\beval\s*\(/.test(content), `${rel} must not use eval()`);
    assert.ok(!/console\.log\(.*token/i.test(content), `${rel} must not log tokens`);
  }
});
