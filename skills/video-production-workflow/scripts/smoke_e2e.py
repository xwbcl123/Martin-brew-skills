#!/usr/bin/env python3
"""Offline End-to-End Smoke Test chaining all 7 new video-* skills + video-release-contract."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from vskit import atomic_write_text, sha_file, utc_now_iso  # noqa: E402


def _tree_sha(root: Path) -> dict[str, str]:
    out: dict[str, str] = {}
    if not root.is_dir():
        return out
    for p in sorted(root.rglob("*")):
        if "__pycache__" in p.parts or p.name.endswith(".pyc") or p.name == ".DS_Store":
            continue
        if p.is_file():
            out[p.relative_to(root).as_posix()] = sha_file(p)
    return out


def _run(argv: list[str], *, env: dict[str, str] | None = None, expect_ok: bool = True) -> tuple[int, str, str]:
    merged = {**os.environ, "PYTHONDONTWRITEBYTECODE": "1"}
    if env:
        merged.update(env)
    if argv and argv[0] == sys.executable and (len(argv) < 2 or argv[1] != "-B"):
        argv = [argv[0], "-B", *argv[1:]]
    proc = subprocess.run(argv, capture_output=True, text=True, env=merged, check=False)
    if expect_ok and proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(argv)}\nSTDOUT: {proc.stdout}\nSTDERR: {proc.stderr}")
    return proc.returncode, proc.stdout.strip(), proc.stderr.strip()


def _synth_portrait_take(out: Path, *, cx: int, cy: int, dur_s: float, audio_expr: str) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=0xDADADA:s=1920x1080:r=30:d={dur_s}",
            "-f", "lavfi", "-i", f"aevalsrc='{audio_expr}|{audio_expr}':s=48000:d={dur_s}",
            "-vf", f"format=yuv420p,geq=lum='if(lte(hypot(X-{cx},Y-{cy}),380),124,218)':cb=120:cr=136",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", "30", "-fps_mode", "cfr",
            "-c:a", "aac", "-b:a", "192k", str(out),
        ],
        check=True,
        capture_output=True,
    )


def _synth_intro(out: Path, dur_s: float = 3.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"testsrc2=s=1920x1080:r=30:d={dur_s}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", "30", "-fps_mode", "cfr", str(out),
        ],
        check=True,
        capture_output=True,
    )


def _synth_alpha_mov(out: Path, frames_n: int) -> None:
    dur_s = frames_n / 30.0
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=0x1E88E5:s=1920x1080:r=30:d={dur_s:.4f}",
            "-vf", "format=rgba,geq=r='40':g='150':b='230':a='if(between(X,120,420)*between(Y,300,600),255,0)',format=yuva444p10le",
            "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le", "-frames:v", str(frames_n), "-r", "30",
            str(out),
        ],
        check=True,
        capture_output=True,
    )


def _synth_rgb_thumb(out: Path) -> None:
    subprocess.run(
        ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=0x172e45:s=1280x720:d=1", "-frames:v", "1", "-pix_fmt", "rgb24", str(out)],
        check=True,
        capture_output=True,
    )


def run_smoke(skills_root: Path, contract_root: Path, uv_bin: str | None, workdir: Path) -> dict[str, Any]:
    steps: list[dict[str, Any]] = []
    refs = SKILL_ROOT / "references"

    # Snapshot all 9 skill dirs before smoke to assert zero self-mutation at end
    skill_dirs = [
        "video-script-storyboard", "video-edit-color", "video-animation-broll",
        "video-audio-mastering", "video-transcription", "video-enrichment",
        "video-production-workflow", "video-release-contract", "video-youtube-publish",
    ]
    before_trees = {name: _tree_sha(skills_root / name) for name in skill_dirs}

    # Build synthetic config & directory layout matching run-layout.json
    for d in ("01_raw", "02_script", "03_pass1", "03_pass2", "04_rough_cut", "05_color_grade", "06_broll", "06_composited", "07_audio", "08_enrichment", "09_release", "reports", "learn"):
        (workdir / d).mkdir(parents=True, exist_ok=True)

    cfg_path = workdir / "config.json"
    atomic_write_text(cfg_path, json.dumps({
        "schema": "video-skills.config/1",
        "profiles": {
            "smoke-test": {"channel_id": "UCxxxxxxxxxxxxxxxxxxxxxx", "loudness_target_lufs": -14.0}
        },
        "skills_root": str(skills_root),
    }, indent=2))
    env = {"VIDEO_SKILLS_CONFIG": str(cfg_path), "VIDEO_SKILLS_ROOT": str(skills_root)}

    fake_whisper_src = skills_root / "video-transcription" / "tests" / "fake_whisper_cli.py"
    fake_whisper = workdir / "fake_whisper_cli.py"
    shutil.copy2(fake_whisper_src, fake_whisper)
    os.chmod(fake_whisper, 0o755)
    script_lines = refs / "smoke-script-lines.json"
    env["FAKE_WHISPER_SCRIPT"] = str(script_lines)

    # Generate synthetic media fixtures (39s total target: 3s intro + 36s takes)
    raw_t1 = workdir / "01_raw" / "take01.mp4"
    raw_t2 = workdir / "01_raw" / "take02.mp4"
    raw_t3 = workdir / "01_raw" / "take03.mp4"
    _synth_portrait_take(raw_t1, cx=1469, cy=647, dur_s=12.0, audio_expr="0.25*sin(2*PI*300*t)*(between(t,0.5,5.0)+between(t,5.3,11.2))")
    _synth_portrait_take(raw_t2, cx=1469, cy=647, dur_s=6.0, audio_expr="0.25*sin(2*PI*300*t)*between(t,0.5,4.5)")
    _synth_portrait_take(raw_t3, cx=1469, cy=647, dur_s=24.0, audio_expr="0.25*sin(2*PI*300*t)*(between(t,0.4,7.0)+between(t,7.82,15.5)+between(t,15.80,23.2))")

    # Step 0: startup check --offline
    _, out0, _ = _run([sys.executable, str(SKILL_ROOT / "scripts/startup.py"), "check", "--offline", "--profile", "smoke-test", "--skills-root", str(skills_root), "--require-siblings", "--report", str(workdir / "reports/00-startup.json")], env=env)
    rep0 = json.loads(out0)
    assert rep0["ok"] and rep0["metrics"]["vskit_parity"]
    steps.append({"n": 0, "name": "startup_check", "ok": True})

    # Step 1: storyboard lint -> gate1 -> export-broll
    geom_p = workdir / "02_script" / "geometry.json"
    shutil.copy2(skills_root / "video-script-storyboard/references/obs-scene-geometry.example.json", geom_p)
    sb_p = workdir / "02_script" / "storyboard.json"
    shutil.copy2(refs / "smoke-storyboard.json", sb_p)
    sb_cli = str(skills_root / "video-script-storyboard/scripts/storyboard.py")
    _run([sys.executable, sb_cli, "lint", "--storyboard", str(sb_p), "--geometry", str(geom_p), "--report", str(workdir / "reports/01-sb-lint.json")], env=env)
    _, g1_out, _ = _run([sys.executable, sb_cli, "gate1", "--storyboard", str(sb_p), "--geometry", str(geom_p), "--report", str(workdir / "reports/01-sb-gate1.json")], env=env)
    _run([sys.executable, sb_cli, "export-broll", "--storyboard", str(sb_p), "--geometry", str(geom_p), "--out", str(workdir / "06_broll/broll_plan.json")], env=env)
    steps.append({"n": 1, "name": "storyboard", "ok": True, "transitions": json.loads(g1_out)["metrics"]["visual_transitions"]})

    # Step 2: pass1 ASR
    tr_cli = str(skills_root / "video-transcription/scripts/transcribe.py")
    _, p1_out, _ = _run([sys.executable, tr_cli, "pass1", "--input", str(raw_t1), str(raw_t2), str(raw_t3), "--out-dir", str(workdir / "03_pass1"), "--whisper-cli", str(fake_whisper), "--report", str(workdir / "reports/03-pass1.json")], env=env)
    assert json.loads(p1_out)["metrics"]["purpose"] == "roughcut_reference_only"
    steps.append({"n": 2, "name": "transcription_pass1", "ok": True})

    # Step 3: roughcut plan (exclude take02 NG) -> render -> measure
    takes_p = workdir / "01_raw" / "takes.json"
    atomic_write_text(takes_p, json.dumps({
        "schema": "video-takes/1", "fps": 30,
        "takes": [
            {"id": "take_01", "file": "take01.mp4", "obs_scene": "A-full"},
            {"id": "take_02", "file": "take02.mp4", "obs_scene": "A-full"},
            {"id": "take_03", "file": "take03.mp4", "obs_scene": "B-half"},
        ],
    }, indent=2))
    ng_p = workdir / "01_raw" / "ng.json"
    atomic_write_text(ng_p, json.dumps({"schema": "video-ng/1", "exclude": [{"take": "take_02", "reason": "NG retake"}]}))
    shutil.copy2(skills_root / "video-edit-color/references/cut-policy.default.json", workdir / "04_rough_cut/cut_policy.json")

    rc_cli = str(skills_root / "video-edit-color/scripts/roughcut.py")
    tl_p = workdir / "04_rough_cut/timeline.json"
    _run([sys.executable, rc_cli, "plan", "--takes", str(takes_p), "--pass1-dir", str(workdir / "03_pass1"), "--ng", str(ng_p), "--out", str(tl_p), "--report", str(workdir / "reports/04-rc-plan.json")], env=env)
    _run([sys.executable, rc_cli, "render", "--timeline", str(tl_p), "--out-dir", str(workdir / "04_rough_cut"), "--per-take", "--report", str(workdir / "reports/04-rc-render.json")], env=env)
    _, mea_out, _ = _run([sys.executable, rc_cli, "measure", "--video", str(workdir / "04_rough_cut/rough_cut.mp4"), "--timeline", str(tl_p), "--out", str(workdir / "04_rough_cut/timeline_report.json"), "--report", str(workdir / "reports/04-rc-measure.json")], env=env)
    assert json.loads(mea_out)["metrics"]["drift_frames"] == 0
    tl_doc = json.loads(tl_p.read_text(encoding="utf-8"))
    steps.append({"n": 3, "name": "roughcut", "ok": True, "total_frames": tl_doc["total_frames"]})

    # Step 4: color grade analyze -> apply -> qc
    shutil.copy2(skills_root / "video-edit-color/references/grade-policy.default.json", workdir / "05_color_grade/grade_policy.json")
    gr_cli = str(skills_root / "video-edit-color/scripts/grade.py")
    _run([sys.executable, gr_cli, "analyze", "--video", str(workdir / "04_rough_cut/rough_cut.mp4"), "--scene", "B-half", "--geometry", str(geom_p), "--out", str(workdir / "05_color_grade/grade_plan.json")], env=env)
    _run([sys.executable, gr_cli, "apply", "--video", str(workdir / "04_rough_cut/rough_cut.mp4"), "--plan", str(workdir / "05_color_grade/grade_plan.json"), "--out", str(workdir / "05_color_grade/graded.mp4")], env=env)
    _, gqc_out, _ = _run([sys.executable, gr_cli, "qc", "--before", str(workdir / "04_rough_cut/rough_cut.mp4"), "--after", str(workdir / "05_color_grade/graded.mp4"), "--plan", str(workdir / "05_color_grade/grade_plan.json"), "--out", str(workdir / "05_color_grade/grade_report.json"), "--report", str(workdir / "reports/05-grade-qc.json")], env=env)
    steps.append({"n": 4, "name": "color_grade", "ok": True, "metrics": json.loads(gqc_out)["metrics"]})

    # Step 5: B-roll alpha MOV + intro + validate/safezone/lock/composite
    t1_frames = sum(s["picture_frames"] for s in tl_doc["segments"] if s["take"] == "take_01")
    intro_mp4 = workdir / "06_broll/intro.mp4"
    s01_mov = workdir / "06_broll/S01_alpha.mov"
    _synth_intro(intro_mp4, dur_s=3.0)
    _synth_alpha_mov(s01_mov, t1_frames)
    b_man = workdir / "06_broll/broll_manifest.json"
    atomic_write_text(b_man, json.dumps({
        "schema": "video-broll-manifest/1",
        "episode_key": "ep00-smoke",
        "canvas": {"w": 1920, "h": 1080, "fps": 30},
        "slices": [
            {
                "id": "S01", "storyboard_beat": "b01", "priority": "P0", "canvas": "B-half",
                "kind": "overlay_alpha", "file": "S01_alpha.mov", "expected_frames": t1_frames, "take_ref": "take_01",
                "insert": {"base": "rough_cut", "start_frame": 0},
                "safe_zone": {"mode": "contain", "rects": [[60, 240, 920, 700]], "avoid": [[1037, 215, 865, 865]], "caption_band_free": True},
                "first_30s": True, "first_30s_locked": False, "sha256": None,
            },
            {"id": "intro", "priority": "P2", "canvas": "full", "kind": "fullframe", "file": "intro.mp4", "expected_frames": 90, "allow_audio": True, "sha256": None},
        ],
        "program": {"prepend": ["intro"], "append": []},
    }, indent=2))
    br_cli = str(skills_root / "video-animation-broll/scripts/broll.py")
    _run([sys.executable, br_cli, "validate", "--manifest", str(b_man), "--timeline", str(tl_p)], env=env)
    _run([sys.executable, br_cli, "safezone", "--manifest", str(b_man), "--geometry", str(geom_p)], env=env)
    _run([sys.executable, br_cli, "lock", "--manifest", str(b_man), "--storyboard", str(sb_p)], env=env)
    _, cmp_out, _ = _run([sys.executable, br_cli, "composite", "--base", str(workdir / "05_color_grade/graded.mp4"), "--manifest", str(b_man), "--out", str(workdir / "06_composited/composited.mp4"), "--timeline-out", str(workdir / "06_composited/master_timeline.json"), "--report", str(workdir / "reports/06-composite.json")], env=env)
    mtl_doc = json.loads((workdir / "06_composited/master_timeline.json").read_text(encoding="utf-8"))
    assert mtl_doc["program_offset_frames"] == 90
    steps.append({"n": 5, "name": "animation_broll", "ok": True, "program_frames": mtl_doc["program_frames"]})

    # Step 6: BGM + credits + master run + mux + verify
    prog_dur_s = mtl_doc["program_frames"] / 30.0
    bgm_wav = workdir / "07_audio/bed.wav"
    subprocess.run(["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc=0.2*sin(2*PI*2200*t)|0.2*sin(2*PI*2200*t):s=48000:d={prog_dur_s:.3f}", str(bgm_wav)], check=True, capture_output=True)
    bgm_cli = str(skills_root / "video-audio-mastering/scripts/bgm.py")
    mst_cli = str(skills_root / "video-audio-mastering/scripts/master.py")
    pool_p = workdir / "07_audio/bgm_pool.json"
    _run([sys.executable, bgm_cli, "add", "--pool", str(pool_p), "--id", "bgm_01", "--file", str(bgm_wav), "--title", "Smoke Bed", "--author", "example_author", "--source", "openverse", "--license", "CC0-1.0", "--url", "https://example.org/audio/1"], env=env)
    credits_p = workdir / "07_audio/credits.txt"
    _run([sys.executable, bgm_cli, "credits", "--pool", str(pool_p), "--used", "bgm_01", "--out", str(credits_p)], env=env)
    shutil.copy2(skills_root / "video-audio-mastering/references/mastering-policy.default.json", workdir / "07_audio/mastering_policy.json")
    bplan_p = workdir / "07_audio/bgm_plan.json"
    atomic_write_text(bplan_p, json.dumps({"tracks": [{"asset_id": "bgm_01", "program_start_s": 0.0, "program_end_s": prog_dur_s, "gain_lufs": -26.0, "fade_in_s": 0.2, "fade_out_s": 0.5, "loop": True}]}))

    _, mrun_out, _ = _run([sys.executable, mst_cli, "run", "--voice-audio", str(workdir / "04_rough_cut/rough_cut.mp4"), "--master-timeline", str(workdir / "06_composited/master_timeline.json"), "--timeline", str(tl_p), "--bgm-plan", str(bplan_p), "--bgm-pool", str(pool_p), "--profile", "smoke-test", "--out-dir", str(workdir / "07_audio")], env=env)
    v_off_ms = json.loads(mrun_out)["metrics"]["vocal_offset_ms"]
    deliv_mp4 = workdir / "07_audio/delivery.mp4"
    _run([sys.executable, mst_cli, "mux", "--video", str(workdir / "06_composited/composited.mp4"), "--audio", str(workdir / "07_audio/master_audio.wav"), "--out", str(deliv_mp4)], env=env)
    _, ver_out, _ = _run([sys.executable, mst_cli, "verify", "--media", str(deliv_mp4), "--profile", "smoke-test", "--meta", str(workdir / "07_audio/master_meta.json"), "--credits", str(credits_p), "--out", str(workdir / "07_audio/mastering_report.json"), "--report", str(workdir / "reports/07-master-verify.json")], env=env)
    steps.append({"n": 6, "name": "audio_mastering", "ok": True, "lufs": json.loads(ver_out)["metrics"]["integrated_lufs"], "vocal_offset_ms": v_off_ms})

    # Step 7: Pass 2 clean-vocal ASR (0 hallucinations) + negative control on master_audio.wav
    gl_p = workdir / "03_pass2/glossary.json"
    shutil.copy2(skills_root / "video-transcription/references/glossary.example.json", gl_p)
    shutil.copy2(skills_root / "video-transcription/references/subtitle-profile.zh-v1.json", workdir / "03_pass2/subtitle_profile.json")
    _, p2_out, _ = _run([sys.executable, tr_cli, "pass2", "--voice", str(workdir / "07_audio/voice_clean.wav"), "--offset-ms", str(v_off_ms), "--video-duration-s", f"{prog_dur_s:.3f}", "--glossary", str(gl_p), "--whisper-cli", str(fake_whisper), "--out-dir", str(workdir / "03_pass2"), "--report", str(workdir / "reports/03b-pass2.json")], env=env)
    p2_rep = json.loads(p2_out)
    assert p2_rep["metrics"]["stages"]["hallucinations_dropped"] == 0
    neg_dir = workdir / "03_pass2_neg"
    _, neg_out, _ = _run([sys.executable, tr_cli, "pass2", "--voice", str(workdir / "07_audio/master_audio.wav"), "--offset-ms", "0", "--video-duration-s", f"{prog_dur_s:.3f}", "--glossary", str(gl_p), "--whisper-cli", str(fake_whisper), "--out-dir", str(neg_dir)], env=env)
    assert json.loads(neg_out)["metrics"]["stages"]["hallucinations_dropped"] >= 1
    _run([sys.executable, tr_cli, "lint", "--srt", str(workdir / "03_pass2/subtitles_clean.srt"), "--reading", str(workdir / "03_pass2/reading_transcript.md"), "--contract-policy", str(contract_root / "references/policy.json"), "--video-duration-s", f"{prog_dur_s:.3f}"], env=env)
    steps.append({"n": 7, "name": "transcription_pass2", "ok": True, "neg_hallucinations_dropped": json.loads(neg_out)["metrics"]["stages"]["hallucinations_dropped"]})

    # Step 8: enrichment build
    thumb_p = workdir / "08_enrichment/thumbnail.png"
    _synth_rgb_thumb(thumb_p)
    enr_in_p = workdir / "08_enrichment/enrichment_input.json"
    shutil.copy2(refs / "smoke-enrichment-input.json", enr_in_p)
    enr_cli = str(skills_root / "video-enrichment/scripts/enrich.py")
    _run([sys.executable, enr_cli, "thumbnail-check", "--file", str(thumb_p), "--strict"], env=env)
    _run([sys.executable, enr_cli, "chapters", "--input", str(enr_in_p), "--duration-s", f"{prog_dur_s:.3f}"], env=env)
    pkg_dir = workdir / "09_release/package"
    asm_in_p = workdir / "08_enrichment/assemble_input.json"
    _, bld_out, _ = _run([
        sys.executable, enr_cli, "build", "--input", str(enr_in_p),
        "--video", str(deliv_mp4), "--srt", str(workdir / "03_pass2/subtitles_clean.srt"),
        "--reading", str(workdir / "03_pass2/reading_transcript.md"), "--credits", str(credits_p),
        "--thumbnail", str(thumb_p), "--profile", "smoke-test",
        "--package-dir", str(pkg_dir), "--assemble-input-out", str(asm_in_p),
        "--report", str(workdir / "reports/08-enrich-build.json"),
    ], env=env)
    assert not (pkg_dir / "youtube_payload.json").exists()
    assert json.loads(asm_in_p.read_text(encoding="utf-8"))["snippet"]["tags"] == ["alpha-tag", "workflow", "zeta-tag"]
    steps.append({"n": 8, "name": "enrichment", "ok": True})

    # Step 9: video-release-contract (offline locked uv env or venv)
    if not uv_bin:
        raise RuntimeError("uv executable is required to invoke video-release-contract without skipping")
    c_env = {**env, "UV_OFFLINE": "1"}

    def run_contract(script_name: str, extra_args: list[str]) -> dict[str, Any]:
        _, co, _ = _run([uv_bin, "run", "--offline", "--no-sync", "--project", str(contract_root), "python", str(contract_root / "scripts" / script_name), *extra_args], env=c_env)
        return json.loads(co)

    run_contract("assemble.py", ["--package", str(pkg_dir), "--profile", "smoke-test", "--input", str(asm_in_p), "--config", str(cfg_path)])
    r1_p = workdir / "09_release/r1.json"
    r2_p = workdir / "09_release/acceptance_report.json"
    run_contract("validate.py", ["--package", str(pkg_dir), "--profile", "smoke-test", "--config", str(cfg_path), "--report", str(r1_p)])
    run_contract("seal.py", ["--package", str(pkg_dir), "--profile", "smoke-test", "--config", str(cfg_path)])
    prev_out = workdir / "09_release/video-release-preview.html"
    prev_rep = run_contract("render_preview.py", ["--package", str(pkg_dir), "--profile", "smoke-test", "--config", str(cfg_path), "--output", str(prev_out)])
    r2_rep = run_contract("validate.py", ["--package", str(pkg_dir), "--profile", "smoke-test", "--config", str(cfg_path), "--require-seal", "--report", str(r2_p)])
    assert r2_rep["contract_passed"] is True
    assert prev_rep["human_preview_ready"] is True
    assert r2_rep["publish_authorized"] is False
    assert (pkg_dir / "seal.json").is_file() and (pkg_dir / "youtube_payload.json").is_file()
    seal_doc = json.loads((pkg_dir / "seal.json").read_text(encoding="utf-8"))
    steps.append({
        "n": 9,
        "name": "release_contract",
        "ok": True,
        "contract_passed": True,
        "human_preview_ready": True,
        "seal_sha256": sha_file(pkg_dir / "seal.json"),
        "contract_bundle_sha256": seal_doc.get("contract_bundle_sha256"),
        "gates": {g["id"]: g["status"] for g in r2_rep["gates"]},
    })

    # Step 10: DAG lock -> mutate enrichment_input -> plan -> verify ASR untouched
    dag_cli = str(SKILL_ROOT / "scripts/dag.py")
    lock1 = workdir / "lock1.json"
    lock2 = workdir / "lock2.json"
    inv_p = workdir / "inv.json"
    _run([sys.executable, dag_cli, "lock", "--run-dir", str(workdir), "--out", str(lock1)], env=env)
    enr_mod = json.loads(enr_in_p.read_text(encoding="utf-8"))
    enr_mod["aeo_summary"] = "Updated AEO summary for DAG invalidation test."
    atomic_write_text(enr_in_p, json.dumps(enr_mod, indent=2))
    _run([sys.executable, dag_cli, "lock", "--run-dir", str(workdir), "--out", str(lock2)], env=env)
    _, inv_out, _ = _run([sys.executable, dag_cli, "plan", "--previous", str(lock1), "--current", str(lock2), "--out", str(inv_p)], env=env)
    inv_metrics = json.loads(inv_out)["metrics"]
    assert "enrichment_pack" in inv_metrics["invalidated_nodes"]
    assert "release_package" in inv_metrics["invalidated_nodes"]
    assert "master_audio" not in inv_metrics["invalidated_nodes"]
    assert "pass2_raw" not in inv_metrics["invalidated_nodes"]
    steps.append({"n": 10, "name": "dag_invalidation", "ok": True, "invalidated": inv_metrics["invalidated_nodes"]})

    # Step 11: /learn flywheel scan & propose (synthetic user correction) -> zero Skill mutations
    corr_p = workdir / "corrections.jsonl"
    atomic_write_text(corr_p, json.dumps({"code": "caption_chinese_line_too_long", "skill": "video-transcription", "what": "Cue 3 slightly long", "why": "Break clauses tighter", "suggested_change": "Lower max_graphemes_target to 15."}) + "\n")
    fw_cli = str(SKILL_ROOT / "scripts/learn_flywheel.py")
    _, fw_out, _ = _run([sys.executable, fw_cli, "propose", "--run-dir", str(workdir), "--corrections", str(corr_p), "--skills-root", str(skills_root), "--out-dir", str(workdir / "learn")], env=env)
    fw_rep = json.loads((workdir / "learn/flywheel_report.json").read_text(encoding="utf-8"))
    assert fw_rep["applied_changes"] == []
    assert any(p["target"]["skill"] == "video-transcription" for p in fw_rep["proposals"])
    assert (workdir / "learn/learning_proposal.md").is_file()

    # Assert zero bytes altered across all 9 skill dirs
    after_trees = {name: _tree_sha(skills_root / name) for name in skill_dirs}
    mutated = [n for n in skill_dirs if before_trees[n] != after_trees[n]]
    assert not mutated, f"Skill directories mutated during smoke: {mutated}"
    steps.append({"n": 11, "name": "learn_flywheel_readonly", "ok": True, "proposals": len(fw_rep["proposals"])})

    return {
        "schema": "video-smoke-report/1",
        "ok": True,
        "contract_passed": True,
        "steps": steps,
        "finished_at": utc_now_iso(),
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Offline E2E smoke test for video workflow skills")
    parser.add_argument("--skills-root", type=Path, default=SKILL_ROOT.parent)
    parser.add_argument("--contract-root", type=Path)
    parser.add_argument("--uv", type=str)
    parser.add_argument("--keep", action="store_true")
    parser.add_argument("--workdir", type=Path)
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)

    os.umask(0o077)
    sr = args.skills_root.resolve()
    cr = (args.contract_root or (sr / "video-release-contract")).resolve()
    uv_bin = args.uv or shutil.which("uv")
    temp_dir = args.workdir or Path(tempfile.mkdtemp(prefix="vsk-smoke-"))
    temp_dir.mkdir(parents=True, exist_ok=True)
    try:
        rep = run_smoke(sr, cr, uv_bin, temp_dir)
        out_line = json.dumps(rep, ensure_ascii=False)
        if args.report:
            atomic_write_text(args.report, json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
        print(out_line)
        return 0
    except Exception as exc:
        err_rep = {"schema": "video-smoke-report/1", "ok": False, "contract_passed": False, "error": str(exc)}
        if args.report:
            atomic_write_text(args.report, json.dumps(err_rep, ensure_ascii=False, indent=2) + "\n")
        print(json.dumps(err_rep, ensure_ascii=False))
        return 1
    finally:
        if not args.keep and args.workdir is None:
            shutil.rmtree(temp_dir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())
