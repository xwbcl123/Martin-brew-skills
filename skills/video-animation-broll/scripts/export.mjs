#!/usr/bin/env node
// export.mjs --shot shot.json --outdir out/ [--name take04_broll] [--captions captions.json] [--prores]
// overlay scenes -> WebM VP9 alpha (ProRes kept with --prores); FULL -> H.264 mp4. Writes <clip>.json recipe.
import { spawnSync } from 'node:child_process';
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import { fileURLToPath } from 'node:url';
import { checkArgs } from './args.mjs';
import { captionsFile } from './captions.mjs';

const args = process.argv.slice(2);
checkArgs('export.mjs', args, ['--shot', '--outdir', '--name', '--captions'], ['--prores']);
const opt = (k, d) => (args.includes(k) ? args[args.indexOf(k) + 1] : d);
const here = path.dirname(fileURLToPath(import.meta.url));
const shotPath = path.resolve(opt('--shot', 'shot.json'));
const shot = JSON.parse(fs.readFileSync(shotPath, 'utf8'));
const outdir = path.resolve(opt('--outdir', 'out'));
const name = opt('--name', shot.id || 'broll');
const scene = shot.obs_scene || 'FULL';
const overlay = scene !== 'FULL';
const captions = captionsFile(shot, shotPath, opt('--captions'));
const captionArgs = captions ? ['--captions', captions] : [];
const sha = (f) => crypto.createHash('sha256').update(fs.readFileSync(f)).digest('hex');
const run = (cmd, a, { soft = false, quiet = false } = {}) => {
  const r = spawnSync(cmd, a, { stdio: ['ignore', 'pipe', 'inherit'], encoding: 'utf8', maxBuffer: 1 << 26 });
  if (!quiet) process.stdout.write(r.stdout || '');
  if (r.status !== 0 && !soft) { console.error(`failed: ${path.basename(cmd)} ${path.basename(a[0] || '')}`); process.exit(r.status || 1); }
  return r;
};
fs.mkdirSync(outdir, { recursive: true });
const qaDir = path.join(outdir, `${name}_qa`);
fs.mkdirSync(qaDir, { recursive: true });
const sceneDir = path.dirname(path.resolve(path.dirname(shotPath), shot.scene_file || 'scene/index.html'));
run(process.execPath, [path.join(here, 'lint_scene.mjs'), sceneDir, shotPath]);
const master = path.join(outdir, `${name}.${overlay ? 'mov' : 'mp4'}`);
const report = path.join(qaDir, 'render.json');
run(process.execPath, [path.join(here, 'render.mjs'), '--shot', shotPath, '--out', master, '--report', report, ...captionArgs]);
let clip = master;
if (overlay) {
  clip = path.join(outdir, `${name}.webm`);
  run('ffmpeg', ['-y', '-v', 'error', '-i', master, '-c:v', 'libvpx-vp9', '-pix_fmt', 'yuva420p', '-auto-alt-ref', '0', '-b:v', '0', '-crf', '24', '-an', clip]);
  if (!args.includes('--prores')) fs.unlinkSync(master);
}
let wav = null;
if (shot.sfx?.length) {
  wav = path.join(outdir, `${name}.wav`);
  run('python3', [path.join(here, 'synth_sfx.py'), '--shot', shotPath, '--out', wav, ...captionArgs]);
}
const qaJson = path.join(qaDir, 'qa.json');
fs.rmSync(qaJson, { force: true }); // never let an earlier run's verdict into this recipe
// review copy of an overlay over its backdrop; the editor gets the transparent clip, not this
let preview = null;
if (overlay && shot.preview_backdrop) {
  preview = path.join(outdir, `${name}_preview.mp4`);
  const fps = String(shot.fps || 30);
  run('ffmpeg', ['-y', '-v', 'error', '-loop', '1', '-framerate', fps, '-i', path.resolve(path.dirname(shotPath), shot.preview_backdrop),
    '-c:v', 'libvpx-vp9', '-i', clip, ...(wav ? ['-i', wav] : []),
    '-filter_complex', '[0:v]scale=1920:1080[bg];[bg][1:v]overlay=format=auto:shortest=1,format=yuv420p[v]',
    '-map', '[v]', ...(wav ? ['-map', '2:a', '-c:a', 'aac'] : []), '-c:v', 'libx264', '-crf', '20', '-r', fps, '-t', String(shot.duration), preview]);
}
const qa = run('python3', [path.join(here, 'qa.py'), '--clip', clip, '--scene', scene, '--report', report, '--dir', qaDir, '--shot', shotPath], { soft: true });
if (!fs.existsSync(qaJson)) { console.error('failed: qa.py wrote no verdict'); process.exit(1); }
const ffprobe = run('ffprobe', ['-v', 'error', '-show_entries', 'stream=codec_name,pix_fmt,width,height,r_frame_rate:stream_tags=alpha_mode:format=duration', '-of', 'json', clip], { quiet: true });
const probe = JSON.parse(ffprobe.stdout);
if (!probe.streams?.length) { console.error('failed: no video stream in the clip'); process.exit(1); }
const files = (d) => fs.readdirSync(d, { recursive: true }).filter((f) => fs.statSync(path.join(d, f)).isFile()).sort();
fs.writeFileSync(`${clip}.json`, JSON.stringify({
  schema: 'video-broll-recipe/1', clip: path.basename(clip), sha256: sha(clip), sfx: wav && { file: path.basename(wav), sha256: sha(wav) },
  preview: preview && path.basename(preview), captions_sha256: captions && sha(captions),
  shot, scene_sha256: Object.fromEntries(files(sceneDir).map((f) => [f, sha(path.join(sceneDir, f))])),
  tokens_sha256: sha(path.join(here, '../tokens/cyber-tintin-brand-tokens-v2.1.json')), probe,
  render: JSON.parse(fs.readFileSync(report, 'utf8')), qa: JSON.parse(fs.readFileSync(qaJson, 'utf8')),
  tools: { node: process.version, ffmpeg: spawnSync('ffmpeg', ['-version'], { encoding: 'utf8' }).stdout.split('\n')[0] },
}, null, 2) + '\n');
console.log(`${clip}.json`);
process.exit(qa.status ?? 1);
