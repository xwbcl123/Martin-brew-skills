#!/usr/bin/env python3
"""Shared stdlib-only utility kit vendored identically across video-* skills."""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import stat
import subprocess
import tempfile
import unicodedata
from datetime import datetime, timezone
from fractions import Fraction
from pathlib import Path
from typing import Any

VSKIT_VERSION = "1.0.0"

FORBIDDEN_CONFIG_KEYS = frozenset({
    "approvals",
    "authorization",
    "authorizations",
    "privacy_escalation",
    "rights_clearance",
    "publish_authorized",
})

CHANNEL_RE = re.compile(r"^UC[A-Za-z0-9_-]{22}$")
SAFE_REL_RE = re.compile(r"^[A-Za-z0-9._/-]+$")

_EMAIL_RE = re.compile(r"\b([A-Za-z0-9._%+-]+)@(?!example\.(?:com|org)\b)([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
_CHANNEL_FIND_RE = re.compile(r"\bUC(?!xxxxxxxxxxxxxxxxxxxxxx\b)[A-Za-z0-9_-]{22}\b")
_USER_HOME_RE = re.compile(r"(/Users/|/home/)(?!example(?:/|\b))[^/\s'\"`]+")
_CRED_RE = re.compile(
    r"(?:Bearer\s+[A-Za-z0-9._~+/=-]{8,}|ya29\.[A-Za-z0-9._-]+|GOCSPX-[A-Za-z0-9._-]+|1//[A-Za-z0-9._-]+|access_token=[^\s&'\"]+)"
)


class VskitError(Exception):
    """Structured error carrying exit code and machine-readable error code."""

    def __init__(self, code: str, detail: str, *, exit_code: int = 2) -> None:
        super().__init__(detail)
        self.code = code
        self.detail = detail
        self.exit_code = exit_code


def utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def canonical_bytes(obj: Any) -> bytes:
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def canonical_str(obj: Any) -> str:
    return canonical_bytes(obj).decode("utf-8")


def sha_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha_file(path: Path | str) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def atomic_write_bytes(path: Path | str, data: bytes, *, exclusive: bool = False, mode: int = 0o600) -> None:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    if exclusive and p.exists():
        raise VskitError("target_exists", f"Refusing to overwrite existing file: {p}", exit_code=2)
    fd, tmp_name = tempfile.mkstemp(prefix=".vskit-", suffix=".tmp", dir=str(p.parent))
    tmp_path = Path(tmp_name)
    try:
        os.fchmod(fd, mode)
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if exclusive:
            try:
                os.link(tmp_name, str(p))
            except FileExistsError as exc:
                raise VskitError("target_exists", f"Target created concurrently: {p}", exit_code=2) from exc
        else:
            os.replace(tmp_name, str(p))
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def atomic_write_text(path: Path | str, text: str, *, exclusive: bool = False, mode: int = 0o600) -> None:
    atomic_write_bytes(path, text.encode("utf-8"), exclusive=exclusive, mode=mode)


def copy_exact(src: Path | str, dst: Path | str, *, mode: int = 0o600) -> None:
    src_p = Path(src)
    dst_p = Path(dst)
    if not src_p.is_file() or src_p.is_symlink():
        raise VskitError("invalid_source_file", f"Source must be a regular non-symlink file: {src_p}", exit_code=2)
    data = src_p.read_bytes()
    atomic_write_bytes(dst_p, data, exclusive=True, mode=mode)
    st = dst_p.lstat()
    if stat.S_ISLNK(st.st_mode) or not stat.S_ISREG(st.st_mode):
        raise VskitError("unsafe_copy", f"Copied file is not regular: {dst_p}", exit_code=1)
    if st.st_nlink != 1:
        raise VskitError("hardlink_forbidden", f"Copied file must have nlink==1: {dst_p}", exit_code=1)


def load_json(path: Path | str) -> Any:
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise VskitError("invalid_json", f"Cannot read JSON from {path}: {exc}", exit_code=2) from exc


def resolve_config_path(cli_path: str | Path | None = None) -> Path | None:
    if cli_path:
        p = Path(cli_path).expanduser()
        if not p.is_file():
            raise VskitError("config_missing", f"Config file not found: {p}", exit_code=2)
        return p
    env_val = os.environ.get("VIDEO_SKILLS_CONFIG", "").strip()
    if env_val:
        p = Path(env_val).expanduser()
        if not p.is_file():
            raise VskitError("config_missing", f"VIDEO_SKILLS_CONFIG not found: {p}", exit_code=2)
        return p
    default_p = Path("~/.config/video-skills/config.json").expanduser()
    return default_p if default_p.is_file() else None


def _find_forbidden_keys(obj: Any, prefix: str = "") -> list[str]:
    hits: list[str] = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            full = f"{prefix}.{k}" if prefix else str(k)
            if str(k) in FORBIDDEN_CONFIG_KEYS:
                hits.append(full)
            hits.extend(_find_forbidden_keys(v, full))
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            hits.extend(_find_forbidden_keys(item, f"{prefix}[{idx}]"))
    return hits


def load_config(cli_path: str | Path | None = None, *, require_file: bool = False) -> dict[str, Any]:
    path = resolve_config_path(cli_path)
    if path is None:
        if require_file:
            raise VskitError("config_missing", "No video-skills config found", exit_code=2)
        return {}
    cfg = load_json(path)
    if not isinstance(cfg, dict) or "profiles" not in cfg or not isinstance(cfg["profiles"], dict):
        raise VskitError("config_invalid_structure", "Config must be a JSON object with top-level 'profiles' map", exit_code=2)
    forbidden = _find_forbidden_keys(cfg)
    if forbidden:
        raise VskitError("config_forbidden_key", f"Forbidden authorization/approval keys in config: {forbidden}", exit_code=2)
    return cfg


def resolve_value(
    cli_val: Any,
    env_var: str | None,
    cfg: dict[str, Any],
    cfg_keys: tuple[str, ...],
    default: Any = None,
) -> Any:
    if cli_val is not None:
        return cli_val
    if env_var:
        ev = os.environ.get(env_var, "").strip()
        if ev:
            return ev
    cur: Any = cfg
    for key in cfg_keys:
        if isinstance(cur, dict) and key in cur and cur[key] is not None:
            cur = cur[key]
        else:
            cur = None
            break
    if cur is not None:
        return cur
    return default


def resolve_tool(name: str, cli_val: str | None = None, cfg: dict[str, Any] | None = None, *, required: bool = True) -> str | None:
    cfg = cfg or {}
    env_name = "VIDEO_SKILLS_" + name.upper().replace("-", "_")
    tools_map = cfg.get("tools", {}) if isinstance(cfg.get("tools"), dict) else {}
    cfg_key = name.replace("-", "_")
    candidate = cli_val or os.environ.get(env_name, "").strip() or tools_map.get(cfg_key) or tools_map.get(name)
    if candidate:
        cand_str = str(Path(str(candidate)).expanduser())
        if os.path.sep in cand_str:
            p = Path(cand_str)
            if p.is_file() and os.access(p, os.X_OK):
                return str(p)
            if required:
                raise VskitError("tool_missing", f"Configured tool '{name}' is not executable: {cand_str}", exit_code=3)
            return None
        resolved = shutil.which(cand_str)
        if resolved:
            return resolved
        if required:
            raise VskitError("tool_missing", f"Configured tool '{name}' not found on PATH: {cand_str}", exit_code=3)
        return None
    resolved = shutil.which(name)
    if resolved:
        return resolved
    if required:
        raise VskitError("tool_missing", f"Required tool '{name}' not found on PATH", exit_code=3)
    return None


def tool_version(bin_path: str | None) -> str | None:
    if not bin_path:
        return None
    try:
        res = subprocess.run([bin_path, "-version"], capture_output=True, text=True, timeout=10)
        if res.returncode != 0:
            res = subprocess.run([bin_path, "--version"], capture_output=True, text=True, timeout=10)
        first = (res.stdout or res.stderr or "").strip().splitlines()[0]
        return first[:120]
    except (OSError, subprocess.SubprocessError, IndexError):
        return None


def run_cmd(
    argv: list[str],
    *,
    timeout: int = 300,
    dry_run: bool = False,
    check: bool = True,
    env: dict[str, str] | None = None,
) -> subprocess.CompletedProcess[str]:
    if dry_run:
        return subprocess.CompletedProcess(argv, 0, stdout="", stderr="")
    merged_env = os.environ.copy()
    if env:
        merged_env.update(env)
    proc = subprocess.run(argv, capture_output=True, text=True, timeout=timeout, env=merged_env)
    if check and proc.returncode != 0:
        stderr_tail = (proc.stderr or "")[-4096:]
        raise VskitError(
            "subprocess_failed",
            f"Command exited {proc.returncode}: {' '.join(argv[:4])} ... | {stderr_tail.strip()}",
            exit_code=1,
        )
    return proc


def ffprobe_json(ffprobe_bin: str, media_path: Path | str, *, count_frames: bool = False) -> dict[str, Any]:
    argv = [ffprobe_bin, "-v", "error", "-show_streams", "-show_format", "-of", "json"]
    if count_frames:
        argv.insert(3, "-count_frames")
    argv.append(str(media_path))
    proc = run_cmd(argv, timeout=120, check=True)
    try:
        return json.loads(proc.stdout)
    except json.JSONDecodeError as exc:
        raise VskitError("ffprobe_invalid_json", f"Invalid ffprobe JSON for {media_path}: {exc}", exit_code=1) from exc


def video_stream(probe: dict[str, Any]) -> dict[str, Any]:
    vids = [
        s for s in probe.get("streams", [])
        if s.get("codec_type") == "video" and not s.get("disposition", {}).get("attached_pic")
    ]
    if len(vids) != 1:
        raise VskitError("video_stream_count", f"Expected 1 video stream, found {len(vids)}", exit_code=1)
    return vids[0]


def audio_streams(probe: dict[str, Any]) -> list[dict[str, Any]]:
    return [s for s in probe.get("streams", []) if s.get("codec_type") == "audio"]


def count_frames(ffprobe_bin: str, media_path: Path | str) -> int:
    probe = ffprobe_json(ffprobe_bin, media_path, count_frames=True)
    v = video_stream(probe)
    raw = v.get("nb_read_frames") or v.get("nb_frames")
    if raw is not None and str(raw).isdigit():
        return int(raw)
    proc = run_cmd(
        [ffprobe_bin, "-v", "error", "-select_streams", "v:0", "-count_packets", "-show_entries", "stream=nb_read_packets", "-of", "csv=p=0", str(media_path)],
        timeout=120,
        check=True,
    )
    txt = proc.stdout.strip()
    if not txt.isdigit():
        raise VskitError("frame_count_unavailable", f"Cannot count frames for {media_path}: {txt!r}", exit_code=1)
    return int(txt)


def frames(seconds: float, fps: int = 30, mode: str = "round") -> int:
    import math

    val = float(seconds) * fps
    if mode == "floor":
        return int(math.floor(val + 1e-9))
    return int(round(val))


def exact_time(frame: int, fps: int = 30) -> str:
    """Truncate frame/fps downward to 6 decimal places to avoid rounding past next frame."""
    import math

    micro = int(math.floor((int(frame) * 1_000_000) / int(fps)))
    return f"{micro // 1_000_000}.{micro % 1_000_000:06d}"


def ebur128_measure(ffmpeg_bin: str, media_path: Path | str, *, stream_spec: str = "0:a:0") -> dict[str, float]:
    proc = run_cmd(
        [
            ffmpeg_bin, "-nostdin", "-hide_banner", "-v", "info", "-xerror",
            "-i", str(media_path), "-map", stream_spec, "-vn",
            "-af", "ebur128=peak=true", "-f", "null", "-",
        ],
        timeout=600,
        check=True,
    )
    summary = proc.stderr.rsplit("Summary:", 1)[-1]
    loud = re.search(r"\bI:\s*(-?[\d.]+)\s*LUFS", summary)
    peak = re.search(r"\bPeak:\s*(-?[\d.]+)\s*dBFS", summary)
    lra = re.search(r"\bLRA:\s*(-?[\d.]+)\s*LU", summary)
    if not loud or not peak:
        raise VskitError("ebur128_parse_failed", f"Could not parse ebur128 summary for {media_path}", exit_code=1)
    return {
        "I": float(loud.group(1)),
        "TP": float(peak.group(1)),
        "LRA": float(lra.group(1)) if lra else 0.0,
    }


def is_cjk(ch: str) -> bool:
    code = ord(ch)
    return (
        0x4E00 <= code <= 0x9FFF
        or 0x3400 <= code <= 0x4DBF
        or 0xF900 <= code <= 0xFAFF
        or 0x20000 <= code <= 0x2EBEF
    )


def grapheme_len(s: str) -> int:
    r"""Approximate Unicode extended grapheme clusters (\X) in stdlib Python."""
    if not s:
        return 0
    chars = list(s)
    count = 0
    i = 0
    n = len(chars)
    while i < n:
        ch = chars[i]
        if ch == "\r" and i + 1 < n and chars[i + 1] == "\n":
            count += 1
            i += 2
            continue
        count += 1
        cp = ord(ch)
        if 0x1F1E6 <= cp <= 0x1F1FF and i + 1 < n and 0x1F1E6 <= ord(chars[i + 1]) <= 0x1F1FF:
            i += 2
            continue
        i += 1
        while i < n:
            nxt = chars[i]
            ncp = ord(nxt)
            cat = unicodedata.category(nxt)
            if cat in ("Mn", "Mc", "Me") or 0xFE00 <= ncp <= 0xFE0F or 0xE0100 <= ncp <= 0xE01EF or 0x1F3FB <= ncp <= 0x1F3FF:
                i += 1
                continue
            if nxt == "\u200d" and i + 1 < n:
                i += 2
                continue
            break
    return count


def redact(text: str) -> str:
    if not text:
        return text
    out = _EMAIL_RE.sub("user@example.com", text)
    out = _CHANNEL_FIND_RE.sub("UCxxxxxxxxxxxxxxxxxxxxxx", out)
    out = _CRED_RE.sub("<redacted-credential>", out)
    out = _USER_HOME_RE.sub(r"\1example", out)
    out = re.sub(r"GoogleDrive-[^\s/]+", "GoogleDrive-example", out)
    out = out.replace("我的云端硬盘", "cloud-drive")
    return out


def redact_path(path: Path | str, *, base_dir: Path | str | None = None) -> str:
    p = Path(path)
    if base_dir is not None:
        try:
            rel = p.resolve().relative_to(Path(base_dir).resolve())
            return rel.as_posix()
        except ValueError:
            pass
    if not p.is_absolute():
        return redact(p.as_posix())
    return redact(f"<abs>/{p.name}")


def artifact_entry(role: str, path: Path | str, *, base_dir: Path | str | None = None) -> dict[str, Any]:
    p = Path(path)
    if p.exists() and p.is_file():
        return {
            "role": role,
            "path": redact_path(p, base_dir=base_dir),
            "bytes": p.stat().st_size,
            "sha256": sha_file(p),
        }
    return {"role": role, "path": redact_path(p, base_dir=base_dir), "bytes": 0, "sha256": None}


def make_envelope(
    skill: str,
    skill_version: str,
    command: str,
    *,
    ok: bool,
    exit_code: int,
    params: dict[str, Any] | None = None,
    inputs: list[dict[str, Any]] | None = None,
    outputs: list[dict[str, Any]] | None = None,
    metrics: dict[str, Any] | None = None,
    warnings: list[dict[str, Any]] | None = None,
    errors: list[dict[str, Any]] | None = None,
    tools: dict[str, str | None] | None = None,
    started_at: str | None = None,
    finished_at: str | None = None,
) -> dict[str, Any]:
    core = {
        "schema": "video-skills.report/1",
        "skill": skill,
        "skill_version": skill_version,
        "vskit_version": VSKIT_VERSION,
        "command": command,
        "ok": bool(ok),
        "exit_code": int(exit_code),
        "params": params or {},
        "inputs": inputs or [],
        "outputs": outputs or [],
        "metrics": metrics or {},
        "warnings": warnings or [],
        "errors": errors or [],
        "tools": tools or {},
    }
    digest = sha_bytes(canonical_bytes(core))
    return {
        **core,
        "started_at": started_at or utc_now_iso(),
        "finished_at": finished_at or utc_now_iso(),
        "digest": digest,
    }


def emit_envelope(envelope: dict[str, Any], report_path: Path | str | None = None) -> None:
    line = canonical_str(envelope)
    if report_path is not None:
        atomic_write_text(report_path, json.dumps(envelope, ensure_ascii=False, indent=2) + "\n")
    print(line, flush=True)


def parse_fraction(val: str) -> Fraction:
    return Fraction(val)


def ensure_safe_relpath(rel: str) -> str:
    if rel.startswith("/") or ".." in Path(rel).parts or not SAFE_REL_RE.fullmatch(rel):
        raise VskitError("unsafe_relpath", f"Relative path must match ASCII safe filepath: {rel!r}", exit_code=2)
    return rel
