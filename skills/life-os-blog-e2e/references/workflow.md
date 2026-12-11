# Workflow reference

## Stage inputs (loaded by `stage-context`, hashed into a manifest)

The loader reads the Blogs `AGENTS.md` read-first list, `00-admin/rules/rules-registry.yaml`
(stage rules by priority), `00-admin/commands/README.md`, the chosen
`00-admin/templates/pipelines/pipeline-*.md`, the draft/enhance/visual Skill files,
cognition, conventions and glossary. Required files that are missing refuse the stage.
The bundle written under the run directory contains each file verbatim with its SHA-256.
Records keep the `context_id`; `record-stage` rejects unknown context ids.

## Stage output paths

| Stage | File |
| --- | --- |
| research | `05-research/<slug>-research.md` |
| draft | `10-drafts/<date>-<slug>-draft.md` |
| enhance, visuals | `15-enhance/<date>-<slug>.md` (+ referenced `50-assets/img/posts/<slug>/*`) |
| publish-ready | `20-published/<year>/<date>-<slug>.md` (controller copy) |

Every record is one exact Git commit (pathspec-limited, with Run/Revision/Stage/hash trailers);
identical content makes no commit.

## Finalized text to illustrated review

1. Resolve the exact run and approved draft revision/hash; retain the author's finalization and
   preview requests separately. Run `finalize --run R --revision N` with the real inbound event.
   A later request to review illustrations before release leaves text finalization intact while
   keeping publication gated.
2. Obtain `stage-context --run R --stage enhance`, read its complete bundle, prepare the exact
   `expected_output`, and call `record-stage --run R --stage enhance --file FILE --context-id C`.
   Finish this record before requesting the visuals context: `stage-context ... --stage visuals`
   requires a recorded enhance stage, not merely a finalized draft or an existing candidate file.
   If illustrations are not yet available, record an honest prose-preserving enhancement checkpoint
   and mark visuals pending; do not freeze or call it release-ready. A required `published: true`
   metadata change prepares rendering and is not an external publish action.
3. Obtain the visuals context and bind the worker to the newly recorded enhance revision/hash,
   not the earlier draft revision. Follow the Background Codex illustration upgrade procedure
   below. Compare candidate prose with the approved text after removing only the deliberately
   added image references/captions and provenance; do not silently rewrite the accepted narrative.
4. Integrate reviewed assets through the controller, exercise the exact illustrated candidate in
   isolated Hexo, and complete render-check plus real desktop/mobile checks. Inspect body-image
   readability, title overlay and the real index-card crop as distinct visual roles. Then expose
   the scoped site using the CF-tunnel procedure and deliver the clickable URL first.
5. Keep visual review pending until the author has seen that version. Only request or consume a
   publish approval for its final frozen digest; neither the earlier text sign-off nor permission
   to create the public preview authorizes release.

## Additive appendices and live project introductions

1. **Bind the change.** Resolve the exact accepted run/base revision, save its source and asset
   hashes, and retain the actual request. Record acceptance of existing visuals and any editorial
   warnings separately from the requested addition; none is publication approval.
2. **Inspect the reader journey.** Open the public site and its substantive linked guide/game
   pages. For interactive sites, compare extracted text with rendered headings, navigation and
   media controls: a prose extractor can omit entire chapter/video sections. Collect distinct
   video sources from the rendered controls, not just the initial `video` count, because a player
   may be created only after its play button is activated. Label current functionality separately
   from roadmap goals and avoid implying later features existed on the article's event date.
3. **Verify the claimed evidence level.** Use bounded resource checks, such as HTTP HEAD for
   each distinct MP4 and its MIME type. If a client is denied, inspect the exact live resource
   through the normal browser and retain both observations; browser success does not erase the
   client failure. A media URL or HEAD200 establishes an endpoint, not successful playback or
   full viewing. Do not claim to have watched every film or completed the game without doing so.
