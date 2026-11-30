#!/usr/bin/env python3
"""Dual-pass ASR and 4-stage subtitle/reading-transcript pipeline."""

from __future__ import annotations

import argparse
import json
import re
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
    emit_envelope,
    ffprobe_json,
    grapheme_len,
    is_cjk,
    load_config,
    load_json,
    make_envelope,
    redact_path,
    resolve_tool,
    resolve_value,
    run_cmd,
    sha_file,
    tool_version,
    utc_now_iso,
)

SKILL_NAME = "video-transcription"
SKILL_VERSION = "1.0.0"

_SIL_START_RE = re.compile(r"silence_start:\s*([-0-9.]+)")
_SIL_END_RE = re.compile(r"silence_end:\s*([-0-9.]+)\s*\|\s*silence_duration:\s*([-0-9.]+)")
_SRT_TIME_RE = re.compile(r"^(\d{2}:\d{2}:\d{2}[.,]\d{3})\s+-->\s+(\d{2}:\d{2}:\d{2}[.,]\d{3})$")


def _fmt_srt_ms(ms: int) -> str:
    ms = max(0, int(ms))
    h, rem = divmod(ms, 3600000)
    m, rem = divmod(rem, 60000)
    s, rem = divmod(rem, 1000)
    return f"{h:02d}:{m:02d}:{s:02d},{rem:03d}"


def _parse_srt_ms(ts: str) -> int:
    parts = ts.replace(",", ".").split(":")
    sec, ms = parts[-1].split(".")
    if int(sec) >= 60 or int(parts[-2]) >= 60:
        raise VskitError("caption_timeline", f"Invalid SRT timestamp field >= 60: {ts!r}", exit_code=1)
    return 1000 * (int(sec) + 60 * int(parts[-2]) + (3600 * int(parts[0]) if len(parts) == 3 else 0)) + int(ms)


def _speech_windows_ms(ffmpeg_bin: str, wav_path: Path, dur_ms: int) -> list[tuple[int, int]]:
    proc = run_cmd(
        [ffmpeg_bin, "-nostdin", "-hide_banner", "-v", "info", "-i", str(wav_path), "-af", "silencedetect=noise=-38dB:d=0.25", "-f", "null", "-"],
        timeout=180,
        check=True,
    )
    sil: list[tuple[int, int]] = []
    cur: int | None = None
    for line in proc.stderr.splitlines():
        ms = _SIL_START_RE.search(line)
        if ms:
            cur = max(0, int(round(float(ms.group(1)) * 1000)))
            continue
        me = _SIL_END_RE.search(line)
        if me:
            ev = int(round(float(me.group(1)) * 1000))
            dv = int(round(float(me.group(2)) * 1000))
            sil.append((cur if cur is not None else max(0, ev - dv), ev))
            cur = None
    wins: list[tuple[int, int]] = []
    pos = 0
    for s0, s1 in sorted(sil):
        if s0 > pos + 20:
            wins.append((pos, s0))
        pos = max(pos, s1)
    if dur_ms > pos + 20:
        wins.append((pos, dur_ms))
    return wins or [(0, dur_ms)]


def _parse_whisper_json(path: Path) -> list[dict[str, Any]]:
    doc = load_json(path)
    out: list[dict[str, Any]] = []
    # Support whisper.cpp JSON format (`transcription` list with offsets.from / offsets.to) or generic `segments` list
    if isinstance(doc.get("transcription"), list):
        for seg in doc["transcription"]:
            off = seg.get("offsets") or {}
            t0 = int(off.get("from", 0))
            t1 = int(off.get("to", t0 + 1000))
            txt = str(seg.get("text") or "").strip()
            if txt and t1 > t0:
                out.append({"start_ms": t0, "end_ms": t1, "text": txt})
    elif isinstance(doc.get("segments"), list):
        for seg in doc["segments"]:
            t0 = int(seg.get("start_ms", round(float(seg.get("start", 0.0)) * 1000)))
            t1 = int(seg.get("end_ms", round(float(seg.get("end", 0.0)) * 1000)))
            txt = str(seg.get("text") or "").strip()
            if txt and t1 > t0:
                out.append({"start_ms": t0, "end_ms": t1, "text": txt})
    return out


