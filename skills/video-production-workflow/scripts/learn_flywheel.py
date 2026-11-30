#!/usr/bin/env python3
"""Post-run /learn iterative improvement flywheel (proposal-only, zero silent self-mutation)."""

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
    canonical_bytes,
    emit_envelope,
    load_json,
    make_envelope,
    redact,
    sha_bytes,
    sha_file,
    utc_now_iso,
)

SKILL_NAME = "video-production-workflow"
SKILL_VERSION = "1.0.0"


def _assert_safe_output_path(
    target: Path,
    skills_root: Path,
    *,
    required_roots: tuple[Path, ...] = (),
    allowed_suffixes: tuple[str, ...] = (),
) -> None:
    if target.is_symlink():
        raise VskitError("forbidden_output_symlink", f"Flywheel refuses symlink output path: {target}", exit_code=2)
    if target.exists() and not target.is_dir() and target.stat().st_nlink > 1:
        raise VskitError("forbidden_output_hardlink", f"Flywheel refuses hardlinked output path (nlink={target.stat().st_nlink}): {target}", exit_code=2)
    resolved = target.resolve()
    sr_resolved = skills_root.resolve()
    cfg_dir = Path("~/.config/video-skills").expanduser().resolve()
    for restricted in (sr_resolved, cfg_dir):
        if resolved == restricted or resolved.is_relative_to(restricted):
            raise VskitError("forbidden_output_dir", f"Flywheel cannot write inside protected dir: {target}", exit_code=2)
    for raw_or_res in (target, resolved):
        if any(p in (".agents", ".gemini", ".codex", ".claude") for p in raw_or_res.parts):
            raise VskitError("forbidden_output_dir", f"Flywheel cannot write inside runtime customization dirs: {target}", exit_code=2)
    if required_roots:
        res_roots = tuple(r.resolve() for r in required_roots)
        if not any(resolved == r or resolved.is_relative_to(r) for r in res_roots):
            raise VskitError("forbidden_output_dir", f"Flywheel output escapes allowed boundary {required_roots[0]}: {target}", exit_code=2)
    if allowed_suffixes and target.suffix.lower() not in allowed_suffixes:
        raise VskitError("forbidden_output_ext", f"Flywheel requires suffix in {allowed_suffixes}: {target}", exit_code=2)