4. **Write an extension, not a second essay.** Put the appendix after the existing conclusion
   and postscript. Include the supplied public link, a concise explanation of the site's premise,
   how introductory videos lead into guide chapters, and where readers can try or investigate
   further. Use source-supported descriptions rather than invented first-person praise. Prefer
   links to the real chapter/video anchors over heavy embedded players unless embedding is
   requested. Keep substantial new subsections readable without multiplying decorative artwork.
5. **Capture and preserve.** If adding a screenshot, assert the live URL and distinctive heading
   immediately before capture; inspect the saved image rather than trusting an earlier loaded
   tab. Save a versioned, unupscaled WebP derivative plus original/provenance in the audit lane.
   Assert the accepted narrative remains byte-identical apart from the requested insertion and
   deliberate metadata update, and verify all pre-existing asset hashes. Recompute section,
   image and link expectations from the new scope instead of reusing the previous fixed counts.
6. **Integrate and return the revised preview.** Use `revise --run R --base-revision N` with
   the verified event and current stage context, then rebuild the exact source, run render-check,
   and update the same article's authorized tunnel using `references/tunnel-preview.md`. Recheck
   the added links, all old and new browser images, private-path exclusions and phone overflow.
   Deliver a revision-qualified URL; derive any appendix fragment from the actual generated
   heading ID and URL-encode it instead of guessing the renderer's heading slug.
7. **Keep the audit additive.** Preserve the exact stage commit, baseline-relative changed paths,
   source/media evidence and article-scoped editorial decision. Separately commit audit files
   omitted from the referenced-asset stage set, verify backup readback, and re-freeze changed
   bytes. Report author acceptance and automatic validation as distinct statuses; follow the
   SKILL.md editorial-acceptance rule if a hard gate still fails.

## Closed list of rule adaptations

A1 TODO count, A2 source count, A3 image count, A4 Socratic rounds, A5 machine paths,
A6 legacy approve flag. Meanings are in `ADAPTATIONS` in the controller; anything else is
rejected. Voice, categories, front matter, formatting, fact checking and Anti-AI rules stay.

## Publish phases and resume

Journal `<state_dir>/runs/<run>/publish.json` is the single record of publish intent and result:
it is written before the approval is marked used, every phase result (commit SHA, url path,
baseline parent) lives only inside its phase entry and is written in one atomic step, and
completion stores the whole result so a lost `run.json` projection can be repaired without
republishing the same approved digest. A historical `done` record is not evidence that the live
article exists, and must not authorize publishing changed bytes under an old approval.

`place` (Blogs commit) -> `baseline` (target identity, fetch, ff-only, no staged changes, records
parent SHA) -> `copy` (refuses dirty targets, byte-verifies) -> `build` (known side-effect files
restored) -> `commit` (HEAD must equal the baseline parent; a commit found by trailer is trusted only
after ancestry, parent, exact file set and blob hashes match the frozen sources) -> `push`
(commit tree re-verified, then `<exact sha>:refs/heads/<recorded branch>`, plain fast-forward;
timeout leaves `unknown` and origin is checked before any retry; success needs remote ancestry).

The digest binds site, repo root, origin (credentials stripped) and branch with article and asset
hashes, so drift refuses resume (`resume_digest_changed`). Before every external phase the approval
is re-checked (`approval_revoked_or_invalid`, actor still allowed); edits invalidate used approvals;
`revoke` is coordinator-only. Approval ids derive from the gateway event or manifest nonce+digest,
so replays return the original approval.

## Publication readiness and incident triage

