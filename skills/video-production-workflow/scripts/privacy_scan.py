#!/usr/bin/env python3
"""Strict privacy, credential, artifact-hygiene, and portability scanner for exported skill trees."""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path
from typing import Any

SCRIPT_DIR = Path(__file__).resolve().parent
SKILL_ROOT = SCRIPT_DIR.parent
sys.path.insert(0, str(SCRIPT_DIR))

from vskit import (  # noqa: E402
    VskitError,
    emit_envelope,
    make_envelope,
    sha_file,
    utc_now_iso,
)

SKILL_NAME = "video-production-workflow"
SKILL_VERSION = "1.0.0"

DENY_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("real_email", re.compile(r"\b[A-Za-z0-9._%+-]+@(?!example\.(?:com|org|net)\b)[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
    ("real_channel_id", re.compile(r"\bUC(?!xxxxxxxxxxxxxxxxxxxxxx\b)[A-Za-z0-9_-]{22}\b")),
    ("workstation_home_path", re.compile(r"(?:/Users/|/home/)(?!example(?:/|\b))[A-Za-z0-9._-]+")),
    ("cloud_drive_path", re.compile(r"(?:GoogleDrive-[^\s/'\"]+|我的云端硬盘|Library/CloudStorage)")),
    ("credential_token", re.compile(r"(?:Bearer\s+[A-Za-z0-9._~+/=-]{8,}|ya29\.[A-Za-z0-9._-]+|GOCSPX-[A-Za-z0-9._-]+|1//[A-Za-z0-9._-]+)")),
    ("private_vault_ref", re.compile(r"\bLife-OS/")),
)

FORBIDDEN_EXTS = frozenset({".mp4", ".mov", ".wav", ".mp3", ".m4a", ".aac", ".png", ".jpg", ".jpeg", ".pyc"})
FORBIDDEN_NAMES = frozenset({".DS_Store", "__pycache__", ".pytest_cache", ".venv"})


def scan_skill_tree(skill_dir: Path, extra_terms: list[str]) -> tuple[list[dict[str, str]], int]:
    findings: list[dict[str, str]] = []
    scanned_files = 0
    if not skill_dir.is_dir():
        raise VskitError("skill_dir_missing", f"Skill dir not found: {skill_dir}", exit_code=2)

    skill_md = skill_dir / "SKILL.md"
    if not skill_md.is_file():
        findings.append({"code": "missing_skill_md", "detail": f"Missing SKILL.md in {skill_dir.name}"})
    else:
        head = skill_md.read_text(encoding="utf-8")[:600]
        if f"name: {skill_dir.name}" not in head:
            findings.append({"code": "frontmatter_name_mismatch", "detail": f"SKILL.md frontmatter missing 'name: {skill_dir.name}'"})

    for path in sorted(skill_dir.rglob("*")):
        rel = path.relative_to(skill_dir).as_posix()
        if any(part in FORBIDDEN_NAMES for part in path.parts):
            findings.append({"code": "forbidden_cache_or_artifact", "detail": f"{skill_dir.name}/{rel}"})
            continue
        if path.is_symlink():
            findings.append({"code": "symlink_forbidden", "detail": f"{skill_dir.name}/{rel}"})
            continue
        if path.is_dir():
            continue
        scanned_files += 1
        if path.suffix.lower() in FORBIDDEN_EXTS:
            findings.append({"code": "forbidden_binary_or_media", "detail": f"{skill_dir.name}/{rel}"})
            continue
        if path.stat().st_size > 1_000_000:
            findings.append({"code": "oversized_file", "detail": f"{skill_dir.name}/{rel} ({path.stat().st_size} bytes)"})
            continue
        if path.name.endswith("_report.json") and "tests/fixtures/" not in rel:
            findings.append({"code": "generated_report_leaked", "detail": f"{skill_dir.name}/{rel}"})
            continue

        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append({"code": "non_utf8_binary", "detail": f"{skill_dir.name}/{rel}"})
            continue

        # Never flag privacy_scan.py's own regex definitions line
        for lineno, line in enumerate(text.splitlines(), start=1):
            if path.name == "privacy_scan.py" and ("re.compile(" in line or "DENY_PATTERNS" in line or 'path.name == "vskit.py"' in line):
                continue
            if path.name == "vskit.py" and ("_EMAIL_RE" in line or "_CHANNEL_FIND_RE" in line or "_USER_HOME_RE" in line or "_CRED_RE" in line or "GoogleDrive-" in line or "我的云端硬盘" in line):
                continue
            for code, pat in DENY_PATTERNS:
                if pat.search(line):
                    findings.append({"code": code, "detail": f"{skill_dir.name}/{rel}:{lineno}"})
            for term in extra_terms:
                if term and term in line:
                    findings.append({"code": "denylist_term_hit", "detail": f"{skill_dir.name}/{rel}:{lineno} matched external denylist term"})

    return findings, scanned_files


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Privacy and artifact-hygiene scanner")
    parser.add_argument("--skill-dir", type=Path, action="append", required=True)
    parser.add_argument("--denylist", type=Path, help="Optional external newline-delimited sensitive terms file")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--report", type=Path)
    args = parser.parse_args(argv)

    try:
        extra_terms: list[str] = []
        if args.denylist:
            if not args.denylist.is_file():
                raise VskitError("denylist_missing", f"Denylist not found: {args.denylist}", exit_code=2)
            extra_terms = [ln.strip() for ln in args.denylist.read_text(encoding="utf-8").splitlines() if ln.strip() and not ln.lstrip().startswith("#")]

        all_findings: list[dict[str, str]] = []
        total_files = 0
        vskit_hashes: dict[str, str] = {}
        for sd in args.skill_dir:
            errs, cnt = scan_skill_tree(sd, extra_terms)
            all_findings.extend(errs)
            total_files += cnt
            vk = sd / "scripts" / "vskit.py"
            if vk.is_file():
                vskit_hashes[sd.name] = sha_file(vk)

        if len(set(vskit_hashes.values())) > 1:
            all_findings.append({"code": "vskit_parity_mismatch", "detail": f"Multiple distinct vskit.py hashes: {sorted(vskit_hashes)}"})

        ok = len(all_findings) == 0
        rc = 0 if ok else 1
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, "privacy_scan",
            ok=ok, exit_code=rc,
            metrics={"scanned_dirs": len(args.skill_dir), "scanned_files": total_files, "findings": len(all_findings)},
            errors=all_findings,
            started_at=started,
        )
        emit_envelope(env, args.report)
        return rc
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, "privacy_scan",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, args.report)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
