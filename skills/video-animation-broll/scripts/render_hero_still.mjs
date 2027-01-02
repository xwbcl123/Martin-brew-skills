#!/usr/bin/env node
// Hero Still gate: node render_hero_still.mjs --shot shot.json [--out preview_still.png]
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const args = process.argv.slice(2);
const opt = (k, d) => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const r = spawnSync(process.execPath, [path.join(path.dirname(fileURLToPath(import.meta.url)), 'render.mjs'),
  '--shot', opt('--shot', 'shot.json'), '--hero', opt('--out', 'preview_still.png')], { stdio: 'inherit' });
process.exit(r.status ?? 1);
