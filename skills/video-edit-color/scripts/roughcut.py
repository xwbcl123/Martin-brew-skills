#!/usr/bin/env python3
"""Stage 04 roughcut CLI: plan, render, measure."""

from __future__ import annotations

import argparse
import json
import math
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
    count_frames,
    emit_envelope,
    exact_time,
    ffprobe_json,
    frames,
    load_config,
    load_json,
    make_envelope,
    redact_path,
    resolve_tool,
    run_cmd,
    tool_version,
    utc_now_iso,
    video_stream,
)

SKILL_NAME = "video-edit-color"
SKILL_VERSION = "1.0.0"

_SIL_START_RE = re.compile(r"silence_start:\s*([-0-9.]+)")
_SIL_END_RE = re.compile(r"silence_end:\s*([-0-9.]+)\s*\|\s*silence_duration:\s*([-0-9.]+)")


def _detect_silences(ffmpeg_bin: str, media_path: Path, noise_db: float, min_dur: float) -> list[tuple[float, float]]:
    proc = run_cmd(
        [
            ffmpeg_bin, "-nostdin", "-hide_banner", "-v", "info",
            "-i", str(media_path), "-vn",
            "-af", f"silencedetect=noise={noise_db}dB:d={min_dur}",
            "-f", "null", "-",
        ],
        timeout=300,
        check=True,
    )
    out: list[tuple[float, float]] = []
    cur_start: float | None = None
    for line in proc.stderr.splitlines():
        ms = _SIL_START_RE.search(line)
        if ms:
            cur_start = max(0.0, float(ms.group(1)))
            continue
        me = _SIL_END_RE.search(line)
        if me:
            end_v = float(me.group(1))
            dur_v = float(me.group(2))
            st_v = cur_start if cur_start is not None else max(0.0, end_v - dur_v)
            out.append((st_v, end_v))
            cur_start = None
    return out


def _speech_windows(dur_s: float, silences: list[tuple[float, float]]) -> list[tuple[float, float]]:
    windows: list[tuple[float, float]] = []
    cursor = 0.0
    for s_start, s_end in sorted(silences):
        if s_start > cursor + 0.02:
            windows.append((cursor, s_start))
        cursor = max(cursor, s_end)
    if dur_s > cursor + 0.02:
        windows.append((cursor, dur_s))
    return windows or [(0.0, dur_s)]


def _subtract_ranges(spans: list[tuple[float, float]], drops: list[tuple[float, float]]) -> list[tuple[float, float]]:
    res = list(spans)
    for d0, d1 in drops:
        nxt: list[tuple[float, float]] = []
        for a, b in res:
            if d1 <= a or d0 >= b:
                nxt.append((a, b))
            else:
                if a < d0:
                    nxt.append((a, d0))
                if d1 < b:
                    nxt.append((d1, b))
        res = nxt
    return [(a, b) for a, b in res if b - a > 0.05]


def _resolve_media(base_dir: Path, raw_file: str) -> Path:
    p = Path(raw_file)
    return p if p.is_absolute() else (base_dir / p).resolve()


