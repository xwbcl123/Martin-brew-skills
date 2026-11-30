#!/usr/bin/env python3
"""Stage 05 localized radial soft-mask face brightening color grader (Y-plane maskedmerge)."""

from __future__ import annotations

import argparse
import json
import math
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
    emit_envelope,
    ffprobe_json,
    load_config,
    load_json,
    make_envelope,
    resolve_tool,
    run_cmd,
    tool_version,
    utc_now_iso,
    video_stream,
)

SKILL_NAME = "video-edit-color"
SKILL_VERSION = "1.0.0"


def _parse_roi(roi_str: str | None, scene: str | None, geom_path: Path | None) -> tuple[float, float, float]:
    if roi_str:
        m = roi_str.strip()
        if not m.startswith("circle:"):
            raise VskitError("invalid_roi", "ROI must be circle:CX,CY,R", exit_code=2)
        parts = [float(x) for x in m.split(":", 1)[1].split(",")]
        if len(parts) != 3 or parts[2] <= 0:
            raise VskitError("invalid_roi", "ROI requires circle:CX,CY,R with R > 0", exit_code=2)
        return parts[0], parts[1], parts[2]
    if scene:
        if not geom_path or not geom_path.is_file():
            raise VskitError("geometry_missing", "Provide --geometry FILE when specifying --scene", exit_code=2)
        geom = load_json(geom_path)
        sc = geom.get("scenes", {}).get(scene, {})
        subj = sc.get("subject", {})
        if "circle" not in subj:
            raise VskitError("scene_has_no_circle_roi", f"Scene {scene!r} does not define subject.circle", exit_code=2)
        cx, cy, r = subj["circle"]
        return float(cx), float(cy), float(r)
    raise VskitError("roi_missing", "Specify --roi circle:CX,CY,R or --scene + --geometry", exit_code=2)


def _sample_luma_frames(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    video_path: Path,
    sample_count: int,
    w_an: int,
    h_an: int,
) -> tuple[list[bytes], list[float], int, int]:
    probe = ffprobe_json(ffprobe_bin, video_path, count_frames=False)
    v = video_stream(probe)
    src_w, src_h = int(v["width"]), int(v["height"])
    dur_s = float(v.get("duration") or probe["format"]["duration"])
    timestamps = [round((i + 0.5) * dur_s / sample_count, 3) for i in range(sample_count)]
    frames_bytes: list[bytes] = []
    frame_size = w_an * h_an
    for t in timestamps:
        proc_bin = __import__("subprocess").run(
            [
                ffmpeg_bin, "-nostdin", "-v", "error",
                "-ss", f"{t:.3f}", "-i", str(video_path),
                "-frames:v", "1", "-vf", f"scale={w_an}:{h_an},format=gray",
                "-f", "rawvideo", "pipe:1",
            ],
            capture_output=True,
            timeout=60,
            check=True,
        )
        if len(proc_bin.stdout) >= frame_size:
            frames_bytes.append(proc_bin.stdout[:frame_size])
    if not frames_bytes:
        raise VskitError("luma_sample_failed", f"Could not extract grayscale frames from {video_path}", exit_code=1)
    return frames_bytes, timestamps, src_w, src_h


def _roi_bg_indices(
    w_an: int,
    h_an: int,
    src_w: int,
    src_h: int,
    cx: float,
    cy: float,
    r: float,
    feather_ratio: float,
) -> tuple[list[int], list[int]]:
    sx = w_an / src_w
    sy = h_an / src_h
    acx, acy, ar = cx * sx, cy * sy, r * ((sx + sy) / 2.0)
    r_inner = ar * max(0.2, 1.0 - feather_ratio)
    r_outer = ar * (1.0 + feather_ratio)
    roi_idx: list[int] = []
    bg_idx: list[int] = []
    for y in range(h_an):
        dy2 = (y - acy) ** 2
        row = y * w_an
        for x in range(w_an):
            d = math.sqrt((x - acx) ** 2 + dy2)
            if d <= r_inner:
                roi_idx.append(row + x)
            elif d >= r_outer:
                bg_idx.append(row + x)
    if not roi_idx or not bg_idx:
        raise VskitError("degenerate_roi", "ROI or background region contains zero pixels", exit_code=2)
    return roi_idx, bg_idx


