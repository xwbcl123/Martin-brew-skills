# Deck Visual & Quality QC Rubric (10 Items / 20 Points)

Apply to every formal deck before delivery, after template compliance (template compliance checker or host finalizer) passes and **after the full deck is actually rendered to PDF/PNG**. A compliance PASS is necessary, not sufficient: it checks geometry and font floors, not whether the deck communicates or passes audience review.

> **Hard Render Rule**: If actual rendered PNGs / PowerPoint-exported PDF do not exist (e.g., blocked by environment permissions), mark the deliverable **`unverified-draft`** and **never report a Rubric QC score**.

## Procedure (Anti-Anchoring Protocol)

1. Choose a reference deck: the latest Martin-accepted deck on the same template and audience. Prefer the most recent accepted deck in the same series.
2. Render both decks to images. Inspect every candidate slide image side by side with the closest reference page. Never score from XML or script output alone.
3. Score all **10 items** below (`0 / 1 / 2` each, total **20**):
   - **Per-item justification mandatory**: Write a concrete 1-line rationale and cite exact slide numbers for every item in `_qc.md`. Never report only a total score, and never anchor to `"17/20 just passed"`.
   - **Mail consistency**: Any score cited in a review email must match the exact total recorded in `_qc.md`.
4. Record in `_qc.md`: per-item scores + rationales, total (`X/20`), the **weakest 3 slides**, and the concrete fix for each.
5. **Gate**: Total **`< 17/20`**, or **any single item at `0`**, **blocks delivery**. Fix the weakest slides first, rerender, and rescore. The producing agent self-scores; the reviewer (CoS / Main Agent) rescores independently across all 10 items before forwarding. *(Note: supersedes the legacy 8-item 13/16 threshold).*

## Items (10 × 2 = 20 Points)

| # | Item | 2 | 1 | 0 |
|---|---|---|---|---|
| 1 | **Action titles** | Every content title states the page's conclusion, at most two lines | Some topic labels or vague claims | Mostly topic labels |
| 2 | **Information structure** | One clear pattern per page (map + status, hub, chain, decision, table, timeline, stages); reading order obvious; core highlights given clean space | Structure present but crowded, misaligned, or mildly repetitive | Text walls, mismatched grids, or card grids without logic |
| 3 | **Brand and template** | Real template masters/layouts, palette used cleanly (no flat near-black cards), template typography (matching the selected template), no emoji | Minor drift (off colors, inconsistent axes) | Blank layouts with hand-drawn chrome, foreign palette, emoji |
| 4 | **Density and fit** | Readable at presentation scale, no clipping, detail moved to notes, Occam's razor applied (no premature How-to/TBC clutter) | One or two crowded pages | Overflow, shrunk text, or near-empty pages |
| 5 | **Visual assets ("图文并茂")** | Purposeful visual assets (`Codex` / `Anti-Gravity` illustrations/infographics/diagrams/architecture, native charts, or first-hand evidence figures) with **transparent cutouts**, consistent style, anchored native labels, and meaningful visual weight (not tiny thumbnails) | Visuals generic, slightly detached, or under-weighted on some body pages | Dry text-wall pages, white-box non-transparent cutouts, or emoji/icon cards standing in for evidence |
| 6 | **Decision & stakeholder usability** | Ask/recommendation/owner aligned to audience authority; next steps cover only presenting group's actions with dates/owners | Ask present but slightly buried or loosely scoped | Missing ask, or next steps cross into another group's authority |
| 7 | **Sources, data authority & notes** | Speaker notes and source IDs on every slide; figures match authoritative sources & lexicon; conflicts flagged; uncertainty preserved | Notes/sources missing on a few slides or minor unflagged uncertainty | Missing notes, unverified oral/ASR numbers, or wrong names/acronyms |
| 8 | **Reference comparison** | Each page equal to or better than its accepted reference counterpart | Some pages clearly weaker | Most pages clearly weaker |
| 9 | **Structure, navigation & closing loop** | TOC `≤ 5` modules right after cover/summary; body slides carry top-right breadcrumbs aligned 1-to-1 with TOC; chapter dividers follow `≤ 12` omit / `> 20` mandatory (`Icon + Line + Text`); closing is dedicated `Thank You + 2–3 Takeaways` | Minor navigation drift (e.g., missing breadcrumb on 1 slide, TOC slightly broad) | Missing TOC or `> 5` modules, missing breadcrumbs, violated chapter-page threshold, or bare/merged Thank You |
| 10 | **Audience narrative & language QA** | Cross-slide logic & count bridges explicit; actors/actions/basis complete; strict `advise vs decide` boundary; regulatory/analogy genre order respected; zero missing subjects/verbs, vague attribution, process leakage, or bare `1 2 3` confusion; CJK line-break hygiene (`eaLnBrk`) clean | Minor phrasing stiffness or isolated CJK punctuation wrap | Missing subjects/verbs, `advise/decide` overreach, unbridged count jumps, process-note leakage, or bare numerals colliding with legal citations |
