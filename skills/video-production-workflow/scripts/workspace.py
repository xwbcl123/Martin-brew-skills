"""Optional local workspace helper. No publishing, migration or deletion."""
from pathlib import Path
from datetime import datetime, timedelta, timezone
import json
import re


def init(root, project, run, episode="main", film="main", kind="standalone"):
    # Private operator-owned root. Do not infer it from an input filename.
    root = Path(root).expanduser()
    if not root.is_absolute() or root.is_symlink() or root.resolve() != root or not root.is_dir():
        raise ValueError("explicit existing local root required")
    for value in (project, run, episode, film, kind):
        if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", value):
            raise ValueError("invalid id")
    root = root.resolve()
    def child(parent, name):
        path = parent / name
        if path.is_symlink():
            raise ValueError("managed path is a symlink")
        path.mkdir(mode=0o700, exist_ok=True)
        return path
    base = child(root, project)
    meta = base / "project.json"
    identity = {"schema": "video-project/1", "id": project, "type": kind}
    if meta.is_symlink() or (meta.exists() and meta.stat().st_nlink != 1):
        raise ValueError("linked identity")
    if meta.exists():
        if json.loads(meta.read_text()) != identity:
            raise ValueError("project identity mismatch")
    elif any(base.iterdir()):
        raise ValueError("unregistered project: import separately")
    else:
        with meta.open("x") as out:
            json.dump(identity, out)
    unit = child(child(base, "episodes"), episode)
    runs = child(child(unit, "04_runs"), film)
    for name in ("01_sources", "02_project", "03_assets", "05_release", "90_archive"):
        child(unit, name)
    rd = child(runs, run)
    key = json.dumps([project, episode, film], separators=(",", ":"))
    marker = rd / "workspace-id.json"
    value = {"episode_key": key, "run": run}
    if marker.is_symlink() or (marker.exists() and marker.stat().st_nlink != 1):
        raise ValueError("linked marker")
    if marker.exists():
        if json.loads(marker.read_text()) != value:
            raise ValueError("run collision")
    elif any(rd.iterdir()):
        raise ValueError("unmanaged run")
    else:
        with marker.open("x") as out:
            json.dump(value, out)
    managed_identity(rd)
    return rd


def reviewable(record, now):
    """Filter verified inventory records only. A True result cannot authorize deletion."""
    try:
        if record["kind"] != "rebuildable-cache" or record["references"] != []:
            return False
        if not all(record[k] is True for k in (
                "graph_complete", "inputs_retained", "release_verified",
                "scope_verified", "no_writers", "path_verified", "unshared")):
            return False
        h = record["sha256"]
        if not re.fullmatch("[0-9a-f]{64}", h) or h != record["replay_sha256"] or h != record["current_sha256"]:
            return False
        dates = [datetime.fromisoformat(record[k]) for k in ("released_at", "accepted_at")]
        if any(d.tzinfo is None for d in dates) or now.tzinfo is None:
            return False
        return now.astimezone(timezone.utc) >= max(d.astimezone(timezone.utc) for d in dates) + timedelta(days=30)
    except (ValueError, KeyError, TypeError, AttributeError, OverflowError):
        return False