1. Parse the actual final source front matter with a real YAML parser. Keep `published: false` for drafts, but set explicit `published: true` in the publication candidate before committing, freezing and requesting approval. Do not silently transform an already approved source while copying it to the publish repository: the digest binds those metadata bytes too.
2. Exercise the exact candidate, not a preview copy whose publication flag was overridden. Use an isolated Hexo workspace with the existing theme, configuration, dependencies, one target post and its referenced assets; run `node "$BUILD_ROOT/node_modules/hexo/bin/hexo" generate` from that workspace. Do not delete shared production output or expose other drafts merely to test one post. If diagnosing the publication flag, run clean isolated before/after builds: an exit-zero result with the false flag can omit the page, while the true flag must produce the expected article.
3. Require concrete generated-page evidence before push: a non-null located URL, an HTML file for the target article, matching title and distinctive body text, resolved image references and matching local asset bytes. Reject missing, stale same-slug, placeholder or unrelated pages. Neither process exit zero nor an asset directory with the article slug proves that the article HTML was generated.
4. After deployment, read the exact production URL and verify the article content and assets; separately confirm that the deployment corresponds to the pushed commit. If an HTTP client is blocked, use a real browser to distinguish an access interstitial from the actual page status. Do not use an archived copy or a success deployment badge as evidence that the current article is live.
5. If acceptance fails after a push, record the real partial outcome: pushed commit, deployment result, generated-page evidence and live response. Preserve the prior source, journal, approvals and relevant hashes before correcting anything. A generated URL of null or a live 404 must remain an explicit failure, not be smoothed into successful publication.
6. Obtain authorization for a controller repair when needed. Reproduce the failure and test draft rejection, exit-zero/missing output, stale output and approval-preserving recovery in temporary repositories before adopting a fix. For a changed candidate, require a fresh frozen digest and a new unused approval; keep prior journals and used approvals immutable. If the installed controller lacks a tested correction path, stop at that blocker rather than deleting its completed journal, clearing approval usage, manufacturing an authorization manifest or issuing an ad hoc push. Do not describe an unfinished recovery implementation as a proven workflow.

## Enrichment and runtime verification

- Run controller validation with an existing Python environment that has the article validator's dependencies (especially PyYAML). When the system interpreter reports empty `categories` for valid multiline YAML, inspect `common.parse_frontmatter` and rerun using the already provisioned profile venv; do not flatten valid metadata, install packages unattended, alter checks, or change approval policy to hide a parser fallback failure. Keep the real failure and successful rerun in the QA record.
- Choose visual form by semantic job. For an explanatory essay, a text-integrated infographic can combine the section's exact keywords/relationships with a consistent cartoon author guide; do not replace the text's argument with an unrelated scenic story. When the author specifies his cartoon anchor, preserve Asian adult male appearance and glasses consistently. Use scene-based editorial art only when it supports the brief, not as the blanket default for every abstract L2. Generate one style/character/text anchor and inspect it before the remaining set. Inspect all Chinese labels at full resolution and mobile size, not merely a contact sheet. Preserve correct names, qualifiers and source context; add no metrics or achievements. If native text needs correction, use bounded native edits, or transparent typography-only compositing onto genuinely generated reserved regions; never misrepresent the production method. Review anatomy, logo-like marks, cropping and repetition. Record native dimensions and any crop separately; do not upscale to disguise a shortfall or present manually authored SVGs as native image generation.
- Before freezing, parse the final Markdown in Python, enumerate actual `##` sections and classify each real Markdown/Hexo image reference as a lead illustration or supporting diagram. For one-image-per-L2 requests, assert one distinct lead per meaningful section; count intentionally retained secondary/folded diagrams separately rather than rejecting the enrichment for having additional explanatory images. Exclude cover/banner and commented source links from body coverage. Resolve every referenced file, verify hashes, and decode raster outputs. A plain source-note paragraph need not become an artificial image-requiring section; do not remove meaningful sections to lower coverage requirements.
- Bind source SVGs and the visual provenance manifest with explicit local `/img/posts/<slug>/...` references in article comments when those bytes must be committed, frozen and backed up with the WebP outputs. Inspect every asset via a contact sheet and key diagrams at larger size.
- Preserve natural-language finalization instructions verbatim and distinguish them from preceding editorial feedback. A request to publish after edits may authorize finalization, never a digest-bound publish approval.

## Photo-first travel and family refresh

