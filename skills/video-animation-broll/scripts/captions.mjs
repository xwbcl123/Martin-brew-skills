// captions.json: [{"startMs": 0, "endMs": 2070, "text": "…"}] or {"captions": [...]}.
// --captions wins over shot.captions, so picture and sound are always timed from the same file.
import fs from 'node:fs';
import path from 'node:path';

export function captionsFile(shot, shotPath, flag) {
  if (flag) return path.resolve(flag);
  return shot.captions ? path.resolve(path.dirname(shotPath), shot.captions) : null;
}

export function readCaptions(file) {
  if (!file) return [];
  const data = JSON.parse(fs.readFileSync(file, 'utf8'));
  const list = Array.isArray(data) ? data : data.captions;
  if (!Array.isArray(list) || !list.every((c) => Number.isFinite(c.startMs))) throw new Error(`${file}: expected a list of {startMs, endMs, text}`);
  return list;
}
