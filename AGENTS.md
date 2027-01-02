# AGENTS.md

## Project Purpose

This repository stores Martin's self-built, reusable skills for cross-PC and cross-project sharing.

The goal is portability, reuse, and safe publication. It is not a dumping ground for private workspace state.

## Working Principles

- Make the smallest necessary change
- Do not revert unrelated work
- Prefer reusable structure over project-specific hacks
- Sanitize before publishing
- Keep the repository easy to copy into other projects

## Scope

Only include skills that Martin built or substantially shaped by hand.

Current in-scope skills:

- `artifact-template-asf-deck`

- `audio-transcriber`
- `brand-guidelines`
- `cloudflare-r2-publisher`
- `codex-fluent`
- `codex-retrospective`
- `conference-video-deck-transcript`
- `create-cover-illustration`
- `ds-citations`
- `doc-intelligent-summary`
- `duolingo-math-solver`
- `grill-me`
- `life-os-reflect-cover-orchestrator`
- `journal-reflection-coach`
- `life-os-blog-e2e`
- `life-os-deep-research`
- `martin-agent-roster`
- `martin-cos-coordinator`
- `martin-outcome-package`
- `martin-pptx-skill`
- `podcast-enrichment`
- `podcast-final-edit`
- `podcast-mastering`
- `podcast-production-workflow`
- `podcast-release-package`
- `podcast-transcription`
- `podcast-transistor-publish`
- `publish-assets`
- `reflect`
- `slide-renamer`
- `skill-comprehension`
- `prompt-crafter`
- `video-animation-broll`
- `video-audio-mastering`
- `video-edit-color`
- `video-enrichment`
- `video-production-workflow`
- `video-release-contract`
- `video-script-storyboard`
- `video-transcription`
- `video-youtube-publish`
- `visual-mail`

Out of scope:

- temporary experiments
- one-off project scripts
- unsanitized real examples
- secrets, tokens, internal URLs, private glossary content

## Repository Layout

- top-level reusable documentation lives in the repo root
- each skill lives under `skills/<skill-name>/`
- each skill should be portable on its own

Prefer to keep:

- `SKILL.md`
- scripts
- prompts
- generic references
- minimal tests

Prefer to remove:

- caches
- generated outputs
- `.venv`
- private examples
- local machine artifacts

## Privacy Rules

Before publishing any change, review for:

- real names, internal project names, customer context
- private glossary entries
- raw meeting transcripts or journals
- secrets or `.env` values
- private infrastructure references
- workstation-specific paths unless they are generic installation examples

If content is useful structurally but not safe to publish:

- replace it with a template
- replace it with a sanitized demo
- or remove it entirely

## Skill-Specific Notes

### brand-guidelines

- keep Martin's personal Life identity portable and self-contained
- public Work examples must use the generic `Organization Brand` adapter; never publish private organization names, Logos, templates, or customer context
- keep the HTML visual reference free of remote dependencies and validate all packaged relative asset paths
- preserve the single-primary-brand rule and keep personal identity subordinate on organization-authorized artifacts

### cloudflare-r2-publisher

- keep Bucket names, account IDs, public URLs, credentials, and machine-specific Hermes paths out of the public package
- preserve explicit publish authorization, immutable version keys, public readback, append-only lifecycle records, and exact plan-ID cleanup confirmation
- keep configuration examples placeholder-only and require credentials to remain external in a mode-`600` environment file

### podcast production family

