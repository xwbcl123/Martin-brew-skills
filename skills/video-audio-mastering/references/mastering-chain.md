# Mastering Chain & Clean Vocal Rationale

1. **Per-Segment Speech Normalization**: Extract 48 kHz stereo PCM audio from the rough-cut voice source; if `timeline.json` is supplied, measure and linear-loudnorm each take window independently to `-16.0 LUFS` with `0.04s` crossfades so retakes have even loudness.
2. **BGM Bed & Sidechain Ducking**: Place `bgm_plan` tracks along the full program timeline (starting at `frame 0`, covering prepended intro and appended outro), then duck music beds under normalized speech via `sidechaincompress=threshold=0.03:ratio=8:attack=20:release=400`.
3. **Two-Pass Final Loudnorm & AAC Verification**: Mix speech (shifted by `program_offset_frames / fps` seconds) + ducked BGM -> two-pass linear `loudnorm` targeting `-14.0 LUFS` (`-16.0 LUFS` for `asf-channel`) and `-1.5 dBFS` true peak -> mux AAC 320 kbps -> run fresh `ffmpeg -af ebur128=peak=true` on the final `.mp4`.
4. **Dry Clean Vocal Stem (`voice_clean.wav`)**: Trim `voice_norm.wav` to the active speech span `[voice_start_s, voice_end_s]` without any BGM, and record `vocal_offset_ms = round((program_offset_frames / fps + voice_start_s) * 1000)` for `video-transcription pass2`.
