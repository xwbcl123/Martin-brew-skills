# Safe-Zone Compositing Rules

1. **`contain` Mode** (e.g. `B-half` left column): Extract sampled alpha channel (`alpha > 8`), compute bounding box across sampled frames, and assert containment inside declared `rects` and zero overlap with `avoid` or `caption_band`.
2. **`full_bleed_with_hole` Mode** (e.g. `C-pip` background with bottom-right PiP cutout): Assert pixels inside `hole.circle` stay near-zero alpha (`mean < 2/255`) so the talker PiP remains completely unobstructed.
3. **Audio Isolation**: B-roll animation slices carry no audio track by default (`unexpected_audio` if found) unless explicitly marked otherwise; audio belongs to Stage `07`.
