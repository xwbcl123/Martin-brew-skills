#!/usr/bin/env python3
"""Stage 07 audio mastering CLI: run, mux, verify."""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from vskit import (  # noqa: E402
    VskitError,
    artifact_entry,
    atomic_write_text,
    audio_streams,
    ebur128_measure,
    emit_envelope,
    exact_time,
    ffprobe_json,
    load_config,
    load_json,
    make_envelope,
    resolve_tool,
    run_cmd,
    sha_file,
    tool_version,
    utc_now_iso,
)

SKILL_NAME = "video-audio-mastering"
SKILL_VERSION = "1.0.0"

_SIL_START_RE = re.compile(r"silence_start:\s*([-0-9.]+)")
_SIL_END_RE = re.compile(r"silence_end:\s*([-0-9.]+)\s*\|\s*silence_duration:\s*([-0-9.]+)")


def _two_pass_loudnorm_cmd(
    ffmpeg_bin: str,
    in_wav: Path,
    out_wav: Path,
    *,
    target_i: float,
    target_tp: float,
    target_lra: float = 11.0,
    sr: int = 48000,
    extra_filter: str = "",
) -> dict[str, float]:
    prefix = f"{extra_filter}," if extra_filter else ""
    p1_filter = f"{prefix}loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:print_format=json"
    p1 = run_cmd(
        [ffmpeg_bin, "-y", "-nostdin", "-hide_banner", "-v", "info", "-i", str(in_wav), "-af", p1_filter, "-f", "null", "-"],
        timeout=300,
        check=True,
    )
    m = re.findall(r"\{[^{}]*\"input_i\"[^{}]*\}", p1.stderr, flags=re.S)
    if not m:
        raise VskitError("loudnorm_pass1_failed", f"Cannot parse loudnorm stats for {in_wav}", exit_code=1)
    stats = json.loads(m[-1])
    in_i = float(stats["input_i"])
    in_tp = float(stats["input_tp"])
    in_lra = float(stats["input_lra"])
    in_thresh = float(stats["input_thresh"])
    offset = float(stats["target_offset"])

    # If input is pure silence (-inf / -99 LUFS), fall back cleanly to single-pass filter without linear crash
    if in_i <= -70.0:
        run_cmd(
            [
                ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(in_wav),
                "-af", f"{prefix}aresample={sr}", "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(out_wav),
            ],
            timeout=300,
            check=True,
        )
        return {"input_i": in_i, "input_tp": in_tp, "linear": False}

    p2_filter = (
        f"{prefix}loudnorm=I={target_i}:TP={target_tp}:LRA={target_lra}:"
        f"measured_I={in_i}:measured_TP={in_tp}:measured_LRA={in_lra}:"
        f"measured_thresh={in_thresh}:offset={offset}:linear=true:print_format=summary"
    )
    run_cmd(
        [
            ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(in_wav),
            "-af", p2_filter, "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(out_wav),
        ],
        timeout=300,
        check=True,
    )
    return {"input_i": in_i, "input_tp": in_tp, "offset": offset, "linear": True}


def _detect_speech_span(ffmpeg_bin: str, wav_path: Path, dur_s: float) -> tuple[float, float]:
    proc = run_cmd(
        [
            ffmpeg_bin, "-nostdin", "-hide_banner", "-v", "info",
            "-i", str(wav_path), "-af", "silencedetect=noise=-35dB:d=0.25", "-f", "null", "-",
        ],
        timeout=300,
        check=True,
    )
    silences: list[tuple[float, float]] = []
    cur: float | None = None
    for line in proc.stderr.splitlines():
        ms = _SIL_START_RE.search(line)
        if ms:
            cur = max(0.0, float(ms.group(1)))
            continue
        me = _SIL_END_RE.search(line)
        if me:
            ev = float(me.group(1))
            dv = float(me.group(2))
            silences.append((cur if cur is not None else max(0.0, ev - dv), ev))
            cur = None
    windows: list[tuple[float, float]] = []
    pos = 0.0
    for s0, s1 in sorted(silences):
        if s0 > pos + 0.02:
            windows.append((pos, s0))
        pos = max(pos, s1)
    if dur_s > pos + 0.02:
        windows.append((pos, dur_s))
    if not windows:
        return 0.0, dur_s
    return max(0.0, windows[0][0] - 0.15), min(dur_s, windows[-1][1] + 0.20)


