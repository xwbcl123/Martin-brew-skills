# Content + visual Deck Outline

Use for new decks or material narrative/visual changes, through the host `/deck-outline` command or directly when no command exists. Both entry points share this reference. Reuse existing content, sources, template and approvals; complete only missing decisions. Do not generate a second outline for asset production or a narrow text correction.

## 1. Deck-Level Contract

Specify before any slide plan:
- **Audience & Authority Profile**: Who reads/hears this deck, what they already know (avoid re-explaining known org changes), and their decision boundary (**`advise` expert/advisor vs. `decide` decision owner**). Write it as `audience_role: general | advisor | decision` and pass the same value to `eval_deck_quality.py --audience-role`. Next-step actions belong strictly to the presenting group's own scope.
- **Goal, Central Message, Tone & Language**: Select tone by genre (objective restrained energy for milestone reports; calm crisp plainspokenness for strategy/decisions; proportionate evidence-led framing for progress).
- **Slide & Navigation Plan**:
  - **Total slide budget**: A one-hour topic meeting defaults to 10–15 slides (combine decision asks onto one decision summary page). **Core-point expansion exception**: key highlights, `Model + Original Figure` insights, or `Official Knowledge + Application` pairs may expand as `1 Overview + N Focused Pages` instead of overcrowding.
  - **TOC (Content / Agenda) Modules**: 3–4 modules preferred, hard cap **≤ 5 modules** (appendices excluded).
  - **Chapter Divider Decision**: Explicit declaration under [Structure & Navigation](structure-navigation.md) (`≤ 12` slides: **omit**; `13–20`: optional; `> 20`: **mandatory** `Icon + Separation Line + Text` dividers).
  - **Closing Loop**: Dedicated `Thank You + 2–3 Takeaways/Summary` page (never merged onto Next Steps).
- **Selected Template / Design / Style & Source Boundaries**: Keep source facts, inference, and uncertainty distinct.

## 1.5 Upstream Spec & Handoff Hygiene Gate (Prevent Inherited Defects)

Before turning a `10_spec.md`, revision brief, or worker handoff into slides, check the upstream input itself against the rules above—never copy defective upstream constraints blindly:
- Flag and split any upstream TOC/brief listing `> 5` main modules (keep appendices out of main TOC).
- Reject contradictory length caps (e.g. strict 12-slide ceiling paired with 14+ mandatory content blocks); surface the tradeoff before building.
- Verify that every Next-Steps ask stays inside the presenting group's own authority and respects `advise` vs `decide`.
- **Executable step**: run `python3 <skill>/scripts/eval_deck_quality.py --outline <10_spec.md | brief | handoff> --audience-role <role> --out <qa/spec-eval.json>` before dispatch (controller) or before building (worker). Every failure and warning is fixed in the spec or escalated to the owner; do not build on top of it.

## 2. Fact Authority, Lexicon & Consistency Gate (Pre-Outline Share)

- **Fact & Boundary Table**: Lock `metric/claim | exact wording | authoritative source (commit/path) | conflict resolution`.
  - When a file exists as inbox/draft and filed/published copy, use the filed copy with the newest commit and record path + revision.
  - When oral/ASR input conflicts with authoritative minutes or legal texts (e.g., `60→600` vs `≈70→≈350`; `12-21` vs `12-11`), **never silently pick one**—surface the conflict explicitly to the owner and lock the resolution.
  - Verify regulatory dates against latest amendments and lock exact names, titles, and acronyms against the lexicon. Resolve the lexicon in this order on every host: ① the project's private lexicon file when the session or project names one; ② the host agent memory org/terminology lexicon; ③ ask the owner. Items marked "verify" in the lexicon are always confirmed with the owner, never guessed.
- **Outline Language & Scope Lint** (see [Narrative & Language QA](narrative-language-qa.md)):
  - Check for `advise` vs `decide` overreach before sharing Outline.
  - Check cross-slide count/dimension parity and explicit bridging titles.
  - Strip premature IT "How-to" details and internal TBC clutter to `sources-tbc.md` / Appendix.
  - Strip internal scaffolding/meta-language (`仅供输入`, `不纳入`, etc.).

## 3. Per-Slide Specification

Each slide specifies:
- **ID, Section Module (`①..⑤`), Purpose & Action Title**: Content slide titles are conclusion-style action titles (the claim the slide proves); topic titles only for cover, TOC, and section dividers.
- **Page Pattern**: From the selected template's page patterns (e.g., `toc`, `section_divider`, `summary`, `stages`, `pillars2`, `thanks`).
- **Visual Form, ImageGen Route & Relationship**: Plain text-only body slides fail by default unless explicitly justified. Declare visual form (`infographic` / `diagram` / `chart` / `illustration` / `photo` / `evidence` / `architecture_diagram` / `structured_text_list_visual`), generation route (`Codex gpt-6-luna` or `Anti-Gravity image-generator`), and alpha cutout requirement (`transparent cutout` default).
- **Composition, Anchors & Acceptance**: Reading order, image regions, native labels with component anchors, exact embedded text when selected, required editable data/objects, planned assets, speaker points, source IDs, and decision/advise ask.

Bind the existing template/Design/Style and the separate production `visual-contract.json` defined in [verification](verification.md). Review content and materially new visual decisions together, reuse current user approval, and save the outline revision/approval reference through the host's task convention.
