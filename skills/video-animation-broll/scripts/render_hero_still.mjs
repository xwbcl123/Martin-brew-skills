#!/usr/bin/env node
// Hero Still gate: node render_hero_still.mjs --shot shot.json [--out preview_still.png] [--captions captions.json]
// --hero is accepted as another name for --out.
import { spawnSync } from 'node:child_process';
import path from 'node:path';
import { fileURLToPath } from 'node:url';
import { checkArgs } from './args.mjs';

const args = process.argv.slice(2);
checkArgs('render_hero_still.mjs', args, ['--shot', '--out', '--hero', '--captions']);
const opt = (k, d) => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const captions = opt('--captions');
const r = spawnSync(process.execPath, [path.join(path.dirname(fileURLToPath(import.meta.url)), 'render.mjs'),
  '--shot', opt('--shot', 'shot.json'), '--hero', opt('--out', opt('--hero', 'preview_still.png')),
  ...(captions ? ['--captions', captions] : [])], { stdio: 'inherit' });
process.exit(r.status ?? 1);
