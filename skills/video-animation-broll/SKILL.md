---
name: video-animation-broll
description: Design, code, render, check and composite B-roll animations and OBS overlays for the Cyber-Tintin channel (赛博丁丁的漫游指南, @Martin-Lanse) - narration-first deterministic vector scenes driven by window.seek(t), Hero Still gate, WebM VP9 Alpha / ProRes 4444 export for Filmora, optional SFX and recipe sidecar. Also validates, safe-zone checks, Gate-1 locks and composites existing alpha MOV / MP4 B-roll, with guarded gflow CLI and ego-browser HITL generative routing. Use for 动效, B-roll, 叠层, 知识卡片, 数据动画, 片头片尾, or when a pipeline calls broll.py.
---

# Video Animation & B-Roll

Stage `06` (`animation-broll`). Two jobs: **make** a clip (sections 1–6) and **verify or composite** clips (section 7). For a pipeline call to `broll.py`, go straight to section 7.

For an ordinary full-screen or overlay shot, this file, [tokens](tokens/cyber-tintin-brand-tokens-v2.1.json) and [asset pipeline](references/asset-pipeline.md) are enough. Open another reference only when its row in section 8 applies.

## 1. Narration first

You are the designer. Composition, drawing and choreography are yours; where this skill is silent, do what makes the better film.

- Start from the sentence. Each beat shows its **verb** as a physical event: one thing acts, another gives way, the result stays visible. With sound off and text covered, cause and effect still read.
- In a multi-beat film each beat is a new picture; scale and viewpoint follow the idea. A single overlay card (one `shot.json`, a few seconds) is **one** picture whose state changes visibly on every beat: do not cut inside the card.
- The subject is seen first: large, simple shapes that survive on a phone. The key figure is large, sits with the thing it measures, arrives on its spoken word, and stays readable for about 2 s.
- Spread cause, contact and consequence across the sentence. Text being read stays still; the picture carries on around it.
- The end answers the beginning. Words on screen are the claim, not a copy of the narration.
- If a picture does not help the viewer understand, leave the host or the screen recording alone and say so.

## 2. Pick the route

| Route | When | Where |
|---|---|---|
| 1. Coded scene over real assets (**default**) | concepts, data, flows, cards, overlays | this file |
| 2. Layered 2.5D | a still picture needs depth: parallax of a few cut layers | [route-2.5d](references/route-2.5d-layered-reference.md) |
| 3. 3D or video model | only what 1 and 2 cannot draw; keep it under about 10% of an episode | [generative-routing](references/generative-routing.md) |
| 4. Screen recording or stills | real UI, real documents, real footage | cut it in Filmora; do not redraw a UI that can be recorded |

## 3. Assets and accents

**Real artwork, not paper cut-outs.** For every object the viewer looks at: first the brand library (`assets/icons-44/`, search `manifest.json`), then a generated HD asset with transparency in the same style ([asset pipeline](references/asset-pipeline.md)), and only then code-drawn shapes. Code draws text, cards, data, lines and trails, plus the shadows and glows that seat the art. One shot keeps one treatment: the supporting shapes follow the artwork (soft shadow, shading), not the other way round.

**Library icons need size.** They carry fine glows and sparkles that turn to mud when small. Show one at **128 px or more** (96 px only for a plain silhouette such as the compass or bulb). Below that, use a version without glow or sparkles (generate it, or draw the simple shape). The installed files are 512 px; for larger use, take the 1024 px original named in `manifest.json` from the brand kit's `cyber-tintin_native-transparent-icons` zip.

Accents, used where they help the beat:

- **Cyan cube** (小方块): the channel's AI companion (`25_ai_companion_cube.png`). Acts by moving, tilting and squashing; does not speak.
- **Orange trail:** a line with an ink edge that leads the eye and becomes a route, thread or edge.
- **Slipped-colour misprint:** flat fill a few pixels off its ink outline, one direction, never on text.