def _cjk_latin_spacing(text: str) -> str:
    res: list[str] = []
    for ch in text:
        if res:
            prev = res[-1]
            if (is_cjk(prev) and ch.isascii() and ch.isalnum()) or (prev.isascii() and prev.isalnum() and is_cjk(ch)):
                res.append(" ")
        res.append(ch)
    return re.sub(r"[ \t]+", " ", "".join(res)).strip()


def _split_text_to_grapheme_cap(text: str, hard_cap: int, target_cap: int) -> list[str]:
    if grapheme_len(text) <= hard_cap:
        return [text]
    # Split on inner punctuation first
    tokens = [t.strip() for t in re.split(r"([，。、；：！？,\.\?!])", text) if t.strip()]
    chunks: list[str] = []
    cur = ""
    for tok in tokens:
        if tok in "，。、；：！？,.?!" and cur:
            if grapheme_len(cur + tok) <= hard_cap:
                cur += tok
                continue
        if not cur:
            cur = tok
        elif grapheme_len(cur + tok) <= target_cap:
            cur += tok
        elif grapheme_len(cur + tok) <= hard_cap:
            cur += tok
            chunks.append(cur)
            cur = ""
        else:
            chunks.append(cur)
            cur = tok
    if cur:
        chunks.append(cur)

    # Hard wrap any remaining oversized chunk without splitting graphemes
    final_chunks: list[str] = []
    for ch in chunks:
        if grapheme_len(ch) <= hard_cap:
            final_chunks.append(ch)
            continue
        buf = ""
        for char in ch:
            if grapheme_len(buf + char) > hard_cap and buf:
                final_chunks.append(buf.strip())
                buf = char
            else:
                buf += char
        if buf.strip():
            final_chunks.append(buf.strip())
    return [c for c in final_chunks if c]


