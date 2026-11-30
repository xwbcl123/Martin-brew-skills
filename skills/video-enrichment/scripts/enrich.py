#!/usr/bin/env python3
"""Stage 08 enrichment CLI: chapters, thumbnail-check, build, update-payload."""

from __future__ import annotations

import argparse
import json
import os
import re
import struct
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
    copy_exact,
    emit_envelope,
    ffprobe_json,
    load_config,
    load_json,
    make_envelope,
    resolve_tool,
    utc_now_iso,
)

SKILL_NAME = "video-enrichment"
SKILL_VERSION = "1.0.0"

STAMP_RE = re.compile(r"^(?P<time>\d{1,4}:\d\d(?::\d\d)?)\s+(?P<title>.+?)\s*$")
LANG_TAG_RE = re.compile(r"^[A-Za-z0-9-]+$")
PNG_SIG = b"\x89PNG\r\n\x1a\n"
JPEG_SOFS = frozenset({0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB})


def _parse_stamp_seconds(ts: str) -> int:
    parts = [int(x) for x in ts.strip().split(":")]
    if len(parts) not in (2, 3):
        raise VskitError("invalid_chapter_time", f"Bad chapter timestamp {ts!r}", exit_code=1)
    if parts[-1] >= 60 or (len(parts) == 3 and parts[-2] >= 60):
        raise VskitError("invalid_chapter_time", f"Chapter timestamp component >= 60: {ts!r}", exit_code=1)
    return sum(p * (60 ** i) for i, p in enumerate(reversed(parts)))


def _fmt_stamp(sec: int) -> str:
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{h}:{m:02d}:{s:02d}"
    return f"{m}:{s:02d}"


def _parse_chapters_from_text(text: str) -> list[dict[str, Any]]:
    out = []
    for line in text.splitlines():
        m = STAMP_RE.fullmatch(line.strip())
        if not m:
            continue
        out.append({"start_seconds": _parse_stamp_seconds(m.group("time")), "title": m.group("title")})
    return out


def _check_chapters(raw_chapters: list[dict[str, Any]], dur_s: float, exemption: str | None) -> tuple[list[dict[str, Any]], list[dict[str, str]]]:
    errors: list[dict[str, str]] = []
    parsed: list[dict[str, Any]] = []
    for ch in raw_chapters:
        st = ch.get("start_seconds")
        if st is None:
            st = _parse_stamp_seconds(str(ch["start"]))
        title = str(ch.get("title") or "").strip()
        if not title or any(c in title for c in "<>\0"):
            errors.append({"code": "invalid_chapter_title", "detail": f"Invalid chapter title: {title!r}"})
        parsed.append({"start_seconds": int(st), "title": title})

    if not parsed:
        if dur_s >= 120.0 and not (exemption or "").strip():
            errors.append({"code": "chapters_required", "detail": "Videos >= 120s require chapters or chapter_exemption"})
        return parsed, errors

    times = [c["start_seconds"] for c in parsed]
    if len(times) < 3 or times[0] != 0:
        errors.append({"code": "chapter_order_or_minimum_duration", "detail": "Chapters require >=3 entries starting at 0:00"})
    else:
        for a, b in zip(times, [*times[1:], dur_s]):
            if b - a < 10.0 - 1e-6:
                errors.append({"code": "chapter_order_or_minimum_duration", "detail": f"Chapter interval [{a}, {b}] < 10s"})
                break
    return parsed, errors


