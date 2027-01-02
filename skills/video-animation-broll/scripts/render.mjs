#!/usr/bin/env node
// Deterministic renderer for seek(t) scenes, driven by an external shot.json.
//   node render.mjs --shot shot.json --out clip.mov            (overlay scenes: ProRes 4444; FULL: H.264 mp4)
//   node render.mjs --shot shot.json --hero preview_still.png  (one frame with OBS guides; never in the clip)
//   node render.mjs --shot shot.json --stills 0,1.5,4 --out dir/
// The page receives the shot as window.SHOT. --report file.json writes hold / font / determinism facts.
import { createRequire } from 'node:module';
import fs from 'node:fs';
import path from 'node:path';
import os from 'node:os';
import crypto from 'node:crypto';
import { spawn } from 'node:child_process';
import { pathToFileURL, fileURLToPath } from 'node:url';
import { checkArgs } from './args.mjs';
import { captionsFile, readCaptions } from './captions.mjs';

const args = process.argv.slice(2);
checkArgs('render.mjs', args, ['--shot', '--out', '--hero', '--stills', '--report', '--captions'], ['--probe']);
const has = (k) => args.includes(k);
const opt = (k, d) => (has(k) ? args[args.indexOf(k) + 1] : d);
const skill = path.join(path.dirname(fileURLToPath(import.meta.url)), '..');
if (args.includes('--probe')) { await probe(); process.exit(0); }
const shotPath = path.resolve(opt('--shot', 'shot.json'));
const shot = JSON.parse(fs.readFileSync(shotPath, 'utf8'));
const tokens = JSON.parse(fs.readFileSync(path.join(skill, 'tokens/cyber-tintin-brand-tokens-v2.1.json'), 'utf8'));
const captions = readCaptions(captionsFile(shot, shotPath, opt('--captions')));
const scene = path.resolve(path.dirname(shotPath), shot.scene_file || 'scene/index.html');
const fps = shot.fps || tokens.video.fps;
const frames = Math.round(shot.duration * fps);
const mode = shot.obs_scene || 'FULL';
if (!['FULL', 'A-full', 'B-half', 'C-pip'].includes(mode)) throw new Error(`unknown obs_scene ${mode}`);
if (!(frames > 0)) throw new Error('shot.duration must be > 0');
const alpha = mode !== 'FULL';
const out = path.resolve(opt('--out', has('--stills') ? 'stills' : alpha ? 'out/clip.mov' : 'out/clip.mp4'));
// binary brand assets ship beside the skill, or (text-only installs) in $VIDEO_BROLL_ASSETS
const fonts = path.join(process.env.VIDEO_BROLL_ASSETS || path.join(skill, 'assets'), 'fonts');
const sha = (b) => crypto.createHash('sha256').update(b).digest('hex');

async function probe() {
  await loadPuppeteer();
  if (!fs.existsSync(chrome())) throw new Error('no headless Chrome');
}

// puppeteer-core next to the scripts, or in a cache dir so node_modules stays out of a synced skill folder
async function loadPuppeteer() {
  for (const base of [path.join(skill, 'scripts'), process.env.VIDEO_BROLL_NODE_DIR, path.join(os.homedir(), '.cache/video-animation-broll')]) {
    if (!base) continue;
    try {
      const file = createRequire(path.join(base, 'resolve.js')).resolve('puppeteer-core');
      const mod = await import(pathToFileURL(file).href);
      return mod.default ?? mod;
    } catch (e) { if (e.code !== 'MODULE_NOT_FOUND') throw e; }
  }
  throw new Error('puppeteer-core not found: npm i --prefix ~/.cache/video-animation-broll puppeteer-core@^26.3.0');
}

function chrome() {
  if (process.env.CHROME_BIN) return process.env.CHROME_BIN;
  const base = path.join(os.homedir(), '.cache/puppeteer/chrome-headless-shell');
  if (!fs.existsSync(base)) throw new Error('No headless Chrome: npx @puppeteer/browsers install chrome-headless-shell, or set CHROME_BIN');
  const v = fs.readdirSync(base).filter((d) => /^(mac|linux)/.test(d)).sort((a, b) => a.localeCompare(b, 'en', { numeric: true })).at(-1);
  const dir = path.join(base, v, fs.readdirSync(path.join(base, v)).find((d) => d.startsWith('chrome-headless-shell')));
  return path.join(dir, 'chrome-headless-shell');
}