- the eight `podcast-*` skills (`podcast-enrichment`, `podcast-final-edit`, `podcast-mastering`, `podcast-production-workflow`, `podcast-release-package`, `podcast-topic-planning`, `podcast-transcription`, `podcast-transistor-publish`) form one family: install them side by side (the release, publishing, transcription, mastering, enrichment and final-edit skills import each other); `podcast-topic-planning` stands alone
- personal values (tool paths, workspace, author, brand text, approver name, real profiles) live in `~/.config/podcast-skills/config.json` (`$PODCAST_CONFIG`), never in a skill; the example is `podcast-release-package/references/config.example.json`. The config can never supply approvals, authorizations, rights or source declarations
- `podcast-transistor-publish` needs the external Transistor CLI (https://github.com/xwbcl123/transistor-cli); real show ids, family profiles and workstation paths stay out of the repository (`profiles.private/`, `references-private/` and `*.private.*` are never exported)
- keep episode media, transcripts, session notes, receipts, real hashes tied to a published episode, and personal names of private individuals out of the repository
- preserve the release contract gates: independent receipts, seal, hash-bound publication authorization; user acceptance of editorial uncertainty never replaces them

### audio-transcriber

- keep the script and public prompts
- glossary must remain a starter template, not a private working glossary
- reference examples must stay sanitized

### codex-fluent

- keep maintenance references generic and report-first
- do not encode private local session paths or machine-specific archive locations
- preserve handoff-first safety language before any cleanup or archive action

### codex-retrospective

- keep examples focused on reusable behavior updates, not private session details
- require evidence-backed, minimal AGENTS.md or skill changes
- avoid committing raw conversation history, transcripts, or private retrospectives

### conference-video-deck-transcript

- keep examples generic; do not commit real conference videos, transcripts, extracted frames, or generated decks
- keep paths repo-relative and avoid hardcoded vault or media archive locations
- preserve the final-deliverables-vs-artifacts separation in docs and scripts

### create-cover-illustration

- keep prompts and journal examples generic
- do not hardcode private workspace paths, personal vault names, or local upload pipeline paths
- document Gemini fallback configuration through placeholders only
- do not commit generated images or E2E artifacts unless they are sanitized fixtures

### ds-citations

- keep script, tests, and docs aligned
- prefer path examples that match this repository layout

### doc-intelligent-summary

- keep the workflow portable and repo-relative
- do not commit generated output folders or private source documents
- preserve the audit-oriented structure: source chunks, summary chunks, and run log

### duolingo-math-solver

- never commit login state, cookies, `agent-browser` restore files, screenshots of a real account, or run logs
- fixtures under `tests/fixtures/` must stay synthetic DOM reproductions
- preserve the safety invariant: click `player-next` only on `CHECK` after a read-back or on `CONTINUE`; every new question type needs a fixture, a planner that returns `ERR` instead of guessing, and a read-back before acting

### grill-me

- keep the workflow session-scoped and repo-relative
- do not hardcode private Life-OS or Work-PKM absolute paths
- preserve the one-question-at-a-time interview pattern and recommended-answer structure
- keep upstream attribution generic without copying private task examples

### life-os-reflect-cover-orchestrator

- keep terminal orchestration rules generic; do not commit real journal paths, dates, screenshots, or worker transcripts
- avoid hardcoded hosted image domains, asset folders, or local upload pipeline paths
- preserve the strict ordering: finish reflection before assigning cover generation

### life-os-deep-research

- keep task/session and report-library paths repo-relative or discoverable through `LIFE_OS_ROOT`
- preserve the grill-first gate, asymmetric Gemini/Codex roles, source ledger, and evidence-backed delivery validation
- keep public publishing opt-in through `#publish`; do not commit real reports, Telegram IDs, cmux surface IDs, runtime logs, or infrastructure URLs

### journal-reflection-coach

- keep journal and blog locations as arguments or environment variables; never add vault layouts or workstation paths
- examples and fixtures stay fictional; never commit journal entries, context packs, model outputs or eval results
- keep the quote/date verifier step and the publication filter for `blog` and `social`

### martin-agent-roster

- keep terminal roster commands portable and profile-scoped
- do not commit credentials, token values, or raw terminal transcripts
- preserve the tested-state boundary: cmux has been tested; WezTerm remains pending until a real WezTerm dry-run and apply test complete
- keep machine-specific profiles explicit and marked as profiles rather than global defaults

### martin-outcome-package

- keep the six-deliverable package contract portable and self-contained
- do not commit real `.req.md` captures, transcripts, client examples, or vault session outputs
- preserve the D5 boundary: this skill authors `design.md`, `design-stack.md`, and `martin-pptx-handoff.md`; `martin-pptx-skill` owns `deck-spec`, artifacts, and PPTX production
- keep adapter or vault-specific routing examples optional; runtime instructions must work without Work-PKM, Life-OS, or local absolute paths

### martin-pptx-skill

- keep the staged workflow, reusable scripts, references, and templates
- do not commit benchmark run folders, generated motherboard images, real decks, or private source packages
- keep design examples generic and avoid hardcoded brand, client, policy, or local-machine context
- preserve `deck-outline.md` / `design.md` / visual motherboard separation

### publish-assets

- treat it as an integration skill
- do not hardcode private infrastructure paths
- document external prerequisites through placeholders and examples

### skill-comprehension

- keep the package self-contained: scripts, references, and templates only
- do not commit real learning-unit dumps, Notebook receipts, or quiz answers
- keep path examples repo-relative; never add workstation or vault absolute paths
- preserve Stage 7/8 as human mastery gates; wiki compile and experiment scaffold are not completion

### slide-renamer

- keep examples generic
- avoid embedding project-specific folder structures in docs

### prompt-crafter

- keep references generic and reusable
- avoid leaking old private prompt history

### visual-mail

- keep examples audience-neutral and avoid copying real report artifacts
- keep screenshot helpers portable; prefer repo-relative paths in docs
- do not commit generated email, HTML, screenshot, or E2E artifact outputs unless they are sanitized fixtures
- keep brand references optional and provide fallback styles for standalone use

## Installation Guidance

When updating docs, assume users may:

- clone the whole repo
- copy a single skill into another project's skill directory
- use a submodule or their own sync layer

Prefer commands that work from the repository root, for example:

```bash
python skills/<skill-name>/scripts/<tool>.py
```

## Final Check Before Commit

- repository contains no secrets
- no private glossary or raw transcript remains
- docs point to repo-relative paths
- copied skills are still understandable and portable

### life-os-blog-e2e

- keep site/workshop roots, Telegram identities, gateway commands, Cloudflare profile and credentials in external configuration
- preserve exact source/assets digest, trusted gateway approval, production-equivalent preview checks, append-only corrective journals and online content/image/deployment readback
- tests use synthetic temporary sites and local bare remotes; optional native Hexo tests reuse explicit installed dependencies without installing or mutating a live site
- exclude article materials, operational logs, private configuration, caches and real run receipts from exports

### martin-cos-coordinator

- keep this a thin host-integrated discovery entry; continuity, delegation and Session rules remain host-owned
- preserve Coordinator/Worker boundaries, current-task precedence, advisory-only routing and fresh identity checks
- never export private handoffs, Memory bodies, runtime bindings, model rosters or machine paths; the public variant resolves host contracts through AGENTS

### video-release-contract

- keep sealed packages, media fixtures, channel-profile maps, and HTML previews outside git and outside the skill directory
- preserve offline determinism and zero-network preview guarantees (`file://` Chrome check, no external fetches, `publish_authorized` never enabled by the contract)
- never embed real channel IDs, API keys, credentials, or workstation-specific absolute paths in fixtures or docs

### video-youtube-publish

- keep OAuth client secrets, tokens, account registries, operator authorization ledgers, and job journals external in mode `0700`/`0600` directories outside git
- locate the paired CLI via `YTPUB_CLI_ROOT` (defaulting to `~/Code/ytpub-cli`) and the profile map via `VIDEO_SKILLS_CONFIG` rather than hardcoded user home paths
- preserve mandatory safety invariants: explicit `private` + `notifySubscribers=false` smoke policy (including channel aliases), risk-bound production approvals (`unlisted`/`public`/`publishAt`/`--yes`), hash-bound operator approvals (monotonic `--supersedes` chain, `--mode update` same-MP4 guard, and explicit `--supersedes-revision` for higher MP4 revisions without auto-deleting prior YouTube videos), no automatic blind retries on ambiguous writes, and independent owner readback verification

### video production family

- keep real channel IDs, API keys, whisper models, BGM pools, glossaries, and workstation paths external in `~/.config/video-skills/config.json` (mode `0600`, resolved via `VIDEO_SKILLS_CONFIG`)
- preserve strict standalone portability across all 7 production skills (`video-script-storyboard`, `video-edit-color`, `video-animation-broll`, `video-audio-mastering`, `video-transcription`, `video-enrichment`, `video-production-workflow`): Python 3 stdlib + `ffmpeg`/`ffprobe` only, identical `scripts/vskit.py`, and zero third-party packages
- one exception: `video-animation-broll` has an optional authoring layer (render, export, QA, SFX and asset scripts) that needs Node, `puppeteer-core`, headless Chrome, `numpy` and `Pillow`. Its pipeline CLI (`broll.py`, `vskit.py`) stays stdlib-only, no pipeline step may depend on the optional layer, its tests skip when the layer is missing, and `node_modules` and binary brand assets (icons, fonts) are never committed here
- preserve Player/Referee separation (`video-release-contract` validation/seal and `video-youtube-publish` upload authority are never bypassed) and keep `learn_flywheel.py` strictly proposal-only inside `--run-dir` without writing into skill directories or lowering contract thresholds
- never commit real episode media, recordings, private glossaries, or `__pycache__`/`.pyc`/binary fixtures; `privacy_scan.py --strict` must pass with 0 findings before release

### critical-thinking-truth-razor

- keep `scripts/excalidraw_builder.py` strictly Python 3 stdlib-only, deterministic, and zero-network
- enforce CLD semantic checks (closed directed loops, R/B negative-edge parity, strict polarity enum `"+"`/`"-"`/`""`) and native Excalidraw `points[0] == [0, 0]` coordinates before delivering any `.excalidraw` file
- keep `references/excalidraw-cli.md` free of personal vault paths, machine-specific state directories, or public `excalidraw.com` sharing links