def _plan_roughcut(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    takes_path: Path,
    pass1_dir: Path | None,
    ng_path: Path | None,
    policy: dict[str, Any],
    fps: int,
) -> dict[str, Any]:
    takes_doc = load_json(takes_path)
    if takes_doc.get("schema") != "video-takes/1" or not isinstance(takes_doc.get("takes"), list):
        raise VskitError("invalid_takes", "takes.json must match schema video-takes/1", exit_code=2)
    base_dir = takes_path.parent
    ng_doc = load_json(ng_path) if ng_path else {"schema": "video-ng/1", "exclude": []}

    ng_whole: dict[str, str] = {}
    ng_ranges: dict[str, list[tuple[float, float]]] = {}
    for item in ng_doc.get("exclude", []):
        tid = str(item.get("take", ""))
        reason = str(item.get("reason") or "excluded")
        if "range_s" in item and item["range_s"]:
            r0, r1 = float(item["range_s"][0]), float(item["range_s"][1])
            ng_ranges.setdefault(tid, []).append((r0, r1))
        else:
            ng_whole[tid] = reason

    lead_s = float(policy.get("lead_s", 0.15))
    tail_s = float(policy.get("tail_s", 0.20))
    keep_pause_max = float(policy.get("keep_pause_max_s", 0.35))
    silence_db = float(policy.get("silence_db", -35.0))
    silence_min = float(policy.get("silence_min_s", 0.25))

    segments: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []
    rc_cursor = 0

    for t_item in takes_doc["takes"]:
        tid = str(t_item["id"])
        if tid in ng_whole:
            excluded.append({"take": tid, "reason": ng_whole[tid]})
            continue
        media_p = _resolve_media(base_dir, str(t_item["file"]))
        if not media_p.is_file():
            raise VskitError("take_file_missing", f"Missing raw take: {media_p}", exit_code=2)

        probe = ffprobe_json(ffprobe_bin, media_p, count_frames=False)
        v_stream = video_stream(probe)
        src_fps = float(v_stream["r_frame_rate"].split("/")[0]) / float(v_stream["r_frame_rate"].split("/")[1]) if "/" in str(v_stream["r_frame_rate"]) else float(fps)
        raw_frames = count_frames(ffprobe_bin, media_p)
        dur_s = float(v_stream.get("duration") or probe["format"]["duration"])
        raw_rel = redact_path(media_p, base_dir=base_dir)

        silences = _detect_silences(ffmpeg_bin, media_p, silence_db, silence_min)
        speech_wins = _speech_windows(dur_s, silences)
        take_ng = ng_ranges.get(tid, [])
        if take_ng:
            speech_wins = _subtract_ranges(speech_wins, take_ng)
            excluded.extend({"take": tid, "range_s": [r0, r1], "reason": "ng_range"} for r0, r1 in take_ng)

        def crosses_ng(t_a: float, t_b: float) -> bool:
            return any(r0 < t_b - 1e-6 and r1 > t_a + 1e-6 for r0, r1 in take_ng)

        # Group adjacent windows separated by <= keep_pause_max_s; NEVER bridge across excluded ng_ranges
        grouped: list[dict[str, Any]] = []
        pauses_tightened: list[dict[str, Any]] = []
        for idx, (w0, w1) in enumerate(speech_wins):
            seg_start = max(0.0, w0 - lead_s) if idx == 0 else w0
            seg_end = min(dur_s, w1 + tail_s) if idx == len(speech_wins) - 1 else w1
            if not grouped:
                grouped.append({"s": seg_start, "e": seg_end})
            else:
                prev_end = speech_wins[idx - 1][1]
                gap = w0 - prev_end
                if crosses_ng(prev_end, w0):
                    grouped.append({"s": seg_start, "e": seg_end})
                elif gap <= keep_pause_max:
                    grouped[-1]["e"] = seg_end
                else:
                    extra = keep_pause_max / 2.0
                    grouped[-1]["e"] = min(dur_s, grouped[-1]["e"] + extra)
                    new_s = max(0.0, seg_start - extra)
                    pauses_tightened.append({
                        "at_s": round(prev_end, 3),
                        "from_s": round(gap, 3),
                        "to_s": round(keep_pause_max, 3),
                    })
                    grouped.append({"s": new_s, "e": seg_end})

        p1_note = f"{tid}.json" if pass1_dir and (pass1_dir / f"{tid}.json").is_file() else None
        final_spans: list[tuple[float, float]] = [(g["s"], g["e"]) for g in grouped]
        if take_ng:
            final_spans = _subtract_ranges(final_spans, take_ng)

        for part_idx, (sp_s, sp_e) in enumerate(final_spans):
            # Quantize inward away from excluded NG boundaries so rounded frames never enter ng_ranges
            near_ng_start = any(abs(sp_s - r1) < 1e-6 for _, r1 in take_ng)
            near_ng_end = any(abs(sp_e - r0) < 1e-6 for r0, _ in take_ng)
            src_in = int(math.ceil(sp_s * src_fps - 1e-9)) if near_ng_start else int(round(sp_s * src_fps))
            src_out = int(math.floor(sp_e * src_fps + 1e-9)) if near_ng_end else int(round(sp_e * src_fps))
            for r0, r1 in take_ng:
                ng_f0 = int(math.floor(r0 * src_fps + 1e-9))
                ng_f1 = int(math.ceil(r1 * src_fps - 1e-9))
                if src_in < ng_f1 and src_out > ng_f0:
                    if sp_s >= r1 - 1e-6:
                        src_in = max(src_in, ng_f1)
                    if sp_e <= r0 + 1e-6:
                        src_out = min(src_out, ng_f0)
            src_in = max(0, min(raw_frames, src_in))
            src_out = max(src_in, min(raw_frames, src_out))
            if src_out <= src_in:
                continue
            pic_frames = max(1, frames((src_out - src_in) / src_fps, fps, mode="round"))
            segments.append({
                "take": tid,
                "part": part_idx,
                "file": str(media_p),
                "file_rel": raw_rel,
                "obs_scene": t_item.get("obs_scene", "A-full"),
                "storyboard_beats": t_item.get("storyboard_beats", []),
                "src_fps": round(src_fps, 6),
                "src_in_frame": src_in,
                "src_out_frame": src_out,
                "rc_start_frame": rc_cursor,
                "picture_frames": pic_frames,
                "audio_s": round(pic_frames / fps, 6),
                "pauses_tightened": pauses_tightened if part_idx == 0 else [],
                "pass1_ref": p1_note,
            })
            rc_cursor += pic_frames

    if not segments:
        raise VskitError("empty_timeline", "No active segments left after NG pruning", exit_code=1)

    return {
        "schema": "video-timeline/1",
        "fps": fps,
        "base_dir": str(base_dir),
        "policy": policy,
        "segments": segments,
        "total_frames": rc_cursor,
        "excluded": excluded,
    }