// dashed OBS guides for the hero still only; outlines, so the shot's colours stay true
function guides() {
  const z = tokens.safeZones;
  const box = (x, y, w, h, c, label = '', round = 0, fill = 'transparent') => `<div style="position:fixed;left:${x}px;top:${y}px;width:${w}px;height:${h}px;box-sizing:border-box;border:4px dashed ${c};background:${fill};border-radius:${round}px;font:700 28px NotoSC;color:${c};padding:6px 12px">${label}</div>`;
  const r = z.subtitleReserve;
  let html = box(r.x, r.y, r.width, r.height, '#FF5A5F', `字幕禁区 y≥${r.y} · 青色虚线 = ${mode} 安全区`, 0, '#FF5A5F22');
  const s = z[mode];
  const safe = mode === 'A-full' ? s && { ...s.allowedLowerThird, width: 474 - s.allowedLowerThird.x } : s?.brollSafeArea;
  if (safe) html += box(safe.x, safe.y, safe.width, safe.height, '#0B5D69');
  if (s?.hostCircle) html += box(s.hostCircle.x, s.hostCircle.y, s.hostCircle.width, s.hostCircle.height, '#2563EB', '人像圆窗', 9999);
  if (s?.excludedCorner) { const e = s.excludedCorner; html += box(e.x, e.y, e.width, e.height, '#C2410C', '排除角'); }
  return html;
}

const puppeteer = await loadPuppeteer();
const browser = await puppeteer.launch({ executablePath: chrome(), headless: true,
  args: ['--allow-file-access-from-files', '--force-color-profile=srgb', '--font-render-hinting=none', '--hide-scrollbars'] });