The icon library and fonts are binary files. An install without an `assets/` folder is text-only: set `VIDEO_BROLL_ASSETS` to a folder holding `icons-44/` and `fonts/`; without it the scripts still run, with system fonts.

## 4. Hard rules

1. **The frame is a pure function of time.** `window.seek(t)` draws the complete frame. No clock, timer, `requestAnimationFrame`, CSS transition or animation, unseeded random, or network.
2. **Safe zones** (1920×1080, origin top left). The caption band y ≥ 910 stays free on every frame, motion included.

   | `obs_scene` | Host | Content area | Captions per line |
   |---|---|---|---|
   | `FULL` | none | opaque, whole frame above 910; background runs to the bottom edge | 18 |
   | `A-full` | centre, full body | x 60–474, y 740–890: one small card | 18 |
   | `B-half` | large circle, right | x 76–960, **y 260–890** | 16 |
   | `C-pip` | small circle, bottom right | x 96–1824, y 120–890, minus x ≥ 1430 with y ≥ 640 | 16 |

   B-half starts at **260, not 220**: Cyber-Tintin guide v1.1 reserves the channel name on the backdrop. This corrects the 2027-01-01 Brief v2.1. The tokens file wins over any number written elsewhere, except A-full: its box reaches x 520, but the guide keeps content at x ≤ 474 until a real recording confirms the host's outline. A C-pip backdrop that carries the channel name also starts at 260.
3. **On transparency, text stands on a card** (`pure` or `deepTeal`).
4. **Never embed a forbidden colour** (`colors.forbidden`), not even as unused data or in a comment. Copy only the colours you use; never paste the token block into a scene.
5. **Never draw reference ids** (`[n]`, `来源[n]`). Name a source only when the script does and the viewer needs it.
6. **No text covered or clipped**, by an object, text, container, transition edge or frame edge, while it is meant to be read.
7. **Motion:** 0.28 / 0.55 / 1.40 s, stagger 0.08 s, token bezier. The token spring is for icons and stickers only. Entrances combine movement, scale and opacity. At most 3 flashes per second. These durations are for entrances, exits and transitions; a physical process (a fall, a leak, a fill) takes the time its physics and the narration need.
8. **Time:** keyword times come from `captions.json` (`startMs`, see below). The first frame is a complete picture (an overlay may enter from empty); the last 0.5 s is still.
9. **Truth:** only figures, names and quotations from the script, with their qualifiers. If a beat needs a number the script does not give, ask.

**Type and colour.** NotoSC for Chinese, Jakarta for Latin and digits, JBMono for code; headline 700, body 500. Minimums: headline 64 px, card text 44 px, labels 32 px, measured **as drawn**: text that scales in from 0.9 must be set large enough at 0.9, or faded instead of scaled. Keep about 24 px inside the safe zone for overshoot, shadows and glows, which count as pixels.

| Text on | Use | Accent word |
|---|---|---|
| `sunlit`, `pure` | `midnightTeal`, `slateBlue`, `oceanTeal`, `denimCobalt` | `orangeInk` |
| `deepTeal` | `onDarkPrimary`, `onDarkSecondary` | `sunshineGold`, `electricCyan` |
| `sunburstOrange`, `sunshineGold`, `coralPop`, `electricCyan` | `midnightTeal`, never white | |
| `orangeInk`, `oceanTeal`, `denimCobalt` | `pure` | |

Never: parchment beige, brown ink, black with pink or purple neon, fake dashboards, glowing locks, stock team photos, other organisations' marks.

## 5. Workflow

A project with its own preview command and engine contract keeps them; use those instead of the scripts here.

First use of the authoring scripts (an optional layer; `broll.py` needs none of it): `npm i --prefix ~/.cache/video-animation-broll puppeteer-core@^26.3.0` (keeps `node_modules` out of the skill folder), a headless Chrome (`npx @puppeteer/browsers install chrome-headless-shell --path ~/.cache/puppeteer`, or `CHROME_BIN`), `ffmpeg`, and Python with `numpy` and `Pillow`.