1. **Bind and preserve.** Resolve the named article to its explicit run, base revision and source hash; preserve the current article before preparing candidates. Keep the original date, slug and production permalink unless a migration is requested. In an isolated Hexo build, preserve the production post's filename as well as its front matter: the configured permalink can include the dated filename. A refresh is not a new article or a reusable historical publish grant.
2. **Read both kinds of source.** Read the complete source clip and the matching day's personal journal/voice transcript. Use photos and captions for visible scene details, and the personal account for the author's lived experience, reactions and reflection. Distinguish raw speech from an organized transcript and AI-written reference passages; do not turn edited prose into direct quotations. Record source-backed additions and unresolved contradictions in a private evidence sidecar. New diary evidence may establish meals, departure, return or reactions absent from the earlier clip; do not inherit an old exclusion without checking its reason. A photographed menu still does not establish an order, restaurant or expenditure.
3. **Inventory before editing.** Parse all image references in the source and candidate, resolve local files, and save a deduplicated manifest with source identifier/hash, output path/hash, dimensions and intended scene. Report total references separately from unique photos and distinguish body images from cover reuse. Compare the sets programmatically; restore each requested unique photo or explicitly explain an agreed exclusion. Do not count one photograph twice to imply complete coverage. Inspect a labeled contact sheet and ambiguous originals before assigning captions; do not infer exact species or show names from an uncertain image.
4. **Produce genuine photo assets.** Use real source photographs, not generated substitutes. Save versioned WebP derivatives without overwriting prior assets, apply EXIF orientation and omit metadata including GPS. Record actual conversion parameters and any resizing; do not upscale to conceal a resolution shortfall. Keep public provenance manifests limited to needed source identifiers and transformations, not absolute private paths or full diary contents. A journal may describe a moment for which no photo was supplied: retain the sourced prose without inventing its image.
5. **Rewrite around experience.** Connect selected scenes with what the author noticed, felt and later thought; use approximate times only when they help orientation. Prefer a few concrete, source-backed human details over repeated declarations that the day was wonderful. Handle family friction gently, without assigning blame, inventing dialogue or claiming others' feelings. Place restored photos adjacent to their relevant prose with accurate ALT/captions; do not hide supposedly restored content behind a collapsed block. Keep maps and menus as useful supporting material rather than turning the essay back into a schedule or price list.
6. **Verify distinct acceptance lanes.** Decode every derivative, assert the source-to-body photo set, then build the exact candidate in an isolated workspace with existing Hexo dependencies. Require the correct generated article, diary-derived text probes, all expected body image references and matching output image bytes. In a real mobile browser, scroll the whole article and inspect actual image sources rather than counting decoded loading placeholders; use the visibility/lazy-loading checks in `references/tunnel-preview.md`. Compare `.markdown-body img` title values with `.markdown-body figcaption.image-caption` text in document order, asserting one caption per intended photo; do not assume a `<figure>` ancestor, because Fluid can render an image link and figcaption inside a `<p>`. Inspect image enlargement and overflow separately. After parent review, apply the base-bound revision, freeze/validate, preserve exact commits and verify additive backup readback. Deliver the revised Markdown and a useful contact sheet; expose a public tunnel or publish only under the corresponding current authorization. Do not describe a candidate-generation handoff as an integrated or published refresh.

## Herdr writer handoff

1. **Bind the revision and creative scope.** Preserve the exact run, base revision, article SHA
   and current Markdown. Retain the real author request. Distinguish a whole-prose literary pass
   from a bounded factual correction: do not tell a polishing writer to keep every unaffected
   sentence byte-identical when the author expressly wants richer language. Keep quotations,
   facts, metadata and accepted assets protected according to the actual request.
2. **Build a complete, bounded context packet.** Put the full draft, original oral/text input,
   chronological author corrections, complete relevant field notes/research, minimal event-day
   journal evidence, ordered image paths/captions and contact sheets under a durable job directory.
   Exclude unrelated journal material. Explain source precedence: direct corrections override
   conflicting organized notes; actual-recording transcriptions are testimony, not invented dialogue;
   completed events stay in the past. State the article's reportage/reflection balance and the
   desired emotional/poetic effect. Give the writer room to improve rhythm, imagery and transitions
   rather than prescribing finished prose or reducing the job to adjective substitution.
