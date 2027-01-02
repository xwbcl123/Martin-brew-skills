#!/usr/bin/env node
// node lint_scene.mjs <scene dir> [shot.json] : static bans (determinism, forbidden colours, network). Exit 1 on any finding.
// Safe zones, font sizes and the end hold are checked on rendered pixels by export_for_filmora.sh.
import fs from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const dir = process.argv[2] || 'scene';
const here = path.dirname(fileURLToPath(import.meta.url));
const tokens = JSON.parse(fs.readFileSync(path.join(here, '../tokens/cyber-tintin-brand-tokens-v2.1.json'), 'utf8'));
const rules = [
  [/Math\.random\s*\(/, 'unseeded Math.random'], [/Date\.now\s*\(|new Date\s*\(\s*\)|performance\.now/, 'wall clock'],
  [/requestAnimationFrame|setTimeout|setInterval/, 'timer driven motion'], [/\btransition\s*:|\banimation\s*:|@keyframes/, 'CSS transition/animation'],
  [/https?:\/\/(?!www\.w3\.org)/, 'network reference'],
  ...tokens.colors.forbidden.map((c) => [new RegExp(c, 'i'), `forbidden colour ${c}`]),
];
let bad = 0, seen = 0;
const targets = fs.readdirSync(dir, { recursive: true }).filter((n) => /\.(html|js|mjs|css|svg|json)$/i.test(n)).map((n) => [n, path.join(dir, n)]);
if (process.argv[3]) targets.push([path.basename(process.argv[3]), process.argv[3]]);
for (const [name, file] of targets) {
  seen++;
  fs.readFileSync(file, 'utf8').split('\n').forEach((line, i) => {
    for (const [re, why] of rules) if (re.test(line)) { console.log(`${name}:${i + 1}: ${why}`); bad++; }
  });
}
if (!seen) { console.log(`no scene sources in ${dir}`); process.exit(1); }
console.log(bad ? `${bad} finding(s)` : 'lint ok');
process.exit(bad ? 1 : 0);