def _load_corrections(path: Path | None) -> list[dict[str, Any]]:
    if not path or not path.is_file():
        return []
    out: list[dict[str, Any]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        out.append(json.loads(line))
    return out


def _collect_signals(run_dir: Path, corrections_path: Path | None) -> tuple[list[dict[str, Any]], list[dict[str, Any]], str, str]:
    signals: list[dict[str, Any]] = []
    input_entries: list[dict[str, Any]] = []
    run_kind = "production"
    episode_key = run_dir.name

    wf_path = run_dir / "workflow_run.json"
    if wf_path.is_file():
        wf = load_json(wf_path)
        input_entries.append(artifact_entry("workflow_run", wf_path, base_dir=run_dir))
        run_kind = str(wf.get("run_kind") or ("smoke" if wf.get("profile") == "smoke-test" else "production"))
        episode_key = str(wf.get("episode_key") or episode_key)
        for st in wf.get("stages", []):
            if st.get("attempt", 1) > 1 or st.get("exit_code", 0) != 0:
                signals.append({
                    "source": "workflow_run",
                    "code": "stage_retry_or_failure" if st.get("exit_code") != 0 else "stage_retry",
                    "severity": "error" if st.get("exit_code") != 0 else "warn",
                    "stage": st.get("stage"),
                    "skill_hint": st.get("skill"),
                    "detail": redact(f"stage={st.get('stage')} attempt={st.get('attempt')} exit={st.get('exit_code')}"),
                    "report_digest": st.get("report_digest") or "n/a",
                })

    # Scan all JSON report files inside run_dir (excluding flywheel outputs)
    for rep_p in sorted(run_dir.rglob("*.json")):
        if "learn" in rep_p.parts or rep_p.name in ("flywheel_report.json", "workflow_run.json", "artifact-lock.json"):
            continue
        try:
            doc = load_json(rep_p)
        except VskitError:
            continue
        if not isinstance(doc, dict):
            continue
        # Envelope reports (`video-skills.report/1`) or contract acceptance_report
        if doc.get("schema") == "video-skills.report/1":
            input_entries.append(artifact_entry("skill_report", rep_p, base_dir=run_dir))
            dig = doc.get("digest", "n/a")
            for err in doc.get("errors", []):
                signals.append({
                    "source": rep_p.name,
                    "code": err.get("code", "unknown_error"),
                    "severity": "error",
                    "skill_hint": doc.get("skill"),
                    "detail": redact(str(err.get("detail", ""))[:120]),
                    "report_digest": dig,
                })
            for wrn in doc.get("warnings", []):
                signals.append({
                    "source": rep_p.name,
                    "code": wrn.get("code", "unknown_warn"),
                    "severity": "warn",
                    "skill_hint": doc.get("skill"),
                    "detail": redact(str(wrn.get("detail", ""))[:120]),
                    "report_digest": dig,
                })
        elif "gates" in doc and "contract_passed" in doc:
            input_entries.append(artifact_entry("acceptance_report", rep_p, base_dir=run_dir))
            dig = sha_file(rep_p)
            for g in doc.get("gates", []):
                for err in g.get("errors", []):
                    signals.append({
                        "source": rep_p.name,
                        "code": err.get("code", g.get("id")),
                        "severity": "error",
                        "detail": redact(f"{g.get('id')}: {err.get('code')}"),
                        "report_digest": dig,
                    })
                for wrn in g.get("warnings", []):
                    w_code = wrn if isinstance(wrn, str) else wrn.get("code", str(wrn))
                    signals.append({
                        "source": rep_p.name,
                        "code": w_code,
                        "severity": "warn",
                        "detail": redact(f"{g.get('id')}: {w_code}"),
                        "report_digest": dig,
                    })

    for idx, corr in enumerate(_load_corrections(corrections_path), start=1):
        signals.append({
            "source": "human_correction",
            "code": corr.get("code") or "human_correction",
            "severity": "error" if corr.get("hard") else "correction",
            "skill_hint": corr.get("skill"),
            "target_override": corr.get("target_skill"),
            "detail": redact(f"{corr.get('what', 'correction')}: {corr.get('why', '')}"[:120]),
            "proposed_change": redact(str(corr.get("suggested_change") or f"Address feedback: {corr.get('what','')}")[:240]),
            "report_digest": sha_bytes(canonical_bytes(corr)),
        })

    return signals, input_entries, episode_key, run_kind


def _load_history(history_path: Path | None) -> tuple[dict[str, int], set[str]]:
    seen_runs: dict[str, set[str]] = {}
    rejected_keys: set[str] = set()
    if not history_path or not history_path.is_file():
        return {}, set()
    for line in history_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        item = json.loads(line)
        dk = item.get("dedup_key")
        if not dk:
            continue
        if item.get("run_kind") != "smoke" and item.get("episode_key"):
            seen_runs.setdefault(dk, set()).add(item["episode_key"])
        if item.get("decision") == "reject":
            rejected_keys.add(dk)
    return {k: len(v) for k, v in seen_runs.items()}, rejected_keys


def _route_signal(sig: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any] | None:
    code = sig.get("code", "")
    override = sig.get("target_override")
    if override:
        return {"skill": override, "file": "SKILL.md", "kind": "skill_procedure"}
    for route in rules.get("routes", []):
        if code in route.get("codes", []):
            return dict(route["target"])
    hint = sig.get("skill_hint")
    if hint:
        return {"skill": hint, "file": "SKILL.md", "kind": "skill_procedure"}
    return None


def _build_proposals(
    signals: list[dict[str, Any]],
    rules: dict[str, Any],
    skills_root: Path,
    episode_key: str,
    run_kind: str,
    history_path: Path | None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    prior_counts, rejected_keys = _load_history(history_path)
    referee_set = set(rules.get("referee_immutable") or [])
    relax_words = tuple(rules.get("relax_keywords") or ())
    repeat_thresh = int((rules.get("thresholds") or {}).get("repeat_runs_for_default_change", 2))
    max_props = int((rules.get("thresholds") or {}).get("max_proposals_per_run", 5))

    proposals: list[dict[str, Any]] = []
    observations: list[dict[str, Any]] = []
    seen_dedup: set[str] = set()

    for idx, sig in enumerate(signals, start=1):
        target = _route_signal(sig, rules)
        if not target:
            observations.append(sig)
            continue

        t_skill = target["skill"]
        t_file = target["file"]
        t_kind = target["kind"]
        detail_l = (sig.get("detail", "") + " " + sig.get("proposed_change", "")).lower()

        dedup_key = hashlib.sha256(f"{t_skill}/{t_file}:{sig['code']}".encode("utf-8")).hexdigest()[:16]
        if dedup_key in seen_dedup:
            continue
        seen_dedup.add(dedup_key)

        is_referee = t_skill in referee_set or any(kw in detail_l for kw in relax_words)
        prior_prod_count = prior_counts.get(dedup_key, 0) + (1 if run_kind == "production" else 0)

        # Gating: errors & explicit corrections always become proposals; warnings for defaults wait for >=2 production runs
        if sig["severity"] == "warn" and t_kind == "skill_default" and prior_prod_count < repeat_thresh and not is_referee:
            observations.append({**sig, "note": f"Observed ({run_kind}); need >={repeat_thresh} production runs before proposing default change"})
            continue

        t_abs = skills_root / t_skill / t_file
        t_sha = sha_file(t_abs) if t_abs.is_file() else None
        status = "blocked_out_of_scope" if is_referee else ("duplicate_rejected" if dedup_key in rejected_keys else "proposed")
        if is_referee:
            status = "blocked_out_of_scope"

        change_text = sig.get("proposed_change") or (
            "Blocked: Referee gate thresholds cannot be weakened by the flywheel."
            if is_referee
            else f"Tighten upstream handling for `{sig['code']}` in `{t_skill}/{t_file}` and add regression test."
        )

        proposals.append({
            "id": f"LP-{episode_key}-{len(proposals) + 1}",
            "dedup_key": dedup_key,
            "target": target,
            "target_file_sha256": t_sha,
            "signal": sig,
            "confidence": "high" if sig["severity"] in ("error", "correction") else "medium",
            "status": status,
            "proposed_change": redact(change_text),
            "regression_test": f"Add unit test asserting `{sig['code']}` is prevented/caught cleanly in `{t_skill}/tests/`.",
            "evidence_count": prior_prod_count,
        })
        if len(proposals) >= max_props:
            break

    return proposals, observations


def _render_markdown(episode_key: str, run_kind: str, signals: list[dict[str, Any]], proposals: list[dict[str, Any]], observations: list[dict[str, Any]]) -> str:
    tmpl = (SKILL_ROOT / "references" / "learning-proposal.template.md").read_text(encoding="utf-8")
    if not proposals:
        prop_md = "_No actionable proposals generated in this run._\n"
    else:
        chunks = []
        for p in proposals:
            t = p["target"]
            chunks.append(
                f"### {p['id']} (`{p['status']}` · confidence: {p['confidence']})\n\n"
                f"- **Target**: `{t['skill']}/{t['file']}` (`{t['kind']}`, sha256: `{p['target_file_sha256']}`)\n"
                f"- **Signal**: `{p['signal']['code']}` ({p['signal']['detail']})\n"
                f"- **Report Digest**: `{p['signal']['report_digest']}`\n"
                f"- **Proposed Change**: {p['proposed_change']}\n"
                f"- **Required Regression Test**: {p['regression_test']}\n"
                f"- **Human Decision**: `[ ] accept  [ ] reject  [ ] defer` (Reviewer / Date)\n"
            )
        prop_md = "\n".join(chunks)

    if not observations:
        obs_md = "_No unrouted observations._\n"
    else:
        obs_md = "\n".join(f"- `{o.get('code')}` ({o.get('source')}): {o.get('detail')} {o.get('note','')}" for o in observations) + "\n"

    return tmpl.format(
        episode_key=episode_key,
        generated_at=utc_now_iso(),
        run_kind=run_kind,
        signal_count=len(signals),
        proposal_count=len(proposals),
        observation_count=len(observations),
        proposals_section=prop_md,
        observations_section=obs_md,
    )


def main(argv: list[str] | None = None) -> int:
    started = utc_now_iso()
    parser = argparse.ArgumentParser(description="/learn post-run improvement flywheel (proposal-only)")
    sub = parser.add_subparsers(dest="command", required=True)

    for cmd in ("scan", "propose"):
        p = sub.add_parser(cmd)
        p.add_argument("--run-dir", type=Path, required=True)
        p.add_argument("--corrections", type=Path)
        p.add_argument("--history", type=Path)
        p.add_argument("--skills-root", type=Path)
        p.add_argument("--rules", type=Path)
        p.add_argument("--out-dir", type=Path, required=True)
        p.add_argument("--report", type=Path)
        p.add_argument("--dry-run", action="store_true")

    p_dec = sub.add_parser("record-decision")
    p_dec.add_argument("--flywheel-report", type=Path, required=True)
    p_dec.add_argument("--proposal", required=True)
    p_dec.add_argument("--decision", choices=("accept", "reject", "defer"), required=True)
    p_dec.add_argument("--by", required=True)
    p_dec.add_argument("--note", default="")
    p_dec.add_argument("--ledger", type=Path, required=True)
    p_dec.add_argument("--skills-root", type=Path)
    p_dec.add_argument("--report", type=Path)
    p_dec.add_argument("--dry-run", action="store_true")

    args = parser.parse_args(argv)
    allowed_report_roots: tuple[Path, ...] = ()
    try:
        skills_root = (args.skills_root or SKILL_ROOT.parent).resolve()

        if args.command in ("scan", "propose"):
            run_root = args.run_dir.resolve()
            _assert_safe_output_path(args.out_dir, skills_root, required_roots=(run_root,))
            allowed_report_roots = (run_root, args.out_dir.resolve())
            if getattr(args, "report", None):
                _assert_safe_output_path(args.report, skills_root, required_roots=allowed_report_roots, allowed_suffixes=(".json",))
            rules = load_json(args.rules or (SKILL_ROOT / "references" / "flywheel-signal-rules.json"))
            signals, inputs, ep_key, run_kind = _collect_signals(args.run_dir, args.corrections)
            proposals, observations = _build_proposals(signals, rules, skills_root, ep_key, run_kind, args.history)

            rep_doc = {
                "schema": "video-flywheel-report/1",
                "episode_key": ep_key,
                "run_kind": run_kind,
                "inputs": inputs,
                "signals": signals,
                "observations": observations,
                "proposals": proposals if args.command == "propose" else [],
                "applied_changes": [],
            }
            outputs: list[dict[str, Any]] = []
            if not args.dry_run:
                args.out_dir.mkdir(parents=True, exist_ok=True)
                f_rep = args.out_dir / "flywheel_report.json"
                atomic_write_text(f_rep, json.dumps(rep_doc, ensure_ascii=False, indent=2) + "\n")
                outputs.append(artifact_entry("flywheel_report", f_rep, base_dir=args.out_dir))
                if args.command == "propose":
                    md_p = args.out_dir / "learning_proposal.md"
                    atomic_write_text(md_p, _render_markdown(ep_key, run_kind, signals, proposals, observations))
                    outputs.append(artifact_entry("learning_proposal", md_p, base_dir=args.out_dir))

            env = make_envelope(
                SKILL_NAME, SKILL_VERSION, f"flywheel {args.command}",
                ok=True, exit_code=0,
                params={"dry_run": args.dry_run},
                inputs=inputs, outputs=outputs,
                metrics={
                    "signals": len(signals),
                    "proposals": len(rep_doc["proposals"]),
                    "observations": len(observations),
                    "applied_changes": 0,
                },
                started_at=started,
            )
            emit_envelope(env, None if args.dry_run else args.report)
            return 0

        elif args.command == "record-decision":
            rep_parent = args.flywheel_report.resolve().parent
            local_share = Path("~/.local/share/video-skills").expanduser().resolve()
            _assert_safe_output_path(args.ledger, skills_root, required_roots=(rep_parent, local_share), allowed_suffixes=(".jsonl",))
            allowed_report_roots = (rep_parent, args.ledger.resolve().parent)
            if getattr(args, "report", None):
                _assert_safe_output_path(args.report, skills_root, required_roots=allowed_report_roots, allowed_suffixes=(".json",))
            frep = load_json(args.flywheel_report)
            match = next((p for p in frep.get("proposals", []) if p.get("id") == args.proposal), None)
            if not match:
                raise VskitError("proposal_not_found", f"Proposal {args.proposal!r} not found", exit_code=2)
            rec = {
                "ts": utc_now_iso(),
                "proposal_id": args.proposal,
                "dedup_key": match["dedup_key"],
                "target": match["target"],
                "target_file_sha256": match.get("target_file_sha256"),
                "episode_key": frep.get("episode_key"),
                "run_kind": frep.get("run_kind"),
                "decision": args.decision,
                "by": redact(args.by),
                "note": redact(args.note),
            }
            if not args.dry_run:
                args.ledger.parent.mkdir(parents=True, exist_ok=True)
                with open(args.ledger, "a", encoding="utf-8") as f:
                    f.write(json.dumps(rec, ensure_ascii=False) + "\n")
            env = make_envelope(
                SKILL_NAME, SKILL_VERSION, "flywheel record-decision",
                ok=True, exit_code=0,
                outputs=[artifact_entry("learning_ledger", args.ledger, base_dir=args.ledger.parent)] if not args.dry_run else [],
                metrics={"decision": args.decision, "applied_changes": 0},
                started_at=started,
            )
            emit_envelope(env, None if args.dry_run else args.report)
            return 0

    except VskitError as exc:
        env = make_envelope(
            SKILL_NAME, SKILL_VERSION, f"flywheel {getattr(args, 'command', 'unknown')}",
            ok=False, exit_code=exc.exit_code, errors=[{"code": exc.code, "detail": exc.detail}], started_at=started,
        )
        rep_p = None if getattr(args, "dry_run", False) else getattr(args, "report", None)
        if rep_p is not None:
            try:
                _assert_safe_output_path(
                    rep_p,
                    (getattr(args, "skills_root", None) or SKILL_ROOT.parent).resolve(),
                    required_roots=allowed_report_roots,
                    allowed_suffixes=(".json",),
                )
            except VskitError:
                rep_p = None
        emit_envelope(env, rep_p)
        return exc.exit_code
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
