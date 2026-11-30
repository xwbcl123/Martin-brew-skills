#!/usr/bin/env python3
"""Stage 00 setup and preflight health checker for the video workflow family."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from vskit import (  # noqa: E402
    CHANNEL_RE,
    VskitError,
    artifact_entry,
    atomic_write_text,
    emit_envelope,
    load_config,
    load_json,
    make_envelope,
    resolve_tool,
    resolve_value,
    run_cmd,
    sha_file,
    tool_version,
    utc_now_iso,
)

SKILL_NAME = "video-production-workflow"
SKILL_VERSION = "1.0.0"

REQUIRED_FILTERS = ("loudnorm", "ebur128", "sidechaincompress", "maskedmerge", "alphaextract", "geq", "silencedetect")
REQUIRED_ENCODERS = ("prores_ks", "libx264", "aac")
FAMILY_SKILLS = (
    "video-script-storyboard",
    "video-edit-color",
    "video-animation-broll",
    "video-audio-mastering",
    "video-transcription",
    "video-enrichment",
    "video-production-workflow",
    "video-release-contract",
    "video-youtube-publish",
)
NEW_SKILLS = FAMILY_SKILLS[:7]


def _resolve_skills_root(cli_root: Path | None, cfg: dict[str, Any]) -> Path:
    val = resolve_value(str(cli_root) if cli_root else None, "VIDEO_SKILLS_ROOT", cfg, ("skills_root",))
    return Path(val).expanduser().resolve() if val else SKILL_ROOT.parent.resolve()


def _check_ffmpeg_caps(ffmpeg_bin: str) -> tuple[list[str], list[str]]:
    flt_txt = run_cmd([ffmpeg_bin, "-hide_banner", "-filters"], timeout=30, check=True).stdout
    enc_txt = run_cmd([ffmpeg_bin, "-hide_banner", "-encoders"], timeout=30, check=True).stdout
    missing_filters = [f for f in REQUIRED_FILTERS if not re.search(rf"\b{re.escape(f)}\b", flt_txt)]
    missing_encoders = [e for e in REQUIRED_ENCODERS if not re.search(rf"\b{re.escape(e)}\b", enc_txt)]
    return missing_filters, missing_encoders


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Video workflow setup & preflight checker")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p_set = sub.add_parser("setup")
    p_set.add_argument("--out", type=Path, default=Path("~/.config/video-skills/config.json"))
    p_set.add_argument("--non-interactive", action="store_true")
    p_set.add_argument("--set", action="append", default=[], help="key=value dotted overrides")
    add_common(p_set)

    p_chk = sub.add_parser("check")
    p_chk.add_argument("--offline", action="store_true")
    p_chk.add_argument("--profile", type=str)
    p_chk.add_argument("--skills-root", type=Path)
    p_chk.add_argument("--require-siblings", action="store_true")
    add_common(p_chk)

    args = parser.parse_args(argv)
    try:
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        warnings: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        metrics: dict[str, Any] = {}
        tools: dict[str, str | None] = {}
        ok = True
        exit_code = 0

        if args.command == "setup":
            out_p = args.out.expanduser()
            base_cfg = load_json(SKILL_ROOT / "references" / "config.example.json")
            if out_p.is_file():
                existing = load_json(out_p)
                if isinstance(existing, dict):
                    base_cfg.update({k: v for k, v in existing.items() if k != "profiles"})
                    if isinstance(existing.get("profiles"), dict):
                        base_cfg["profiles"] = existing["profiles"]
            for kv in args.set:
                if "=" not in kv:
                    raise VskitError("invalid_set_arg", f"Expected key=value, got {kv!r}", exit_code=2)
                k, v = kv.split("=", 1)
                cur = base_cfg
                parts = k.split(".")
                for part in parts[:-1]:
                    cur = cur.setdefault(part, {})
                cur[parts[-1]] = v
            if not args.dry_run:
                atomic_write_text(out_p, json.dumps(base_cfg, ensure_ascii=False, indent=2) + "\n", mode=0o600)
                os.chmod(out_p, 0o600)
                outputs = [artifact_entry("config", out_p, base_dir=out_p.parent)]
            metrics = {"config_written": str(out_p.name), "mode": "0600"}

        elif args.command == "check":
            if sys.version_info < (3, 10):
                errors.append({"code": "python_too_old", "detail": f"Require Python >=3.10, got {sys.version}"})
            cfg = load_config(args.config)
            ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=True)
            ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=True)
            assert ffmpeg_bin and ffprobe_bin
            tools["ffmpeg"] = tool_version(ffmpeg_bin)
            tools["ffprobe"] = tool_version(ffprobe_bin)
            for opt in ("whisper-cli", "gflow", "ytpub", "uv"):
                opt_p = resolve_tool(opt, None, cfg, required=False)
                tools[opt] = "present" if opt_p else None

            m_filt, m_enc = _check_ffmpeg_caps(ffmpeg_bin)
            if m_filt:
                errors.append({"code": "ffmpeg_missing_filters", "detail": f"Missing filters: {m_filt}"})
            if m_enc:
                errors.append({"code": "ffmpeg_missing_encoders", "detail": f"Missing encoders: {m_enc}"})

            skills_root = _resolve_skills_root(args.skills_root, cfg)
            present_skills = [s for s in FAMILY_SKILLS if (skills_root / s / "SKILL.md").is_file()]
            missing_skills = [s for s in FAMILY_SKILLS if s not in present_skills]
            if missing_skills:
                msg = {"code": "siblings_missing", "detail": f"Missing sibling skills: {missing_skills}"}
                if args.require_siblings:
                    errors.append(msg)
                else:
                    warnings.append(msg)

            # Verify vendored vskit.py byte parity across present new skills
            base_vskit = sha_file(SKILL_ROOT / "scripts" / "vskit.py")
            vskit_drift = []
            for s in NEW_SKILLS:
                vp = skills_root / s / "scripts" / "vskit.py"
                if vp.is_file() and sha_file(vp) != base_vskit:
                    vskit_drift.append(s)
            if vskit_drift:
                errors.append({"code": "vskit_parity_drift", "detail": f"vskit.py differs in: {vskit_drift}"})

            # Verify transcription filler/term superset against contract policy.json when available
            c_pol_p = skills_root / "video-release-contract" / "references" / "policy.json"
            t_prof_p = skills_root / "video-transcription" / "references" / "subtitle-profile.zh-v1.json"
            if c_pol_p.is_file() and t_prof_p.is_file():
                c_pol = load_json(c_pol_p)
                t_prof = load_json(t_prof_p)
                if not (set(c_pol.get("filler_terms") or []) <= set(t_prof.get("filler_terms") or [])):
                    errors.append({"code": "policy_filler_not_superset", "detail": "Transcription profile fillers must be a superset of contract policy"})
                c_rep = c_pol.get("term_replacements") or {}
                t_rep = t_prof.get("term_replacements") or {}
                if not all(t_rep.get(k) == v for k, v in c_rep.items()):
                    errors.append({"code": "policy_replacements_mismatch", "detail": "Transcription term_replacements missing contract rules"})

            if args.profile and cfg:
                prof_entry = (cfg.get("profiles") or {}).get(args.profile)
                if not prof_entry:
                    errors.append({"code": "profile_missing", "detail": f"Profile {args.profile!r} missing in config"})
                else:
                    cid = prof_entry.get("channel_id") if isinstance(prof_entry, dict) else prof_entry
                    if not isinstance(cid, str) or not CHANNEL_RE.fullmatch(cid):
                        errors.append({"code": "profile_channel_invalid", "detail": f"Invalid channel_id for {args.profile!r}"})
                    expected_lufs = -16.0 if args.profile == "asf-channel" else -14.0
                    cfg_lufs = prof_entry.get("loudness_target_lufs") if isinstance(prof_entry, dict) else None
                    if cfg_lufs is not None and abs(float(cfg_lufs) - expected_lufs) > 0.01:
                        warnings.append({"code": "loudness_target_mismatch", "detail": f"Config LUFS {cfg_lufs} != contract {expected_lufs}"})

            ok = len(errors) == 0
            exit_code = 0 if ok else 1
            metrics = {
                "offline": args.offline,
                "present_skills": present_skills,
                "missing_skills": missing_skills,
                "vskit_parity": len(vskit_drift) == 0,
            }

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
