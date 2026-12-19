import { execSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const rootDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const frontendDir = path.join(rootDir, 'frontend');
const distDir = path.join(frontendDir, 'dist');
const distAssetsDir = path.join(distDir, 'assets');
const spaAssetsDir = path.join(rootDir, 'flask_app', 'spa_assets');
const spaTemplatePath = path.join(rootDir, 'flask_app', 'templates', 'spa.html');

const needInstall = process.env.VERCEL === '1' || !fs.existsSync(path.join(frontendDir, 'node_modules'));
if (needInstall) {
  const cmd = fs.existsSync(path.join(frontendDir, 'package-lock.json')) ? 'npm ci' : 'npm install';
  console.log(`[build_frontend] Running "${cmd}" in frontend/...`);
  execSync(cmd, { cwd: frontendDir, stdio: 'inherit' });
}

console.log('[build_frontend] Building React frontend...');
execSync('npm run build', { cwd: frontendDir, stdio: 'inherit' });

fs.rmSync(spaAssetsDir, { recursive: true, force: true });
fs.mkdirSync(spaAssetsDir, { recursive: true });
fs.cpSync(distAssetsDir, spaAssetsDir, { recursive: true });

fs.mkdirSync(path.dirname(spaTemplatePath), { recursive: true });
fs.copyFileSync(path.join(distDir, 'index.html'), spaTemplatePath);

console.log('[build_frontend] Synced flask_app/spa_assets/ and flask_app/templates/spa.html');
