import assert from 'node:assert/strict';
import test from 'node:test';
import fs from 'node:fs';
import path from 'node:path';

import { apiService } from '../src/services/api';

const FRONTEND_SRC = process.env.HEVIKA_FRONTEND_SRC || path.resolve(process.cwd(), 'src');
const FRONTEND_ROOT = path.resolve(FRONTEND_SRC, '..');

test('Stage 4: isSafeHttpsUrl strictly permits https:// and blocks javascript:/http:/data:', () => {
  assert.equal(apiService.isSafeHttpsUrl('https://ai.hevikafunds.in/download'), true);
  assert.equal(apiService.isSafeHttpsUrl('https://github.com/hemanthragipindi/New-folder/releases'), true);
  assert.equal(apiService.isSafeHttpsUrl('javascript:alert(1)'), false);
  assert.equal(apiService.isSafeHttpsUrl('http://ai.hevikafunds.in'), false);
  assert.equal(apiService.isSafeHttpsUrl('data:text/html,<script>alert(1)</script>'), false);
  assert.equal(apiService.isSafeHttpsUrl(''), false);
});

test('Stage 4: Tauri configuration enforces hardened CSP without unsafe-eval and blocks downgrades', () => {
  const tauriConfPath = path.join(FRONTEND_ROOT, 'src-tauri', 'tauri.conf.json');
  const conf = JSON.parse(fs.readFileSync(tauriConfPath, 'utf-8'));
  const csp: string = conf.app?.security?.csp || '';
  assert.equal(csp.includes('unsafe-eval'), false);
  assert.equal(csp.includes("script-src 'self'"), true);
  assert.equal(csp.includes("object-src 'none'"), true);
  assert.equal(conf.bundle?.windows?.allowDowngrades, false);
  assert.equal((conf.bundle?.windows?.timestampUrl || '').startsWith('https://'), true);
});

test('Stage 4: Frontend source contains zero dangerous DOM eval/innerHTML sinks', () => {
  const scanDir = (dir: string): string[] => {
    const out: string[] = [];
    for (const entry of fs.readdirSync(dir, { withFileTypes: true })) {
      const full = path.join(dir, entry.name);
      if (entry.isDirectory()) out.push(...scanDir(full));
      else if (/\.(ts|tsx)$/.test(entry.name)) out.push(full);
    }
    return out;
  };
  const files = scanDir(FRONTEND_SRC);
  assert.ok(files.length > 10);
  for (const file of files) {
    const content = fs.readFileSync(file, 'utf-8');
    assert.equal(/\beval\s*\(/.test(content), false, `eval( found in ${file}`);
    assert.equal(content.includes('dangerouslySetInnerHTML'), false, `dangerouslySetInnerHTML in ${file}`);
  }
});
