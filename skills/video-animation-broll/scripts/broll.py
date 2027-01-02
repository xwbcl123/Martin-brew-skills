#!/usr/bin/env python3
"""Stage 06 B-roll validator, safe-zone checker, Gate 1 lock, compositor, and gflow planner."""

from __future__ import annotations

import argparse
import json
import math
import subprocess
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
    count_frames,
    emit_envelope,
    exact_time,
    ffprobe_json,
    load_config,
    load_json,
    make_envelope,
    parse_fraction,
    resolve_tool,
    run_cmd,
    sha_file,
    tool_version,
    utc_now_iso,
    video_stream,
)

SKILL_NAME = "video-animation-broll"
SKILL_VERSION = "1.0.0"

ALLOWED_ALPHA_FMTS = frozenset({"yuva444p10le", "yuva444p12le", "yuva420p", "rgba", "rgba64le"})


def _resolve_slice_file(manifest_dir: Path, raw: str) -> Path:
    p = Path(raw)
    return p if p.is_absolute() else (manifest_dir / p).resolve()


def _decoder_args(v: dict[str, Any]) -> list[str]:
    """Input options placed before -i: ffmpeg's native VP9 decoder silently drops the alpha plane."""
    return ["-c:v", "libvpx-vp9"] if v.get("codec_name") == "vp9" else []


def _is_vp9_alpha(v: dict[str, Any]) -> bool:
    tags = {str(k).lower(): str(val) for k, val in (v.get("tags") or {}).items()}
    return v.get("codec_name") == "vp9" and tags.get("alpha_mode") == "1"


def _sample_alpha_frames(ffmpeg_bin: str, media_path: Path, dur_s: float, samples: int, w: int, h: int, decoder: list[str] | None = None) -> list[bytes]:
    out: list[bytes] = []
    frame_bytes = w * h
    for i in range(max(1, samples)):
        t = (i + 0.5) * dur_s / max(1, samples)
        proc = subprocess.run(
            [
                ffmpeg_bin, "-nostdin", "-v", "error",
                "-ss", f"{t:.3f}", *(decoder or []), "-i", str(media_path),
                "-frames:v", "1", "-vf", "alphaextract,format=gray",
                "-f", "rawvideo", "pipe:1",
            ],
            capture_output=True,
            timeout=60,
            check=True,
        )
        if len(proc.stdout) >= frame_bytes:
            out.append(proc.stdout[:frame_bytes])
    return out


