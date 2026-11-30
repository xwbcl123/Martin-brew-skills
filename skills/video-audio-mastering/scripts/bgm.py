#!/usr/bin/env python3
"""BGM pool management and strict 5-field credits.txt generator."""

from __future__ import annotations

import argparse
import json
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
    sha_file,
    utc_now_iso,
)

SKILL_NAME = "video-audio-mastering"
SKILL_VERSION = "1.0.0"

DEFAULT_ALLOW_LICENSES = frozenset({"CC0-1.0", "CC-BY-4.0", "CC-BY-3.0", "flowmusic-generated", "self-produced"})


def _check_no_pipe(name: str, value: str) -> str:
    val = str(value).strip()
    if not val:
        raise VskitError("credit_field_empty", f"Credit field '{name}' cannot be empty", exit_code=2)
    if "|" in val:
        raise VskitError("credit_field_pipe", f"Credit field '{name}' must not contain '|': {val!r}", exit_code=2)
    return val


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="BGM pool & credits manager")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffprobe", type=str)

    p_add = sub.add_parser("add")
    p_add.add_argument("--pool", type=Path, required=True)
    p_add.add_argument("--id", type=str)
    p_add.add_argument("--file", type=Path, required=True)
    p_add.add_argument("--title", required=True)
    p_add.add_argument("--author", required=True)
    p_add.add_argument("--source", choices=("openverse", "flow-music", "local"), required=True)
    p_add.add_argument("--license", required=True)
    p_add.add_argument("--url", required=True)
    p_add.add_argument("--hitl-receipt", type=str)
    add_common(p_add)

    p_list = sub.add_parser("list")
    p_list.add_argument("--pool", type=Path, required=True)
    add_common(p_list)

    p_cr = sub.add_parser("credits")
    p_cr.add_argument("--pool", type=Path, required=True)
    p_cr.add_argument("--used", type=str, required=True, help="Comma-separated asset IDs")
    p_cr.add_argument("--self-line", type=str, default="Original narration and visuals | example_author | self-produced | All rights reserved | n/a")
    p_cr.add_argument("--out", type=Path, required=True)
    add_common(p_cr)

    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        policy = load_json(SKILL_ROOT / "references" / "mastering-policy.default.json")
        allowed = set((cfg.get("audio") or {}).get("allow_licenses") or policy.get("allow_licenses") or DEFAULT_ALLOW_LICENSES)

        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}

        if args.command == "add":
            if not args.file.is_file():
                raise VskitError("bgm_file_missing", f"BGM file not found: {args.file}", exit_code=2)
            lic = _check_no_pipe("license", args.license)
            if "NC" in lic.upper() or "ND" in lic.upper() or lic not in allowed:
                raise VskitError("disallowed_license", f"License {lic!r} is disallowed (allow: {sorted(allowed)})", exit_code=1)
            title = _check_no_pipe("title", args.title)
            author = _check_no_pipe("author", args.author)
            source = _check_no_pipe("source", args.source)
            url = _check_no_pipe("url", args.url)
            if source == "openverse" and not (url.startswith("https://") or url.startswith("http://")):
                raise VskitError("openverse_url_required", "Openverse asset requires http/https --url", exit_code=2)
            if source == "flow-music" and not (args.hitl_receipt or "").strip():
                raise VskitError("hitl_receipt_required", "flow-music asset requires --hitl-receipt REF", exit_code=2)

            ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=True)
            assert ffprobe_bin
            probe = ffprobe_json(ffprobe_bin, args.file)
            dur = float((probe.get("format") or {}).get("duration", 0.0))

            pool = load_json(args.pool) if args.pool.is_file() else {"schema": "video-bgm-pool/1", "assets": []}
            assets = pool.setdefault("assets", [])
            aid = args.id or f"bgm_{len(assets) + 1:02d}"
            try:
                stored_file = args.file.resolve().relative_to(args.pool.resolve().parent).as_posix()
            except ValueError:
                stored_file = str(args.file.resolve())
            entry = {
                "id": aid,
                "file": stored_file,
                "sha256": sha_file(args.file),
                "title": title,
                "author": author,
                "source": source,
                "license": lic,
                "url": url,
                "duration_s": round(dur, 3),
                **({"hitl_receipt": args.hitl_receipt} if args.hitl_receipt else {}),
            }
            assets = [a for a in assets if a.get("id") != aid] + [entry]
            pool["assets"] = assets
            if not args.dry_run:
                atomic_write_text(args.pool, json.dumps(pool, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("bgm_pool", args.pool, base_dir=args.pool.parent)]
            inputs = [artifact_entry("bgm_file", args.file, base_dir=args.file.parent)]
            metrics = {"asset_id": aid, "total_assets": len(assets), "duration_s": entry["duration_s"]}

        elif args.command == "list":
            pool = load_json(args.pool)
            inputs = [artifact_entry("bgm_pool", args.pool, base_dir=args.pool.parent)]
            metrics = {"assets": pool.get("assets", [])}

        elif args.command == "credits":
            pool = load_json(args.pool)
            asset_map = {a["id"]: a for a in pool.get("assets", [])}
            used_ids = [x.strip() for x in args.used.split(",") if x.strip()]
            lines: list[str] = []
            if args.self_line.strip():
                self_parts = [p.strip() for p in args.self_line.split("|")]
                if len(self_parts) < 5 or any(not p for p in self_parts):
                    raise VskitError("invalid_self_line", "--self-line must have >=5 non-empty pipe-separated fields", exit_code=2)
                lines.append(" | ".join(self_parts))
            for uid in used_ids:
                if uid not in asset_map:
                    raise VskitError("bgm_id_missing", f"Asset ID {uid!r} missing in pool", exit_code=2)
                a = asset_map[uid]
                row = [a["title"], a["author"], a["source"], a["license"], a["url"]]
                if any("|" in str(x) or not str(x).strip() for x in row):
                    raise VskitError("credit_row_invalid", f"Invalid credit fields for {uid}", exit_code=1)
                lines.append(" | ".join(str(x).strip() for x in row))

            # Strictly verify zero comment lines and >= 5 pipe-delimited fields per line (contract G12)
            for line in lines:
                if line.lstrip().startswith("#") or len([p.strip() for p in line.split("|") if p.strip()]) < 5:
                    raise VskitError("credit_contract_violation", f"Invalid credit row: {line!r}", exit_code=1)

            if not args.dry_run:
                atomic_write_text(args.out, "\n".join(lines) + "\n")
                outputs = [artifact_entry("credits", args.out, base_dir=args.out.parent)]
            inputs = [artifact_entry("bgm_pool", args.pool, base_dir=args.pool.parent)]
            metrics = {"lines": len(lines), "third_party": len(used_ids) > 0}

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"bgm {args.command}",
            ok=True, exit_code=0, params={"dry_run": args.dry_run},
            inputs=inputs, outputs=outputs, metrics=metrics, started_at=started,
        )
        emit_envelope(env, args.report)
        return 0
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"bgm {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