def _render_roughcut(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    timeline: dict[str, Any],
    timeline_dir: Path,
    out_dir: Path,
    *,
    per_take: bool,
    crf: int,
    dry_run: bool,
) -> tuple[Path, list[Path], dict[str, Any]]:
    fps = int(timeline["fps"])
    fade_s = float(timeline.get("policy", {}).get("splice_fade_s", 0.04))
    out_dir.mkdir(parents=True, exist_ok=True)

    seg_clips: list[Path] = []
    take_clips: list[Path] = []
    segs_by_take: dict[str, list[Path]] = {}

    for idx, seg in enumerate(timeline["segments"]):
        src = Path(seg["file"])
        if not src.is_file():
            src = (Path(timeline.get("base_dir") or timeline_dir) / seg["file_rel"]).resolve()
        if not src.is_file():
            raise VskitError("take_file_missing", f"Source media missing: {src}", exit_code=2)

        src_fps_f = float(seg.get("src_fps") or fps)
        t0 = f"{int(seg['src_in_frame']) / src_fps_f:.6f}"
        t1 = f"{int(seg['src_out_frame']) / src_fps_f:.6f}"
        dur_s = seg["picture_frames"] / fps
        clip_path = out_dir / f".seg_{idx:03d}_{seg['take']}.mkv"
        fade_out_st = max(0.0, dur_s - fade_s)
        af = f"atrim=start={t0}:end={t1},asetpts=PTS-STARTPTS,atrim=duration={dur_s:.6f},afade=t=in:st=0:d={fade_s},afade=t=out:st={fade_out_st:.6f}:d={fade_s}"
        vf = f"trim=start_frame={seg['src_in_frame']}:end_frame={seg['src_out_frame']},setpts=PTS-STARTPTS,fps={fps},trim=end_frame={seg['picture_frames']},format=yuv420p"
        argv = [
            ffmpeg_bin, "-y", "-nostdin", "-v", "error",
            "-i", str(src),
            "-vf", vf, "-af", af,
            "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
            "-r", str(fps), "-fps_mode", "cfr", "-frames:v", str(seg["picture_frames"]),
            "-x264-params", "open_gop=0:keyint=30:min-keyint=30",
            "-c:a", "pcm_s24le", "-ar", "48000", "-ac", "2",
            str(clip_path),
        ]
        run_cmd(argv, timeout=600, dry_run=dry_run, check=True)
        seg_clips.append(clip_path)
        segs_by_take.setdefault(seg["take"], []).append(clip_path)

    if per_take and not dry_run:
        for tid, paths in segs_by_take.items():
            t_out = out_dir / f"{tid}.mp4"
            if len(paths) == 1:
                run_cmd([ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(paths[0]), "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", str(t_out)], timeout=300, check=True)
            else:
                clist = out_dir / f".concat_{tid}.txt"
                clist.write_text("".join(f"file '{p.resolve()}'\n" for p in paths), encoding="utf-8")
                run_cmd(
                    [ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(clist), "-c:v", "copy", "-c:a", "aac", "-b:a", "320k", str(t_out)],
                    timeout=300,
                    check=True,
                )
                clist.unlink()
            take_clips.append(t_out)

    rough_out = out_dir / "rough_cut.mp4"
    if not dry_run:
        concat_txt = out_dir / ".concat_all.txt"
        concat_txt.write_text("".join(f"file '{p.resolve()}'\n" for p in seg_clips), encoding="utf-8")
        # Re-encode video cleanly on concat so timestamps and progressive frame stream stay seamless
        inputs: list[str] = []
        filters: list[str] = []
        for i, p in enumerate(seg_clips):
            inputs.extend(["-i", str(p)])
            filters.append(f"[{i}:v:0][{i}:a:0]")
        f_complex = "".join(filters) + f"concat=n={len(seg_clips)}:v=1:a=1[vcat][acat];[vcat]fps={fps},format=yuv420p[vout];[acat]atrim=duration={int(timeline['total_frames']) / fps:.6f}[aout]"
        run_cmd(
            [
                ffmpeg_bin, "-y", "-nostdin", "-v", "error",
                *inputs,
                "-filter_complex", f_complex,
                "-map", "[vout]", "-map", "[aout]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-r", str(fps), "-fps_mode", "cfr", "-frames:v", str(int(timeline["total_frames"])), "-movflags", "+faststart",
                "-c:a", "aac", "-b:a", "320k", "-ar", "48000", "-ac", "2",
                str(rough_out),
            ],
            timeout=600,
            check=True,
        )
        concat_txt.unlink(missing_ok=True)
        for p in seg_clips:
            p.unlink(missing_ok=True)

        measured_total = count_frames(ffprobe_bin, rough_out)
        expected_total = int(timeline["total_frames"])
        metrics = {"expected_frames": expected_total, "measured_frames": measured_total, "segment_count": len(seg_clips)}
    else:
        metrics = {"expected_frames": int(timeline["total_frames"]), "segment_count": len(seg_clips)}

    return rough_out, take_clips, metrics


