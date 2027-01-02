---
name: video-animation-broll
description: Validate, safe-zone check, Gate-1 lock, and frame-accurately composite HyperFrames/ProRes 4444 alpha MOV and MP4 B-roll animations, with guarded gflow CLI and ego-browser HITL generative routing.
---

# Video Animation & B-Roll

Standalone portable Skill for Stage `06` (`animation-broll`). Supports `overlay_alpha` (ProRes 4444 transparent MOV), `overlay_composite` (opaque inset MP4), and `fullframe` (intro/outro MP4), plus credit-capped `gflow` / HITL `ego-browser` routing.

## CLI

```bash
python3 scripts/broll.py validate --manifest broll_manifest.json [--timeline timeline.json]
python3 scripts/broll.py safezone --manifest broll_manifest.json --geometry obs-scene-geometry.json [--samples 16]
python3 scripts/broll.py lock --manifest broll_manifest.json --storyboard storyboard.json [--unlock --reason TEXT]
python3 scripts/broll.py composite --base graded.mp4 --manifest broll_manifest.json --out composited.mp4 --timeline-out master_timeline.json
python3 scripts/broll.py gflow-plan --prompt-file prompt.txt --kind video --max-credits 20 --out gflow_request.json [--execute --approve-credit-cap 20]
```

## Core Invariants

1. **Seek-Safe Deterministic Rendering**: Read [references/hyperframes-playbook.md](references/hyperframes-playbook.md). Frame counts use `ffprobe -count_frames`; overlay enable expressions use exact half-open frame ranges `[start_frame, start_frame + frames - 1]`.
2. **Alpha & Safe-Zone Verification**: Read [references/safe-zone-rules.md](references/safe-zone-rules.md). `overlay_alpha` slices must carry real transparent pixels (`alphaextract` check) and stay clear of portrait/PiP `avoid` regions and caption bands.
3. **Gate 1 30s Lock**: Once locked, `validate` refuses to silently refresh `sha256` on modified locked slices unless explicitly unlocked (`--unlock --reason`).
4. **Generative Spend Guardrail**: Read [references/generative-routing.md](references/generative-routing.md). `gflow-plan` never spends credits without matching `--max-credits` and `--approve-credit-cap`; interactive Google verification stops cleanly (`exit 4`) for `ego-browser` HITL handling. Flow image/video defaults to the `gflow` CLI (`0.126.0+`), falling back to `ego-browser` on failure; Flow Music BGM defaults to `ego-browser`, falling back to `gflow audio generate` on failure.
