---
name: video-script-storyboard
description: Plan AI-era video scripts and motion storyboards using fact/experience/opinion separation, 3-column director scripts, OBS multi-scene layout, P0/P1/P2 B-roll specs, and Gate 1 first-30s visual transition checks.
---

# Video Script & Storyboard

Standalone portable Skill for Stages `01-02` (`topic-planning` + `script-director`). Produces deterministic JSON contracts (`storyboard.json`, `broll_plan.json`) and 3-column director scripts (`script_three_column.md`) with zero external media dependencies.

## CLI

```bash
python3 scripts/storyboard.py init --episode-key ep00-example --title "Episode Title" --out DIR
python3 scripts/storyboard.py lint --storyboard storyboard.json [--geometry PATH] [--report R]
python3 scripts/storyboard.py gate1 --storyboard storyboard.json [--hook-window-s 30] [--min-transitions 2]
python3 scripts/storyboard.py render-md --storyboard storyboard.json --out script_three_column.md
python3 scripts/storyboard.py export-broll --storyboard storyboard.json --out broll_plan.json
```

All subcommands emit one single-line `video-skills.report/1` JSON envelope to stdout (`0` pass, `1` gate/lint fail, `2` invalid input).

## Core Invariants

1. **Three-Separation Claims**: Read [references/method-three-separation.md](references/method-three-separation.md). Every `fact` claim requires a non-empty `source` (`https://...` or `ref:...`); `opinion` beats may not masquerade as unsourced facts.
2. **Three-Column Director Format + OBS Scenes**: Read [references/three-column-script.md](references/three-column-script.md). Every beat binds spoken lines (`col_a`), shot/OBS scene/B-roll motion (`col_b`), and preparation checklist (`col_c`).
3. **Motion B-Roll Methodology & Gate 1**: Read [references/motion-broll-methodology.md](references/motion-broll-methodology.md). Every motion slice specifies `priority` (`P0`/`P1`/`P2`), `canvas`, `method`, and `safe_zone` derived from scene geometry. Within `[0, 30s)`, visual state `(obs_scene, shot_tag, broll_id)` must change `>= 2` times with a hook beat starting `< 30s`.
4. **`/learn` Flywheel**: Post-run friction (`gate1_insufficient_transitions`, `fact_without_source`) feeds `video-production-workflow/scripts/learn_flywheel.py` as proposals only.