3. **Dispatch the exact revision.** Use the controller's current run revision and the applicable
   `stage-context` ID. Prepare a self-contained Markdown brief with only user-authorized
   sources, keeping raw approval material, secrets, identifiers and unrelated personal context
   outside the brief. Source facts and the original author instruction belong in distinct sections.
   From the skill directory use the installed writer configuration:
   ```sh
   python3 scripts/blog_writer_herdr.py probe
   python3 scripts/blog_writer_herdr.py submit --run RUN --stage draft --base-revision N \
     --context-id CONTEXT --request SOURCE_EVENT_KEY --prompt-file BRIEF
   python3 scripts/blog_writer_herdr.py status --job JOB
   ```
   The configured seat is dedicated to automated Blogger drafts. Use `hc attach --observe` for
   passive viewing. Before human keyboard takeover, use the writer CLI `hold`, then attach.
   Detach before `release`. A busy or ambiguous delivery stays with its original job. If it
   remains unsettled, the operator reconciles the recorded instance and evidence before making
   another assignment. Restarted seats require an explicit operator binding before new dispatch.
4. **Watch the exact job and verify the receipt.** Run `python3 scripts/blog_writer_herdr.py watch
   --job JOB` via the native terminal tool using `background=true` and `notify_on_complete=true`.
   The launch receipt identifies the watcher. Store it with the originating Topic, run and job.
   When the watcher returns, use `collect --job JOB` to recheck the full job identity, actual
   turn, current run revision, stage context, and candidate/editing-note digests. A timeout is a
   pending job. Resume the observer with the same job ID after recovery. Keep the candidate
   separate until editorial review, then use the controller to record the exact stage and reply
   in the original Topic. Recover an uncertain message delivery using its original binding.
5. **Review and integrate separately.** Read the full result and compare it with the base: exact
   quoted text, real-photo/illustration counts, asset URLs and hashes, chronology, corrected tense,
   private-data exclusions and agreed metadata. Judge whether the prose genuinely became brighter
   and more expressive without turning the field account into generic sentiment. Resolve unsupported
   embellishments before recording a base-bound draft revision with its real feedback event and
   current stage context. Run the applicable render checks, exact commits and additive backup
   readback, then deliver the integrated Markdown. A writer's task completion grants neither text
   finalization nor public-preview/publication approval.

## Background Codex illustration upgrade

1. Bind the job to an explicit run, base revision and verified article hash. Choose the stage from the actual article state and authorized change, not from the presence of an image request. For finalized-text enrichment, finish the recorded enhance stage before obtaining the visuals context. For a bounded correction or supplemental image in an unfinalized draft, obtain the draft context and keep integration as a draft revision; do not claim visuals or manufacture finalization. Read the entire applicable bundle and give the worker the relevant visualizer rules and actual feedback, not merely an image count. For journal-backed scenes, supply only the minimal verified public facts and distinguish artistic composition from documented event details; do not pass unrelated diary material into the image prompt or public manifest.
2. Write a durable task file under the run directory and launch one tracked native background process:

   ```bash
   codex exec -C "$BLOGS_ROOT" --sandbox workspace-write --json \
     --output-last-message "$JOB_DIR/result.md" - \
     < "$JOB_DIR/task.md" > "$JOB_DIR/events.jsonl" 2> "$JOB_DIR/stderr.log"
   ```

   Use the terminal tool's background/completion notification support; retain its process handle in the run ledger. Keep the usual sandbox and approval baseline. Do not launch a second worker for the same asset set.
