# Acoustic Breath & Frame-Quantized Rough Cut Rules

1. **Boundaries**:
   - Pre-speech lead: `0.15s`
   - Post-speech tail: `0.20s`
   - Internal pauses `<= 0.35s`: keep intact (natural cadence)
   - Internal pauses `> 0.35s`: compress to `0.35s` around centered pause window
   - Splice crossfade: `0.04s` (`afade` at segment edges)
2. **NG Take Pruning**:
   - Whole aborted takes and flawed internal `[start_s, end_s]` windows listed in `ng.json` with `reason` are excluded deterministically and logged in `timeline.json.excluded`.
3. **Picture Frame Truth**:
   - Video and audio container durations can drift by 1+ frame at take boundaries. Quantize every edit segment to exact integer video frames (`picture_frames`), render with CFR progressive H.264, and verify decoded `nb_read_frames` via `roughcut.py measure` before scheduling downstream B-roll overlays.
