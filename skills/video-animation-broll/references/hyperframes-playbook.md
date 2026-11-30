# HyperFrames & Coded Motion Playbook

1. **Seek-Safe Single Timeline**: Register one paused deterministic timeline per sub-composition; forbid `Math.random()`, `Date.now()`, `requestAnimationFrame`, and unbounded loops (`repeat: -1`).
2. **Dual Artifact Contract**: Render both preview composited MP4 (`ref=true`) and production transparent ProRes 4444 (`yuva444p10le` / `yuva444p12le`, `ref=false`) MOV slices with exact integer frame lengths (`expected_frames`).
3. **Host Alignment**: Truncate frame start/duration seconds downward to 6 decimal places (`vskit.exact_time`) so floating-point rounding never shifts slice `frame 0` past an edit cut.
4. **Fonts & Self-Containment**: Subset OFL-licensed fonts locally inside the composition directory; forbid remote font/CDN fetches during headless rendering.