try {
  const errors = [];
  const open = async () => {
    const page = await browser.newPage();
    await page.setViewport({ width: 1920, height: 1080 });
    page.on('pageerror', (e) => errors.push(String(e.message || e)));
    page.on('console', (m) => { if (m.type() === 'error') errors.push(m.text()); });
    page.on('request', (r) => { if (!/^(file|data|blob):/.test(r.url())) errors.push(`network: ${r.url()}`); });
    await page.evaluateOnNewDocument((s, c) => {
      window.SHOT = s;
      window.CAPTIONS = c;
      window.__minFont = 1e9;
      const orig = CanvasRenderingContext2D.prototype.fillText;
      CanvasRenderingContext2D.prototype.fillText = function (...a) {
        const m = /([\d.]+)px/.exec(this.font), t = this.getTransform();
        if (m && this.globalAlpha > 0.5) window.__minFont = Math.min(window.__minFont, +m[1] * Math.hypot(t.a, t.b));
        return orig.apply(this, a);
      };
    }, shot, captions);
    await page.goto(pathToFileURL(scene).href, { waitUntil: 'load' });
    const face = (n, f) => (fs.existsSync(path.join(fonts, f)) ? `@font-face{font-family:"${n}";src:url("${pathToFileURL(path.join(fonts, f)).href}");font-weight:100 900}` : '');
    const css = face('NotoSC', 'NotoSC.woff') + face('Jakarta', 'Jakarta.ttf') + face('JBMono', 'JBMono.ttf');
    if (css) await page.addStyleTag({ content: css });
    await page.evaluate(async () => {
      await Promise.all(['NotoSC', 'Jakarta', 'JBMono'].map((f) => document.fonts.load(`700 48px ${f}`, '中文Aa1')));
      if (window.ready) await window.ready;
    });
    if (!(await page.evaluate(() => typeof window.seek === 'function'))) throw new Error('window.seek(t) is not defined');
    return page;
  };
  const grab = async (page, f) => {
    await page.evaluate(async (t) => { await window.seek(t); await new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(r))); }, f / fps);
    return page.screenshot({ type: 'png', omitBackground: alpha, optimizeForSpeed: true, captureBeyondViewport: false });
  };
  // smallest DOM text seen so far: visible elements only, CSS scale included
  const domFont = (page) => page.evaluate(() => {
    for (const el of document.body?.querySelectorAll('*') || []) {
      if (el.closest('script,style') || ![...el.childNodes].some((n) => n.nodeType === 3 && n.textContent.trim())) continue;
      if (!el.checkVisibility({ checkOpacity: true, checkVisibilityCSS: true })) continue;
      const scale = el.offsetHeight ? el.getBoundingClientRect().height / el.offsetHeight : 1;
      window.__minFont = Math.min(window.__minFont, parseFloat(getComputedStyle(el).fontSize) * scale);
    }
  });
  const at = (t) => Math.min(frames - 1, Math.max(0, Math.round(t * fps)));
  // previews only: the real OBS frame behind an overlay
  const backdrop = shot.preview_backdrop ? `url("${pathToFileURL(path.resolve(path.dirname(shotPath), shot.preview_backdrop)).href}") center/cover` : null;
  const page = await open();
  if (has('--hero')) {
    const file = path.resolve(opt('--hero'));
    fs.mkdirSync(path.dirname(file), { recursive: true });
    await grab(page, at(shot.hero_t ?? shot.duration * 0.75));
    const bg = alpha ? backdrop || '#8A99A0' : null; // opaque shots keep their own background
    await page.evaluate((html, bg) => {
      if (bg) document.documentElement.style.background = bg;
      const d = document.createElement('div'); d.innerHTML = html; d.style.cssText = 'position:fixed;inset:0;z-index:2147483647';
      document.body.appendChild(d);
    }, guides(), bg);
    fs.writeFileSync(file, await page.screenshot({ type: 'png' }));
    console.log(file);
  } else if (has('--stills')) {
    fs.mkdirSync(out, { recursive: true });
    if (alpha && backdrop) await page.evaluate((bg) => { document.documentElement.style.background = bg; }, backdrop);
    for (const s of opt('--stills').split(',').map(Number)) {
      const file = path.join(out, `still_${s}.png`);
      fs.writeFileSync(file, await grab(page, at(s)));
      console.log(file);
    }
  } else {
    fs.mkdirSync(path.dirname(out), { recursive: true });
    const codec = alpha ? ['-c:v', 'prores_ks', '-profile:v', '4444', '-pix_fmt', 'yuva444p10le']
      : ['-c:v', 'libx264', '-crf', '18', '-pix_fmt', 'yuv420p', '-movflags', '+faststart'];
    const ff = spawn('ffmpeg', ['-y', '-v', 'error', '-f', 'image2pipe', '-framerate', String(fps), '-i', '-', ...codec, '-an', out], { stdio: ['pipe', 'inherit', 'inherit'] });
    const done = new Promise((res, rej) => ff.on('close', (c, sig) => (c === 0 ? res() : rej(new Error(`ffmpeg ${c ?? sig}`)))));
    const marks = new Map(), tail = new Set();
    const hold = Math.round((tokens.video.endCleanHoldSec || 0.5) * fps);
    for (let f = 0; f < frames; f++) {
      const png = await grab(page, f);
      if (f % Math.max(1, Math.floor(frames / 8)) === 0) marks.set(f, sha(png));
      if (f >= frames - hold) tail.add(sha(png));
      if (f % 3 === 0 || f === frames - 1) await domFont(page);
      if (!ff.stdin.write(png)) await new Promise((r) => ff.stdin.once('drain', r));
    }
    ff.stdin.end();
    await done;
    await grab(page, frames - 1);
    const minFont = await page.evaluate(() => (window.__minFont === 1e9 ? null : Math.round(window.__minFont * 10) / 10));
    const p2 = await open();
    const drift = [];
    for (const [f, h] of [...marks].reverse()) if (sha(await grab(p2, f)) !== h) drift.push(f);
    const report = { frames, fps, obs_scene: mode, end_hold_still: tail.size === 1 && frames >= hold, min_font_px: minFont, nondeterministic_frames: drift, page_errors: errors.slice(0, 5) };
    if (has('--report')) fs.writeFileSync(path.resolve(opt('--report')), JSON.stringify(report, null, 2));
    console.log(JSON.stringify(report));
  }
  if (errors.length) { console.error('page errors:', errors.slice(0, 5)); process.exitCode = 1; }
} finally {
  await browser.close();
}
