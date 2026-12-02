import { build } from 'esbuild';
import fs from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const frontendRoot = path.resolve(__dirname, '..');
const outDir = fs.mkdtempSync(path.join(os.tmpdir(), 'hevika-fe-tests-'));
const testEntries = [
  { entry: path.join(frontendRoot, 'tests', 'stage2_regression.test.ts'), out: path.join(outDir, 'stage2_regression.test.mjs') },
  { entry: path.join(frontendRoot, 'tests', 'stage4_security.test.ts'), out: path.join(outDir, 'stage4_security.test.mjs') },
  { entry: path.join(frontendRoot, 'tests', 'stage5_integration.test.ts'), out: path.join(outDir, 'stage5_integration.test.mjs') },
  { entry: path.join(frontendRoot, 'tests', 'stage6_admin.test.ts'), out: path.join(outDir, 'stage6_admin.test.mjs') },
  { entry: path.join(frontendRoot, 'tests', 'registration_access_code.test.ts'), out: path.join(outDir, 'registration_access_code.test.mjs') },
  { entry: path.join(frontendRoot, 'tests', 'updatePolicy.test.ts'), out: path.join(outDir, 'updatePolicy.test.mjs') },
];

try {
  for (const item of testEntries) {
    await build({
      entryPoints: [item.entry],
      bundle: true,
      platform: 'node',
      format: 'esm',
      outfile: item.out,
      external: ['node:*'],
      define: {
        'import.meta.env': '{}',
      },
    });
  }

  const result = spawnSync(process.execPath, ['--test', ...testEntries.map((t) => t.out)], {
    stdio: 'inherit',
    env: { ...process.env, HEVIKA_FRONTEND_SRC: path.join(frontendRoot, 'src') },
  });
  process.exitCode = result.status ?? 1;
} finally {
  fs.rmSync(outDir, { recursive: true, force: true });
}