3. Have the worker call its native `image_gen` directly, checkpoint each real output, and write only candidate Markdown, new versioned asset filenames, per-image provenance, a visual manifest, contact sheet and machine-readable QA. Keep the official article and prior assets unchanged during generation. Preserve successful images if a later call fails; resume from checkpoints rather than regenerating the set.
4. Treat process exit zero as a handoff, not acceptance. A nonzero exit can also occur after assets, candidate and QA have been saved (for example, model capacity during final handoff); inspect checkpoints before retrying or discarding the set. Preserve the exact failure and have the parent finish acceptance when the actual deliverables are sufficient, rather than regenerating paid/subscription outputs. Do not conflate unrelated MCP OAuth or websocket fallback warnings with image-generation failure. Read the result and QA, inspect the actual contact sheet, decode files, verify original/derivative hashes and count distinct leads. Compare normalized candidate prose against the bound base; image-only work may change paths, ALT, captions and image front matter, not the author's arguments. Remove robotic audit disclaimers from captions before integration.
   For native-generation provenance, inspect the Codex rollout's `custom_tool_call` records as well as standalone function calls: current versions may invoke `await tools.image_gen__imagegen(...)` inside the `exec` tool, while `--json` output exposes only command events. Count actual image-tool dispatches, excluding scripts that merely mention the tool name, and match every retained PNG byte-for-byte against its returned `.codex/generated_images/` original. Do not infer missing generation from a zero standalone-function count or trust a worker's receipt alone.
5. Have the parent integrate at the controller's exact expected article path using `revise --run R --stage STAGE --base-revision N --context-id C` and the exact verified feedback event, where STAGE is the applicable draft or visuals stage selected above. Assert only the requested passage/image references, captions, provenance and deliberate metadata changed; preserve all unaffected sections, quotations and existing asset hashes. Leave an unfinalized draft recorded as a draft. For publication candidates, re-freeze and validate; asset changes invalidate the previous approval digest even when prose is unchanged.
6. Let the controller make its exact article/referenced-asset commit. Preserve source originals, edit predecessors and QA sidecars with a separate explicit-path audit commit when they are not included in that stage commit. Never use broad `git add .`; tools may leave unrelated local state files beside the writing work.
7. Run `backup --run R --extra <path>` for audit artifacts and source originals omitted by the referenced-asset set, then read back every returned destination. Keep unexplained Drive-side conflicts intact. Distinguish a verified mounted-directory mirror from remote cloud synchronization.
8. Rebuild the integrated article in isolation and verify its substantial prose plus every generated image byte. Count genuine photographs and generated illustrations separately; a supplemental drawing must not inflate the real-photo total. If a draft requires a published-flag override for editorial rendering, record it as a derivative, not release evidence. Without a preview request, deliver the current Markdown and requested illustration as native attachments and do not start a server or tunnel. When an isolated public preview is already authorized, update it via `references/tunnel-preview.md` and return a cache-busting revision URL and useful contact sheet only after public/mobile readback. Separate content illustrations/infographics from cover roles: when the author asks for new covers, independently generate a full-bleed, comfortable hero background and a small-card-readable, eye-catching index image, rather than cropping/pasting a character out of an accepted body infographic. Text-free covers are appropriate; preserve all approved body assets and check hero title contrast, real desktop/mobile cropping, and an actual Fluid index card. Measure the actual rendered image rectangle and object-fit at desktop and phone widths; a theme's fixed-height mobile card can be much wider than the simulated 3:2/320×200 thumbnail, so verify face, glasses and focal objects under the real CSS crop rather than claiming zero cropping from an asset-only mockup. Check phone-size key labels separately from detail readability. Prefer the theme's native image-click/Fancybox enlargement; verify it by clicking an image before omitting redundant text links. Do not add repeated “查看清晰大图” links when the image itself already enlarges. Report remaining detail-size or margin shortfalls honestly. Inspect the full article metadata overlay, not just the title: phone-size dates and reading statistics can cover faces even when the title fits its clear area. For remote Fancybox checks, wait for the opened image's actual `naturalWidth` rather than using a short fixed delay as a pass/fail signal. If legacy lexical checks flag already-finalized prose, retain the exact failures and apply the SKILL.md article-scoped editorial-acceptance rule; keep publishing blocked while an automatic hard gate remains unresolved. Do not insert artificial first-person phrases, silently rewrite the approved text, or change approval baselines to suppress a warning. Do not publish or reuse an old digest approval.

## Editorial-only acceptance without changing the approved article

1. Verify the exact inbound editorial decision and the existing ordinary approval separately.
   Preserve the current article bytes, all frozen asset hashes, revision, frozen body/digest and
   the approval record including its zero use count. Never add a whitespace or metadata edit
   merely to trigger revision recording; that would invalidate the approved artifact.