def _validate_manifest(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    manifest_path: Path,
    timeline_path: Path | None,
    *,
    dry_run: bool,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    manifest = load_json(manifest_path)
    base_dir = manifest_path.parent
    canvas = manifest.get("canvas") or {"w": 1920, "h": 1080, "fps": 30}
    cw, ch, cfps = int(canvas["w"]), int(canvas["h"]), int(canvas["fps"])

    tl_take_frames: dict[str, int] = {}
    if timeline_path:
        tl = load_json(timeline_path)
        for seg in tl.get("segments", []):
            tl_take_frames[seg["take"]] = tl_take_frames.get(seg["take"], 0) + int(seg["picture_frames"])

    errors: list[dict[str, str]] = []
    validated = 0
    for sl in manifest.get("slices", []):
        sid = str(sl["id"])
        fpath = _resolve_slice_file(base_dir, sl["file"])
        if not fpath.is_file():
            errors.append({"code": "slice_file_missing", "detail": f"Slice {sid} missing: {fpath}"})
            continue
        actual_sha = sha_file(fpath)
        if sl.get("first_30s_locked") and sl.get("sha256") and sl["sha256"] != actual_sha:
            errors.append({"code": "locked_slice_changed", "detail": f"Locked slice {sid} sha changed"})
            continue

        probe = ffprobe_json(ffprobe_bin, fpath, count_frames=False)
        v = video_stream(probe)
        if not sl.get("allow_audio") and audio_streams(probe):
            errors.append({"code": "unexpected_audio", "detail": f"Slice {sid} unexpectedly contains audio"})

        w, h = int(v["width"]), int(v["height"])
        kind = sl["kind"]
        if kind in ("overlay_alpha", "fullframe") and (w != cw or h != ch):
            errors.append({"code": "resolution_mismatch", "detail": f"Slice {sid} {w}x{h} != {cw}x{ch}"})
        if kind == "overlay_composite" and (w > cw or h > ch):
            errors.append({"code": "resolution_exceeds_canvas", "detail": f"Slice {sid} {w}x{h} > {cw}x{ch}"})

        avg_r = parse_fraction(v["avg_frame_rate"])
        r_r = parse_fraction(v["r_frame_rate"])
        if avg_r != cfps or avg_r != r_r:
            errors.append({"code": "fps_mismatch", "detail": f"Slice {sid} fps {avg_r}/{r_r} != {cfps}"})

        actual_frames = count_frames(ffprobe_bin, fpath)
        expected = int(sl["expected_frames"])
        if actual_frames != expected:
            errors.append({"code": "frame_count_mismatch", "detail": f"Slice {sid} has {actual_frames} frames, expected {expected}"})

        t_ref = sl.get("take_ref")
        if t_ref and t_ref in tl_take_frames and actual_frames != tl_take_frames[t_ref]:
            errors.append({"code": "timeline_take_mismatch", "detail": f"Slice {sid} ({actual_frames}f) != take {t_ref} ({tl_take_frames[t_ref]}f)"})

        codec = v.get("codec_name")
        pix = v.get("pix_fmt", "")
        if kind == "overlay_alpha":
            if not (codec == "prores" and pix in ALLOWED_ALPHA_FMTS) and not _is_vp9_alpha(v):
                errors.append({"code": "alpha_codec_mismatch", "detail": f"Slice {sid} expects ProRes 4444 or VP9 alpha, got {codec}/{pix}"})
            else:
                dur_s = float(v.get("duration") or probe["format"]["duration"])
                abufs = _sample_alpha_frames(ffmpeg_bin, fpath, dur_s, 4, w, h, _decoder_args(v))
                has_trans = any(min(b) < 240 for b in abufs)
                has_opaque = any(max(b) > 15 for b in abufs)
                if not has_trans:
                    errors.append({"code": "alpha_absent", "detail": f"Slice {sid} has no transparent pixels"})
                elif not has_opaque:
                    errors.append({"code": "alpha_empty_canvas", "detail": f"Slice {sid} is completely transparent"})
        elif kind in ("overlay_composite", "fullframe"):
            if codec not in ("h264", "hevc", "av1"):
                errors.append({"code": "composite_codec_mismatch", "detail": f"Slice {sid} unexpected codec {codec}"})

        if not errors or not any(e["detail"].startswith(f"Slice {sid} ") for e in errors):
            sl["sha256"] = actual_sha
            validated += 1

    if not errors and not dry_run:
        atomic_write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return errors, {"validated_slices": validated, "total_slices": len(manifest.get("slices", []))}


def _rect_intersect(a: tuple[int, int, int, int], b: list[int]) -> bool:
    ax0, ay0, ax1, ay1 = a
    bx, by, bw, bh = b
    return not (ax1 < bx or ax0 > bx + bw - 1 or ay1 < by or ay0 > by + bh - 1)


def _check_safezone(ffmpeg_bin: str, ffprobe_bin: str, manifest_path: Path, geom_path: Path, samples: int) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, Any]]:
    manifest = load_json(manifest_path)
    geom = load_json(geom_path)
    cap_band = geom.get("caption_band", {})
    base_dir = manifest_path.parent
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    checked = 0

    for sl in manifest.get("slices", []):
        if sl["kind"] != "overlay_alpha":
            continue
        sid = str(sl["id"])
        sz = sl.get("safe_zone") or {}
        mode = sz.get("mode", "contain")
        fpath = _resolve_slice_file(base_dir, sl["file"])
        probe = ffprobe_json(ffprobe_bin, fpath, count_frames=False)
        v = video_stream(probe)
        w, h = int(v["width"]), int(v["height"])
        dur_s = float(v.get("duration") or probe["format"]["duration"])
        abufs = _sample_alpha_frames(ffmpeg_bin, fpath, dur_s, samples, w, h, _decoder_args(v))
        checked += 1

        if mode == "contain":
            min_x, min_y, max_x, max_y = w, h, -1, -1
            for buf in abufs:
                for y in range(0, h, 4):
                    row = y * w
                    for x in range(0, w, 4):
                        if buf[row + x] > 8:
                            if x < min_x: min_x = x
                            if x > max_x: max_x = x
                            if y < min_y: min_y = y
                            if y > max_y: max_y = y
            if max_x >= 0:
                bbox = (min_x, min_y, max_x, max_y)
                rects = sz.get("rects") or []
                in_safe = any(
                    r[0] <= bbox[0] and r[1] <= bbox[1] and bbox[2] <= r[0] + r[2] and bbox[3] <= r[1] + r[3]
                    for r in rects
                )
                if rects and not in_safe:
                    errors.append({"code": "safe_zone_violation", "detail": f"Slice {sid} bbox {bbox} outside safe rects {rects}"})
                for av in sz.get("avoid") or []:
                    if _rect_intersect(bbox, av):
                        errors.append({"code": "safe_zone_violation", "detail": f"Slice {sid} bbox {bbox} overlaps avoid box {av}"})
                if sz.get("caption_band_free") and "y0" in cap_band and max_y >= int(cap_band["y0"]):
                    warnings.append({"code": "caption_band_overlap", "detail": f"Slice {sid} alpha reaches y={max_y} >= {cap_band['y0']}"})
        elif mode == "full_bleed_with_hole":
            hole = (sz.get("hole") or {}).get("circle")
            if hole:
                hx, hy, hr = float(hole[0]), float(hole[1]), float(hole[2])
                vals: list[int] = []
                for buf in abufs:
                    for y in range(max(0, int(hy - hr)), min(h, int(hy + hr)), 4):
                        row = y * w
                        for x in range(max(0, int(hx - hr)), min(w, int(hx + hr)), 4):
                            if math.hypot(x - hx, y - hy) <= hr * 0.9:
                                vals.append(buf[row + x])
                if vals and (sum(vals) / len(vals)) >= 2.0:
                    errors.append({"code": "safe_zone_violation", "detail": f"Slice {sid} hole alpha mean {(sum(vals)/len(vals)):.2f} >= 2"})

    return errors, warnings, {"checked_alpha_slices": checked}


