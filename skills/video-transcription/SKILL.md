---
name: video-transcription
description: Produce dual-pass video transcripts: Pass 1 pre-cut raw ASR for rough cuts, and Pass 2 clean-vocal offset-aligned single-line Chinese SRT + punctuated reading transcript passing release-contract G10 checks.
---

# Video Transcription

Standalone portable Skill for Stage `03` (Pass 1 raw + Pass 2 aligned subtitles & reading edition). Uses Python stdlib + `ffmpeg` + configured `whisper-cli` (or offline mock CLI for tests).

## CLI

```bash
python3 scripts/transcribe.py pass1 --input raw_take.mp4 --out-dir pass1/ [--whisper-cli P --model M]
python3 scripts/transcribe.py pass2 --voice voice_clean.wav --offset-ms 3000 [--trim-start-ms 0] [--video-duration-s 40.0] [--glossary G] --out-dir pass2/
python3 scripts/transcribe.py normalize --raw pass2/asr_raw.json [--glossary G] --out-dir pass2/
python3 scripts/transcribe.py lint --srt pass2/subtitles_clean.srt [--reading pass2/reading_transcript.md] [--contract-policy P] [--video-duration-s 40.0]
```

## Core Invariants

1. **Dual-Track Isolation**: Read [references/dual-pass.md](references/dual-pass.md). Pass 1 outputs (`purpose: roughcut_reference_only`) assist rough-cut take selection only and MUST NEVER drive final release SRT timestamps.
2. **Clean-Vocal Offset Alignment (Eliminate Intro/Outro Hallucinations)**: Pass 2 consumes dry `voice_clean.wav` (plus optional `--trim-start-ms` trimmed before Whisper) and shifts every segment by `trim_start_ms + offset_ms` onto the final program timeline.
3. **Contract G10 Superset Compliance**: `subtitle-profile.zh-v1.json` is a strict superset of `video-release-contract/references/policy.json`. Every cue in `subtitles_clean.srt` is single-line plain text, monotonic within video duration, and `<= 18` graphemes (`<= 16` target) for `zh`; `reading_transcript.md` preserves full sentences ending with proper punctuation.
4. **Incremental `normalize`**: `asr_raw.json` persists `offset_ms`, `trim_start_ms`, and `video_duration_s`, enabling glossary-only updates via `normalize` without re-running ASR.
