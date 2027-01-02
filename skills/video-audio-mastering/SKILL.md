---
name: video-audio-mastering
description: Manage licensed BGM pools (5-field credits), per-segment speech loudness normalization (-16 LUFS), sidechain ducking, two-pass -14 LUFS mastering with post-AAC ebur128 QC, and clean aligned vocal stem export for Pass 2 ASR.
---

# Video Audio Mastering

Standalone portable Skill for Stage `07` (`audio-mastering`). Uses Python stdlib + `ffmpeg`/`ffprobe` only.

## CLI

```bash
# BGM Pool & Copyright Credits
python3 scripts/bgm.py add --pool bgm_pool.json --file track.mp3 --title "Track" --author "Author" --source openverse --license CC0-1.0 --url "https://example.org/1"
python3 scripts/bgm.py list --pool bgm_pool.json
python3 scripts/bgm.py credits --pool bgm_pool.json --used bgm_01 --self-line "Original narration | example_author | self-produced | All rights reserved | n/a" --out credits.txt

# Mastering, Mux & Verification
python3 scripts/master.py run --voice-audio rough_cut.mp4 --master-timeline master_timeline.json [--timeline timeline.json] --bgm-plan bgm_plan.json --bgm-pool bgm_pool.json --out-dir out/
python3 scripts/master.py mux --video composited.mp4 --audio out/master_audio.wav --out delivery.mp4 [--audio-bitrate 320k]
python3 scripts/master.py verify --media delivery.mp4 [--profile example-channel] --out mastering_report.json
```

## BGM Sources

- **Flow Music (AI)**: defaults to `ego-browser` on `flowmusic.app` (Producer chat → Download 48 kHz WAV); routing in `../video-animation-broll/references/generative-routing.md`. Fallback on failure: `gflow audio generate` with `source = "flow-music"` (verified once after two server-side failures; requires explicit operator credit approval and `--allow-public-clips`, which makes the clip publicly reachable). Add the result with `--source flow-music --license flowmusic-generated --hitl-receipt manifest.json`.
- **Openverse (free, CC0/CC-BY)**: `gflow audio generate` with `source = "openverse"` (see the host `tool-gflow-cli.md` guide); copy `attribution`, `licence` and `public_url` from its `manifest.json` into `bgm.py add`.

## Core Invariants

1. **Clean Vocal Stem (`voice_clean.wav` + `vocal_offset_ms`)**: Read [references/mastering-chain.md](references/mastering-chain.md). Always export a dry, normalized speech-only `voice_clean.wav` (stripped of intro/outro music and BGM) plus exact millisecond `vocal_offset_ms` so Pass 2 Whisper produces zero instrumental hallucinations.
2. **Post-Encode Measurement**: Measure `ebur128=peak=true` on the final AAC-encoded MP4 (not only pre-encode WAV); if `TP > -1.0 dBFS`, retry pre-encode mastering with reduced true-peak headroom (`-2.5` then `-3.0 dBFS`) before failing.
3. **Strict 5-Field `credits.txt` (Contract G12)**: `credits.txt` writes zero `#` comments; every non-empty line carries `>= 5` pipe-separated non-empty fields (`title | author | source | license | url`). Reject `NC`/`ND` licenses by default.
4. **Video Scan Integrity on Mux**: Preserve progressive CFR `1080p` video via `-c:v copy` (assumes upstream progressive encode) and encode single stereo `48000 Hz` AAC track with `-movflags +faststart`.