def _apply_eq_y(y: int, gamma: float, brightness: float) -> float:
    # Matches FFmpeg eq filter brightness + gamma transform cleanly in [0, 255]
    # FFmpeg eq applies: val_norm^(1/gamma) when lowering? Verified on FFmpeg 8.1.1: gamma=1.25 brightens 128->147 => val^(1/gamma).
    v = max(0.0, min(1.0, (y / 255.0)))
    lifted = math.pow(v, 1.0 / gamma) + brightness
    return max(0.0, min(255.0, lifted * 255.0))


def _luma_stats(frames_bytes: list[bytes], roi_idx: list[int], bg_idx: list[int], gamma: float = 1.0, brightness: float = 0.0) -> dict[str, Any]:
    lut = [y if (gamma == 1.0 and brightness == 0.0) else _apply_eq_y(y, gamma, brightness) for y in range(256)]
    face_means: list[float] = []
    bg_means: list[float] = []
    bg_p90s: list[float] = []
    bg_clip_fracs: list[float] = []

    for buf in frames_bytes:
        f_vals = [lut[buf[i]] for i in roi_idx]
        b_vals = [float(buf[i]) for i in bg_idx]
        face_means.append(sum(f_vals) / len(f_vals))
        bg_means.append(sum(b_vals) / len(b_vals))
        sb = sorted(b_vals)
        bg_p90s.append(sb[min(len(sb) - 1, int(0.90 * len(sb)))])
        bg_clip_fracs.append(sum(1 for v in b_vals if v >= 250.0) / len(b_vals))

    return {
        "face_mean": round(sum(face_means) / len(face_means), 3),
        "bg_mean": round(sum(bg_means) / len(bg_means), 3),
        "bg_p90": round(sum(bg_p90s) / len(bg_p90s), 3),
        "bg_clip_frac": round(sum(bg_clip_fracs) / len(bg_clip_fracs), 6),
        "per_frame_face": [round(x, 2) for x in face_means],
        "per_frame_bg": [round(x, 2) for x in bg_means],
    }


def _solve_grade(frames_bytes: list[bytes], roi_idx: list[int], policy: dict[str, Any]) -> tuple[float, float, float]:
    t_lo, t_hi = policy.get("face_target_mean", [150.0, 162.0])
    target_mid = (float(t_lo) + float(t_hi)) / 2.0
    g_min = float(policy.get("min_gamma", 1.0))
    g_max = float(policy.get("max_gamma", 1.85))
    b_max = float(policy.get("max_brightness", 0.08))

    cur = _luma_stats(frames_bytes, roi_idx, [0], gamma=1.0, brightness=0.0)["face_mean"]
    if cur >= target_mid:
        return 1.0, 0.0, cur

    lo, hi = g_min, g_max
    for _ in range(24):
        mid = (lo + hi) / 2.0
        est = _luma_stats(frames_bytes, roi_idx, [0], gamma=mid, brightness=0.0)["face_mean"]
        if est < target_mid:
            lo = mid
        else:
            hi = mid
    gamma = round((lo + hi) / 2.0, 4)
    est_face = _luma_stats(frames_bytes, roi_idx, [0], gamma=gamma, brightness=0.0)["face_mean"]

    brightness = 0.0
    if est_face < float(t_lo) and b_max > 0:
        blo, bhi = 0.0, b_max
        for _ in range(20):
            bmid = (blo + bhi) / 2.0
            best = _luma_stats(frames_bytes, roi_idx, [0], gamma=gamma, brightness=bmid)["face_mean"]
            if best < target_mid:
                blo = bmid
            else:
                bhi = bmid
        brightness = round((blo + bhi) / 2.0, 4)
        est_face = _luma_stats(frames_bytes, roi_idx, [0], gamma=gamma, brightness=brightness)["face_mean"]

    return gamma, brightness, round(est_face, 3)