def _measure_roughcut(ffprobe_bin: str, video_path: Path, timeline: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, str]]]:
    actual_frames = count_frames(ffprobe_bin, video_path)
    expected_frames = int(timeline["total_frames"])
    drift = actual_frames - expected_frames
    errors: list[dict[str, str]] = []
    if drift != 0:
        errors.append({
            "code": "picture_cut_drift",
            "detail": f"Measured picture frames ({actual_frames}) differ from planned ({expected_frames}) by {drift}",
        })
    measured_cuts = [
        {
            "take": s["take"],
            "part": s["part"],
            "planned_start_frame": s["rc_start_frame"],
            "picture_frames": s["picture_frames"],
        }
        for s in timeline["segments"]
    ]
    report = {
        "schema": "video-timeline-report/1",
        "expected_frames": expected_frames,
        "measured_frames": actual_frames,
        "drift_frames": drift,
        "measured_cuts": measured_cuts,
        "pass": drift == 0,
    }
    return report, errors


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Frame-quantized acoustic roughcut tool")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p_plan = sub.add_parser("plan")
    p_plan.add_argument("--takes", type=Path, required=True)
    p_plan.add_argument("--pass1-dir", type=Path)
    p_plan.add_argument("--ng", type=Path)
    p_plan.add_argument("--policy", type=Path)
    p_plan.add_argument("--fps", type=int, default=30)
    p_plan.add_argument("--out", type=Path, required=True)
    add_common(p_plan)

    p_ren = sub.add_parser("render")
    p_ren.add_argument("--timeline", type=Path, required=True)
    p_ren.add_argument("--out-dir", type=Path, required=True)
    p_ren.add_argument("--per-take", action="store_true")
    p_ren.add_argument("--crf", type=int, default=16)
    add_common(p_ren)

    p_mea = sub.add_parser("measure")
    p_mea.add_argument("--video", type=Path, required=True)
    p_mea.add_argument("--timeline", type=Path, required=True)
    p_mea.add_argument("--out", type=Path, required=True)
    add_common(p_mea)

    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=True)
        ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=True)
        assert ffmpeg_bin and ffprobe_bin

        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        errors: list[dict[str, str]] = []
        metrics: dict[str, Any] = {}
        ok = True
        exit_code = 0

        if args.command == "plan":
            policy_p = args.policy or (SKILL_ROOT / "references" / "cut-policy.default.json")
            policy = load_json(policy_p)
            inputs = [artifact_entry("takes", args.takes, base_dir=args.takes.parent)]
            if args.ng:
                inputs.append(artifact_entry("ng", args.ng, base_dir=args.takes.parent))
            tl = _plan_roughcut(ffmpeg_bin, ffprobe_bin, args.takes, args.pass1_dir, args.ng, policy, args.fps)
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(tl, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("timeline", args.out, base_dir=args.out.parent)]
            metrics = {"total_frames": tl["total_frames"], "segments": len(tl["segments"]), "excluded": len(tl["excluded"])}

        elif args.command == "render":
            tl = load_json(args.timeline)
            inputs = [artifact_entry("timeline", args.timeline, base_dir=args.timeline.parent)]
            rough_p, take_ps, metrics = _render_roughcut(
                ffmpeg_bin, ffprobe_bin, tl, args.timeline.parent, args.out_dir,
                per_take=args.per_take, crf=args.crf, dry_run=args.dry_run,
            )
            if not args.dry_run:
                outputs = [artifact_entry("rough_cut", rough_p, base_dir=args.out_dir)]
                for tp in take_ps:
                    outputs.append(artifact_entry("take_clip", tp, base_dir=args.out_dir))

        elif args.command == "measure":
            tl = load_json(args.timeline)
            inputs = [
                artifact_entry("video", args.video, base_dir=args.video.parent),
                artifact_entry("timeline", args.timeline, base_dir=args.timeline.parent),
            ]
            rep, errors = _measure_roughcut(ffprobe_bin, args.video, tl)
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("timeline_report", args.out, base_dir=args.out.parent)]
            metrics = {"expected_frames": rep["expected_frames"], "measured_frames": rep["measured_frames"], "drift_frames": rep["drift_frames"]}
            if errors:
                ok = False
                exit_code = 1

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"roughcut {args.command}",
            ok=ok, exit_code=exit_code,
            params={"dry_run": args.dry_run},
            inputs=inputs, outputs=outputs, metrics=metrics, errors=errors,
            tools={"ffmpeg": tool_version(ffmpeg_bin), "ffprobe": tool_version(ffprobe_bin)},
            started_at=started,
        )
        emit_envelope(env, args.report)
        return exit_code
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"roughcut {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
