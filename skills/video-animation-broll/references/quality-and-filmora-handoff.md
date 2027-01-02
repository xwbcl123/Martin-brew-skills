# Quality checks and Filmora hand-off

## What `export_for_filmora.sh` does

1. `lint_scene.mjs` on the scene folder and `shot.json`: clock, timers, unseeded random, CSS animation, network, forbidden colours.
2. `render.mjs`: overlay → ProRes 4444; `FULL` → H.264. Records end hold, smallest font, determinism (sampled frames re-rendered in a second page), page errors.
3. Overlay → WebM VP9 with alpha (`yuva420p`, `alpha_mode=1`). `ffprobe` reports `yuv420p` for it; that is normal. Decode with `-c:v libvpx-vp9` before `-i`, or the alpha is silently dropped.
4. `synth_sfx.py` if `shot.sfx` is set: 48 kHz mono WAV, peak about −12 dBFS.
5. `qa.py`: failures below; five keyframes (first, 25%, 50%, 75%, last) over a checkerboard in `keyframes.png`; `broll.py validate` and `safezone`.
6. `<clip>.json`: recipe and results.

| `qa.json` failure | Meaning |
|---|---|
| `end_hold` | something still moves in the last 0.5 s |
| `font:` | text under 32 px (card text should be 44 px or more; that is not machine-checked) |
| `determinism` | a frame differs when rendered again |
| `safe_zone` | more than 16 visible pixels outside the scene's content area on some frame |
| `broll validate` / `safezone` | the pipeline contract fails |

Not machine-checked: clipping, collisions, legibility, brand fit, truth of figures. Look at `keyframes.png` and the stills.

## Import into Filmora V15

Put the `.webm` on a track above the camera, the `.wav` on an audio track at the same start. **Alpha import in Filmora V15 has not been verified on a real install yet**: after the first import check that the background is transparent, not black. If it is black or the file will not import, export with `--prores` and use the `.mov`.
