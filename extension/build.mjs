// Produces the extension as it should be published: the production API
// address built in, and no permission for anything but UYAP and that API.
// The source tree keeps the development values (localhost, tunnel hosts).
//
//   node extension/build.mjs https://api.example.com/api/v1
//
// Writes extension/dist/. Zip that folder's contents to upload it to the
// Chrome Web Store.

import { cpSync, mkdirSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const apiBase = (process.argv[2] || '').replace(/\/+$/, '');

let api;
try {
  api = new URL(apiBase);
} catch {
  api = null;
}
if (!api || api.protocol !== 'https:') {
  console.error('Usage: node extension/build.mjs https://<api host>/api/v1   (the address must be https)');
  process.exit(1);
}

const dist = join(here, 'dist');
rmSync(dist, { recursive: true, force: true });
mkdirSync(join(dist, 'content'), { recursive: true });

for (const file of ['options.html', 'options.js', 'content/uyap-api.js']) {
  cpSync(join(here, file), join(dist, file));
}

const DEV_LINE = "const DEFAULT_API_BASE = 'http://127.0.0.1:5001/api/v1';";
const background = readFileSync(join(here, 'background.js'), 'utf8');
if (!background.includes(DEV_LINE)) {
  console.error('background.js no longer contains the development API line this script replaces.');
  process.exit(1);
}
writeFileSync(join(dist, 'background.js'), background.replace(DEV_LINE, `const DEFAULT_API_BASE = '${apiBase}';`));

const manifest = JSON.parse(readFileSync(join(here, 'manifest.json'), 'utf8'));
manifest.host_permissions = [
  'https://avukat.uyap.gov.tr/*',
  'https://arasta.adalet.gov.tr/*',
  `${api.origin}/*`,
];
writeFileSync(join(dist, 'manifest.json'), `${JSON.stringify(manifest, null, 2)}\n`);

console.log(`Built extension ${manifest.version} for ${apiBase} in ${dist}`);
console.log('Host permissions:', manifest.host_permissions.join(', '));