def managed_identity(rd):
    """Legacy runs without a workspace marker retain their existing identity."""
    rd = Path(rd).absolute()
    marker = rd / "workspace-id.json"
    if not marker.is_symlink() and not marker.exists():
        if (len(rd.parents) >= 5 and rd.parents[1].name == "04_runs"
                and rd.parents[3].name == "episodes"
                and (rd.parents[4] / "project.json").exists()):
            raise ValueError("missing managed identity")
        return {}
    if len(rd.parents) < 6 or rd.resolve() != rd:
        raise ValueError("non-canonical managed path")
    film, runs, ep, episodes, project = rd.parents[:5]
    if runs.name != "04_runs" or episodes.name != "episodes":
        raise ValueError("unexpected layout")
    def read(p):
        if p.is_symlink() or not p.is_file() or p.stat().st_nlink != 1:
            raise ValueError("invalid metadata file")
        return json.loads(p.read_text())
    meta = read(project / "project.json")
    if not isinstance(meta, dict) or meta.get("id") != project.name or meta.get("schema") != "video-project/1":
        raise ValueError("incorrect project")
    for v in (project.name, ep.name, film.name, rd.name, meta.get("type")):
        if not isinstance(v, str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", v):
            raise ValueError("incorrect identity")
    key = json.dumps([project.name, ep.name, film.name], separators=(",", ":"))
    doc = read(marker)
    if doc != {"episode_key": key, "run": rd.name}:
        raise ValueError("incorrect marker")
    ledger = rd / "workflow_run.json"
    if ledger.is_symlink() or ledger.exists():
        previous = read(ledger)
        if not isinstance(previous, dict) or previous.get("episode_key") != key:
            raise ValueError("run ledger mismatch")
    return doc



def resolve_asset(roots, item):
    """Resolve an existing authorized asset, never import or copy its bytes."""
    import hashlib
    import os
    owner, rel = item["root"], item["path"]
    if item.get("role") == "podcast-source" and owner != "podcast":
        raise ValueError("podcast source must belong to its original workspace")
    base = Path(roots[owner]).expanduser()
    if (not base.is_absolute() or not base.is_dir() or base.is_symlink() or base.resolve() != base
            or not isinstance(rel, str) or not rel or "\\" in rel
            or any(p in ("", ".", "..") for p in rel.split("/"))):
        raise ValueError("invalid root or relative path")
    base = base.resolve(strict=True)
    p = base
    for component in rel.split("/"):
        p = p / component
        if p.is_symlink():
            raise ValueError("linked asset")
    if not p.is_file() or not p.resolve(strict=True).is_relative_to(base):
        raise ValueError("missing asset")
    with p.open("rb") as stream:
        before = os.fstat(stream.fileno())
        digest = hashlib.sha256()
        for block in iter(lambda: stream.read(1024*1024), b""):
            digest.update(block)
        after = p.stat()
    if (not os.path.samestat(before, after) or before.st_mtime_ns != after.st_mtime_ns
            or before.st_size != item["bytes"] or digest.hexdigest() != item["sha256"]):
        raise ValueError("asset changed")
    return p


def verify_receipt(roots, receipt):
    """Local integrity check only. Never confers release authorization."""
    if not isinstance(receipt, dict) or receipt.get("schema") != "workspace-receipt/1":
        raise ValueError("unknown receipt")
    required = ("project", "episode", "film", "run", "revision", "audience",
                "destination", "external_id", "released_at", "accepted_at")
    if not all(isinstance(receipt.get(k), str) and receipt[k].strip() for k in required):
        raise ValueError("missing release binding")
    if any(datetime.fromisoformat(receipt[k]).tzinfo is None
           for k in ("released_at", "accepted_at")):
        raise ValueError("unqualified time")
    for k in ("project", "episode", "film", "run", "revision", "kind"):
        if not isinstance(receipt.get(k), str) or not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,79}", receipt[k]):
            raise ValueError("bad release identity")
    if receipt["kind"] == "podcast":
        video, podcast = (Path(roots[k]).expanduser() for k in ("video", "podcast"))
        if any(not p.is_dir() or p.resolve() != p for p in (video, podcast)):
            raise ValueError("noncanonical root")
        if video.is_relative_to(podcast) or podcast.is_relative_to(video) or video.samefile(podcast):
            raise ValueError("overlapping workspaces")
    rows = receipt["assets"]
    roles = {x["role"] for x in rows}
    if not {"lock", "master", "playback", "subtitles", "acceptance", "seal"} <= roles:
        raise ValueError("incomplete evidence")
    if receipt.get("kind") == "podcast" and "podcast-source" not in roles:
        raise ValueError("missing source reference")
    return [resolve_asset(roots, x) for x in rows]


def cache_candidate(record, now, roots, receipts):
    """Use a fresh, complete inventory. Unknown, referenced and linked objects stay."""
    try:
        if not reviewable(record, now) or not isinstance(receipts, list) or not receipts:
            return False
        candidate = resolve_asset(roots, record)
        if candidate.stat().st_nlink != 1 or record["root"] != "video" or record["role"] != "cache":
            return False
        bound = False
        seen = set()
        identity = ("project", "episode", "film", "revision", "destination", "external_id")
        for receipt in receipts:
            verify_receipt(roots, receipt)
            key = tuple(receipt[k] for k in identity)
            if key in seen:
                return False
            seen.add(key)
            if key == tuple(record[k] for k in identity):
                if any(receipt[k] != record[k] for k in ("released_at", "accepted_at", "run")) or record["release_kind"] != receipt["kind"]:
                    return False
                bound = True
            if any(x["sha256"] == record["sha256"] for x in receipt["assets"]):
                return False
        return bound
    except (OSError, ValueError, TypeError, AttributeError, KeyError, OverflowError):
        return False
