#!/usr/bin/env node
// ─── Cross-platform backend başlatıcı ────────────────────────────────────────
// Önce PostgreSQL'i başlatır, ardından uvicorn'u backend/ dizininde çalıştırır.
// Windows/macOS/Linux'ta aynı şekilde çalışır (bash'e özgü `&` kullanmaz).

import { spawn, spawnSync } from 'node:child_process';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const BACKEND = resolve(ROOT, '..', 'backend');

// 1. Veritabanını başlat (başarısız olursa uvicorn'u da başlatma).
const db = spawnSync(process.execPath, [join(ROOT, 'scripts', 'dev-db.mjs'), 'start'], {
  stdio: 'inherit',
});
if (db.status !== 0) {
  console.error('[backend] PostgreSQL başlatılamadı, uvicorn başlatılmıyor.');
  process.exit(db.status ?? 1);
}

// 2. uvicorn'u başlat.
const python = process.env.PYTHON || (process.platform === 'win32' ? 'python' : 'python3');
const args = ['-X', 'utf8', '-m', 'uvicorn', 'server:app', '--host', '127.0.0.1', '--port', '8000', '--reload'];

const proc = spawn(python, args, { cwd: BACKEND, stdio: 'inherit' });

const forward = (signal) => () => proc.kill(signal);
process.on('SIGINT', forward('SIGINT'));
process.on('SIGTERM', forward('SIGTERM'));

proc.on('exit', (code) => process.exit(code ?? 0));
proc.on('error', (err) => {
  console.error(`[backend] ${python} çalıştırılamadı: ${err.message}`);
  process.exit(1);
});