def _resolve_asset(pool_dir: Path, raw_file: str) -> Path:
    p = Path(raw_file)
    return p if p.is_absolute() else (pool_dir / p).resolve()


def _run_mastering(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    voice_src: Path,
    master_tl_path: Path | None,
    timeline_path: Path | None,
    bgm_plan_path: Path | None,
    bgm_pool_path: Path | None,
    policy: dict[str, Any],
    target_lufs: float,
    out_dir: Path,
    dry_run: bool,
) -> dict[str, Any]:
    out_dir.mkdir(parents=True, exist_ok=True)
    sr = int(policy.get("sample_rate", 48000))
    speech_lufs = float(policy.get("speech_segment_lufs", -16.0))
    tp_target = float(policy.get("true_peak_dbtp", -1.5))
    lra = float(policy.get("lra", 11.0))

    mtl = load_json(master_tl_path) if master_tl_path else None
    fps = int(mtl["fps"]) if mtl else 30
    program_offset_frames = int(mtl["program_offset_frames"]) if mtl else 0
    program_offset_s = program_offset_frames / fps

    # Determine voice_raw duration
    v_probe = ffprobe_json(ffprobe_bin, voice_src)
    if not audio_streams(v_probe):
        raise VskitError("voice_audio_missing", f"No audio stream in {voice_src}", exit_code=2)
    voice_raw_wav = out_dir / ".voice_raw.wav"
    run_cmd(
        [
            ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(voice_src),
            "-vn", "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(voice_raw_wav),
        ],
        timeout=300,
        dry_run=dry_run,
        check=True,
    )
    voice_dur_s = float(v_probe["format"]["duration"]) if not dry_run else 10.0
    if not dry_run:
        voice_dur_s = float(ffprobe_json(ffprobe_bin, voice_raw_wav)["format"]["duration"])

    program_frames = int(mtl["program_frames"]) if mtl else int(round(voice_dur_s * fps))
    program_dur_s = program_frames / fps

    # Stage 1: Per-segment speech normalization to -16 LUFS
    voice_norm_wav = out_dir / "voice_norm.wav"
    seg_metrics: list[dict[str, Any]] = []
    if not dry_run:
        tl = load_json(timeline_path) if timeline_path else None
        segs = tl.get("segments", []) if tl else []
        if len(segs) > 1:
            norm_parts: list[Path] = []
            for idx, s in enumerate(segs):
                st_s = exact_time(int(s["rc_start_frame"]), int(tl["fps"]))
                en_s = exact_time(int(s["rc_start_frame"]) + int(s["picture_frames"]), int(tl["fps"]))
                seg_in = out_dir / f".vseg_{idx:03d}.wav"
                seg_out = out_dir / f".vseg_{idx:03d}_norm.wav"
                run_cmd(
                    [
                        ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(voice_raw_wav),
                        "-af", f"atrim=start={st_s}:end={en_s},asetpts=PTS-STARTPTS",
                        "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(seg_in),
                    ],
                    timeout=300,
                    check=True,
                )
                st_stats = _two_pass_loudnorm_cmd(ffmpeg_bin, seg_in, seg_out, target_i=speech_lufs, target_tp=tp_target, target_lra=lra, sr=sr)
                seg_metrics.append({"take": s["take"], "part": s.get("part", 0), "measured_I": st_stats["input_i"]})
                norm_parts.append(seg_out)
                seg_in.unlink(missing_ok=True)
            inputs: list[str] = []
            labels: list[str] = []
            for i, p in enumerate(norm_parts):
                inputs.extend(["-i", str(p)])
                labels.append(f"[{i}:a]")
            run_cmd(
                [
                    ffmpeg_bin, "-y", "-nostdin", "-v", "error", *inputs,
                    "-filter_complex", "".join(labels) + f"concat=n={len(norm_parts)}:v=0:a=1[aout]",
                    "-map", "[aout]", "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(voice_norm_wav),
                ],
                timeout=300,
                check=True,
            )
            for p in norm_parts:
                p.unlink(missing_ok=True)
        else:
            st_stats = _two_pass_loudnorm_cmd(ffmpeg_bin, voice_raw_wav, voice_norm_wav, target_i=speech_lufs, target_tp=tp_target, target_lra=lra, sr=sr)
            seg_metrics.append({"take": "all", "measured_I": st_stats["input_i"]})

        # Clean vocal stem without intro/outro or BGM
        vs, ve = _detect_speech_span(ffmpeg_bin, voice_norm_wav, voice_dur_s)
        voice_clean_wav = out_dir / "voice_clean.wav"
        run_cmd(
            [
                ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(voice_norm_wav),
                "-af", f"atrim=start={vs:.6f}:end={ve:.6f},asetpts=PTS-STARTPTS",
                "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(voice_clean_wav),
            ],
            timeout=300,
            check=True,
        )
        vocal_offset_ms = round((program_offset_s + vs) * 1000)
        vocal_end_ms = round((program_offset_s + ve) * 1000)
    else:
        voice_clean_wav = out_dir / "voice_clean.wav"
        vocal_offset_ms = round(program_offset_s * 1000)
        vocal_end_ms = round(program_dur_s * 1000)

    # Shift voice_norm to program timeline (pad intro offset + tail to program_dur_s)
    voice_prog_wav = out_dir / ".voice_prog.wav"
    delay_ms = round(program_offset_s * 1000)
    pad_filter = f"adelay={delay_ms}|{delay_ms},apad=whole_dur={program_dur_s:.6f},atrim=duration={program_dur_s:.6f}"
    run_cmd(
        [
            ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(voice_norm_wav),
            "-af", pad_filter, "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(voice_prog_wav),
        ],
        timeout=300,
        dry_run=dry_run,
        check=True,
    )

    # Stage 2 & 3: Build BGM bed + Sidechain Ducking + Final 2-pass loudnorm
    bgm_plan = load_json(bgm_plan_path) if bgm_plan_path else {"tracks": []}
    bgm_pool = load_json(bgm_pool_path) if bgm_pool_path else {"assets": []}
    pool_dir = bgm_pool_path.parent if bgm_pool_path else out_dir
    asset_map = {a["id"]: a for a in bgm_pool.get("assets", [])}
    tracks = bgm_plan.get("tracks", [])

    premix_wav = out_dir / ".premix.wav"
    if not dry_run and tracks:
        bgm_clips: list[Path] = []
        for idx, tr in enumerate(tracks):
            aid = tr["asset_id"]
            if aid not in asset_map:
                raise VskitError("bgm_id_missing", f"Asset {aid!r} not found in pool", exit_code=2)
            fpath = _resolve_asset(pool_dir, asset_map[aid]["file"])
            t0 = float(tr["program_start_s"])
            t1 = min(program_dur_s, float(tr["program_end_s"]))
            dur = max(0.1, t1 - t0)
            bed_lufs = float(tr.get("gain_lufs", policy.get("bgm_bed_lufs", -30.0)))
            fin = float(tr.get("fade_in_s", 0.5))
            fout = float(tr.get("fade_out_s", 1.0))
            fade_out_st = max(0.0, dur - fout)

            norm_bed = out_dir / f".bgm_{idx}_norm.wav"
            placed_bed = out_dir / f".bgm_{idx}_placed.wav"
            loop_src = ["-stream_loop", "-1"] if tr.get("loop", True) else []
            run_cmd(
                [
                    ffmpeg_bin, "-y", "-nostdin", "-v", "error", *loop_src, "-i", str(fpath),
                    "-t", f"{dur:.6f}", "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(norm_bed),
                ],
                timeout=300,
                check=True,
            )
            # Normalize BGM track to requested bed LUFS cleanly
            norm_bed2 = out_dir / f".bgm_{idx}_bed.wav"
            _two_pass_loudnorm_cmd(ffmpeg_bin, norm_bed, norm_bed2, target_i=bed_lufs, target_tp=-2.0, sr=sr)
            del_ms = round(t0 * 1000)
            run_cmd(
                [
                    ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(norm_bed2),
                    "-af", (
                        f"afade=t=in:st=0:d={fin},afade=t=out:st={fade_out_st:.6f}:d={fout},"
                        f"adelay={del_ms}|{del_ms},apad=whole_dur={program_dur_s:.6f},atrim=duration={program_dur_s:.6f}"
                    ),
                    "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(placed_bed),
                ],
                timeout=300,
                check=True,
            )
            bgm_clips.append(placed_bed)
            norm_bed.unlink(missing_ok=True)
            norm_bed2.unlink(missing_ok=True)

        duck = policy.get("duck", {})
        bgm_inputs: list[str] = []
        bgm_labels: list[str] = []
        for i, p in enumerate(bgm_clips):
            bgm_inputs.extend(["-i", str(p)])
            bgm_labels.append(f"[{i}:a]")
        v_idx = len(bgm_clips)
        bgm_sum = f"amix=inputs={len(bgm_clips)}:normalize=0[bgmsum];" if len(bgm_clips) > 1 else f"[0:a]acopy[bgmsum];"
        fc = (
            "".join(bgm_labels if len(bgm_clips) > 1 else [])
            + bgm_sum
            + f"[{v_idx}:a]asplit=2[vkey][vmix];"
            + f"[bgmsum][vkey]sidechaincompress=threshold={duck.get('threshold',0.03)}:ratio={duck.get('ratio',8)}:attack={duck.get('attack_ms',20)}:release={duck.get('release_ms',400)}:makeup={duck.get('makeup',1)}[bgm_ducked];"
            + "[vmix][bgm_ducked]amix=inputs=2:normalize=0[premix]"
        )
        run_cmd(
            [
                ffmpeg_bin, "-y", "-nostdin", "-v", "error", *bgm_inputs, "-i", str(voice_prog_wav),
                "-filter_complex", fc, "-map", "[premix]",
                "-c:a", "pcm_s24le", "-ar", str(sr), "-ac", "2", str(premix_wav),
            ],
            timeout=300,
            check=True,
        )
        for p in bgm_clips:
            p.unlink(missing_ok=True)
    elif not dry_run:
        premix_wav.write_bytes(voice_prog_wav.read_bytes())

    master_wav = out_dir / "master_audio.wav"
    pass1_stats = {}
    if not dry_run:
        pass1_stats = _two_pass_loudnorm_cmd(ffmpeg_bin, premix_wav, master_wav, target_i=target_lufs, target_tp=tp_target, target_lra=lra, sr=sr)
        voice_raw_wav.unlink(missing_ok=True)
        voice_prog_wav.unlink(missing_ok=True)
        premix_wav.unlink(missing_ok=True)

    meta = {
        "schema": "video-mastering-meta/1",
        "target_lufs": target_lufs,
        "true_peak_dbtp": tp_target,
        "program_frames": program_frames,
        "program_offset_frames": program_offset_frames,
        "segments": seg_metrics,
        "pass1_loudnorm": pass1_stats,
        "voice_clean": {
            "path": str(voice_clean_wav),
            "sha256": sha_file(voice_clean_wav) if not dry_run else None,
            "vocal_offset_ms": vocal_offset_ms,
            "vocal_end_ms": vocal_end_ms,
            "contains_bgm": False,
        },
        "master_audio": str(master_wav),
    }
    if not dry_run:
        atomic_write_text(out_dir / "master_meta.json", json.dumps(meta, ensure_ascii=False, indent=2) + "\n")
    return meta


