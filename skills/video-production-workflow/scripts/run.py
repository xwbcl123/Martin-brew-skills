#!/usr/bin/env python3
"""Thin stage orchestrator and resume ledger manager."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from dag import compute_invalidation, lock_run_dir  # noqa: E402
from vskit import (  # noqa: E402
    VskitError,
    artifact_entry,
    atomic_write_text,
    emit_envelope,
    load_config,
    load_json,
    make_envelope,
    resolve_value,
    utc_now_iso,
)

SKILL_NAME = "video-production-workflow"
SKILL_VERSION = "1.0.0"

ORDERED_STAGES = (
    "01-storyboard",
    "03-pass1",
    "04-roughcut-plan",
    "04-roughcut-render",
    "05-grade-analyze",
    "05-grade-apply",
    "06-broll-validate",
    "06-broll-composite",
    "07-credits",
    "07-master",
    "07-mux",
    "07-verify",
    "03b-pass2",
    "03b-normalize",
    "08-enrich",
)


def _skills_root(cli_root: Path | None, cfg: dict[str, Any]) -> Path:
    v = resolve_value(str(cli_root) if cli_root else None, "VIDEO_SKILLS_ROOT", cfg, ("skills_root",))
    return Path(v).expanduser().resolve() if v else SKILL_ROOT.parent.resolve()


def _stage_cmd(stage: str, sr: Path, rd: Path, profile: str, extra: list[str]) -> tuple[str, list[str]]:
    py = [sys.executable, "-B"]
    if stage == "01-storyboard":
        return "video-script-storyboard", [*py, str(sr / "video-script-storyboard/scripts/storyboard.py"), "lint", "--storyboard", str(rd / "02_script/storyboard.json"), *extra]
    if stage == "03-pass1":
        takes_p = rd / "01_raw/takes.json"
        take_files = [str((takes_p.parent / t["file"]).resolve()) for t in load_json(takes_p).get("takes", [])] if takes_p.is_file() else []
        if not take_files:
            raise VskitError("takes_missing", f"No take files resolved from {takes_p}", exit_code=2)
        return "video-transcription", [*py, str(sr / "video-transcription/scripts/transcribe.py"), "pass1", "--input", *take_files, "--out-dir", str(rd / "03_pass1"), *extra]
    if stage == "04-roughcut-plan":
        cmd = [*py, str(sr / "video-edit-color/scripts/roughcut.py"), "plan", "--takes", str(rd / "01_raw/takes.json"), "--out", str(rd / "04_rough_cut/timeline.json")]
        if (rd / "01_raw/ng.json").is_file():
            cmd.extend(["--ng", str(rd / "01_raw/ng.json")])
        if (rd / "03_pass1").is_dir():
            cmd.extend(["--pass1-dir", str(rd / "03_pass1")])
        if (rd / "04_rough_cut/cut_policy.json").is_file():
            cmd.extend(["--policy", str(rd / "04_rough_cut/cut_policy.json")])
        return "video-edit-color", [*cmd, *extra]
    if stage == "04-roughcut-render":
        return "video-edit-color", [*py, str(sr / "video-edit-color/scripts/roughcut.py"), "render", "--timeline", str(rd / "04_rough_cut/timeline.json"), "--out-dir", str(rd / "04_rough_cut"), *extra]
    if stage == "05-grade-analyze":
        cmd = [*py, str(sr / "video-edit-color/scripts/grade.py"), "analyze", "--video", str(rd / "04_rough_cut/rough_cut.mp4"), "--scene", "B-half", "--geometry", str(rd / "02_script/geometry.json"), "--out", str(rd / "05_color_grade/grade_plan.json")]
        if (rd / "05_color_grade/grade_policy.json").is_file():
            cmd.extend(["--policy", str(rd / "05_color_grade/grade_policy.json")])
        return "video-edit-color", [*cmd, *extra]
    if stage in ("05-grade", "05-grade-apply"):
        return "video-edit-color", [*py, str(sr / "video-edit-color/scripts/grade.py"), "apply", "--video", str(rd / "04_rough_cut/rough_cut.mp4"), "--plan", str(rd / "05_color_grade/grade_plan.json"), "--out", str(rd / "05_color_grade/graded.mp4"), *extra]
    if stage == "06-broll-validate":
        return "video-animation-broll", [*py, str(sr / "video-animation-broll/scripts/broll.py"), "validate", "--manifest", str(rd / "06_broll/broll_manifest.json"), *extra]
    if stage == "06-broll-composite":
        return "video-animation-broll", [*py, str(sr / "video-animation-broll/scripts/broll.py"), "composite", "--base", str(rd / "05_color_grade/graded.mp4"), "--manifest", str(rd / "06_broll/broll_manifest.json"), "--out", str(rd / "06_composited/composited.mp4"), "--timeline-out", str(rd / "06_composited/master_timeline.json"), *extra]
    if stage == "07-credits":
        return "video-audio-mastering", [*py, str(sr / "video-audio-mastering/scripts/bgm.py"), "credits", "--pool", str(rd / "07_audio/bgm_pool.json"), "--used", "bgm_01", "--out", str(rd / "07_audio/credits.txt"), *extra]
    if stage == "07-master":
        cmd = [*py, str(sr / "video-audio-mastering/scripts/master.py"), "run", "--voice-audio", str(rd / "04_rough_cut/rough_cut.mp4"), "--master-timeline", str(rd / "06_composited/master_timeline.json"), "--profile", profile, "--out-dir", str(rd / "07_audio")]
        if (rd / "07_audio/bgm_plan.json").is_file():
            cmd.extend(["--bgm-plan", str(rd / "07_audio/bgm_plan.json")])
        if (rd / "07_audio/bgm_pool.json").is_file():
            cmd.extend(["--bgm-pool", str(rd / "07_audio/bgm_pool.json")])
        if (rd / "07_audio/mastering_policy.json").is_file():
            cmd.extend(["--policy", str(rd / "07_audio/mastering_policy.json")])
        return "video-audio-mastering", [*cmd, *extra]
    if stage == "07-mux":
        return "video-audio-mastering", [*py, str(sr / "video-audio-mastering/scripts/master.py"), "mux", "--video", str(rd / "06_composited/composited.mp4"), "--audio", str(rd / "07_audio/master_audio.wav"), "--out", str(rd / "07_audio/delivery.mp4"), *extra]
    if stage == "07-verify":
        return "video-audio-mastering", [*py, str(sr / "video-audio-mastering/scripts/master.py"), "verify", "--media", str(rd / "07_audio/delivery.mp4"), "--profile", profile, "--meta", str(rd / "07_audio/master_meta.json"), "--credits", str(rd / "07_audio/credits.txt"), "--out", str(rd / "07_audio/mastering_report.json"), *extra]
    if stage == "03b-pass2":
        meta_p = rd / "07_audio/master_meta.json"
        off_ms = str(load_json(meta_p)["voice_clean"]["vocal_offset_ms"]) if meta_p.is_file() else "0"
        return "video-transcription", [*py, str(sr / "video-transcription/scripts/transcribe.py"), "pass2", "--voice", str(rd / "07_audio/voice_clean.wav"), "--offset-ms", off_ms, "--out-dir", str(rd / "03_pass2"), *extra]
    if stage == "03b-normalize":
        return "video-transcription", [*py, str(sr / "video-transcription/scripts/transcribe.py"), "normalize", "--raw", str(rd / "03_pass2/asr_raw.json"), "--out-dir", str(rd / "03_pass2"), *extra]
    if stage == "08-enrich":
        return "video-enrichment", [*py, str(sr / "video-enrichment/scripts/enrich.py"), "build", "--input", str(rd / "08_enrichment/enrichment_input.json"), "--video", str(rd / "07_audio/delivery.mp4"), "--srt", str(rd / "03_pass2/subtitles_clean.srt"), "--reading", str(rd / "03_pass2/reading_transcript.md"), "--credits", str(rd / "07_audio/credits.txt"), "--thumbnail", str(rd / "08_enrichment/thumbnail.png"), "--profile", profile, "--package-dir", str(rd / "09_release/package"), "--assemble-input-out", str(rd / "08_enrichment/assemble_input.json"), *extra]
    raise VskitError("unsupported_stage", f"Unknown stage {stage!r}", exit_code=2)


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Thin stage runner and resume status tracker")
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd in ("stage", "status", "resume"):
        p = sub.add_parser(cmd)
        if cmd == "stage":
            p.add_argument("stage_name")
        p.add_argument("--run-dir", type=Path, required=True)
        p.add_argument("--profile", default="smoke-test")
        p.add_argument("--skills-root", type=Path)
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")

    args, passthrough = parser.parse_known_args(argv)
    if passthrough and passthrough[0] == "--":
        passthrough = passthrough[1:]

    try:
        cfg = load_config(args.config)
        sr = _skills_root(args.skills_root, cfg)
        rd = args.run_dir
        from workspace import managed_identity
        try:
            identity = managed_identity(rd)
        except (OSError, ValueError, RuntimeError) as exc:
            raise VskitError("workspace_identity", "Invalid managed workspace identity", exit_code=2) from exc
        run_file = rd / "workflow_run.json"
        run_doc = load_json(run_file) if run_file.is_file() else {
            "schema": "video-workflow-run/1",
            "episode_key": identity.get("episode_key", rd.name),
            "profile": args.profile,
            "run_kind": "smoke" if args.profile == "smoke-test" else "production",
            "stages": [],
            "human_corrections": [],
        }

        latest_by_stage: dict[str, dict[str, Any]] = {}
        for s in run_doc["stages"]:
            latest_by_stage[str(s.get("stage"))] = s
        stale_pending: set[str] = set(str(x) for x in run_doc.get("stale_stages", []))

        if args.command == "status":
            completed = {
                st for st, rec in latest_by_stage.items()
                if rec.get("exit_code") == 0 and st not in stale_pending
            }
            pending = [st for st in ORDERED_STAGES if st not in completed]
            env = make_envelope(
                SKILL_NAME, SKILL_VERSION, "run status",
                ok=True, exit_code=0,
                metrics={"completed": sorted(completed), "pending": pending, "next_stage": pending[0] if pending else None},
                started_at=started,
            )
            emit_envelope(env, args.report)
            return 0

        invalidated_stages: set[str] = set(stale_pending)
        if args.command == "resume" and (rd / "artifact-lock.json").is_file():
            prev_lock = load_json(rd / "artifact-lock.json")
            curr_lock = lock_run_dir(rd)
            dag_doc = load_json(SKILL_ROOT / "references/artifact-dependency-dag.json")
            inv_plan = compute_invalidation(dag_doc, prev_lock, curr_lock)
            for st in inv_plan.get("stages_to_rerun", []):
                if st == "05-grade":
                    invalidated_stages.update(("05-grade-analyze", "05-grade-apply"))
                else:
                    invalidated_stages.add(st)

        stale_pending = set(invalidated_stages)
        targets = [args.stage_name] if args.command == "stage" else [
            st for st in ORDERED_STAGES
            if st in stale_pending or latest_by_stage.get(st, {}).get("exit_code") != 0
        ]
        overall_ok = True
        overall_rc = 0
        for st in targets:
            skill, cmd_argv = _stage_cmd(st, sr, rd, args.profile, passthrough)
            rep_path = rd / "reports" / f"{st}.json"
            rep_path.parent.mkdir(parents=True, exist_ok=True)
            full_argv = [*cmd_argv, "--report", str(rep_path)]
            if args.config:
                full_argv.extend(["--config", str(args.config)])
            if args.dry_run:
                full_argv.append("--dry-run")
            proc = subprocess.run(full_argv, capture_output=True, text=True, check=False)
            rep_digest = None
            if rep_path.is_file():
                try:
                    rep_digest = json.loads(rep_path.read_text(encoding="utf-8")).get("digest")
                except json.JSONDecodeError:
                    pass
            attempt = sum(1 for x in run_doc["stages"] if x.get("stage") == st) + 1
            run_doc["stages"].append({
                "stage": st,
                "skill": skill,
                "exit_code": proc.returncode,
                "report": f"reports/{st}.json",
                "report_digest": rep_digest,
                "attempt": attempt,
                "ts": utc_now_iso(),
            })
            if proc.returncode == 0:
                stale_pending.discard(st)
            else:
                stale_pending.add(st)
            run_doc["stale_stages"] = sorted(stale_pending)
            if not args.dry_run:
                atomic_write_text(run_file, json.dumps(run_doc, ensure_ascii=False, indent=2) + "\n")
                if proc.returncode == 0:
                    lock_doc = lock_run_dir(rd)
                    atomic_write_text(rd / "artifact-lock.json", json.dumps(lock_doc, ensure_ascii=False, indent=2) + "\n")
            if proc.returncode != 0:
                overall_ok = False
                overall_rc = proc.returncode
                break

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"run {args.command}",
            ok=overall_ok, exit_code=overall_rc,
            outputs=[artifact_entry("workflow_run", run_file, base_dir=rd)] if run_file.is_file() else [],
            metrics={"ran_stages": targets, "ok": overall_ok},
            started_at=started,
        )
        emit_envelope(env, args.report)
        return overall_rc
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"run {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
