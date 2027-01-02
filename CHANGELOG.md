# Changelog

All notable changes to this repository will be documented in this file.

The format is intentionally lightweight and practical for a personal-but-shareable skills repository.

## 2027-01-02

### Changed

- `video-animation-broll`: the authoring scripts now reject unknown options (a documented `--hero` was silently ignored); export writes a review preview MP4 for overlays; `shot.json` takes `captions` and `impacts`; `keyframes.png` shows the entrance and impacts; docs cover the preview backdrop, caption timing, small icons, motion durations and where to generate assets.

- `video-animation-broll`: adds an authoring layer for the Cyber-Tintin channel (narration-first design rules, library-then-generated asset pipeline with `check_asset.py`, `shot.json` renderer, Hero Still with OBS guides, WebM VP9 Alpha export, optional SFX, recipe sidecar, pixel QA) and accepts WebM VP9 Alpha in `validate`/`composite`. The existing `broll.py` commands are unchanged. Channel tokens are included; icons and fonts are not (set `VIDEO_BROLL_ASSETS`).

## 2026-12-31

### Added

- `journal-reflection-coach`: long-context journal review and coaching for Gemini, with period detection from entry dates, six thinking lenses, three output styles, chunked sending to `agy`, and a quote/date verifier.

## 2026-12-13

### Changed

- `critical-thinking-truth-razor` v4.2 retains the four-quadrant presentation. Phase 1 now distinguishes linked and independent support, intermediate conclusions and per-inference assumptions. Notes and Slim use the same IDs and test analogy relevance and sufficiency. The builder still reads legacy quadrant and mindmap specs. The full ZIP and standalone Slim file are included.

## 2026-12-06

### Changed

- `critical-thinking-truth-razor` (v4): upgraded default left-zone layout to a spacious 2x2 Four-Quadrant Presentation Canvas (`920x560` Frames, clockwise `Q2 -> Q1 -> Q4 -> Q3` with dashed `4 -> 1` calibration loop) using tailored structural diagram grammar per quadrant (CoT dashed-assumption graph, Diamond + 3-Track + AND/OR gate, Claim-to-Verdict lanes, Radial Mindmap) while preserving legacy `"mindmap"` compatibility and requiring per-quadrant expanded Mermaid sub-diagrams in paired Markdown notes.

## 2026-12-05

### Added

- `critical-thinking-truth-razor` (v3): 7-chapter Panoramic Mapping critical thinking skill producing a paired Chinese Markdown analysis note (with verbatim/paragraph citations and 5-dimension evidence audit) and a deterministic Excalidraw Mindmap + System Dynamics CLD diagram (`scripts/excalidraw_builder.py`, stdlib-only). Enforces closed-cycle and R/B parity validation, circular crossing-minimization ordering, arrowhead-adjacent polarity placement, auto `↻`/`↺` loop direction badges, optional `//` delay marks, and native Excalidraw `points[0] == [0, 0]` coordinates.

## 2026-11-30

### Added

- Video production workflow family (7 standalone-portable stdlib + `ffmpeg`/`ffprobe` skills composing upstream of `video-release-contract` and `video-youtube-publish`):
  - `video-script-storyboard`: Fact/Experience/Opinion planner, 3-column script validator, OBS geometry & P0/P1/P2 B-roll specs, and Gate 1 transition verification.
  - `video-edit-color`: frame-quantized acoustic rough cuts (`0.15s`/`0.20s`/`0.35s`/`0.04s`) with post-pad NG exclusion and inward frame quantization, plus in-graph `yuv420p` Y-plane radial face brightening (`maskedmerge=planes=1`) and background drift QC.
  - `video-animation-broll`: alpha MOV/MP4 validation, OBS safe-zone & caption-band checks, Gate 1 slice SHA locking, frame-accurate overlay compositing, and credit-guarded `gflow`/HITL planning.
  - `video-audio-mastering`: licensed BGM pool & 5-field credits generator, `-16 LUFS` voice norm, sidechain ducking, two-pass `-14 LUFS` mastering with AAC true-peak retries & stream-duration QC, and clean aligned `voice_clean.wav` export.
  - `video-transcription`: dual-pass `whisper-cli` wrapper isolating Pass 1 raw ASR from Pass 2 `voice_sha256`-bound clean-vocal ASR, 4-stage normalization, and G10 SRT/reading lint.
  - `video-enrichment`: SEO/AEO enrichment validation, explicit rights enforcement, pre-sorted `assemble_input.json` generation, `1280x720` RGB thumbnail verification, and conservative YouTube `update-payload` diffing.
  - `video-production-workflow`: external config bootstrap (`startup.py`), media-hash-aware DAG invalidation (`dag.py`), stale-stage-aware orchestrator (`run.py`), proposal-only `/learn` flywheel with strict run-dir/symlink/hardlink/referee containment (`learn_flywheel.py`), strict privacy scanner (`privacy_scan.py`), and offline E2E smoke test (`smoke_e2e.py`).