def _lock_manifest(manifest_path: Path, storyboard_path: Path, *, unlock: bool, reason: str | None, dry_run: bool) -> tuple[list[dict[str, str]], dict[str, Any]]:
    manifest = load_json(manifest_path)
    sb = load_json(storyboard_path)
    first30_beats = {b["id"] for b in sb.get("beats", []) if float(b.get("t_start_s", 0)) < 30.0}
    errors: list[dict[str, str]] = []
    locked_ids: list[str] = []

    if unlock:
        if not reason:
            raise VskitError("unlock_reason_required", "--unlock requires --reason TEXT", exit_code=2)
        for sl in manifest.get("slices", []):
            if sl.get("first_30s_locked"):
                sl["first_30s_locked"] = False
                sl["unlock_reason"] = reason
        if not dry_run:
            atomic_write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
        return errors, {"unlocked": True, "reason": reason}

    for sl in manifest.get("slices", []):
        if sl.get("first_30s") or sl.get("storyboard_beat") in first30_beats:
            if not sl.get("sha256"):
                errors.append({"code": "slice_unvalidated", "detail": f"First-30s slice {sl['id']} must be validated before lock"})
                continue
            sl["first_30s"] = True
            sl["first_30s_locked"] = True
            locked_ids.append(sl["id"])
    if not errors and not dry_run:
        atomic_write_text(manifest_path, json.dumps(manifest, ensure_ascii=False, indent=2) + "\n")
    return errors, {"locked_slices": locked_ids}