1. **Plan** one line per beat: start, metaphor, cause and effect, what leads into the next beat, and which assets it needs (library file or to be generated).
2. **Collect assets** into `scene/assets/` and check them, then **write** `shot.json` and `scene/index.html` (contract below).
3. **Hero Still gate.** `node scripts/render_hero_still.mjs --shot shot.json --out preview_still.png` draws the shot's most complete frame with dashed OBS guides over `preview_backdrop` (below). Check hierarchy, safe zone, channel name and host circle before animating further. With the user present, show it and wait; unattended, judge it yourself, note the result and go on.
4. **Loop on real frames** until a full pass after the last edit finds nothing.
   - `node scripts/render.mjs --shot shot.json --stills 0,1.2,2.4 --out stills/`
   - For each transition taking over at `T`: `T−0.15`, `T`, `T+0.15`, `T+0.4`. For each beat: middle and late. Plus first, last and each impact (list impacts in `shot.impacts` so the export captures them).
   - Overlay stills are drawn over `preview_backdrop` when set.
   - **Open the images.** Full size first, then in order at about 480 px wide, which is a phone.
5. **Export**: `bash scripts/export_for_filmora.sh --shot shot.json --outdir out/`. Read `qa.json`, **open** `keyframes.png` (entrance, impacts, quarters, end, each labelled with its time) and, for an overlay, play `<id>_preview.mp4`.

The scripts reject options they do not know (exit 2); they never ignore one.

| You see | Usual fix |
|---|---|
| Blank or near-blank frame | overlap the beats; bring the next subject in earlier; fill a container as it arrives |
| Collision, often only in motion | change path, order or scale; give the newcomer space before it lands |
| Clipped at an edge or by a wipe | let it leave completely, or keep it inside; a wipe must not cut through a title or number still being read |
| Tiny marks, dot grids, tile matrices | replace many small units with a few large ones; count them at 480 px |
| Middle and late stills identical | let the consequence continue: bend, fill, spread, tip |
| Object jumps or resizes at a cut | one continuous path through the cut |
| Needs its label to make sense | change the metaphor, not the label |

Passing scripts do not replace looking at the frames.

### preview_backdrop: what the overlay will sit on

Used by the Hero Still, overlay stills and the preview MP4; never exported into the clip. Best is a frame of the real recording: `ffmpeg -ss 5 -i recording.mp4 -frames:v 1 backdrop.png`. Without one, copy the OBS scene background from the brand assets (`channel-assets/`, mapping in the `cyber-tintin-obs-three-scenes-guide`):

| `obs_scene` | Background file (`cyber-tintin_talking-head-…`) |
|---|---|
| `A-full` | `background_intro_v4.png` |
| `B-half` | `background_content_v3.png` |
| `C-pip` | `background_v1.png` |

These carry no host, so check the host's circle or body against a real frame before delivery.

### captions.json

`[{"startMs": 0, "endMs": 2070, "text": "…"}]`, or the same list under `"captions"`. Take the times from the transcript of the recorded narration (SRT converted as is). With no audio yet, estimate at about **4 Chinese characters or English words per second** (measured on Ep0), add the pauses, say in the hand-over that the times are estimates, and retime once the recording exists.

### shot.json and the page contract

```json
{"id": "shot_04", "duration": 5.0, "fps": 30, "obs_scene": "B-half",
 "scene_file": "scene/index.html", "hero_t": 3.6, "preview_backdrop": "backdrop.png",
 "captions": "captions.json", "impacts": [1.4],
 "params": {"title": "…"}, "sfx": [{"t": 0.3, "type": "pop"}, {"caption": 1, "type": "swipe"}], "seed": 53}
```