## 2026-11-22

### Added

- `video-release-contract`: portable offline video package assembler, validator, seal, and zero-network `file://` HTML preview generator with locked dependency manifest.
- `video-youtube-publish`: operator-authorized, hash-bound YouTube publishing controller supporting both locked `smoke-test` channels and registered production profiles, `--mode update` in-place metadata/thumbnail/caption/privacy/playlist updates, ordered `package_revision` lineage republishing (`--supersedes-revision`, retaining prior videos), operator-bound legacy terminal closure, append-only INTENT/ACK journaling, `--supersedes` chain renewal, combined `QRCodeDetectorAruco` + `QRCodeDetector` thumbnail verification, independent owner readback (`api_omitted_false_default` for `containsSyntheticMedia: false`), and idempotent `noop` reruns.

## 2026-11-19

### Added

- `reflect`: sanitized daily journal pipeline with a final email-delivery phase (HTML rendering, embedded or attached cover, read-back verification, Mail.app fallback recipe); host paths and recipients are placeholders.

## 2026-11-09

### Changed

- `podcast-enrichment`: added integrated typography & cover layout contract (EP08), mandating 25%~28% top layout reserve, four-tier hierarchy (brand wordmark, episode capsule, primary title, subtitle), negative prompt rules against textless illustrations, and canonical style reference anchoring.
- `podcast-production-workflow`: added storage governance and Gate 4 SOP (EP08) covering probe/scratch backup to `12_workflow_backups/`, raw directory hygiene, `/tmp/` cleanup, and Notion `08_Archived & Cleaned` stage transition; added Notion MCP lightweight health pre-check (`notion-get-self`) to intercept OAuth `invalid_grant` early.

## 2026-11-05

### Changed

- `martin-pptx-skill`: Outline review no longer blocks a deadline; one-hour topic meetings default to 10 to 15 slides with decision requests merged on one page; facts are checked for self-consistency and source version before the Outline is shared; review rounds go by e-mail and the accepted final goes through the host's publication channel.

### Added

- `martin-cos-coordinator`: portable thin CoS discovery, host-contract bootstrap, worker/domain selection and evidence-based acceptance; no private continuity or runtime state.

- `martin-pptx-skill`: `scripts/scan_external_traces.py` (internal traces in slide text, notes, image descriptions, file properties and PDF text) and `references/visual-qc-rubric.md`.

## 2026-10-12

### Changed

- Podcast family: personal defaults moved out of the skills into an optional user config (`~/.config/podcast-skills/config.json`, `$PODCAST_CONFIG`) with the precedence CLI argument > environment variable > config file > neutral default; explicit tool paths that do not exist now fail instead of falling back.
- `podcast-release-package` assembling takes the author from the selected show (or an explicit `--author`) and requires `--origin-tool` / `--declaration-source`; `--season` and `--episode-type` are now options.
- `podcast-enrichment` previews carry brand text as content data (`brand_name` / `brand_tagline`) instead of a fixed header; rendering never reads personal configuration.
- `podcast-production-workflow` benchmark approval requires an expected approver; review pages no longer prefill a reviewer.
- `podcast-topic-planning` ships a fictional `example-show` profile and reads real profiles from `--profiles-dir`; `podcast-transistor-publish` documents the external Transistor CLI dependency and requires an explicit CLI checkout for `update_existing.py`.

## 2026-10-11

### Added

- Added the sanitized podcast production skill family: `podcast-enrichment`, `podcast-final-edit`, `podcast-mastering`, `podcast-production-workflow`, `podcast-release-package`, `podcast-transcription` and `podcast-transistor-publish`.
- Added a user-directed rough-cut recovery protocol (NLE project/export binding, versioned measurement policy, explicit user acceptance, time budget) and `wfp_extract_edl.py`, a read-only, fail-closed extractor of the nominal cut list from a Filmora project with 31 offline tests.

### Changed

- Sanitized workstation paths (use `PODCAST_WORKSPACE` / `TRANSISTOR_CLI`), private vault references and personal names in examples and tests; the private canonical trees live elsewhere.
- Updated the root README and agent guidance to include the podcast skill family.

## 2026-10-07

### Added