def _composite(
    ffmpeg_bin: str,
    ffprobe_bin: str,
    base_video: Path,
    manifest_path: Path,
    out_video: Path,
    timeline_out: Path,
    crf: int,
    dry_run: bool,
) -> dict[str, Any]:
    manifest = load_json(manifest_path)
    base_dir = manifest_path.parent
    fps = int((manifest.get("canvas") or {}).get("fps", 30))
    out_video.parent.mkdir(parents=True, exist_ok=True)

    # First apply overlay slices onto base_video if present
    overlays = [s for s in manifest.get("slices", []) if s["kind"] in ("overlay_alpha", "overlay_composite")]
    base_frames = count_frames(ffprobe_bin, base_video) if base_video.is_file() else 0

    working_base = base_video
    temp_overlaid: Path | None = None
    overlay_records: list[dict[str, Any]] = []
    if overlays:
        temp_overlaid = out_video.parent / f".{out_video.stem}_overlaid.mp4"
        inputs = ["-i", str(base_video)]
        fc_parts: list[str] = []
        cur = "[0:v]"
        for i, sl in enumerate(overlays, start=1):
            fpath = _resolve_slice_file(base_dir, sl["file"])
            actual_sha = sha_file(fpath)
            if sl.get("first_30s_locked") and sl.get("sha256") and actual_sha != sl["sha256"]:
                raise VskitError("locked_slice_changed", f"Locked slice {sl['id']} modified before composite", exit_code=1)
            sf = int((sl.get("insert") or {}).get("start_frame", 0))
            n_frames = int(sl["expected_frames"])
            ef = sf + n_frames - 1
            decoder = _decoder_args(video_stream(ffprobe_json(ffprobe_bin, fpath, count_frames=False)))
            inputs.extend(["-itsoffset", exact_time(sf, fps), *decoder, "-i", str(fpath)])
            pos = sl.get("position") or {"x": 0, "y": 0}
            nxt = f"[v{i}]" if i < len(overlays) else "[vout]"
            fc_parts.append(
                f"{cur}[{i}:v]overlay=x={int(pos['x'])}:y={int(pos['y'])}:format=auto:eof_action=pass:enable='between(n,{sf},{ef})'{nxt}"
            )
            cur = nxt
            overlay_records.append({"id": sl["id"], "base_start_frame": sf, "frames": n_frames, "sha256": actual_sha})

        run_cmd(
            [
                ffmpeg_bin, "-y", "-nostdin", "-v", "error",
                *inputs, "-filter_complex", ";".join(fc_parts),
                "-map", "[vout]", "-map", "0:a?",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-r", str(fps), "-fps_mode", "cfr", "-c:a", "copy",
                str(temp_overlaid),
            ],
            timeout=600,
            dry_run=dry_run,
            check=True,
        )
        working_base = temp_overlaid

    # Prepend / append fullframe clips
    full_map = {s["id"]: s for s in manifest.get("slices", []) if s["kind"] == "fullframe"}
    prog = manifest.get("program") or {}
    prepend_ids = list(prog.get("prepend") or [])
    append_ids = list(prog.get("append") or [])

    segments_seq: list[tuple[str, str, Path, int]] = []
    program_offset_frames = 0
    for pid in prepend_ids:
        sl = full_map[pid]
        fp = _resolve_slice_file(base_dir, sl["file"])
        if sl.get("first_30s_locked") and sl.get("sha256") and sha_file(fp) != sl["sha256"]:
            raise VskitError("locked_slice_changed", f"Locked fullframe slice {pid} modified before composite", exit_code=1)
        nf = int(sl["expected_frames"])
        segments_seq.append(("fullframe", pid, fp, nf))
        program_offset_frames += nf
    segments_seq.append(("base", "base", working_base, base_frames))
    for aid in append_ids:
        sl = full_map[aid]
        fp = _resolve_slice_file(base_dir, sl["file"])
        if sl.get("first_30s_locked") and sl.get("sha256") and sha_file(fp) != sl["sha256"]:
            raise VskitError("locked_slice_changed", f"Locked fullframe slice {aid} modified before composite", exit_code=1)
        nf = int(sl["expected_frames"])
        segments_seq.append(("fullframe", aid, fp, nf))

    if len(segments_seq) == 1:
        if not dry_run:
            if working_base != out_video:
                out_video.write_bytes(working_base.read_bytes())
    else:
        c_inputs: list[str] = []
        c_filt: list[str] = []
        for idx, (kind, _, fp, _) in enumerate(segments_seq):
            c_inputs.extend(["-i", str(fp)])
            c_filt.append(f"[{idx}:v:0]fps={fps},format=yuv420p,setpts=PTS-STARTPTS[cv{idx}]")
        concat_v = "".join(f"[cv{i}]" for i in range(len(segments_seq))) + f"concat=n={len(segments_seq)}:v=1:a=0[vout]"
        # Note: composite outputs video stream cleanly (stage 07 mastering builds & muxes mixed program audio)
        run_cmd(
            [
                ffmpeg_bin, "-y", "-nostdin", "-v", "error",
                *c_inputs, "-filter_complex", ";".join([*c_filt, concat_v]),
                "-map", "[vout]",
                "-c:v", "libx264", "-preset", "veryfast", "-crf", str(crf), "-pix_fmt", "yuv420p",
                "-r", str(fps), "-fps_mode", "cfr", "-movflags", "+faststart",
                str(out_video),
            ],
            timeout=600,
            dry_run=dry_run,
            check=True,
        )

    if not dry_run and temp_overlaid and temp_overlaid.exists():
        temp_overlaid.unlink()

    prog_cursor = 0
    tl_segs = []
    for kind, sid, _, nf in segments_seq:
        tl_segs.append({"kind": kind, "id": sid, "program_start_frame": prog_cursor, "frames": nf})
        prog_cursor += nf
    for ov in overlay_records:
        ov["program_start_frame"] = ov["base_start_frame"] + program_offset_frames

    master_tl = {
        "schema": "video-master-timeline/1",
        "fps": fps,
        "program_offset_frames": program_offset_frames,
        "program_frames": prog_cursor,
        "segments": tl_segs,
        "overlays": overlay_records,
    }
    if not dry_run:
        atomic_write_text(timeline_out, json.dumps(master_tl, ensure_ascii=False, indent=2) + "\n")
    return {"program_offset_frames": program_offset_frames, "program_frames": prog_cursor, "overlays": len(overlay_records)}


