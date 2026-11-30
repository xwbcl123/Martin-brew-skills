# Three-Column Director Script & OBS Layout

Compile each episode into contiguous timed beats across three columns:

- **Col A (Spoken & Hook)**: Spoken script lines, explicit `claim_ids`, and `hook: true` on the opening hook beat (`t_start_s < 30`).
- **Col B (Visuals & Bold Motion B-Roll)**:
  - `obs_scene`: `A-full` (talking head full frame), `B-half` (right circular portrait + left motion canvas), `C-pip` (full canvas motion + bottom-right circular PiP).
  - `shot_tag`: `A` (camera A-roll), `S` (screen capture), `P` (static visual card/diagram), `O` (voiceover), `M` (coded motion / HyperFrames / generative B-roll).
  - `motion` (optional): `{priority: P0|P1|P2, canvas, method, description, anchor_phrases}`.
- **Col C (Preparation & Checklist)**: Concrete raw assets, privacy/redaction checklist (strip secrets, tokens, personal paths before screen capture), and OBS transition rhythm (e.g., `1 -> 2 -> 3 -> 2 -> 1`).
