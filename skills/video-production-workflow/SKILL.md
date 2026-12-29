---
name: video-production-workflow
description: Thin orchestrator for the 9-skill video production workflow: preflight setup/check, artifact dependency DAG invalidation, capability-based fleet routing, offline E2E smoke test, privacy scan, and post-run /learn iterative improvement flywheel.
---

# Video Production Workflow

Single entry orchestrator pairing Stages `00` (Preflight) and `11` (DAG & `/learn` Flywheel) with standalone portable child Skills:
`video-script-storyboard`, `video-edit-color`, `video-animation-broll`, `video-audio-mastering`, `video-transcription`, `video-enrichment`, plus Referee `video-release-contract` and Publisher `video-youtube-publish`.

## CLI

```bash
python3 scripts/startup.py setup --non-interactive --out ~/.config/video-skills/config.json
python3 scripts/startup.py check --offline [--profile smoke-test]
python3 scripts/run.py status --run-dir RUN_DIR
python3 scripts/run.py stage <stage> --run-dir RUN_DIR [--profile smoke-test]
python3 scripts/run.py resume --run-dir RUN_DIR [--profile smoke-test]
python3 scripts/dag.py lock --run-dir RUN_DIR --out artifact-lock.json
python3 scripts/dag.py plan --previous lock_a.json --current lock_b.json --out invalidation.json
python3 scripts/learn_flywheel.py propose --run-dir RUN_DIR [--corrections c.jsonl] --out-dir RUN_DIR/learn
python3 scripts/privacy_scan.py --skill-dir PATH [--denylist FILE] --strict
python3 scripts/smoke_e2e.py [--keep] [--report smoke_report.json]
```

## Core Invariants

1. **Externalized Personal Configuration**: Keep real channel IDs, accounts, glossaries, and paths out of Git in `~/.config/video-skills/config.json` (`$VIDEO_SKILLS_CONFIG`). See [references/config.example.json](references/config.example.json). Config never authorizes publication or privacy escalation.
2. **Player vs. Referee Separation**: Downstream gates in `video-release-contract` (G01–G14) and `video-youtube-publish` (operator authorization, `private` defaults) are immutable by this workflow or `/learn`.
3. **Artifact-Level Incremental DAG**: See [references/artifact-dependency-dag.json](references/artifact-dependency-dag.json). Color-grading updates re-render video without invalidating `voice_clean` or Pass 2 ASR; enrichment changes rebuild only the release package and preview.
4. **Post-Run `/learn` Iterative Flywheel (Proposal-Only)**: Read [references/learn-flywheel.md](references/learn-flywheel.md). After every episode or smoke run, run `learn_flywheel.py propose` to emit `learning_proposal.md` and `flywheel_report.json`. Never auto-modify any Skill, Rule, or Config; require explicit human approval before editing target files and re-running tests + `smoke_e2e.py`.
5. **Multi-Agent Fleet Routing**: Read [references/fleet-routing.md](references/fleet-routing.md) when delegating planning, coded motion, review, and verification cleanly across agents.
6. **Workspace reuse**: For managed projects follow [workspace identity, reuse and retention](references/workspace.md). Existing explicit run paths remain valid. Never move files or remove caches on startup.
