---
name: martin-pptx-skill
description: Create or revise branded PPTX decks. Select native objects, image-generated slides, or a background plus editable text. Use for deck production, image-to-PPTX conversion, and final deck verification.
---
# Martin PPTX

Deliver the requested deck using the supplied content, template and approval. For new decks and material visual revisions, design content, narrative logic, and visuals together with [Deck Outline](references/deck-outline.md), [Structure & Navigation](references/structure-navigation.md), [Narrative & Language QA](references/narrative-language-qa.md), and [Visual Contract](references/visual-contract.md). Use the host's `/deck-outline` command if available; otherwise follow the same portable reference directly. Do not claim a slash invocation that the host cannot perform. Reuse complete approved outlines and existing design decisions; a narrow correction does not restart planning or permission.

Production order: content + visual outline (with Fact & Authority check + audience QA) → template/style-bound contract → real assets (transparent cutouts + placement review) → verified assembly gate → host PPTX builder → actual export/render review + deterministic eval + 20-point rubric QC. Keep one `visual-contract.json` using [verification schema and commands](references/verification.md); an existing Design/Style document may supply its design rationale without becoming a second brand authority. Run the verifier's plan/assets/final stages at the corresponding boundary. A script pass cannot replace semantic image inspection.

## Route selection

| User need                                                       | Route                    | Read                                                     |
| --------------------------------------------------------------- | ------------------------ | -------------------------------------------------------- |
| New or existing PPTX with editable charts, tables and diagrams  | `native` (default)     | [native](workflows/native.md)                               |
| Baked/image-generated visuals or an image-only deck        | `image-deck`           | [image deck](workflows/image-deck.md)                       |
| Convert existing slide images; only ordinary text needs editing | `text-editable`        | [two-layer conversion](workflows/image-to-text-editable.md) |
| Explicitly selected NotebookLM generation                       | optional source workflow | [NotebookLM](workflows/notebooklm.md)                       |

If the user requests editable data charts, select `native`. A text-editable chart image does not update its geometry when a number changes. Reuse the source deck's size; otherwise use 16:9. Formal/company work defaults to editable delivery. Per-visual `embedded_text` is allowed when its noneditable scope is selected; keep promised editable titles, data and labels native. This does not require flattening the entire slide.

## Shared contract

- **Structure & Navigation Loop**: Apply [Structure & Navigation](references/structure-navigation.md) to all multi-slide decks. Include a TOC (`3–4` modules, hard cap `≤ 5`), top-right section breadcrumbs on every body slide synced 1-to-1 with the TOC, length-triggered chapter dividers (`≤ 12` slides omit; `> 20` slides mandatory using `Icon + Separation Line + Text`), and a dedicated `Thank You + 2–3 Takeaways/Summary` closing page (never bare "Thank You" or merged onto Next Steps). Use `①②③` or circular badges instead of bare `1 2 3` on slides with legal citations/years/metrics.
- **Audience-First Narrative & Language QA**: Apply [Narrative & Language QA](references/narrative-language-qa.md) at Outline, Draft, and Render. Enforce cross-slide count/dimension bridges, actor/action/basis completeness, strict `advise vs decide` authority boundaries, next-steps group ownership, official-source-first regulatory flow, lexicon/fact authority verification, zero missing subjects/verbs or process-note leakage, and Chinese CJK line-break hygiene (`eaLnBrk="1" hangingPunct="1" lang="zh-CN"`).
- **Visual-First ("图文并茂") & ImageGen Integration**: Dry text-only body slides fail by default. Read [Visual Contract](references/visual-contract.md) and invoke **`Codex` (`gpt-6-luna`)** or **`Anti-Gravity` (`image-generator`)** by content scenario to generate `Icon`, `Illustration`, `Infographic`, `Diagram`, `Chart`, structured `Text List` visual modules, and `Architecture Diagram`, then pair with concise native editable text. Default to **transparent cutouts** and SHA-256 deduplication; avoid detached lists or tiny decorative thumbnails.
- Read `brand-guidelines` and the selected artifact template when applicable. The user's chosen template governs font family, sizes, colors, logo and layout. This skill adds no conflicting Calibri/16pt floor and never cross-applies one template family's font floor (e.g. 14 pt corporate vs 12 pt editorial) to another.
- Discover the current host and authoring backend. In Codex with Presentations, follow its current JS `@oai/artifact-tool` contract and finalizer. On another host use its approved backend. A cached plugin, model name or CLI path does not prove capability.
- Run only the selected route. Gamma and NotebookLM are optional unless requested; ImageGen is invoked whenever body visuals are needed.
- Use the host project's existing task/session convention. Declare the final `artifact_class` and authoritative destination before writing. Put temporary assets and QA in that session's private build directory. Preserve source files and previously issued `vN` deliverables.
- Record source references, exact text/numbers, selected route, design constraints and per-slide artifact hashes in one manifest. See [schema](references/artifact-schema.md).
- Render and inspect the final deck; compare content, brand/template and editability to the request. Repair only affected pages and dependencies. Stop after required checks pass. See [gates](references/gates.md).
- Image generation authorization covers requested deck assets, not publication, global account changes or a comparative paid benchmark. Use approval already given; a source or capability blocker blocks only its dependent step.
- Return the verified deck and material limitations. Keep build notes, quality records and optional planning documents out of product slides.