# Verified 2027-01-02 with gflow-cli 0.126.0 (older releases cannot generate on flow.google.com).
GFLOW_DEFAULT_MODEL = "veo-lite"


def _gflow_plan(
    cfg: dict[str, Any],
    prompt_file: Path,
    kind: str,
    max_credits: int | None,
    aspect: str,
    model: str | None,
    out_path: Path,
    execute: bool,
    approve_cap: int | None,
    gflow_cli: str | None,
    dry_run: bool = False,
) -> tuple[bool, int, dict[str, Any], list[dict[str, str]]]:
    if max_credits is None or max_credits <= 0:
        raise VskitError("max_credits_required", "--max-credits N (>0) is mandatory for generative routing", exit_code=2)
    prompt_text = prompt_file.read_text(encoding="utf-8").strip()
    if not prompt_text:
        raise VskitError("empty_prompt", "Prompt file is empty", exit_code=2)

    if kind == "music":
        req = {
            "schema": "video-gflow-request/1",
            "kind": "music",
            "route": "ego-browser-hitl",
            "target_url": "https://www.flowmusic.app/",
            "max_credits": max_credits,
            "prompt": prompt_text,
            "hitl_required": True,
        }
        if not dry_run:
            atomic_write_text(out_path, json.dumps(req, ensure_ascii=False, indent=2) + "\n")
        return False, 4, req, [{"code": "hitl_browser_required", "detail": "Music generation routes to flowmusic.app via ego-browser HITL"}]

    cmd_args = ["t2v", prompt_text, "--aspect", aspect, "--max-credits", str(max_credits), "--out-dir", str(out_path.parent / "gflow_out")]
    cmd_args.extend(["--model", model or GFLOW_DEFAULT_MODEL])

    req = {
        "schema": "video-gflow-request/1",
        "kind": "video",
        "route": "gflow-cli",
        "argv": ["gflow", "video", *cmd_args],
        "max_credits": max_credits,
        "approved_cap": approve_cap,
        "executed": False,
    }

    if not execute or dry_run:
        if not dry_run:
            atomic_write_text(out_path, json.dumps(req, ensure_ascii=False, indent=2) + "\n")
        return True, 0, req, []

    if approve_cap is None or approve_cap != max_credits:
        atomic_write_text(out_path, json.dumps(req, ensure_ascii=False, indent=2) + "\n")
        return False, 4, req, [{"code": "credit_approval_required", "detail": "--execute requires matching --approve-credit-cap N from human"}]

    gflow_bin = resolve_tool("gflow", gflow_cli, cfg, required=True)
    assert gflow_bin
    proc = subprocess.run([gflow_bin, "video", *cmd_args], capture_output=True, text=True, timeout=600)
    combined = (proc.stdout or "") + "\n" + (proc.stderr or "")
    if proc.returncode == 31 or "Confirm it's you" in combined:
        req["hitl_fallback"] = "ego-browser flow.google.com (0 credits spent)"
        atomic_write_text(out_path, json.dumps(req, ensure_ascii=False, indent=2) + "\n")
        return False, 4, req, [{"code": "gflow_human_verification_gate", "detail": "Hit 'Confirm it\\'s you'; hand off to ego-browser flow.google.com"}]
    if proc.returncode != 0:
        raise VskitError("gflow_failed", f"gflow exited {proc.returncode}: {combined[-500:]}", exit_code=1)

    req["executed"] = True
    req["stdout_tail"] = (proc.stdout or "")[-2000:]
    atomic_write_text(out_path, json.dumps(req, ensure_ascii=False, indent=2) + "\n")
    return True, 0, req, []


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Stage 06 B-roll validator, lock, compositor, and gflow planner")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p_val = sub.add_parser("validate")
    p_val.add_argument("--manifest", type=Path, required=True)
    p_val.add_argument("--timeline", type=Path)
    add_common(p_val)

    p_sz = sub.add_parser("safezone")
    p_sz.add_argument("--manifest", type=Path, required=True)
    p_sz.add_argument("--geometry", type=Path, required=True)
    p_sz.add_argument("--samples", type=int, default=8)
    add_common(p_sz)

    p_lk = sub.add_parser("lock")
    p_lk.add_argument("--manifest", type=Path, required=True)
    p_lk.add_argument("--storyboard", type=Path, required=True)
    p_lk.add_argument("--unlock", action="store_true")
    p_lk.add_argument("--reason", type=str)
    add_common(p_lk)

    p_cmp = sub.add_parser("composite")
    p_cmp.add_argument("--base", type=Path, required=True)
    p_cmp.add_argument("--manifest", type=Path, required=True)
    p_cmp.add_argument("--out", type=Path, required=True)
    p_cmp.add_argument("--timeline-out", type=Path, required=True)
    p_cmp.add_argument("--crf", type=int, default=16)
    add_common(p_cmp)

    p_gf = sub.add_parser("gflow-plan")
    p_gf.add_argument("--prompt-file", type=Path, required=True)
    p_gf.add_argument("--kind", choices=("video", "music"), required=True)
    p_gf.add_argument("--max-credits", type=int)
    p_gf.add_argument("--aspect", default="16:9")
    p_gf.add_argument("--model")
    p_gf.add_argument("--out", type=Path, required=True)
    p_gf.add_argument("--execute", action="store_true")
    p_gf.add_argument("--approve-credit-cap", type=int)
    p_gf.add_argument("--gflow", type=str)
    add_common(p_gf)

    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        warnings: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}
        tools: dict[str, str | None] = {}
        ok = True
        exit_code = 0

        if args.command in ("validate", "safezone", "composite"):
            ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=True)
            ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=True)
            assert ffmpeg_bin and ffprobe_bin
            tools = {"ffmpeg": tool_version(ffmpeg_bin), "ffprobe": tool_version(ffprobe_bin)}

            if args.command == "validate":
                inputs = [artifact_entry("manifest", args.manifest, base_dir=args.manifest.parent)]
                errors, metrics = _validate_manifest(ffmpeg_bin, ffprobe_bin, args.manifest, args.timeline, dry_run=args.dry_run)
                ok = not errors
                exit_code = 0 if ok else 1
            elif args.command == "safezone":
                inputs = [artifact_entry("manifest", args.manifest, base_dir=args.manifest.parent), artifact_entry("geometry", args.geometry, base_dir=args.manifest.parent)]
                errors, warnings, metrics = _check_safezone(ffmpeg_bin, ffprobe_bin, args.manifest, args.geometry, args.samples)
                ok = not errors
                exit_code = 0 if ok else 1
            elif args.command == "composite":
                inputs = [artifact_entry("base_video", args.base, base_dir=args.base.parent), artifact_entry("manifest", args.manifest, base_dir=args.manifest.parent)]
                metrics = _composite(ffmpeg_bin, ffprobe_bin, args.base, args.manifest, args.out, args.timeline_out, args.crf, args.dry_run)
                if not args.dry_run:
                    outputs = [artifact_entry("composited_video", args.out, base_dir=args.out.parent), artifact_entry("master_timeline", args.timeline_out, base_dir=args.timeline_out.parent)]

        elif args.command == "lock":
            inputs = [artifact_entry("manifest", args.manifest, base_dir=args.manifest.parent), artifact_entry("storyboard", args.storyboard, base_dir=args.storyboard.parent)]
            errors, metrics = _lock_manifest(args.manifest, args.storyboard, unlock=args.unlock, reason=args.reason, dry_run=args.dry_run)
            ok = not errors
            exit_code = 0 if ok else 1

        elif args.command == "gflow-plan":
            inputs = [artifact_entry("prompt", args.prompt_file, base_dir=args.prompt_file.parent)]
            ok, exit_code, req, errors = _gflow_plan(
                cfg, args.prompt_file, args.kind, args.max_credits, args.aspect,
                args.model, args.out, args.execute, args.approve_credit_cap, args.gflow, dry_run=args.dry_run,
            )
            outputs = [artifact_entry("gflow_request", args.out, base_dir=args.out.parent)]
            metrics = {"executed": req.get("executed", False), "max_credits": req.get("max_credits")}

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, args.command,
            ok=ok, exit_code=exit_code,
            params={"dry_run": args.dry_run},
            inputs=inputs, outputs=outputs, metrics=metrics, warnings=warnings, errors=errors, tools=tools,
            started_at=started,
        )
        emit_envelope(env, args.report)
        return exit_code
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, getattr(args, "command", "unknown"),
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
