# Motion B-Roll & Bold Storyboard Methodology

Synthesized from multi-scene OBS filming + coded animation production:

1. **Priority Tiering (`P0` / `P1` / `P2`)**:
   - `P0` (Must-render hero sequences): Climax conceptual metaphors, high-contrast narrative reversals (e.g., parallax landscapes, particle transformations). Render standalone alpha MOV + composite test early.
   - `P1` (High-value structural B-roll): Pillar reveals, schematic unfolds, step-by-step map/diagram highlights.
   - `P2` (Restrained polish): Opening brass/title stings, minimal lower-thirds, closing callout notes. Never clutter face close-ups.
2. **Safe-Zone Geometry Coupling**:
   - In `B-half`, keep coded motion inside the left canvas rectangle and strictly outside the speaker circle/avoid box.
   - In `C-pip`, design full-frame compositions with an explicit transparent/clear cutout over the bottom-right PiP inset and subtitle safe band (`y >= 950` on 1080p).
3. **Method Routing**:
   - `hyperframes` / `canvas`: Deterministic seek-safe data/narrative/typography motion requiring frame accuracy and alpha compositing.
   - `filmora`: Simple transitions, lower-third callouts, light zoom keyframes.
   - `gflow`: Photorealistic/cinematic ambient inserts when explicit human credit cap (`--max-credits`) is authorized.
4. **Gate 1 (First 30s Lock)**:
   - Require at least `2` visual state changes `(obs_scene, shot_tag, broll_id)` inside `[0, 30s)`.
   - All slices intersecting `[0, 30s)` are flagged `first_30s: true` for pre-lock validation before full-episode rendering.
