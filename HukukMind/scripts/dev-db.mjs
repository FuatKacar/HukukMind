#!/usr/bin/env node
// ─── Cross-platform PostgreSQL başlatıcı ─────────────────────────────────────
// Kullanım: node scripts/dev-db.mjs start|stop|status
//
// pg_ctl konumu ve veri dizini şu sırayla çözülür:
//   1. Ortam değişkenleri (PG_BIN / PGDATA)
//   2. backend/.env dosyasındaki PG_BIN / PGDATA
//   3. Platforma göre bilinen kurulum yolları / PATH
//
// Veri dizini bulunamazsa hata verir; sunucu zaten çalışıyorsa sessizce geçer.

import { spawnSync } from 'node:child_process';
import { existsSync, readFileSync, readdirSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const BACKEND = resolve(ROOT, '..', 'backend');

/** backend/.env dosyasını basitçe ayrıştırır (KEY=VALUE satırları). */
function readBackendEnv() {
  const envPath = join(BACKEND, '.env');
  if (!existsSync(envPath)) return {};
  const out = {};
  for (const line of readFileSync(envPath, 'utf8').split(/\r?\n/)) {
    const trimmed = line.trim();
    if (!trimmed || trimmed.startsWith('#')) continue;
    const eq = trimmed.indexOf('=');
    if (eq === -1) continue;
    out[trimmed.slice(0, eq).trim()] = trimmed.slice(eq + 1).trim().replace(/^["']|["']$/g, '');
  }
  return out;
}

const fileEnv = readBackendEnv();
const cfg = (key) => process.env[key] || fileEnv[key] || '';

/** pg_ctl çalıştırılabilirinin tam yolunu bulur. */
function findPgCtl() {
  const exe = process.platform === 'win32' ? 'pg_ctl.exe' : 'pg_ctl';

  const explicit = cfg('PG_BIN');
  if (explicit) {
    const candidate = explicit.endsWith(exe) ? explicit : join(explicit, exe);
    if (existsSync(candidate)) return candidate;
    console.error(`[db] PG_BIN ayarlı ama ${candidate} bulunamadı.`);
    process.exit(1);
  }

  if (process.platform === 'win32') {
    // C:\Program Files\PostgreSQL\<sürüm>\bin — en yüksek sürümü seç
    for (const base of ['C:\\Program Files\\PostgreSQL', 'C:\\Program Files (x86)\\PostgreSQL']) {
      if (!existsSync(base)) continue;
      const versions = readdirSync(base)
        .filter((v) => /^\d+$/.test(v))
        .sort((a, b) => Number(b) - Number(a));
      for (const v of versions) {
        const candidate = join(base, v, 'bin', exe);
        if (existsSync(candidate)) return candidate;
      }
    }
  } else {
    for (const candidate of ['/usr/lib/postgresql/17/bin/pg_ctl', '/usr/local/bin/pg_ctl', '/opt/homebrew/bin/pg_ctl']) {
      if (existsSync(candidate)) return candidate;
    }
  }

  // Son çare: PATH üzerinde ara
  const probe = spawnSync(exe, ['--version'], { stdio: 'ignore', shell: false });
  if (!probe.error) return exe;

  console.error(
    '[db] pg_ctl bulunamadı. PostgreSQL kurulu değilse kurun veya\n' +
      '     backend/.env içine PG_BIN=<postgres bin dizini> ekleyin.'
  );
  process.exit(1);
}

function resolvePgData() {
  const configured = cfg('PGDATA');
  const dataDir = configured ? resolve(configured) : join(BACKEND, 'pgdata');
  if (!existsSync(join(dataDir, 'PG_VERSION'))) {
    console.error(
      `[db] Geçerli bir PostgreSQL veri dizini bulunamadı: ${dataDir}\n` +
        '     backend/.env içindeki PGDATA değerini kontrol edin.'
    );
    process.exit(1);
  }
  return dataDir;
}

const action = process.argv[2] || 'start';
const pgCtl = findPgCtl();
const pgData = resolvePgData();

// Zaten çalışıyorsa start'ı tekrarlama (pg_ctl aksi halde hata döndürür).
const status = spawnSync(pgCtl, ['-D', pgData, 'status'], { encoding: 'utf8' });
const isRunning = status.status === 0;

if (action === 'start') {
  if (isRunning) {
    console.log('[db] PostgreSQL zaten çalışıyor.');
    process.exit(0);
  }
  const res = spawnSync(pgCtl, ['-D', pgData, '-w', 'start'], { stdio: 'inherit' });
  process.exit(res.status ?? 1);
}

if (action === 'stop') {
  if (!isRunning) {
    console.log('[db] PostgreSQL zaten durmuş.');
    process.exit(0);
  }
  const res = spawnSync(pgCtl, ['-D', pgData, '-w', '-m', 'fast', 'stop'], { stdio: 'inherit' });
  process.exit(res.status ?? 1);
}

if (action === 'status') {
  console.log(isRunning ? '[db] çalışıyor' : '[db] durmuş');
  process.exit(0);
}

console.error(`[db] Bilinmeyen komut: ${action} (start|stop|status)`);
process.exit(1);
