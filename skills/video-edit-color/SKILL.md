---
name: video-edit-color
description: Perform frame-quantized acoustic rough cuts (Pass 1 + NG pruning + 0.15s/0.20s/0.35s/0.04s breath rules) and radial soft-mask localized face-brightening color grading with Y-plane luma and background drift QC.
---

# Video Edit & Color

Standalone portable Skill for Stages `04-05` (`rough-cut` + `color-grade`). Uses Python stdlib + `ffmpeg`/`ffprobe` only.

## CLI

```bash
# Stage 04: Rough Cut
python3 scripts/roughcut.py plan --takes takes.json [--pass1-dir DIR] [--ng ng.json] [--policy P] [--fps 30] --out timeline.json
python3 scripts/roughcut.py render --timeline timeline.json --out-dir DIR [--per-take] [--crf 16]
python3 scripts/roughcut.py measure --video rough_cut.mp4 --timeline timeline.json --out timeline_report.json

# Stage 05: Localized Radial Soft-Mask Face Brightening
python3 scripts/grade.py analyze --video rough_cut.mp4 (--roi circle:CX,CY,R | --scene B-half --geometry G) [--samples 12] --out grade_plan.json
python3 scripts/grade.py apply --video rough_cut.mp4 --plan grade_plan.json --out graded.mp4
python3 scripts/grade.py qc --before rough_cut.mp4 --after graded.mp4 --plan grade_plan.json --out grade_report.json
```

## Core Invariants

1. **Frame-Quantized Timeline**: Read [references/acoustic-cut-rules.md](references/acoustic-cut-rules.md). Record `src_in_frame`, `src_out_frame`, `rc_start_frame`, and `picture_frames` in integer frames; enforce progressive H.264 CFR output (`-r 30 -fps_mode cfr -pix_fmt yuv420p`).
2. **Y-Plane Localized Brightening**: `grade.py` binary-searches FFmpeg `eq` `gamma >= 1.0` (`gamma > 1.0` lifts midtone Y in FFmpeg `eq`) + optional brightness over a feathered circular `geq` alpha mask blended strictly on the luma plane (`maskedmerge=planes=1`), leaving U/V chroma and bright background regions untouched (`|bg_mean_drift| <= 2.0`, `|bg_p90_drift| <= 2.0`).
3. **Standalone Portability**: Relative paths in `takes.json` resolve relative to `takes.json` parent directory, allowing execution from any CWD.
4. **`/learn` Flywheel**: Emits structured `grade_report.json` and `timeline_report.json` (`picture_cut_drift`, `grade_bg_drift`, `grade_face_under_target`).