2. Use the active article's actual stage and a loaded matching stage context. Call `revise` with
   that same file, the exact current `--base-revision`, and the verified author event/text, including
   its actual chat, thread, user, message and direct-kind origin flags. With no existing instruction,
   the no-op path returns `unchanged_instruction_bound`. When an instruction already exists, supply
   `--session-id` for gateway authentication: the separately bound event returns
   `unchanged_editorial_instruction_bound` without replacing the earlier instruction. Neither path
   increments the revision, makes a content commit or grants publish authority.
3. Both paths require an active, non-stale frozen revision with identical current digest/body.
   They refuse a different active stage, stale base, existing editorial acceptance, prior publish
   journal or already-published run. Preserve the earlier instruction and do not hand-edit stage
   instructions, approvals, index records or acceptance files to get around a refusal.
4. Read back that the article, assets, revision, frozen digest and ordinary approval stayed
   unchanged. Run `accept-editorial` with the verified event, then `validate`. Preserve the original
   `passed:false` and rc2; only the separately verified `effective_passed:true` author decision
   clears the sole eligible Anti-AI dimension. Gateway identity/grammar and every technical check
   remain mandatory. Metadata binding by itself is not editorial acceptance or a publish grant.
5. Consume the already verified unused exact-digest ordinary approval through normal `publish`
   and perform full live readback. Do not ask for another ordinary approval when none of its
   content or target bytes changed. A duplicate author event is idempotent.
6. Keep regression coverage for exact-approval-first binding/accept/validate/publish, byte and
   approval preservation, stale base/scope/asset refusal, immutable old instructions/acceptance,
   real gateway/grammar rejection, idempotence and absence of publication authority. Exercise
   the unchanged original suite too; only temporary repositories/local bare remotes are fixtures.

## Gaps by design

Cloudflare deployment readback runs only if `cf_deploy_readback_cmd` is configured; otherwise
reported as `unsupported_unconfigured` and the public URL readback is the evidence.

## Preview and release acceptance

Build a disposable Hexo site using the configured site's installed dependencies and the exact
current candidate in `source/_posts/<published filename>`. Do not run builds against the production
checkout for editorial preview. Before delivery run:

```sh
python scripts/blog_e2e.py render-check --run RUN --site-dir /path/to/disposable-site
python scripts/blog_e2e.py preview start --run RUN --site-dir /path/to/disposable-site
```

The checker compares source bytes to the current recorded article, rejects unpublishable metadata,
and checks unique generated HTML, all substantial body paragraphs, actual image references and
image bytes. It grants no approval and changes no run state. The local preview serves only the
checked article and image assets. Draft overrides require an explicitly labelled editorial preview;
they cannot count as production parity. Record configuration/HTML-only preview adaptations and
perform browser checks of title overlay, card, zoom, captions, lazy loading and mobile cropping.

The final freeze must bind the publishable candidate. After a release `verify-online` requires all
substantial visible article paragraphs, visible asset references, image MIME/bytes and the configured
deployment reader. A missing/failing reader is partial even if public content matches. HTTP200 of a
placeholder, hidden text, a title-only page, old paragraphs or a commented-out image is not success.
A WAF challenge from one client is not proof of availability or outage: retain the response, retry
with a normal user agent or browser, and verify distinctive live body content and asset hashes.

After successful production deployment, full live readback and browser acceptance, close this
article's temporary tunnel and owned loopback preview server by default, under Martin's standing
authorization; do not ask again unless ownership/scope is ambiguous. An explicit keep-open request
wins for that article. Verify both process shutdowns, the closed local port and the retired public
preview URL; confirm the formal URL still serves the article. Record and back up closure evidence
before the final completion response. Retain source/render/audit files; do not delete snapshots or
other articles' previews as part of this default. Keep previews available for failed/partial releases.

Preserve the original journal on corrective releases; never reset used approvals. Each changed
candidate must have its own freeze and fresh exact gateway approval. User feedback about future
visual style does not authorize editing already accepted current assets.