def _normalize_segments(
    raw_doc: dict[str, Any],
    profile: dict[str, Any],
    hallucinations: list[str],
    glossary: dict[str, Any],
) -> tuple[list[tuple[int, int, str]], str, dict[str, Any]]:
    offset_ms = int(raw_doc.get("offset_ms", 0))
    trim_ms = int(raw_doc.get("trim_start_ms", 0))
    shift_ms = offset_ms + trim_ms
    dur_ms = raw_doc.get("video_duration_ms")
    wins = raw_doc.get("speech_windows_ms") or []

    fillers = list(profile.get("filler_terms") or [])
    standalone_only = set(profile.get("filler_standalone_only") or [])
    inline_fillers = [f for f in fillers if f not in standalone_only]
    term_rep = dict(profile.get("term_replacements") or {})
    strip_trail = str(profile.get("strip_trailing_punct", "，。、；："))
    hard_cap = int(profile.get("max_graphemes_hard", 18))
    target_cap = int(profile.get("max_graphemes_target", 16))
    min_cue_ms = int(round(float(profile.get("cue_min_s", 1.5)) * 1000))

    stats = {"filler_removed": 0, "hallucinations_dropped": 0, "out_of_window_dropped": 0, "glossary_hits": 0, "spaces_inserted": 0}

    cleaned_raw: list[tuple[int, int, str]] = []
    for seg in raw_doc.get("segments", []):
        st = int(seg["start_ms"])
        en = int(seg["end_ms"])
        txt = str(seg["text"]).replace("\r", " ").replace("\n", " ").strip()
        if not txt:
            continue

        # Stage 1a: Drop universal hallucinations
        if any(h.lower() in txt.lower() for h in hallucinations):
            stats["hallucinations_dropped"] += 1
            continue

        # Stage 1b: Drop phantom cues outside speech windows (in local analysis wav coords)
        if wins:
            overlaps = any(min(en, w1) - max(st, w0) >= 80 for w0, w1 in wins)
            if not overlaps:
                stats["out_of_window_dropped"] += 1
                continue

        # Stage 1c: Strip fillers
        if txt.strip(" ，。！？,.!?") in standalone_only:
            stats["filler_removed"] += 1
            continue
        for f in sorted(inline_fillers, key=len, reverse=True):
            if f in txt:
                txt = txt.replace(f, "")
                stats["filler_removed"] += 1
        txt = re.sub(r"\s+", " ", txt).strip(" ，、")
        if not txt or txt.strip(" ，。！？,.!?") in standalone_only:
            stats["filler_removed"] += 1
            continue

        # Stage 2: CJK-Latin spacing, glossary/contract replacements, and casing
        if profile.get("cjk_latin_space", True):
            spaced = _cjk_latin_spacing(txt)
            if spaced != txt:
                stats["spaces_inserted"] += 1
                txt = spaced
        for k, v in term_rep.items():
            pat = rf"(?<![A-Za-z0-9]){re.escape(k)}(?![A-Za-z0-9])" if k.isascii() else re.escape(k)
            new_txt, cnt = re.subn(pat, v, txt)
            if cnt:
                stats["glossary_hits"] += cnt
                txt = new_txt
        for rep in glossary.get("replacements", []):
            fr, to = rep.get("from", ""), rep.get("to", "")
            ctx = rep.get("context_any") or []
            if fr and fr in txt and (not ctx or any(c in txt for c in ctx)):
                txt = txt.replace(fr, to)
                stats["glossary_hits"] += 1
        for case_tok in glossary.get("casing", []):
            pat = rf"(?<![A-Za-z0-9]){re.escape(case_tok)}(?![A-Za-z0-9])" if case_tok.isascii() else re.escape(case_tok)
            txt = re.sub(pat, case_tok, txt, flags=re.I)
        if profile.get("cjk_latin_space", True):
            txt = _cjk_latin_spacing(txt)

        abs_st = max(offset_ms, st + shift_ms)
        abs_en = st + shift_ms if en <= st else en + shift_ms
        if dur_ms is not None:
            abs_en = min(int(dur_ms), abs_en)
        if abs_en > abs_st:
            cleaned_raw.append((abs_st, abs_en, txt))

    # Build reading edition before stripping trailing punctuation / splitting lines
    reading_sents: list[str] = []
    for _, _, txt in cleaned_raw:
        t = txt.strip()
        if not re.search(r"[。！？.!?][”'\"）)]?\s*$", t):
            t += "。"
        reading_sents.append(t)
    reading_md = "\n\n".join(" ".join(reading_sents[i : i + 3]) for i in range(0, len(reading_sents), 3)) + ("\n" if reading_sents else "暂无转写内容。\n")

    # Stage 3 & 4: Strip trailing soft punct for SRT, split <= 18 graphemes, merge tiny cues
    split_cues: list[tuple[int, int, str]] = []
    for abs_st, abs_en, txt in cleaned_raw:
        line_txt = txt.rstrip(strip_trail).strip() or txt
        parts = _split_text_to_grapheme_cap(line_txt, hard_cap, target_cap)
        if len(parts) == 1:
            split_cues.append((abs_st, abs_en, parts[0].rstrip(strip_trail).strip()))
            continue
        weights = [max(1, grapheme_len(p)) for p in parts]
        total_w = sum(weights)
        span = abs_en - abs_st
        cur_t = abs_st
        for idx, (p, w) in enumerate(zip(parts, weights)):
            nxt_t = abs_en if idx == len(parts) - 1 else min(abs_en - 10, cur_t + max(10, round(span * w / total_w)))
            clean_p = p.rstrip(strip_trail).strip()
            if clean_p and nxt_t > cur_t:
                split_cues.append((cur_t, nxt_t, clean_p))
            cur_t = nxt_t

    # Merge tiny consecutive cues (< min_cue_ms) if combined length <= hard_cap
    merged: list[tuple[int, int, str]] = []
    for st, en, txt in split_cues:
        if merged and (merged[-1][1] - merged[-1][0] < min_cue_ms) and (st - merged[-1][1] <= 300):
            cand = (merged[-1][2] + " " + txt) if (merged[-1][2][-1].isascii() and txt[0].isascii()) else (merged[-1][2] + txt)
            cand = _cjk_latin_spacing(cand) if profile.get("cjk_latin_space", True) else cand
            if grapheme_len(cand) <= hard_cap:
                merged[-1] = (merged[-1][0], en, cand)
                continue
        merged.append((st, en, txt))

    # Clamp monotonic non-overlapping
    final_cues: list[tuple[int, int, str]] = []
    for st, en, txt in merged:
        if final_cues and st < final_cues[-1][1]:
            st = final_cues[-1][1]
        if en > st:
            final_cues.append((st, en, txt))

    return final_cues, reading_md, stats


