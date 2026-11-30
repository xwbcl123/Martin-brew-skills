#!/usr/bin/env python3
"""Offline deterministic whisper.cpp-compatible mock CLI for unit and smoke tests.

Inspects actual acoustic bands in the input 16 kHz WAV:
- Speech band (~300 Hz): emits lines from $FAKE_WHISPER_SCRIPT (JSON list of strings)
- Music/BGM band (~2200 Hz or ~880 Hz): emits Whisper hallucination phrase
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
from pathlib import Path

_SIL_START_RE = re.compile(r"silence_start:\s*([-0-9.]+)")
_SIL_END_RE = re.compile(r"silence_end:\s*([-0-9.]+)\s*\|\s*silence_duration:\s*([-0-9.]+)")


def _active_windows(wav: Path, freq_hz: int, width_hz: int = 120) -> list[tuple[int, int]]:
    dur_proc = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(wav)],
        capture_output=True, text=True, check=True,
    )
    dur_ms = int(round(float(dur_proc.stdout.strip()) * 1000))
    proc = subprocess.run(
        [
            "ffmpeg", "-nostdin", "-hide_banner", "-v", "info", "-i", str(wav),
            "-af", f"bandpass=f={freq_hz}:width_type=h:w={width_hz},silencedetect=noise=-38dB:d=0.25",
            "-f", "null", "-",
        ],
        capture_output=True, text=True, check=True,
    )
    sil: list[tuple[int, int]] = []
    cur: int | None = None
    for line in proc.stderr.splitlines():
        ms = _SIL_START_RE.search(line)
        if ms:
            cur = max(0, int(round(float(ms.group(1)) * 1000)))
            continue
        me = _SIL_END_RE.search(line)
        if me:
            ev = int(round(float(me.group(1)) * 1000))
            dv = int(round(float(me.group(2)) * 1000))
            sil.append((cur if cur is not None else max(0, ev - dv), ev))
            cur = None
    wins: list[tuple[int, int]] = []
    pos = 0
    for s0, s1 in sorted(sil):
        if s0 > pos + 80:
            wins.append((pos, s0))
        pos = max(pos, s1)
    if dur_ms > pos + 80:
        wins.append((pos, dur_ms))
    return wins


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("-m", "--model", required=True)
    parser.add_argument("-f", "--file", type=Path, required=True)
    parser.add_argument("-l", "--language", default="zh")
    parser.add_argument("-oj", action="store_true")
    parser.add_argument("-of", "--output-file", required=True)
    parser.add_argument("-t", "--threads", type=int, default=4)
    args = parser.parse_args()

    script_env = os.environ.get("FAKE_WHISPER_SCRIPT", "").strip()
    if script_env:
        lines = json.loads(Path(script_env).read_text(encoding="utf-8")) if Path(script_env).is_file() else json.loads(script_env)
    else:
        lines = ["欢迎来到工作流实测，这是第一句口播，而且它非常顺畅清晰。"]

    speech_wins = _active_windows(args.file, 300, width_hz=120)
    music_wins = _active_windows(args.file, 2200, width_hz=80)

    segments: list[dict] = []
    for idx, (st, en) in enumerate(speech_wins):
        txt = lines[idx % len(lines)]
        segments.append({"offsets": {"from": st, "to": en}, "text": txt})

    for st, en in music_wins:
        # Avoid double-counting windows that already sit inside speech
        if any(min(en, w1) - max(st, w0) > 120 for w0, w1 in speech_wins):
            continue
        segments.append({"offsets": {"from": st, "to": min(en, st + 1800)}, "text": "字幕由 Amara.org 社区提供"})

    segments.sort(key=lambda x: x["offsets"]["from"])
    out_path = Path(f"{args.output_file}.json")
    out_path.write_text(json.dumps({"transcription": segments}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
