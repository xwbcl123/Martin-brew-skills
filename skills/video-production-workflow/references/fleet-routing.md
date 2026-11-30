# Capability-Based Multi-Agent Fleet Routing

Route sub-tasks by model/harness capability rather than hardcoding workstation tab IDs:

- **Orchestrator**: Coordinates task state, DAG invalidation, stage execution, `video-release-contract` assembly/sealing, and closeout reporting.
- **Planner / Creative Architect** (high-context reasoning model, e.g., Opus): Designs cross-stage architectures, script revisions, and complex motion storyboards.
- **Motion Builder** (coding + browser/canvas rendering model): Renders deterministic seek-safe HyperFrames / HTML-Canvas `overlay_alpha` MOV & MP4 slices per `broll_plan.json` and verifies alpha/safe-zone bounds.
- **Editorial & ASR Worker** (media tool + transcript analysis): Runs Pass 1 transcription, NG pruning verification, and Pass 2 subtitle/glossary inspection.
- **Advisor / Code Reviewer** (frontier review model): Audits stage contracts, privacy hygiene, pixel/audio QC boundaries, and `/learn` proposals.
- **Independent Verifier** (verification model): Executes standalone unit tests, isolated portability runs, tamper negative tests, and privacy scans; reviewers never approve their own edits.