def _inspect_thumbnail(path: Path, *, strict: bool) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]]]:
    if not path.is_file():
        raise VskitError("thumbnail_missing", f"Thumbnail not found: {path}", exit_code=2)
    data = path.read_bytes()
    size = len(data)
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    ext = path.suffix.lower()

    w = h = 0
    fmt = ""
    is_rgb = False
    if data.startswith(PNG_SIG):
        fmt = "PNG"
        if ext != ".png":
            errors.append({"code": "thumbnail_format_mismatch", "detail": f"PNG bytes require .png extension, got {ext}"})
        pos = 8
        saw_ihdr = saw_iend = saw_actl = False
        color_type = -1
        bit_depth = 0
        while pos + 8 <= len(data):
            length = struct.unpack(">I", data[pos : pos + 4])[0]
            ctype = data[pos + 4 : pos + 8]
            c_end = pos + 8 + length + 4
            if c_end > len(data):
                errors.append({"code": "thumbnail_truncated", "detail": "Truncated PNG chunk"})
                break
            chunk_body = data[pos + 8 : pos + 8 + length]
            if ctype == b"IHDR" and len(chunk_body) >= 13:
                w, h, bit_depth, color_type = struct.unpack(">IIBB", chunk_body[:10])
                saw_ihdr = True
            elif ctype == b"acTL":
                saw_actl = True
            elif ctype == b"IEND":
                saw_iend = True
                break
            pos = c_end
        if not saw_ihdr or not saw_iend:
            errors.append({"code": "thumbnail_decode", "detail": "PNG missing IHDR or IEND"})
        if saw_actl:
            errors.append({"code": "thumbnail_animated", "detail": "Animated APNG not allowed"})
        if color_type != 2 or bit_depth != 8:
            errors.append({"code": "thumbnail_not_rgb", "detail": f"PNG must be 8-bit RGB (color_type=2), got color_type={color_type}, bit_depth={bit_depth}"})
        else:
            is_rgb = True
    elif data.startswith(b"\xff\xd8"):
        fmt = "JPEG"
        if ext not in (".jpg", ".jpeg"):
            errors.append({"code": "thumbnail_format_mismatch", "detail": f"JPEG bytes require .jpg/.jpeg, got {ext}"})
        pos = 2
        saw_sof = False
        comps = 0
        while pos + 4 <= len(data):
            if data[pos] != 0xFF:
                pos += 1
                continue
            marker = data[pos + 1]
            pos += 2
            if marker in (0x00, 0x01) or 0xD0 <= marker <= 0xD8:
                continue
            if marker == 0xD9:
                break
            if pos + 2 > len(data):
                errors.append({"code": "thumbnail_truncated", "detail": "Truncated JPEG marker"})
                break
            seg_len = struct.unpack(">H", data[pos : pos + 2])[0]
            if marker in JPEG_SOFS and seg_len >= 8 and pos + seg_len <= len(data):
                h, w, comps = struct.unpack(">HHB", data[pos + 3 : pos + 8])
                saw_sof = True
                break
            pos += seg_len
        if not data.endswith(b"\xff\xd9"):
            errors.append({"code": "thumbnail_truncated", "detail": "JPEG missing EOI marker"})
        if not saw_sof:
            errors.append({"code": "thumbnail_decode", "detail": "JPEG missing SOF dimensions"})
        if comps != 3:
            errors.append({"code": "thumbnail_not_rgb", "detail": f"JPEG must have 3 channels (RGB/YCbCr), got {comps}"})
        else:
            is_rgb = True
    else:
        errors.append({"code": "thumbnail_format", "detail": "Thumbnail must be PNG or JPEG"})

    if w > 0 and h > 0:
        if strict and (w != 1280 or h != 720):
            errors.append({"code": "thumbnail_resolution_or_aspect", "detail": f"Strict mode requires 1280x720, got {w}x{h}"})
        elif w < 1280 or h < 720 or abs((w / h) / (16 / 9) - 1.0) > 0.01:
            errors.append({"code": "thumbnail_resolution_or_aspect", "detail": f"Thumbnail {w}x{h} violates >=1280x720 16:9"})
    if size > 50_000_000:
        errors.append({"code": "thumbnail_size", "detail": f"Thumbnail bytes {size} > 50MB"})
    elif size > 2 ** 21:
        warnings.append({"code": "thumbnail_over_2_mib", "detail": f"Thumbnail size {size} bytes > 2 MiB"})

    return {"format": fmt, "width": w, "height": h, "bytes": size, "rgb": is_rgb}, warnings, errors


