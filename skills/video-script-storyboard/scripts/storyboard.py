#!/usr/bin/env python3
"""CLI for Stage 01-02: three-separation linting, 3-column script, and Gate 1 checks."""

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
    emit_envelope,
    load_config,
    load_json,
    make_envelope,
    utc_now_iso,
)

SKILL_NAME = "video-script-storyboard"
SKILL_VERSION = "1.0.0"

EPISODE_KEY_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,95}$")
SCENE_CODE = {"A-full": "1", "B-half": "2", "C-pip": "3"}
VALID_SHOT_TAGS = frozenset({"A", "S", "P", "O", "M"})
VALID_CLAIM_KINDS = frozenset({"fact", "experience", "opinion"})
VALID_PRIORITIES = frozenset({"P0", "P1", "P2"})
VALID_METHODS = frozenset({"hyperframes", "canvas", "filmora", "gflow"})


def _resolve_geometry_path(cli_geom: str | None, sb: dict[str, Any], sb_path: Path | None, cfg: dict[str, Any]) -> Path:
    if cli_geom:
        p = Path(cli_geom).expanduser()
        if not p.is_file():
            raise VskitError("geometry_missing", f"Geometry file not found: {p}", exit_code=2)
        return p
    cfg_geom = cfg.get("obs_geometry") if isinstance(cfg, dict) else None
    if cfg_geom:
        p = Path(str(cfg_geom)).expanduser()
        if p.is_file():
            return p
    ref = sb.get("geometry_ref")
    if isinstance(ref, str) and ref.strip():
        candidates = []
        if sb_path is not None:
            candidates.append(sb_path.parent / ref)
        candidates.append(SKILL_ROOT / "references" / ref)
        candidates.append(SKILL_ROOT / "references" / Path(ref).name)
        for cand in candidates:
            if cand.is_file():
                return cand
    default_p = SKILL_ROOT / "references" / "obs-scene-geometry.example.json"
    if not default_p.is_file():
        raise VskitError("geometry_missing", f"Default geometry missing: {default_p}", exit_code=2)
    return default_p