def _mask_expr(cx: float, cy: float, r: float, feather_ratio: float) -> str:
    feather_px = max(4.0, r * feather_ratio)
    return f"clip(({r:.2f}-hypot(X-{cx:.2f},Y-{cy:.2f}))/{feather_px:.2f},0,1)*255"


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Localized radial soft-mask face-brightening color grader")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p_an = sub.add_parser("analyze")
    p_an.add_argument("--video", type=Path, required=True)
    p_an.add_argument("--roi", type=str)
    p_an.add_argument("--scene", type=str)
    p_an.add_argument("--geometry", type=Path)
    p_an.add_argument("--policy", type=Path)
    p_an.add_argument("--samples", type=int)
    p_an.add_argument("--out", type=Path, required=True)
    add_common(p_an)

    p_ap = sub.add_parser("apply")
    p_ap.add_argument("--video", type=Path, required=True)
    p_ap.add_argument("--plan", type=Path, required=True)
    p_ap.add_argument("--crf", type=int, default=16)
    p_ap.add_argument("--out", type=Path, required=True)
    add_common(p_ap)

    p_qc = sub.add_parser("qc")
    p_qc.add_argument("--before", type=Path, required=True)
    p_qc.add_argument("--after", type=Path, required=True)
    p_qc.add_argument("--plan", type=Path, required=True)
    p_qc.add_argument("--out", type=Path, required=True)
    add_common(p_qc)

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

        if args.command == "analyze":
            policy = load_json(args.policy or (SKILL_ROOT / "references" / "grade-policy.default.json"))
            cx, cy, r = _parse_roi(args.roi, args.scene, args.geometry)
            samples = int(args.samples or policy.get("sample_frames", 8))
            w_an, h_an = [int(x) for x in policy.get("analysis_size", [480, 270])]
            frames_bytes, timestamps, src_w, src_h = _sample_luma_frames(ffmpeg_bin, ffprobe_bin, args.video, samples, w_an, h_an)
            feather = float(policy.get("feather_ratio", 0.18))
            roi_idx, bg_idx = _roi_bg_indices(w_an, h_an, src_w, src_h, cx, cy, r, feather)
            base_stats = _luma_stats(frames_bytes, roi_idx, bg_idx)
            gamma, brightness, est_face = _solve_grade(frames_bytes, roi_idx, policy)
            plan = {
                "schema": "video-grade-plan/1",
                "roi": {"type": "circle", "cx": cx, "cy": cy, "r": r, "feather_ratio": feather},
                "source_size": [src_w, src_h],
                "policy": policy,
                "params": {"gamma": gamma, "brightness": brightness},
                "predicted": {"face_mean_before": base_stats["face_mean"], "face_mean_after": est_face, "bg_mean": base_stats["bg_mean"]},
                "sample_timestamps_s": timestamps,
            }
            inputs = [artifact_entry("video", args.video, base_dir=args.video.parent)]
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("grade_plan", args.out, base_dir=args.out.parent)]
            metrics = {"gamma": gamma, "brightness": brightness, "face_mean_before": base_stats["face_mean"], "predicted_face_mean_after": est_face}

        elif args.command == "apply":
            plan = load_json(args.plan)
            probe = ffprobe_json(ffprobe_bin, args.video, count_frames=False)
            v = video_stream(probe)
            fps = int(round(float(v["r_frame_rate"].split("/")[0]) / float(v["r_frame_rate"].split("/")[1]))) if "/" in str(v["r_frame_rate"]) else 30
            src_w, src_h = int(v["width"]), int(v["height"])
            roi = plan["roi"]
            gamma = float(plan["params"]["gamma"])
            brightness = float(plan["params"].get("brightness", 0.0))
            args.out.parent.mkdir(parents=True, exist_ok=True)
            expr = _mask_expr(float(roi["cx"]), float(roi["cy"]), float(roi["r"]), float(roi.get("feather_ratio", 0.18)))
            # Generate 1-frame radial soft mask inside yuv420p (cb=128, cr=128) and merge ONLY Y plane (planes=1)
            # Avoids pc-to-tv 0->16 scaling drift of PNG gray masks so masked-out background stays untouched.
            fc = (
                f"color=c=black:s={src_w}x{src_h}:r={fps}:d=1,format=yuv420p,"
                f"geq=lum='{expr}':cb='128':cr='128'[mask];"
                f"[0:v]split[orig][lift_in];"
                f"[lift_in]eq=gamma={gamma}:brightness={brightness}:contrast=1.0[lifted];"
                f"[orig][lifted][mask]maskedmerge=planes=1[vout]"
            )
            run_cmd(
                [
                    ffmpeg_bin, "-y", "-nostdin", "-v", "error",
                    "-i", str(args.video),
                    "-filter_complex", fc,
                    "-map", "[vout]", "-map", "0:a?",
                    "-c:v", "libx264", "-preset", "veryfast", "-crf", str(args.crf), "-pix_fmt", "yuv420p",
                    "-r", str(fps), "-fps_mode", "cfr", "-movflags", "+faststart",
                    "-c:a", "copy", str(args.out),
                ],
                timeout=600,
                dry_run=args.dry_run,
                check=True,
            )
            inputs = [artifact_entry("video", args.video, base_dir=args.video.parent), artifact_entry("grade_plan", args.plan, base_dir=args.plan.parent)]
            if not args.dry_run:
                outputs = [artifact_entry("graded_video", args.out, base_dir=args.out.parent)]
            metrics = {"gamma": gamma, "brightness": brightness}

        elif args.command == "qc":
            plan = load_json(args.plan)
            policy = plan["policy"]
            qc_cfg = policy["qc"]
            w_an, h_an = [int(x) for x in policy.get("analysis_size", [480, 270])]
            samples = int(policy.get("sample_frames", 8))
            roi = plan["roi"]
            before_bytes, _, src_w, src_h = _sample_luma_frames(ffmpeg_bin, ffprobe_bin, args.before, samples, w_an, h_an)
            after_bytes, timestamps, _, _ = _sample_luma_frames(ffmpeg_bin, ffprobe_bin, args.after, samples, w_an, h_an)
            roi_idx, bg_idx = _roi_bg_indices(w_an, h_an, src_w, src_h, float(roi["cx"]), float(roi["cy"]), float(roi["r"]), float(roi.get("feather_ratio", 0.18)))
            st_b = _luma_stats(before_bytes, roi_idx, bg_idx)
            st_a = _luma_stats(after_bytes, roi_idx, bg_idx)

            face_lift = st_a["face_mean"] - st_b["face_mean"]
            bg_mean_drift = st_a["bg_mean"] - st_b["bg_mean"]
            bg_p90_drift = st_a["bg_p90"] - st_b["bg_p90"]
            bg_clip_inc = st_a["bg_clip_frac"] - st_b["bg_clip_frac"]

            t_lo, t_hi = policy.get("face_target_mean", [150.0, 162.0])
            if not (float(t_lo) - 2.0 <= st_a["face_mean"] <= float(t_hi) + 5.0):
                errors.append({"code": "grade_face_out_of_target", "detail": f"face_mean_after={st_a['face_mean']} outside [{t_lo}, {t_hi}]"})
            if face_lift < float(qc_cfg.get("face_mean_min_lift", 12.0)):
                errors.append({"code": "grade_insufficient_lift", "detail": f"face_lift={face_lift:.2f} < {qc_cfg['face_mean_min_lift']}"})
            if abs(bg_mean_drift) > float(qc_cfg.get("bg_mean_max_drift", 2.0)):
                errors.append({"code": "grade_bg_mean_drift", "detail": f"bg_mean_drift={bg_mean_drift:.3f}"})
            if abs(bg_p90_drift) > float(qc_cfg.get("bg_p90_max_drift", 2.0)):
                errors.append({"code": "grade_bg_p90_drift", "detail": f"bg_p90_drift={bg_p90_drift:.3f}"})
            if bg_clip_inc > float(qc_cfg.get("bg_clip_frac_max_increase", 0.005)):
                errors.append({"code": "grade_bg_clip_increase", "detail": f"bg_clip_frac_increase={bg_clip_inc:.5f}"})

            ok = len(errors) == 0
            exit_code = 0 if ok else 1
            rep = {
                "schema": "video-grade-report/1",
                "roi": roi,
                "summary": {
                    "face_mean_before": st_b["face_mean"],
                    "face_mean_after": st_a["face_mean"],
                    "face_lift": round(face_lift, 3),
                    "bg_mean_before": st_b["bg_mean"],
                    "bg_mean_after": st_a["bg_mean"],
                    "bg_mean_drift": round(bg_mean_drift, 3),
                    "bg_p90_drift": round(bg_p90_drift, 3),
                    "bg_clip_frac_increase": round(bg_clip_inc, 6),
                },
                "timestamps_s": timestamps,
                "pass": ok,
            }
            inputs = [artifact_entry("before", args.before, base_dir=args.before.parent), artifact_entry("after", args.after, base_dir=args.after.parent)]
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(rep, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("grade_report", args.out, base_dir=args.out.parent)]
            metrics = rep["summary"]

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"grade {args.command}",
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
            SKILL_NAME, SKILL_VERSION, f"grade {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