- Added `duolingo-math-solver`, an `agent-browser` driver for Duolingo Math lessons with read-back before every submit, offline fixture selftests, and an in-page solver for the timed Match the pairs / Match Madness board.

### Changed

- Updated the root README and agent guidance to include `duolingo-math-solver`.

## 2026-09-07

### Added

- Added `skill-comprehension`, a self-contained Skill-learning package with a workflow-native experiment scaffold and a deterministic skill wiki compiler.

### Changed

- Updated the root README and agent guidance to include `skill-comprehension`.

## 2026-07-21

### Added

- Added `brand-guidelines`, Martin's portable Life-versus-Work brand router.
- Added the Balanced Signal personal Logo family, the Light Editorial and Martin-Borealis modes, routing acceptance scenarios, and a responsive HTML visual reference.
- Added a sanitized `Organization Brand` adapter so the public package does not expose private organization identities, templates, or workstation paths.

### Changed

- Updated the root README and agent guidance to include the new portable brand system.
- Added Identity Lockup QA: two-zone headers, explicit alignment axes, optical-bound checks, and independent HTML/PDF render verification.

## 2026-06-18

### Added

- Added `notebooklm-deck-factory`, a NotebookLM alternate-deck generation workflow with run package scaffolding, prompt/source manifests, PPTX/PDF download records, render evidence, and editability QC.

### Changed

- Updated README skill inventory and structure tree to include `notebooklm-deck-factory`.

## 2026-06-03

### Added

- Added `martin-outcome-package`, a portable six-deliverable outcome package skill for turning transcripts, `.req.md` captures, or fuzzy task inputs into D1-D6 delivery packages.
- Included references, templates, smoke-test criteria, DesignMD / DesignStack planning, and a `martin-pptx-skill` handoff template.

### Changed

- Updated root README and agent guidance to include the new outcome-package skill and its D5 delegation boundary.

## 2026-05-28

### Added

- Added `codex-fluent`, a report-first Codex session hygiene and handoff discipline skill.
- Added `codex-retrospective`, a minimal evidence-backed Codex behavior improvement loop.
- Added `grill-me`, a session-scoped requirement grilling workflow adapted from `grill-with-docs`.

### Changed

- Updated README and agent guidance to include the new Codex workflow and session clarification skills.

## 2026-04-26

### Added

- Added `create-cover-illustration`, a hand-drawn 16:9 journal and writing cover illustration skill.
- Included a portable Gemini fallback script plus generic prompt contract and OpenAI-agent metadata.

### Changed

- Updated root README, `.env.example`, and agent guidance to include `create-cover-illustration`.
- Sanitized fallback configuration docs so they use placeholders and repo-relative examples only.

## 2026-04-24

### Added

- Added `visual-mail`, a report-to-email package skill that generates a share-ready email, visual brief HTML, and screenshot preview.
- Included fallback brand styles, output cleanup rules, and Selenium/CDP full-page screenshot capture.

### Changed

- Updated root README and agent guidance to include `visual-mail`.

## 2026-04-03

### Added

- Added `notebooklm-export-formatter`
- Added `pptx-polish`

### Changed

- Updated `README.md` skill inventory and structure tree
- Added public descriptions for the two newly synced skills

## 2026-03-19

### Added

- Initial repository structure for `Martin-brew-skills`
- Root documentation: `README.md`, `AGENTS.md`, `.gitignore`, `.env.example`
- Imported skills:
  - `audio-transcriber`
  - `ds-citations`
  - `publish-assets`
  - `slide-renamer`
  - `prompt-crafter`

### Changed

- Sanitized `audio-transcriber` for public sharing
- Replaced private glossary content with a starter template
- Replaced private references with demo examples
- Rewrote `publish-assets` as a provider-agnostic integration skill
- Normalized repo-relative paths in skill documentation

### Removed

- Private transcript and journal source material
- Project-specific path examples that should not ship in a reusable public repo
- Generated cache artifacts such as `__pycache__`

### Updated Later The Same Day

- Synced `audio-transcriber` to the new transcript-first architecture
- Added `workflows/` routing docs for `reflection`, `meeting`, `voice-note`, glossary loop, and architecture notes
- Migrated prompt files from mixed `.txt` usage to `.md`-based workflow prompts
- Added sanitized public demo files for MoM and voice-note brief outputs
- Kept public `glossary.md` and reference examples sanitized instead of copying private working data

## 2026-10-08 — ASF deck family

- Added ASF profile routing to brand-guidelines while preserving existing identity adapters.
- Added the Paper / Georgia Ink template family with locked brand dependency, native generators and generic samples.
