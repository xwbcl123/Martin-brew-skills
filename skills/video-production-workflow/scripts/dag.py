#!/usr/bin/env python3
"""Artifact-level dependency lock and incremental invalidation planner."""

from __future__ import annotations

import argparse
import hashlib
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
    load_json,
    make_envelope,
    sha_file,
    utc_now_iso,
)

SKILL_NAME = "video-production-workflow"
SKILL_VERSION = "1.0.0"


def _referenced_media_hashes(p: Path, run_dir: Path, h: Any) -> None:
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return
    refs: list[str] = []
    if p.name == "takes.json":
        refs = [str(x.get("file", "")) for x in doc.get("takes", [])]
    elif p.name == "broll_manifest.json":
        refs = [str(x.get("file", "")) for x in doc.get("slices", [])]
    elif p.name == "bgm_pool.json":
        refs = [str(x.get("file", "")) for x in doc.get("assets", [])]
    for r in refs:
        if not r:
            continue
        mp = Path(r) if Path(r).is_absolute() else (p.parent / r).resolve()
        if mp.is_file():
            h.update(mp.name.encode("utf-8"))
            h.update(sha_file(mp).encode("utf-8"))


def _node_digest(run_dir: Path, rel_paths: list[str]) -> tuple[str | None, list[str]]:
    found: list[str] = []
    h = hashlib.sha256()
    for rel in rel_paths:
        p = run_dir / rel
        if p.is_file():
            found.append(rel)
            h.update(rel.encode("utf-8"))
            h.update(sha_file(p).encode("utf-8"))
            if p.name in ("takes.json", "broll_manifest.json", "bgm_pool.json"):
                _referenced_media_hashes(p, run_dir, h)
        elif p.is_dir():
            files = sorted(x for x in p.rglob("*") if x.is_file())
            if files:
                found.append(rel)
            for f in files:
                r = f.relative_to(run_dir).as_posix()
                h.update(r.encode("utf-8"))
                h.update(sha_file(f).encode("utf-8"))
    return (h.hexdigest() if found else None), found


def lock_run_dir(run_dir: Path, layout_path: Path | None = None) -> dict[str, Any]:
    layout = load_json(layout_path or (SKILL_ROOT / "references" / "run-layout.json"))
    nodes: dict[str, Any] = {}
    for node_id, rels in layout["nodes"].items():
        dig, paths = _node_digest(run_dir, rels)
        nodes[node_id] = {"paths": paths, "sha256": dig}
    return {"schema": "video-artifact-lock/1", "nodes": nodes}


def compute_invalidation(
    dag_doc: dict[str, Any],
    prev_lock: dict[str, Any],
    curr_lock: dict[str, Any],
) -> dict[str, Any]:
    dag_nodes = dag_doc["nodes"]
    prev_n = prev_lock.get("nodes", {})
    curr_n = curr_lock.get("nodes", {})

    changed_roots = sorted(
        n for n in dag_nodes
        if (prev_n.get(n) or {}).get("sha256") != (curr_n.get(n) or {}).get("sha256")
    )

    # Reverse adjacency: parent -> [(child, binding_only)]
    children: dict[str, list[tuple[str, bool]]] = {n: [] for n in dag_nodes}
    for n, info in dag_nodes.items():
        for dep in info.get("depends_on", []):
            children[dep["node"]].append((n, bool(dep.get("binding_only", False))))

    invalidated: set[str] = set(changed_roots)
    binding_rebind_only: set[str] = set()
    queue = list(changed_roots)
    while queue:
        cur = queue.pop(0)
        for ch, b_only in children.get(cur, []):
            if b_only:
                binding_rebind_only.add(ch)
                continue
            if ch not in invalidated:
                invalidated.add(ch)
                queue.append(ch)

    # Topological order of dag_nodes
    topo: list[str] = []
    indeg = {n: len(info.get("depends_on", [])) for n, info in dag_nodes.items()}
    ready = [n for n, d in indeg.items() if d == 0]
    while ready:
        n = ready.pop(0)
        topo.append(n)
        for ch, _ in children.get(n, []):
            indeg[ch] -= 1
            if indeg[ch] == 0:
                ready.append(ch)

    inv_ordered = [n for n in topo if n in invalidated]
    reusable = [n for n in topo if n not in invalidated]
    stages_to_rerun: list[str] = []
    for n in inv_ordered:
        st = dag_nodes[n].get("stage")
        if st and st not in stages_to_rerun:
            stages_to_rerun.append(st)

    return {
        "changed_roots": changed_roots,
        "invalidated_nodes": inv_ordered,
        "binding_rebind_only": sorted(binding_rebind_only - invalidated),
        "reusable_nodes": reusable,
        "stages_to_rerun": stages_to_rerun,
    }


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="Artifact dependency DAG tool")
    sub = parser.add_subparsers(dest="command", required=True)

    def add_common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--report", type=Path)
        p.add_argument("--dag", type=Path)
        p.add_argument("--dry-run", action="store_true")

    p_lk = sub.add_parser("lock")
    p_lk.add_argument("--run-dir", type=Path, required=True)
    p_lk.add_argument("--layout", type=Path)
    p_lk.add_argument("--out", type=Path, required=True)
    add_common(p_lk)

    p_pl = sub.add_parser("plan")
    p_pl.add_argument("--previous", type=Path, required=True)
    p_pl.add_argument("--current", type=Path, required=True)
    p_pl.add_argument("--out", type=Path, required=True)
    add_common(p_pl)

    p_ex = sub.add_parser("explain")
    p_ex.add_argument("--node", required=True)
    add_common(p_ex)

    args = parser.parse_args(argv)
    try:
        dag_doc = load_json(args.dag or (SKILL_ROOT / "references" / "artifact-dependency-dag.json"))
        inputs: list[dict[str, Any]] = []
        outputs: list[dict[str, Any]] = []
        metrics: dict[str, Any] = {}

        if args.command == "lock":
            lock_doc = lock_run_dir(args.run_dir, args.layout)
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(lock_doc, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("artifact_lock", args.out, base_dir=args.out.parent)]
            metrics = {"locked_present": sum(1 for v in lock_doc["nodes"].values() if v["sha256"])}

        elif args.command == "plan":
            prev = load_json(args.previous)
            curr = load_json(args.current)
            inputs = [artifact_entry("prev_lock", args.previous, base_dir=args.previous.parent), artifact_entry("curr_lock", args.current, base_dir=args.current.parent)]
            plan_doc = compute_invalidation(dag_doc, prev, curr)
            if not args.dry_run:
                atomic_write_text(args.out, json.dumps(plan_doc, ensure_ascii=False, indent=2) + "\n")
                outputs = [artifact_entry("invalidation_plan", args.out, base_dir=args.out.parent)]
            metrics = plan_doc

        elif args.command == "explain":
            nodes = dag_doc["nodes"]
            if args.node not in nodes:
                raise VskitError("unknown_dag_node", f"Unknown node {args.node!r}", exit_code=2)
            up = [d["node"] for d in nodes[args.node].get("depends_on", [])]
            down = [k for k, v in nodes.items() if any(d["node"] == args.node for d in v.get("depends_on", []))]
            metrics = {"node": args.node, "upstream": up, "downstream": down, "stage": nodes[args.node].get("stage")}

        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"dag {args.command}",
            ok=True, exit_code=0, params={"dry_run": args.dry_run},
            inputs=inputs, outputs=outputs, metrics=metrics, started_at=started,
        )
        emit_envelope(env, args.report)
        return 0
    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"dag {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        emit_envelope(env, getattr(args, "report", None))
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