def _build_package(
    inp: dict[str, Any],
    cfg: dict[str, Any],
    profile: str,
    video_p: Path,
    srt_p: Path,
    reading_p: Path,
    credits_p: Path,
    thumb_p: Path,
    package_dir: Path,
    assemble_out: Path,
    privacy_override: str | None,
    approval_ref: str | None,
    ffmpeg_bin: str | None,
    ffprobe_bin: str | None,
    dry_run: bool,
) -> tuple[dict[str, Any], list[dict[str, str]], list[dict[str, str]]]:
    warnings: list[dict[str, str]] = []
    errors: list[dict[str, str]] = []

    profiles = cfg.get("profiles") or {}
    prof_entry = profiles.get(profile)
    chan_id = prof_entry.get("channel_id") if isinstance(prof_entry, dict) else prof_entry
    if not isinstance(chan_id, str) or not CHANNEL_RE.fullmatch(chan_id):
        raise VskitError("profile_channel_unconfigured", f"Config profiles[{profile!r}].channel_id missing/invalid", exit_code=2)

    if isinstance(prof_entry, dict) and prof_entry.get("privacyStatus") in ("public", "unlisted"):
        warnings.append({"code": "config_cannot_escalate", "detail": "Ignored privacyStatus escalation in config"})

    # Duration for chapter check
    dur_s = float(inp.get("duration_s") or 0.0)
    if dur_s <= 0 and ffprobe_bin and video_p.is_file():
        pr = ffprobe_json(ffprobe_bin, video_p)
        dur_s = float(pr["format"]["duration"])
    if dur_s <= 0:
        dur_s = 120.0

    # Thumbnail check
    t_info, t_warns, t_errs = _inspect_thumbnail(thumb_p, strict=True)
    warnings.extend(t_warns)
    errors.extend(t_errs)

    # Chapters check
    chapters, c_errs = _check_chapters(inp.get("chapters") or [], dur_s, inp.get("chapter_exemption"))
    errors.extend(c_errs)

    # Description assembly & timestamp hygiene
    title = str(inp.get("selected_title") or (inp.get("title_candidates") or [""])[0]).strip()
    if not title or len(title) > 100 or any(c in title for c in "<>\0"):
        errors.append({"code": "metadata_text_budget_or_characters", "detail": "Invalid title length or chars"})

    chap_lines = [f"{_fmt_stamp(c['start_seconds'])} {c['title']}" for c in chapters]
    desc_parts = [str(inp.get("aeo_summary") or "").strip()]
    if chap_lines:
        desc_parts.append("\n".join(chap_lines))
    desc_parts.append(str(inp.get("show_notes") or "").strip())
    desc_parts.append("Music & footage credits are listed in the episode package credits ledger.")
    description = "\n\n".join(p for p in desc_parts if p)

    if len(description.encode("utf-8")) > 5000 or any(c in description for c in "<>\0"):
        errors.append({"code": "metadata_text_budget_or_characters", "detail": f"Description bytes={len(description.encode('utf-8'))} > 5000 or bad chars"})
    if _parse_chapters_from_text(description) != chapters:
        errors.append({"code": "description_extra_timestamp", "detail": "Description contains extra timestamp-like lines outside chapters"})

    # Sorted deduped tags + budget check
    raw_tags = [str(t).strip() for t in (inp.get("tags") or []) if str(t).strip()]
    for t in raw_tags:
        if any(c in t for c in "<>\r\n\0"):
            errors.append({"code": "tag_invalid_chars", "detail": f"Invalid tag: {t!r}"})
    tags = sorted(set(raw_tags))
    tag_budget = sum(len(t) + (2 if " " in t else 0) for t in tags) + max(0, len(tags) - 1)
    if tag_budget > 500:
        errors.append({"code": "tag_budget", "detail": f"Tags budget {tag_budget} > 500"})

    # Privacy enforcement
    privacy = "private"
    if privacy_override in ("unlisted", "public"):
        if profile == "smoke-test":
            errors.append({"code": "smoke_policy", "detail": "smoke-test profile must stay private"})
        elif not (approval_ref or "").strip():
            raise VskitError("privacy_approval_ref_required", "--privacy unlisted|public requires --privacy-approval-ref", exit_code=2)
        else:
            privacy = privacy_override

    # Enrichment markdown (G11 4 required H2 headings)
    t_cands = [str(x).strip() for x in (inp.get("title_candidates") or [title]) if str(x).strip()]
    if len(t_cands) < 2:
        t_cands = [title, f"{title} (Overview)"]
    md_lines = [
        "## 标题候选",
        *[f"- {c}" for c in t_cands],
        "",
        "## Chapters",
        *(chap_lines if chap_lines else ["无分段章节（短片豁免）。"]),
        "",
        "## Show Notes",
        str(inp.get("show_notes") or "Episode overview.").strip(),
        "",
        "## 推广文案",
        str((inp.get("promo") or {}).get("short") or "New episode published.").strip(),
        "",
    ]
    enrichment_md = "\n".join(md_lines)

    # Check package_dir emptiness before writing
    if package_dir.exists():
        if any(package_dir.iterdir()):
            raise VskitError("package_dir_not_empty", f"Target package dir must be empty: {package_dir}", exit_code=2)
    if errors:
        return {"description_bytes": len(description.encode("utf-8")), "tag_budget": tag_budget, "thumbnail": t_info}, warnings, errors

    lang = str(inp.get("default_language") or "zh-Hans").strip()
    if not LANG_TAG_RE.fullmatch(lang):
        raise VskitError("invalid_language_tag", f"Unsafe or invalid default_language for filename: {lang!r}", exit_code=2)
    cap_rel = f"captions/{lang}.srt"
    thumb_ext = ".jpg" if t_info["format"] == "JPEG" else ".png"
    thumb_rel = f"thumbnail{thumb_ext}"

    # Require explicit rights & compliance disclosures rather than fabricating defaults
    rights = inp.get("rights")
    if not isinstance(rights, dict) or not isinstance(rights.get("third_party"), bool) or not str(rights.get("declaration_ref") or "").strip():
        raise VskitError("missing_explicit_rights", "enrichment_input requires explicit rights.third_party (bool) and rights.declaration_ref", exit_code=2)
    st_in = inp.get("status")
    if not isinstance(st_in, dict) or not isinstance(st_in.get("containsSyntheticMedia"), bool) or not isinstance(st_in.get("selfDeclaredMadeForKids"), bool):
        raise VskitError("missing_explicit_disclosures", "enrichment_input.status requires explicit containsSyntheticMedia and selfDeclaredMadeForKids booleans", exit_code=2)
    if not isinstance(inp.get("paid_product_placement"), bool):
        raise VskitError("missing_explicit_disclosures", "enrichment_input requires explicit paid_product_placement boolean", exit_code=2)

    assemble_doc = {
        "contract_version": "1.0",
        "episode_key": inp["episode_key"],
        "channel_profile": profile,
        "target_channel_id": chan_id,
        "package_revision": int(inp.get("package_revision", 1)),
        "region_code": str(inp.get("region_code") or "US"),
        "format": str(inp.get("format") or "landscape"),
        "delivery_video": "delivery.mp4",
        "thumbnail": thumb_rel,
        "reading_transcript": "reading.md",
        "enrichment_pack": "enrichment.md",
        "credits": "credits.txt",
        "captions": [
            {
                "language": lang,
                "name": str((inp.get("captions") or [{}])[0].get("name") or "简体中文"),
                "isDraft": False,
                "file": cap_rel,
            }
        ],
        "snippet": {
            "title": title,
            "description": description,
            "tags": tags,
            "categoryId": str(inp.get("category_id") or "22"),
            "defaultLanguage": lang,
            "defaultAudioLanguage": str(inp.get("default_audio_language") or lang),
        },
        "status": {
            "privacyStatus": privacy,
            "selfDeclaredMadeForKids": st_in["selfDeclaredMadeForKids"],
            "containsSyntheticMedia": st_in["containsSyntheticMedia"],
        },
        "paidProductPlacementDetails": {"hasPaidProductPlacement": inp["paid_product_placement"]},
        "chapters": chapters,
        "chapter_exemption": inp.get("chapter_exemption"),
        "playlist_ids": list(inp.get("playlist_ids") or []),
        "rights": rights,
        "notifySubscribers": False,
    }

    if assemble_out.resolve().is_relative_to(package_dir.resolve()):
        raise VskitError("assemble_input_inside_package", "assemble_input.json must be written outside --package-dir", exit_code=2)
    if not (package_dir / cap_rel).resolve().is_relative_to(package_dir.resolve()):
        raise VskitError("path_traversal_blocked", f"Caption destination escapes package_dir: {cap_rel}", exit_code=2)

    if not dry_run:
        old_umask = os.umask(0o077)
        try:
            package_dir.mkdir(parents=True, exist_ok=True)
            os.chmod(package_dir, 0o700)
            copy_exact(video_p, package_dir / "delivery.mp4", mode=0o600)
            copy_exact(thumb_p, package_dir / thumb_rel, mode=0o600)
            copy_exact(reading_p, package_dir / "reading.md", mode=0o600)
            atomic_write_text(package_dir / "enrichment.md", enrichment_md, exclusive=True, mode=0o600)
            copy_exact(credits_p, package_dir / "credits.txt", mode=0o600)
            (package_dir / "captions").mkdir(mode=0o700, exist_ok=True)
            copy_exact(srt_p, package_dir / cap_rel, mode=0o600)
        finally:
            os.umask(old_umask)
        atomic_write_text(assemble_out, json.dumps(assemble_doc, ensure_ascii=False, indent=2) + "\n")

    return {
        "description_bytes": len(description.encode("utf-8")),
        "tag_budget": tag_budget,
        "tags_sorted": tags,
        "chapters": len(chapters),
        "thumbnail": t_info,
        "package_files": 6,
    }, warnings, errors