def _mux_and_check_tp(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    video_in: Path,
    audio_in: Path,
    out_mp4: Path,
    *,
    bitrate: str,
    policy: dict[str, Any],
    dry_run: bool,
) -> dict[str, Any]:
    out_mp4.parent.mkdir(parents=True, exist_ok=True)
    tp_ceiling = float(policy.get("contract_tp_max", -1.0))
    tp_base = float(policy.get("true_peak_dbtp", -1.5))
    retry_targets = [float(x) for x in policy.get("tp_retry_targets", [-2.5, -3.2])]

    def do_mux(src_aud: Path, attenuation_db: float = 0.0) -> dict[str, float]:
        cmd = [
            ffmpeg_bin, "-y", "-nostdin", "-v", "error",
            "-i", str(video_in), "-i", str(src_aud),
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", bitrate, "-ar", "48000", "-ac", "2",
            "-movflags", "+faststart",
        ]
        if attenuation_db != 0.0:
            cmd.extend(["-af", f"volume={attenuation_db:.2f}dB"])
        cmd.append(str(out_mp4))
        run_cmd(cmd, timeout=600, dry_run=dry_run, check=True)
        if dry_run:
            return {"I": -14.0, "TP": tp_base, "LRA": 0.0}
        return ebur128_measure(ffmpeg_bin, out_mp4)

    eb = do_mux(audio_in, 0.0)
    retries = 0
    for target_tp in retry_targets:
        if dry_run or eb["TP"] <= tp_ceiling:
            break
        retries += 1
        atten = min(-0.5, target_tp - tp_base)
        eb = do_mux(audio_in, atten)

    if not dry_run and eb["TP"] > tp_ceiling:
        raise VskitError("loudness_or_true_peak", f"Post-AAC true peak {eb['TP']} dBFS > {tp_ceiling} after {retries} retries", exit_code=1)

    if not dry_run:
        vp = ffprobe_json(ffprobe_bin, video_in)
        ap = ffprobe_json(ffprobe_bin, out_mp4)
        ast = audio_streams(ap)
        vd = float(vp["streams"][0].get("duration") or vp["format"]["duration"])
        raw_ad = ast[0].get("duration") if ast else None
        if raw_ad is None:
            raise VskitError("mux_audio_duration_missing", "Audio stream missing stream-level duration; cannot verify A/V sync", exit_code=1)
        ad = float(raw_ad)
        if abs(vd - ad) > 0.05:
            raise VskitError("mux_av_duration_mismatch", f"Video stream {vd:.3f}s vs audio stream {ad:.3f}s", exit_code=1)

    return {"post_encode": eb, "tp_retries": retries}