- The renderer sets `window.SHOT` to this object before the page loads. Keep wording, values and timing in `params`, so a retake edits JSON and not code.
- `captions` (path relative to `shot.json`) is handed to the page as `window.CAPTIONS`, so keyword times are read, not retyped. SFX cues with `caption: N` use the same file; `--captions other.json` on export overrides it for both. `impacts` (seconds of each contact) is optional and drives `keyframes.png`.
- The page defines `window.seek(t)`; an optional `window.ready` promise is awaited. Draw with canvas, SVG or DOM.
- Fonts `NotoSC`, `Jakarta`, `JBMono` are injected. Reference other files by relative path; copy the assets you use into `scene/assets/` and decode images inside `window.ready`.
- Overlay scenes keep `html`, `body` and the canvas transparent.
- `sfx` is optional: types `pop`, `paper`, `swipe`, `spark`. The clip itself stays silent; the WAV goes on its own track.

## 6. Hand-over

`export` leaves the clip (`.webm` with alpha for overlays, `.mp4` for `FULL`), the optional `.wav`, for an overlay with a backdrop `<id>_preview.mp4` (review only, never put it in Filmora), and `<clip>.json` (recipe: shot, hashes, probe, QA) in the output folder; `--prores` also keeps the 4444 master. Add a short note: scene type, source per figure, estimated times, and what you did not check. See [quality and Filmora](references/quality-and-filmora-handoff.md).

## 7. Verify and composite (pipeline CLI)

```bash
python3 scripts/broll.py validate --manifest broll_manifest.json [--timeline timeline.json]
python3 scripts/broll.py safezone --manifest broll_manifest.json --geometry obs-scene-geometry.json [--samples 16]
python3 scripts/broll.py lock --manifest broll_manifest.json --storyboard storyboard.json [--unlock --reason TEXT]
python3 scripts/broll.py composite --base graded.mp4 --manifest broll_manifest.json --out composited.mp4 --timeline-out master_timeline.json
python3 scripts/broll.py gflow-plan --prompt-file prompt.txt --kind video --max-credits 20 --out gflow_request.json [--execute --approve-credit-cap 20]
```

Kinds: `overlay_alpha` (ProRes 4444 MOV or WebM VP9 Alpha), `overlay_composite` (opaque inset MP4), `fullframe` (intro/outro MP4).

1. **Seek-safe deterministic rendering** ([playbook](references/hyperframes-playbook.md)). Frame counts use `ffprobe -count_frames`; overlay enable ranges are exact and half-open.
2. **Alpha and safe zones** ([rules](references/safe-zone-rules.md)). `overlay_alpha` slices carry real transparent pixels and stay clear of `avoid` regions and caption bands.
3. **Gate 1 30s lock.** Once locked, `validate` will not refresh `sha256` on a changed slice without `--unlock --reason`.
4. **Generative spend guardrail.** `gflow-plan` never spends credits without matching `--max-credits` and `--approve-credit-cap`; interactive verification stops cleanly (`exit 4`) for `ego-browser`. Flow image/video defaults to the `gflow` CLI (`0.126.0+`), falling back to `ego-browser` on failure; Flow Music BGM defaults to `ego-browser`, falling back to `gflow audio generate` on failure.

## 8. References

| Open when | File |
|---|---|
| any object, character or scenery in the shot | [asset-pipeline](references/asset-pipeline.md) |
| brand detail: character, motifs, voice | [brand-visual-rules](references/brand-visual-rules-v2.1.md) |
| you want a starting pattern for a card, chart or flow | [motion-grammar](references/motion-grammar-and-templates.md) |
| route 2 | [route-2.5d](references/route-2.5d-layered-reference.md) |
| export, QA codes, importing into Filmora | [quality-and-filmora](references/quality-and-filmora-handoff.md) |
| HyperFrames compositions | [hyperframes-playbook](references/hyperframes-playbook.md) |