def _lint_srt(
    srt_path: Path,
    reading_path: Path | None,
    profile: dict[str, Any],
    contract_policy: dict[str, Any] | None,
    dur_s: float | None,
) -> tuple[list[dict[str, str]], list[dict[str, str]], dict[str, Any]]:
    errors: list[dict[str, str]] = []
    warnings: list[dict[str, str]] = []
    text = srt_path.read_text(encoding="utf-8-sig").replace("\r\n", "\n").strip()
    blocks = re.split(r"\n[ \t]*\n", text) if text else []
    if not blocks:
        return [{"code": "caption_empty", "detail": "SRT contains no cues"}], warnings, {"count": 0}

    standalone_only = set(profile.get("filler_standalone_only") or [])
    fillers = [f for f in (profile.get("filler_terms") or []) if f not in standalone_only]
    term_rep = dict(profile.get("term_replacements") or {})
    if contract_policy:
        fillers = sorted(set(fillers) | set(contract_policy.get("filler_terms") or []))
        term_rep.update(contract_policy.get("term_replacements") or {})

    hard_cap = int(profile.get("max_graphemes_hard", 18))
    target_cap = int(profile.get("max_graphemes_target", 16))
    prev_end = -1
    max_g = 0
    over_target = 0
    in_dur_target = 0
    cues_count = 0

    for idx, blk in enumerate(blocks, start=1):
        lines = blk.splitlines()
        if len(lines) != 3 or lines[0].strip() != str(idx):
            errors.append({"code": "caption_cue_not_single_line_plain_text", "detail": f"Block {idx} malformed or multiline"})
            continue
        m = _SRT_TIME_RE.fullmatch(lines[1].strip())
        cue_txt = lines[2].strip()
        if not m or not cue_txt or re.search(r"[<>\0]", cue_txt):
            errors.append({"code": "caption_cue_not_single_line_plain_text", "detail": f"Cue {idx} timing/text invalid"})
            continue
        st = _parse_srt_ms(m.group(1))
        en = _parse_srt_ms(m.group(2))
        if not (0 <= st < en) or st < prev_end:
            errors.append({"code": "caption_timeline", "detail": f"Cue {idx} overlaps or non-monotonic ({st}..{en})"})
        if dur_s is not None and en > int(round(dur_s * 1000)):
            errors.append({"code": "caption_out_of_bounds_or_unclean", "detail": f"Cue {idx} ends at {en}ms > {dur_s}s"})
        if any(f in cue_txt for f in fillers) or any(re.search(rf"\b{re.escape(k)}\b", cue_txt) for k in term_rep):
            errors.append({"code": "caption_out_of_bounds_or_unclean", "detail": f"Cue {idx} retains blocked filler or unreplaced term"})

        g = grapheme_len(cue_txt)
        max_g = max(max_g, g)
        if g > hard_cap:
            errors.append({"code": "caption_chinese_line_too_long", "detail": f"Cue {idx} has {g} graphemes > {hard_cap}"})
        elif g > target_cap:
            over_target += 1
            warnings.append({"code": "caption_chinese_line_target", "detail": f"Cue {idx} has {g} > {target_cap}"})

        if 1500 <= (en - st) <= 3500:
            in_dur_target += 1
        cues_count += 1
        prev_end = en

    if reading_path and reading_path.is_file():
        r_txt = reading_path.read_text(encoding="utf-8")
        if reading_path.suffix != ".md" or not any(
            p.strip() and re.search(r"[。！？.!?][”'\"）)]?\s*$", p) for p in re.split(r"\n\s*\n", r_txt)
        ):
            errors.append({"code": "reading_track_not_punctuated", "detail": "Reading transcript lacks punctuated paragraphs"})

    return errors, warnings, {
        "count": cues_count,
        "max_graphemes": max_g,
        "over_16": over_target,
        "duration_in_target_pct": round(in_dur_target / max(1, cues_count), 3),
    }


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Dual-pass video transcription tool")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--config", type=Path)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")
        p.add_argument("--ffmpeg", type=str)
        p.add_argument("--ffprobe", type=str)

    p1 = sub.add_parser("pass1")
    p1.add_argument("--input", type=Path, nargs="+", required=True)
    p1.add_argument("--out-dir", type=Path, required=True)
    p1.add_argument("--whisper-cli", type=str)
    p1.add_argument("--model", type=str)
    p1.add_argument("--language", default="zh")
    p1.add_argument("--threads", type=int, default=4)
    add_common(p1)

    p2 = sub.add_parser("pass2")
    p2.add_argument("--voice", type=Path, required=True)
    p2.add_argument("--offset-ms", type=int, default=0)
    p2.add_argument("--trim-start-ms", type=int, default=0)
    p2.add_argument("--video-duration-s", type=float)
    p2.add_argument("--profile", type=Path)
    p2.add_argument("--glossary", type=Path)
    p2.add_argument("--hallucinations", type=Path)
    p2.add_argument("--whisper-cli", type=str)
    p2.add_argument("--model", type=str)
    p2.add_argument("--language", default="zh")
    p2.add_argument("--threads", type=int, default=4)
    p2.add_argument("--out-dir", type=Path, required=True)
    add_common(p2)

    p_norm = sub.add_parser("normalize")
    p_norm.add_argument("--raw", type=Path, required=True)
    p_norm.add_argument("--voice", type=Path)
    p_norm.add_argument("--offset-ms", type=int)
    p_norm.add_argument("--allow-offset-override", action="store_true")
    p_norm.add_argument("--profile", type=Path)
    p_norm.add_argument("--glossary", type=Path)
    p_norm.add_argument("--hallucinations", type=Path)
    p_norm.add_argument("--out-dir", type=Path, required=True)
    add_common(p_norm)

    p_lint = sub.add_parser("lint")
    p_lint.add_argument("--srt", type=Path, required=True)
    p_lint.add_argument("--reading", type=Path)
    p_lint.add_argument("--profile", type=Path)
    p_lint.add_argument("--contract-policy", type=Path)
    p_lint.add_argument("--video-duration-s", type=float)
    add_common(p_lint)

    args = parser.parse_args(argv)
    try:
        cfg = load_config(args.config)
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        warnings: list[dict[str, str]] = []
        errors: list[dict[str, str]] = []
        metrics: dict[str, Any] = {}
        tools: dict[str, str | None] = {}
        ok = True
        exit_code = 0

        if args.command == "pass1":
            ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=True)
            whisper_bin = resolve_tool("whisper-cli", args.whisper_cli, cfg, required=True)
            model = resolve_value(args.model, "VIDEO_SKILLS_WHISPER_MODEL", cfg, ("tools", "whisper_model"), default="mock-model")
            assert ffmpeg_bin and whisper_bin
            args.out_dir.mkdir(parents=True, exist_ok=True)
            for inp in args.input:
                inputs.append(artifact_entry("raw_media", inp, base_dir=inp.parent))
                wav = args.out_dir / f".{inp.stem}_16k.wav"
                base = args.out_dir / inp.stem
                run_cmd([ffmpeg_bin, "-y", "-nostdin", "-v", "error", "-i", str(inp), "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav)], dry_run=args.dry_run, check=True)
                run_cmd([whisper_bin, "-m", str(model), "-f", str(wav), "-l", args.language, "-oj", "-of", str(base), "-t", str(args.threads)], dry_run=args.dry_run, check=True)
                if not args.dry_run:
                    raw_j = Path(f"{base}.json")
                    segs = _parse_whisper_json(raw_j) if raw_j.is_file() else []
                    atomic_write_text(raw_j, json.dumps({"schema": "video-asr-raw/1", "purpose": "roughcut_reference_only", "segments": segs}, ensure_ascii=False, indent=2) + "\n")
                    atomic_write_text(args.out_dir / f"{inp.stem}.txt", "\n".join(s["text"] for s in segs) + "\n")
                    wav.unlink(missing_ok=True)
                    outputs.append(artifact_entry("pass1_json", raw_j, base_dir=args.out_dir))
            metrics = {"purpose": "roughcut_reference_only", "files": len(args.input)}

        elif args.command == "pass2":
            ffmpeg_bin = resolve_tool("ffmpeg", args.ffmpeg, cfg, required=True)
            ffprobe_bin = resolve_tool("ffprobe", args.ffprobe, cfg, required=True)
            whisper_bin = resolve_tool("whisper-cli", args.whisper_cli, cfg, required=True)
            model = resolve_value(args.model, "VIDEO_SKILLS_WHISPER_MODEL", cfg, ("tools", "whisper_model"), default="mock-model")
            assert ffmpeg_bin and ffprobe_bin and whisper_bin
            tools = {"ffmpeg": tool_version(ffmpeg_bin), "whisper_cli": redact_path(whisper_bin)}

            prof = load_json(args.profile or (SKILL_ROOT / "references" / "subtitle-profile.zh-v1.json"))
            hal = load_json(args.hallucinations or (SKILL_ROOT / "references" / "hallucination-phrases.json")).get("phrases", [])
            gl_path = resolve_value(str(args.glossary) if args.glossary else None, "VIDEO_SKILLS_GLOSSARY", cfg, ("transcription", "glossary"))
            glossary = load_json(gl_path) if gl_path and Path(gl_path).is_file() else load_json(SKILL_ROOT / "references" / "glossary.example.json")

            args.out_dir.mkdir(parents=True, exist_ok=True)
            wav16 = args.out_dir / ".pass2_16k.wav"
            trim_s = args.trim_start_ms / 1000.0
            ff_cmd = [ffmpeg_bin, "-y", "-nostdin", "-v", "error"]
            if args.trim_start_ms > 0:
                ff_cmd.extend(["-ss", f"{trim_s:.3f}"])
            ff_cmd.extend(["-i", str(args.voice), "-vn", "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav16)])
            run_cmd(ff_cmd, dry_run=args.dry_run, check=True)

            base_out = args.out_dir / ".whisper_tmp"
            run_cmd([whisper_bin, "-m", str(model), "-f", str(wav16), "-l", args.language, "-oj", "-of", str(base_out), "-t", str(args.threads)], dry_run=args.dry_run, check=True)

            if not args.dry_run:
                dur_16k_ms = int(round(float(ffprobe_json(ffprobe_bin, wav16)["format"]["duration"]) * 1000))
                wins_ms = _speech_windows_ms(ffmpeg_bin, wav16, dur_16k_ms)
                tmp_json = Path(f"{base_out}.json")
                segs = _parse_whisper_json(tmp_json) if tmp_json.is_file() else []
                tmp_json.unlink(missing_ok=True)
                wav16.unlink(missing_ok=True)

                raw_doc = {
                    "schema": "video-asr-raw/1",
                    "purpose": "pass2_aligned",
                    "voice_sha256": sha_file(args.voice),
                    "offset_ms": int(args.offset_ms),
                    "trim_start_ms": int(args.trim_start_ms),
                    "video_duration_ms": int(round(args.video_duration_s * 1000)) if args.video_duration_s else None,
                    "speech_windows_ms": wins_ms,
                    "segments": segs,
                }
                raw_out = args.out_dir / "asr_raw.json"
                atomic_write_text(raw_out, json.dumps(raw_doc, ensure_ascii=False, indent=2) + "\n")

                cues, reading_md, st_metrics = _normalize_segments(raw_doc, prof, hal, glossary)
                srt_body = "\n".join(f"{i}\n{_fmt_srt_ms(st)} --> {_fmt_srt_ms(en)}\n{tx}\n" for i, (st, en, tx) in enumerate(cues, start=1))
                srt_out = args.out_dir / "subtitles_clean.srt"
                read_out = args.out_dir / "reading_transcript.md"
                atomic_write_text(srt_out, srt_body, mode=0o600)
                atomic_write_text(read_out, reading_md, mode=0o600)

                l_errs, l_warns, l_metrics = _lint_srt(srt_out, read_out, prof, None, args.video_duration_s)
                warnings.extend(l_warns)
                errors.extend(l_errs)
                ok = len(errors) == 0
                exit_code = 0 if ok else 1

                tr_rep = {
                    "schema": "video-transcription-report/1",
                    "pass": 2,
                    "input": artifact_entry("voice", args.voice, base_dir=args.voice.parent),
                    "offset_ms": args.offset_ms,
                    "trim_start_ms": args.trim_start_ms,
                    "stages": st_metrics,
                    "cues": l_metrics,
                    "lint_pass": ok,
                }
                atomic_write_text(args.out_dir / "transcription_report.json", json.dumps(tr_rep, ensure_ascii=False, indent=2) + "\n")
                outputs = [
                    artifact_entry("asr_raw", raw_out, base_dir=args.out_dir),
                    artifact_entry("srt", srt_out, base_dir=args.out_dir),
                    artifact_entry("reading_transcript", read_out, base_dir=args.out_dir),
                    artifact_entry("transcription_report", args.out_dir / "transcription_report.json", base_dir=args.out_dir),
                ]
                metrics = {"stages": st_metrics, "cues": l_metrics}
            inputs = [artifact_entry("voice", args.voice, base_dir=args.voice.parent)]

        elif args.command == "normalize":
            raw_doc = load_json(args.raw)
            if raw_doc.get("purpose") != "pass2_aligned":
                raise VskitError(
                    "pass1_raw_forbidden_for_subtitles",
                    f"normalize only accepts purpose='pass2_aligned', got {raw_doc.get('purpose')!r}",
                    exit_code=2,
                )
            v_sha = str(raw_doc.get("voice_sha256") or "")
            if not re.fullmatch(r"[0-9a-f]{64}", v_sha) or raw_doc.get("offset_ms") is None:
                raise VskitError(
                    "missing_voice_binding",
                    "asr_raw.json must bind voice_sha256 and offset_ms from clean vocal Pass 2",
                    exit_code=2,
                )
            if args.voice is not None and sha_file(args.voice) != v_sha:
                raise VskitError(
                    "voice_binding_mismatch",
                    f"--voice SHA256 does not match bound voice_sha256 in {args.raw.name}",
                    exit_code=2,
                )
            if args.offset_ms is not None and int(args.offset_ms) != int(raw_doc["offset_ms"]):
                if not args.allow_offset_override:
                    raise VskitError(
                        "offset_override_forbidden",
                        "Overriding bound offset_ms requires explicit --allow-offset-override",
                        exit_code=2,
                    )
                raw_doc["offset_ms"] = int(args.offset_ms)
            prof = load_json(args.profile or (SKILL_ROOT / "references" / "subtitle-profile.zh-v1.json"))
            hal = load_json(args.hallucinations or (SKILL_ROOT / "references" / "hallucination-phrases.json")).get("phrases", [])
            gl_path = resolve_value(str(args.glossary) if args.glossary else None, "VIDEO_SKILLS_GLOSSARY", cfg, ("transcription", "glossary"))
            glossary = load_json(gl_path) if gl_path and Path(gl_path).is_file() else load_json(SKILL_ROOT / "references" / "glossary.example.json")

            cues, reading_md, st_metrics = _normalize_segments(raw_doc, prof, hal, glossary)
            args.out_dir.mkdir(parents=True, exist_ok=True)
            srt_out = args.out_dir / "subtitles_clean.srt"
            read_out = args.out_dir / "reading_transcript.md"
            if not args.dry_run:
                srt_body = "\n".join(f"{i}\n{_fmt_srt_ms(st)} --> {_fmt_srt_ms(en)}\n{tx}\n" for i, (st, en, tx) in enumerate(cues, start=1))
                atomic_write_text(srt_out, srt_body)
                atomic_write_text(read_out, reading_md)
                dur_s = raw_doc["video_duration_ms"] / 1000.0 if raw_doc.get("video_duration_ms") else None
                l_errs, l_warns, l_metrics = _lint_srt(srt_out, read_out, prof, None, dur_s)
                warnings.extend(l_warns)
                errors.extend(l_errs)
                ok = len(errors) == 0
                exit_code = 0 if ok else 1
                outputs = [artifact_entry("srt", srt_out, base_dir=args.out_dir), artifact_entry("reading_transcript", read_out, base_dir=args.out_dir)]
                metrics = {"stages": st_metrics, "cues": l_metrics}
            inputs = [artifact_entry("asr_raw", args.raw, base_dir=args.raw.parent)]

        elif args.command == "lint":
            prof = load_json(args.profile or (SKILL_ROOT / "references" / "subtitle-profile.zh-v1.json"))
            c_pol = load_json(args.contract_policy) if args.contract_policy else None
            errors, warnings, metrics = _lint_srt(args.srt, args.reading, prof, c_pol, args.video_duration_s)
            inputs = [artifact_entry("srt", args.srt, base_dir=args.srt.parent)]
            ok = len(errors) == 0
            exit_code = 0 if ok else 1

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