def _verify_media(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    media_path: Path,
    profile: str | None,
    target_lufs: float,
    policy: dict[str, Any],
    meta_path: Path | None,
    credits_path: Path | None,
) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]]]:
    probe = ffprobe_json(ffprobe_bin, media_path)
    astreams = audio_streams(probe)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if len(astreams) != 1 or astreams[0].get("channels") != 2 or str(astreams[0].get("sample_rate")) != "48000":
        errors.append({"code": "audio_stream_invalid", "detail": f"Expected 1x 48000Hz stereo stream, got {astreams!r}"})

    eb = ebur128_measure(ffmpeg_bin, media_path)
    tol_soft = float(policy.get("integrated_tolerance", 0.5))
    tol_hard = float(policy.get("contract_tolerance", 1.0))
    tp_soft = float(policy.get("true_peak_dbtp", -1.5))
    tp_hard = float(policy.get("contract_tp_max", -1.0))

    delta_i = abs(eb["I"] - target_lufs)
    if delta_i > tol_hard:
        errors.append({"code": "loudness_or_true_peak", "detail": f"Integrated LUFS {eb['I']} differs >{tol_hard} from {target_lufs}"})
    elif delta_i > tol_soft:
        warnings.append({"code": "loudness_outside_tight_band", "detail": f"Integrated LUFS {eb['I']} outside +/-{tol_soft}"})

    if eb["TP"] > tp_hard:
        errors.append({"code": "loudness_or_true_peak", "detail": f"True peak {eb['TP']} dBFS > {tp_hard}"})
    elif eb["TP"] > tp_soft:
        warnings.append({"code": "true_peak_tight_margin", "detail": f"True peak {eb['TP']} dBFS > {tp_soft}"})

    meta = load_json(meta_path) if meta_path and meta_path.is_file() else {}
    cr_info: dict[str, Any] = {}
    if credits_path and credits_path.is_file():
        lines = [ln.strip() for ln in credits_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
        cr_info = {"path": credits_path.name, "lines": len(lines)}

    report = {
        "schema": "video-mastering-report/1",
        "targets": {"integrated_lufs": target_lufs, "true_peak_dbtp": tp_soft, "contract_tp_max": tp_hard},
        "post_encode": {"integrated_lufs": eb["I"], "true_peak_dbtp": eb["TP"], "lra": eb["LRA"], "source": media_path.name},
        **({"voice_clean": meta["voice_clean"]} if "voice_clean" in meta else {}),
        **({"segments": meta["segments"]} if "segments" in meta else {}),
        **({"credits": cr_info} if cr_info else {}),
        "pass": len(errors) == 0,
    }
    return report, warnings, errors


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Stage 07 audio mastering tool")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p_run = sub.add_parser("run")
    p_run.add_argument("--voice-audio", type=Path, required=True)
    p_run.add_argument("--master-timeline", type=Path)
    p_run.add_argument("--timeline", type=Path)
    p_run.add_argument("--bgm-plan", type=Path)
    p_run.add_argument("--bgm-pool", type=Path)
    p_run.add_argument("--policy", type=Path)
    p_run.add_argument("--profile", type=str)
    p_run.add_argument("--target-lufs", type=float)
    p_run.add_argument("--out-dir", type=Path, required=True)
    add_common(p_run)

    p_mux = sub.add_parser("mux")
    p_mux.add_argument("--video", type=Path, required=True)
    p_mux.add_argument("--audio", type=Path, required=True)
    p_mux.add_argument("--policy", type=Path)
    p_mux.add_argument("--audio-bitrate", default="320k")
    p_mux.add_argument("--out", type=Path, required=True)
    add_common(p_mux)

    p_ver = sub.add_parser("verify")
    p_ver.add_argument("--media", type=Path, required=True)
    p_ver.add_argument("--profile", type=str)
    p_ver.add_argument("--target-lufs", type=float)
    p_ver.add_argument("--policy", type=Path)
    p_ver.add_argument("--meta", type=Path)
    p_ver.add_argument("--credits", type=Path)
    p_ver.add_argument("--out", type=Path, required=True)
    add_common(p_ver)

    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=True)
        ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=True)
        assert ffmpeg_bin and ffprobe_bin

        policy = load_json(getattr(args, "policy", None) or (SKILL_ROOT / "references" / "mastering-policy.default.json"))
        prof = getattr(args, "profile", None)
        prof_lufs = ((cfg.get("profiles") or {}).get(prof) or {}).get("loudness_target_lufs") if prof else None
        default_lufs = -16.0 if prof == "asf-channel" else float(policy.get("target_lufs", -14.0))
        target_lufs = float(getattr(args, "target_lufs", None) or prof_lufs or default_lufs)

        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        warnings: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        metrics: dict[str, Any] = {}
        ok = True
        exit_code = 0

        if args.command == "run":
            inputs = [artifact_entry("voice_audio", args.voice_audio, base_dir=args.voice_audio.parent)]
            meta = _run_mastering(
                ffmpeg_bin, ffprobe_bin, args.voice_audio, args.master_timeline, args.timeline,
                args.bgm_plan, args.bgm_pool, policy, target_lufs, args.out_dir, args.dry_run,
            )
            if not args.dry_run:
                outputs = [
                    artifact_entry("master_audio", args.out_dir / "master_audio.wav", base_dir=args.out_dir),
                    artifact_entry("voice_clean", args.out_dir / "voice_clean.wav", base_dir=args.out_dir),
                ]
            metrics = {
                "vocal_offset_ms": meta["voice_clean"]["vocal_offset_ms"],
                "vocal_end_ms": meta["voice_clean"]["vocal_end_ms"],
                "target_lufs": target_lufs,
            }

        elif args.command == "mux":
            inputs = [artifact_entry("video", args.video, base_dir=args.video.parent), artifact_entry("audio", args.audio, base_dir=args.audio.parent)]
            metrics = _mux_and_check_tp(
                ffmpeg_bin, ffprobe_bin, args.video, args.audio, args.out,
                bitrate=args.audio_bitrate, policy=policy, dry_run=args.dry_run,
            )
            if not args.dry_run:
                outputs = [artifact_entry("delivery_video", args.out, base_dir=args.out.parent)]

        elif args.command == "verify":
            inputs = [artifact_entry("media", args.media, base_dir=args.media.parent)]
            rep, warnings, errors = _verify_media(
                ffmpeg_bin, ffprobe_bin, args.media, prof, target_lufs, policy, args.meta, args.credits,
            )
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("mastering_report", args.out, base_dir=args.out.parent)]
            metrics = rep["post_encode"]
            ok = rep["pass"]
            exit_code = 0 if ok else 1

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"master {args.command}",
            ok=ok, exit_code=exit_code,
            params={"dry_run": args.dry_run, "target_lufs": target_lufs},
            inputs=inputs, outputs=outputs, metrics=metrics, warnings=warnings, errors=errors,
            tools={"ffmpeg": tool_version(ffmpeg_bin), "ffprobe": tool_version(ffprobe_bin)},
            started_at=started,
        )
        emit_envelope(env, args.report)
        return exit_code
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"master {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