## Production discipline

- Do not outsource production to an executor that cannot render and view slides. Never report a Rubric QC score without actual rendered PNGs / PowerPoint-exported PDF (`unverified-draft` otherwise).
- Before building, write a Fact & Boundary Table and a per-slide plan table: `section | action title | pattern | visual_form & ImageGen route | sources`. Content slide titles are conclusion-style action titles.
- The Outline gate is the default, but it never blocks a deadline: when the reviewer is only reachable asynchronously, send the Outline or draft for review and keep building; record the waiver in the session decision log and run the 3-slide sample check before building the rest.
- Length follows the talk, not the agenda count: a one-hour topic meeting is 10 to 15 slides. Combine decision requests into one decision summary page. Depth comes from density per page, not from padding pages—except high-value core points (`1 Overview + N Focused`, `Model + Original Figure`, `Knowledge + Application`).
- Check facts for self-consistency and lexicon accuracy before building (lexicon resolution: project lexicon → host memory org/terminology lexicon → ask the owner). Surface oral-vs-source conflicts explicitly. See [Deck Outline](references/deck-outline.md).
- Declare the audience role (`general`, `advisor` or `decision`) in the Outline's Audience & Authority Profile and pass it to every evaluator run as `--audience-role`. Overreach wording (`请…判断/拍板/决定/把关`, `请示`) fails for `advisor` and `decision`; under `general` it is still reported as a warning.
- **Upstream Spec / Handoff gate (before dispatch)**: the CoS or controller runs `scripts/eval_deck_quality.py --outline <10_spec.md | revision brief | handoff> --audience-role <role>` before sending a deck packet to a worker, and fixes or escalates every failure and warning. A worker that receives an unchecked spec runs it first and reports the findings instead of building on them.
- A first draft of 10 or more slides finished in under 10 minutes triggers stop-and-review.
- Every slide has speaker notes and source ids. No emoji cards.
- All native-route decks follow the owner's [style preferences](references/style-preferences.md) (no near-black fills, gradient bars with icons, red bold lead-ins with full sentences, "启示" vs "总结" bands, transparent visual cover, Thank You + Takeaway page) unless a template or request specifies otherwise.
- Delivery needs template compliance PASS + `scripts/eval_deck_quality.py` + the [10-item visual QC rubric](references/visual-qc-rubric.md) at **17/20 or above** (0 items at 0, per-item rationales + weakest 3 slides recorded) against a reference deck; PASS alone is not sufficient.
- Material leaving the team passes `scripts/scan_external_traces.py` on both PPTX and PDF (notes, meta-language traces, and file properties included).
- Intermediate versions go out for review (e.g. email); once accepted, the final is published through the host project's own closeout/publication channel instead of another email. See [gates](references/gates.md).

## Executable tools & Eval regression

- [scripts/README.md](scripts/README.md) documents the two-layer composer, package validator, route decision helper, and the deterministic deck/outline quality evaluator (`scripts/eval_deck_quality.py`).
- [evals/README.md](evals/README.md) and [evals/evals.json](evals/evals.json) maintain the standardized regression benchmark suite covering navigation, chapter thresholds, language/logic QA, visual-first coverage, and CJK typography. Run `python3 -B -m unittest discover -s skills/martin-pptx-skill/tests -v` after modifying skill scripts or rules.
- Existing Option 1–6 scripts/templates are historical adapters, not required production stages. Read [legacy adapters](references/legacy-adapters.md) only when resuming an old run.

## Origin

The image workflow and coordinate discipline draw on Gorden Sun's GordenSuperPPTSkills at a frozen revision. [Attribution and adaptation](references/upstream-gorden.md) records source, differences and rights. No claim of fully editable graphic objects is made for the two-layer route.