def _validate_schema_and_claims(sb: dict[str, Any]) -> tuple[list[dict[str, str]], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []

    if sb.get("schema") != "video-storyboard/1":
        errors.append({"code": "schema_invalid", "detail": "schema must equal 'video-storyboard/1'"})
    ep_key = sb.get("episode_key", "")
    if not isinstance(ep_key, str) or not EPISODE_KEY_RE.fullmatch(ep_key):
        errors.append({"code": "invalid_episode_key", "detail": "episode_key must match ^[a-z0-9][a-z0-9_-]{0,95}$"})
    if not isinstance(sb.get("title"), str) or not sb["title"].strip():
        errors.append({"code": "title_missing", "detail": "title must be a non-empty string"})
    if not isinstance(sb.get("target_duration_s"), (int, float)) or sb["target_duration_s"] <= 0:
        errors.append({"code": "invalid_duration", "detail": "target_duration_s must be > 0"})

    claims_list = sb.get("claims")
    beats_list = sb.get("beats")
    if not isinstance(claims_list, list):
        errors.append({"code": "claims_invalid", "detail": "claims must be a list"})
        claims_list = []
    if not isinstance(beats_list, list) or not beats_list:
        errors.append({"code": "beats_empty", "detail": "beats must be a non-empty list"})
        beats_list = []

    claim_map: dict[str, dict[str, Any]] = {}
    for c in claims_list:
        if not isinstance(c, dict) or not c.get("id"):
            errors.append({"code": "claim_malformed", "detail": f"Invalid claim entry: {c!r}"})
            continue
        cid = str(c["id"])
        kind = c.get("kind")
        if kind not in VALID_CLAIM_KINDS:
            errors.append({"code": "invalid_claim_kind", "detail": f"Claim {cid} has invalid kind {kind!r}"})
        if kind == "fact":
            src = str(c.get("source") or "").strip()
            if not src:
                errors.append({"code": "fact_without_source", "detail": f"Fact claim {cid} requires non-empty source"})
        claim_map[cid] = c

    prev_end: float | None = None
    for idx, beat in enumerate(beats_list):
        if not isinstance(beat, dict):
            errors.append({"code": "beat_malformed", "detail": f"Beat {idx} must be object"})
            continue
        bid = str(beat.get("id") or f"b{idx + 1:02d}")
        ts = beat.get("t_start_s")
        te = beat.get("t_end_s")
        if not isinstance(ts, (int, float)) or not isinstance(te, (int, float)) or te <= ts or ts < 0:
            errors.append({"code": "beat_timing_invalid", "detail": f"Beat {bid} has invalid interval [{ts}, {te}]"})
        elif prev_end is not None and abs(float(ts) - float(prev_end)) > 1e-6:
            errors.append({"code": "beat_timeline_gap_or_overlap", "detail": f"Beat {bid} starts at {ts}, expected {prev_end}"})
        if isinstance(te, (int, float)):
            prev_end = float(te)

        col_a = beat.get("col_a") or {}
        col_b = beat.get("col_b") or {}
        if not isinstance(col_a.get("spoken"), str) or not col_a["spoken"].strip():
            errors.append({"code": "col_a_spoken_empty", "detail": f"Beat {bid} col_a.spoken is empty"})

        cids = col_a.get("claim_ids") or []
        kinds = set()
        for cid in cids:
            if cid not in claim_map:
                errors.append({"code": "unknown_claim_ref", "detail": f"Beat {bid} references missing claim {cid}"})
            else:
                kinds.add(claim_map[cid].get("kind"))
        if kinds == {"opinion"} and col_a.get("presented_as_fact"):
            warnings.append({"code": "opinion_presented_as_fact", "detail": f"Beat {bid} cites only opinion claims"})

        if col_b.get("shot_tag") not in VALID_SHOT_TAGS:
            errors.append({"code": "invalid_shot_tag", "detail": f"Beat {bid} shot_tag must be one of {sorted(VALID_SHOT_TAGS)}"})
        if not col_b.get("obs_scene"):
            errors.append({"code": "obs_scene_missing", "detail": f"Beat {bid} missing obs_scene"})

        motion = col_b.get("motion")
        if motion is not None:
            if not isinstance(motion, dict):
                errors.append({"code": "motion_malformed", "detail": f"Beat {bid} motion must be object"})
            else:
                if motion.get("priority") not in VALID_PRIORITIES:
                    errors.append({"code": "motion_priority_missing", "detail": f"Beat {bid} motion.priority must be P0|P1|P2"})
                if not motion.get("canvas"):
                    errors.append({"code": "motion_canvas_missing", "detail": f"Beat {bid} motion.canvas is required"})
                if motion.get("method") and motion["method"] not in VALID_METHODS:
                    errors.append({"code": "motion_method_invalid", "detail": f"Beat {bid} invalid motion method {motion['method']!r}"})

    return errors, warnings


def _gate1_check(
    sb: dict[str, Any],
    geom: dict[str, Any],
    *,
    hook_window_s: float,
    min_transitions: int,
) -> tuple[list[dict[str, str]], dict[str, Any]]:
    errors: list[dict[str, str]] = []
    scenes = geom.get("scenes", {})
    beats = [b for b in sb.get("beats", []) if float(b.get("t_start_s", 0)) < hook_window_s]

    states: list[tuple[Any, Any, Any]] = []
    has_hook = False
    first30_motions = 0
    for b in beats:
        bid = b.get("id", "?")
        col_a = b.get("col_a") or {}
        col_b = b.get("col_b") or {}
        if col_a.get("hook"):
            has_hook = True
        states.append((col_b.get("obs_scene"), col_b.get("shot_tag"), col_b.get("broll_id")))
        motion = col_b.get("motion")
        if motion is not None:
            first30_motions += 1
            if motion.get("priority") not in VALID_PRIORITIES:
                errors.append({"code": "motion_priority_missing", "detail": f"Beat {bid} missing valid priority"})
            canvas = motion.get("canvas")
            if canvas not in scenes:
                errors.append({"code": "safe_zone_unresolvable", "detail": f"Beat {bid} canvas {canvas!r} missing in geometry"})

    transitions = sum(1 for a, b in zip(states, states[1:]) if a != b)
    if transitions < min_transitions:
        errors.append({
            "code": "gate1_insufficient_transitions",
            "detail": f"Found {transitions} visual state transitions within {hook_window_s}s, require >= {min_transitions}",
        })
    if not has_hook:
        errors.append({"code": "gate1_missing_hook", "detail": f"Require at least one beat with col_a.hook=true starting < {hook_window_s}s"})

    for b in sb.get("beats", []):
        motion = (b.get("col_b") or {}).get("motion")
        if isinstance(motion, dict):
            canvas = motion.get("canvas")
            if canvas not in scenes:
                errors.append({"code": "safe_zone_unresolvable", "detail": f"Beat {b.get('id')} canvas {canvas!r} not in geometry"})

    return errors, {
        "hook_window_s": hook_window_s,
        "visual_transitions": transitions,
        "has_hook": has_hook,
        "first_30s_motion_count": first30_motions,
    }


def _render_markdown(sb: dict[str, Any]) -> str:
    beats = sb.get("beats", [])
    rhythm = " -> ".join(SCENE_CODE.get((b.get("col_b") or {}).get("obs_scene", ""), "?") for b in beats)
    lines = [
        f"# {sb['title']}",
        "",
        f"- **Episode Key**: `{sb['episode_key']}`",
        f"- **Language**: `{sb['language']}`",
        f"- **Target Duration**: `{sb['target_duration_s']}s`",
        f"- **OBS Scene Rhythm**: `{rhythm}`",
        "",
        "## Claims (Three Separation)",
        "",
        "| ID | Kind | Claim | Source |",
        "|---|---|---|---|",
    ]
    for c in sb.get("claims", []):
        lines.append(f"| {c.get('id','')} | {c.get('kind','')} | {str(c.get('text','')).replace('|','/')} | {str(c.get('source') or 'n/a').replace('|','/')} |")
    lines.extend([
        "",
        "## Three-Column Director Script",
        "",
        "| Beat | Time | Col A (Spoken) | Col B (Visual / Motion) | Col C (Assets & Checklist) |",
        "|---|---|---|---|---|",
    ])
    for b in beats:
        t_str = f"{b['t_start_s']}s-{b['t_end_s']}s"
        col_a = str((b.get("col_a") or {}).get("spoken", "")).replace("|", "/")
        cb = b.get("col_b") or {}
        motion = cb.get("motion")
        motion_str = f"[{motion.get('priority')}/{motion.get('method','manual')}] {motion.get('description','')}" if isinstance(motion, dict) else "-"
        col_b = f"`{cb.get('obs_scene','')}` · `{cb.get('shot_tag','')}` · `{cb.get('broll_id','') or '-'}` · {motion_str}".replace("|", "/")
        cc = b.get("col_c") or {}
        col_c = "; ".join([*(cc.get("assets") or []), *(cc.get("checklist") or [])]).replace("|", "/") or "-"
        lines.append(f"| {b.get('id','')} | {t_str} | {col_a} | {col_b} | {col_c} |")
    return "\n".join(lines) + "\n"


def _build_broll_plan(sb: dict[str, Any], geom: dict[str, Any], *, hook_window_s: float = 30.0) -> dict[str, Any]:
    scenes = geom.get("scenes", {})
    slices = []
    for b in sb.get("beats", []):
        cb = b.get("col_b") or {}
        motion = cb.get("motion")
        if not isinstance(motion, dict):
            continue
        canvas = motion.get("canvas", "full")
        scene_geom = scenes.get(canvas)
        if not scene_geom:
            raise VskitError("safe_zone_unresolvable", f"Unknown canvas {canvas!r} for beat {b.get('id')}", exit_code=1)
        slices.append({
            "broll_id": cb.get("broll_id") or b.get("id"),
            "storyboard_beat": b.get("id"),
            "take_hint": b.get("take_hint"),
            "t_start_s": b["t_start_s"],
            "t_end_s": b["t_end_s"],
            "first_30s": float(b["t_start_s"]) < hook_window_s,
            "priority": motion["priority"],
            "canvas": canvas,
            "method": motion.get("method", "hyperframes"),
            "description": motion.get("description", ""),
            "anchor_phrases": motion.get("anchor_phrases", []),
            "safe_zone": {
                "rects": scene_geom.get("safe", []),
                "avoid": scene_geom.get("avoid", []),
                "subject": scene_geom.get("subject", {}),
                "caption_band": geom.get("caption_band", {}),
            },
        })
    return {
        "schema": "video-broll-plan/1",
        "episode_key": sb["episode_key"],
        "canvas": geom.get("canvas", {"w": 1920, "h": 1080, "fps": 30}),
        "slices": slices,
    }


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Video script & storyboard planner/linter")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")

    p_init = sub.add_parser("init")
    p_init.add_argument("--episode-key", required=True)
    p_init.add_argument("--title", required=True)
    p_init.add_argument("--out", type=Path, required=True)
    p_init.add_argument("--language", default="zh-Hans")
    p_init.add_argument("--target-duration-s", type=float, default=150.0)
    p_init.add_argument("--geometry", type=Path)
    add_common(p_init)

    p_lint = sub.add_parser("lint")
    p_lint.add_argument("--storyboard", type=Path, required=True)
    p_lint.add_argument("--geometry", type=Path)
    add_common(p_lint)

    p_g1 = sub.add_parser("gate1")
    p_g1.add_argument("--storyboard", type=Path, required=True)
    p_g1.add_argument("--geometry", type=Path)
    p_g1.add_argument("--hook-window-s", type=float, default=30.0)
    p_g1.add_argument("--min-transitions", type=int, default=2)
    add_common(p_g1)

    p_md = sub.add_parser("render-md")
    p_md.add_argument("--storyboard", type=Path, required=True)
    p_md.add_argument("--out", type=Path, required=True)
    add_common(p_md)

    p_exp = sub.add_parser("export-broll")
    p_exp.add_argument("--storyboard", type=Path, required=True)
    p_exp.add_argument("--geometry", type=Path)
    p_exp.add_argument("--hook-window-s", type=float, default=30.0)
    p_exp.add_argument("--out", type=Path, required=True)
    add_common(p_exp)

    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        warnings: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}
        ok = True
        exit_code = 0

        if args.command == "init":
            if not EPISODE_KEY_RE.fullmatch(args.episode_key):
                raise VskitError("invalid_episode_key", "episode_key must match ^[a-z0-9][a-z0-9_-]{0,95}$", exit_code=2)
            out_dir = args.out
            sb_out = out_dir / "storyboard.json"
            md_out = out_dir / "script_three_column.md"
            if sb_out.exists() or md_out.exists():
                raise VskitError("target_exists", f"Target already exists inside {out_dir}", exit_code=2)
            geom_ref = str(args.geometry) if args.geometry else "obs-scene-geometry.example.json"
            skeleton = {
                "schema": "video-storyboard/1",
                "episode_key": args.episode_key,
                "title": args.title,
                "language": args.language,
                "target_duration_s": args.target_duration_s,
                "geometry_ref": geom_ref,
                "claims": [
                    {"id": "c1", "kind": "experience", "text": "Replace with concrete experience claim", "source": "ref:notes"}
                ],
                "beats": [
                    {
                        "id": "b01",
                        "take_hint": "take_01",
                        "t_start_s": 0.0,
                        "t_end_s": 10.0,
                        "col_a": {"spoken": "Replace with opening hook line.", "claim_ids": ["c1"], "hook": True},
                        "col_b": {
                            "obs_scene": "A-full",
                            "shot_tag": "A",
                            "broll_id": "S01",
                            "motion": {
                                "priority": "P2",
                                "canvas": "full",
                                "method": "filmora",
                                "description": "Subtle push-in title card.",
                                "anchor_phrases": ["opening"],
                            },
                        },
                        "col_c": {"assets": ["raw/take01.mp4"], "checklist": ["quiet background", "1s lead silence"]},
                    }
                ],
            }
            if not args.dry_run:
                out_dir.mkdir(parents=True, exist_ok=True)
                atomic_write_text(sb_out, json.dumps(skeleton, ensure_ascii=False, indent=2) + "\n", exclusive=True)
                atomic_write_text(md_out, _render_markdown(skeleton), exclusive=True)
                outputs = [artifact_entry("storyboard", sb_out, base_dir=out_dir), artifact_entry("script_md", md_out, base_dir=out_dir)]

        elif args.command in ("lint", "gate1", "render-md", "export-broll"):
            sb = load_json(args.storyboard)
            inputs.append(artifact_entry("storyboard", args.storyboard, base_dir=args.storyboard.parent))
            errors, warnings = _validate_schema_and_claims(sb)
            geom_path = _resolve_geometry_path(str(getattr(args, "geometry", "") or "") or None, sb, args.storyboard, cfg)
            geom = load_json(geom_path)
            inputs.append(artifact_entry("geometry", geom_path, base_dir=args.storyboard.parent))

            if args.command == "gate1":
                g_errs, g_metrics = _gate1_check(sb, geom, hook_window_s=args.hook_window_s, min_transitions=args.min_transitions)
                errors.extend(g_errs)
                metrics.update(g_metrics)
            elif args.command == "lint":
                metrics["claims_count"] = len(sb.get("claims", []))
                metrics["beats_count"] = len(sb.get("beats", []))
            elif args.command == "render-md" and not errors:
                md_text = _render_markdown(sb)
                if not args.dry_run:
                    atomic_write_text(args.out, md_text)
                    outputs.append(artifact_entry("script_md", args.out, base_dir=args.out.parent))
                metrics["beats_count"] = len(sb.get("beats", []))
            elif args.command == "export-broll" and not errors:
                plan = _build_broll_plan(sb, geom, hook_window_s=args.hook_window_s)
                if not args.dry_run:
                    atomic_write_text(args.out, json.dumps(plan, ensure_ascii=False, indent=2) + "\n")
                    outputs.append(artifact_entry("broll_plan", args.out, base_dir=args.out.parent))
                metrics["slice_count"] = len(plan["slices"])

            if errors:
                ok = False
                exit_code = 1

        env = make_envelope(
            SKILL_NAME,
            SKILL_VERSION,
            args.command,
            ok=ok,
            exit_code=exit_code,
            params={"dry_run": args.dry_run},
            inputs=inputs,
            outputs=outputs,
            metrics=metrics,
            warnings=warnings,
            errors=errors,
            started_at=started,
        )
        emit_envelope(env, args.report)
        return exit_code
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME,
            SKILL_VERSION,
            getattr(args, "command", "unknown"),
            ok=False,
            exit_code=exc.exit_code,
            errors=[{"code": exc.code, "detail": exc.detail}],
            started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
