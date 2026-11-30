# `/learn` Post-Run Iterative Improvement Flywheel

Run `learn_flywheel.py propose --run-dir RUN_DIR [--corrections c.jsonl] --out-dir OUT` after every episode release or E2E smoke test.

## Core Guardrails (Anti-Drift & Zero Silent Mutation)

1. **Proposal-Only**: `learn_flywheel.py` never writes inside any Skill, `.agents`, config, or rule directory (verified via resolved-path checks). `flywheel_report.json` enforces `applied_changes: []`.
2. **Referee Immutability**: Any error or proposal attempting to relax `video-release-contract` or `video-youtube-publish` thresholds (e.g., audio LUFS/TP tolerances, caption limits, privacy requirements) is automatically marked `blocked_out_of_scope`.
3. **Production vs. Smoke Thresholds**:
   - Hard failures (`ok: false`) emit proposals immediately for diagnosis.
   - Repeated warnings or default parameter tuning proposals require `>= 2` distinct **production** episodes (`run_kind="production"`); synthetic `smoke` runs are logged as observations (`applied_to_repeat_threshold: false`) unless an explicit hard error or `--corrections` item exists.
   - Explicit user corrections (`--corrections`) become actionable proposals immediately.
4. **Target Hash & Ledger Binding**: Every proposal hashes the target file (`target_file_sha256`). Decisions recorded via `record-decision` write only to a ledger JSONL inside workspace/run storage and require fresh review if target bytes change.
5. **Privacy Redaction**: All snippets and paths pass through `vskit.redact()` without copying raw transcripts or private metadata.