def _build_update_payload(baseline_path: Path, new_payload_path: Path, out_path: Path, dry_run: bool) -> dict[str, Any]:
    base_raw = load_json(baseline_path)
    # Accept either raw ytpub readback wrapper or video item dict
    item = (base_raw.get("video") or base_raw).get("data", {}).get("items", [base_raw])[0] if ("data" in base_raw or "video" in base_raw) else base_raw
    new_doc = load_json(new_payload_path)
    vid = str(item.get("id") or new_doc.get("id") or "")

    base_sn = item.get("snippet") or {}
    new_sn = new_doc.get("snippet") or {}
    base_st = item.get("status") or {}
    new_st = new_doc.get("status") or {}

    sn_merged = {
        "title": new_sn.get("title", base_sn.get("title")),
        "description": new_sn.get("description", base_sn.get("description")),
        "categoryId": new_sn.get("categoryId", base_sn.get("categoryId")),
        "defaultLanguage": new_sn.get("defaultLanguage", base_sn.get("defaultLanguage")),
        "tags": sorted(set(str(t).strip() for t in (new_sn.get("tags") if "tags" in new_sn else base_sn.get("tags", [])) if str(t).strip())),
    }
    st_merged = {
        k: (new_st[k] if k in new_st else base_st[k])
        for k in ("privacyStatus", "selfDeclaredMadeForKids", "containsSyntheticMedia", "embeddable", "license", "publicStatsViewable")
        if k in new_st or k in base_st
    }
    new_ppd = new_doc.get("paidProductPlacementDetails")
    base_ppd = item.get("paidProductPlacementDetails")
    out_doc = {
        **({"id": vid} if vid else {}),
        "snippet": sn_merged,
        "status": st_merged,
        **({"paidProductPlacementDetails": new_ppd if new_ppd is not None else base_ppd} if (new_ppd is not None or base_ppd is not None) else {}),
        **({"localizations": new_doc["localizations"]} if "localizations" in new_doc else ({"localizations": item["localizations"]} if "localizations" in item else {})),
    }

    changed: list[str] = []
    if sn_merged.get("title") != base_sn.get("title"): changed.append("snippet.title")
    if sn_merged.get("description") != base_sn.get("description"): changed.append("snippet.description")
    if sn_merged.get("categoryId") != base_sn.get("categoryId"): changed.append("snippet.categoryId")
    if sn_merged.get("defaultLanguage") != base_sn.get("defaultLanguage"): changed.append("snippet.defaultLanguage")
    if sorted(set(base_sn.get("tags") or [])) != sn_merged["tags"]: changed.append("snippet.tags")
    for st_k in ("privacyStatus", "containsSyntheticMedia", "selfDeclaredMadeForKids", "embeddable", "license", "publicStatsViewable"):
        if st_k in st_merged and st_merged.get(st_k) != base_st.get(st_k):
            changed.append(f"status.{st_k}")
    if new_ppd is not None and new_ppd != base_ppd:
        changed.append("paidProductPlacementDetails")
    if "localizations" in new_doc and new_doc.get("localizations") != item.get("localizations"):
        changed.append("localizations")

    if not dry_run:
        atomic_write_text(out_path, json.dumps(out_doc, ensure_ascii=False, indent=2) + "\n")
    return {"changed_fields": changed, "noop": len(changed) == 0, "tags": sn_merged["tags"]}


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Stage 08 video enrichment tool")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p_ch = sub.add_parser("chapters")
    p_ch.add_argument("--input", type=Path, required=True)
    p_ch.add_argument("--duration-s", type=float, required=True)
    p_ch.add_argument("--from-srt", type=Path)
    add_common(p_ch)

    p_th = sub.add_parser("thumbnail-check")
    p_th.add_argument("--file", type=Path, required=True)
    p_th.add_argument("--strict", action="store_true")
    add_common(p_th)

    p_b = sub.add_parser("build")
    p_b.add_argument("--input", type=Path, required=True)
    p_b.add_argument("--video", type=Path, required=True)
    p_b.add_argument("--srt", type=Path, required=True)
    p_b.add_argument("--reading", type=Path, required=True)
    p_b.add_argument("--credits", type=Path, required=True)
    p_b.add_argument("--thumbnail", type=Path, required=True)
    p_b.add_argument("--profile", required=True)
    p_b.add_argument("--package-dir", type=Path, required=True)
    p_b.add_argument("--assemble-input-out", type=Path, required=True)
    p_b.add_argument("--privacy", choices=("private", "unlisted", "public"))
    p_b.add_argument("--privacy-approval-ref", type=str)
    add_common(p_b)

    p_up = sub.add_parser("update-payload")
    p_up.add_argument("--baseline", type=Path, required=True)
    p_up.add_argument("--new", type=Path, required=True)
    p_up.add_argument("--out", type=Path, required=True)
    add_common(p_up)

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

        if args.command == "chapters":
            doc = load_json(args.input)
            inputs = [artifact_entry("enrichment_input", args.input, base_dir=args.input.parent)]
            chaps, errors = _check_chapters(doc.get("chapters") or [], args.duration_s, doc.get("chapter_exemption"))
            metrics = {"chapters": chaps}
            ok = len(errors) == 0
            exit_code = 0 if ok else 1

        elif args.command == "thumbnail-check":
            inputs = [artifact_entry("thumbnail", args.file, base_dir=args.file.parent)]
            metrics, warnings, errors = _inspect_thumbnail(args.file, strict=args.strict)
            ok = len(errors) == 0
            exit_code = 0 if ok else 1

        elif args.command == "build":
            inp = load_json(args.input)
            ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=False)
            ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=False)
            metrics, warnings, errors = _build_package(
                inp, cfg, args.profile, args.video, args.srt, args.reading, args.credits, args.thumbnail,
                args.package_dir, args.assemble_input_out, args.privacy, args.privacy_approval_ref,
                ffmpeg_bin, ffprobe_bin, args.dry_run,
            )
            inputs = [artifact_entry("enrichment_input", args.input, base_dir=args.input.parent)]
            if not errors and not args.dry_run:
                outputs = [artifact_entry("assemble_input", args.assemble_input_out, base_dir=args.assemble_input_out.parent)]
            ok = len(errors) == 0
            exit_code = 0 if ok else 1

        elif args.command == "update-payload":
            metrics = _build_update_payload(args.baseline, args.new, args.out, args.dry_run)
            inputs = [artifact_entry("baseline", args.baseline, base_dir=args.baseline.parent)]
            if not args.dry_run:
                outputs = [artifact_entry("update_payload", args.out, base_dir=args.out.parent)]

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, args.command,
            ok=ok, exit_code=exit_code, params={"dry_run": args.dry_run},
            inputs=inputs, outputs=outputs, metrics=metrics, warnings=warnings, errors=errors, started_at=started,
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
