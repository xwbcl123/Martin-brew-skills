---
name: critical-thinking-truth-razor
description: Perform structured critical thinking analysis on articles, URLs, arguments, or questions using the 7-chapter Panoramic Mapping workflow. Produces a paired deliverable in Chinese: a complete emoji-headed Markdown analysis note (.md) and a downloadable Excalidraw (.excalidraw) Mindmap + Causal Loop Diagram (CLD). Use whenever the user shares an article URL, text, or claim and asks to dissect it, find hidden assumptions, check logical fallacies, evaluate argument strength and evidence credibility, or generate an Excalidraw mindmap and CLD.
---

# critical-thinking-truth-razor

Cut through rhetoric, filler, and hidden assumptions to decompose articles, arguments, or complex questions into a rigorous critical thinking analysis using the 7-chapter Panoramic Mapping methodology (see `references/framework.md`), delivering a paired full Markdown note and an Excalidraw Mindmap + CLD diagram in Chinese.

Bundled resources:

- `references/framework.md`: operational criteria for Ch.1 to Ch.7, 5-dimension evidence scoring rubric, and CLD modeling rules.
- `scripts/excalidraw_builder.py`: builds and validates the two-zone diagram from a JSON spec (Python standard library only, no network).
- `references/excalidraw-cli.md`: optional local render verification via the Obsidian Excalidraw plugin.

## When to Use

- The user shares an article URL, pasted text, document, or claim and asks "what does this say?" or asks for a critical thinking breakdown.
- The user requests an analysis of hidden assumptions, logical chains, fallacies, argument strength, or evidence credibility.
- The user asks for an Excalidraw mindmap + CLD (Causal Loop Diagram) summarizing an article or argument.

## Steps

### 1. Ingest and Verify Input

- If the user provides a URL, fetch and read the full article content first.
- If the URL is blocked by a paywall, login wall, or anti-scraping mechanism, stop immediately and ask the user to paste the text or upload a PDF/Markdown file. Never fabricate or guess article content.
- Always output both the Markdown notes and the Excalidraw diagram in **Chinese**, regardless of the source article's language.

### 2. Run the 5-Step Panoramic Mapping Analysis

Apply the operational criteria in `references/framework.md` systematically:

1. **Structure Stripping (Ch.1-2)**: Strip away rhetoric, emotional framing, and filler. Extract the core thesis and the "Reasons -> Conclusion" skeleton. Explicitly distinguish between Explaining (explaining a phenomenon) and Arguing (proving a claim).
2. **Hidden Assumptions & Logic Chains (Ch.3)**: Surface unstated premises the author takes for granted and map the logical chain connecting premises to conclusions.
3. **Three-Track Verification (Ch.4-6)**:
   - **Red-Team Fallacy Scan (Ch.4)**: Identify specific logical fallacies (e.g., hasty generalization, false analogy, causal inversion, slippery slope, straw man, false dichotomy) and cite where each appears in the source.
   - **Blue-Team Strength Test (Ch.5)**: Classify the reasoning type (Deductive vs. Inductive/Analogical) and rate argument strength (Strong, Moderate, Moderate-Weak, or Weak) with concrete justification.
   - **Evidence Credibility Audit (Ch.6)**: Score key evidence across five dimensions: Source (来源), Independence (独立性), Objectivity (客观性), Consistency (一致性), and Reliability (可靠性), using the High/Medium/Low rubric in `references/framework.md`.
4. **Precision Counter-Questions (Ch.7)**: Compile the discovered gaps, hidden assumptions, and weak evidence into 3 to 5 sharp red-team questions for further inquiry.
5. **Systems Synthesis (CLD)**: Extract measurable causal variables (noun phrases), causal edges with strict polarities (`"+"` or `"-"`), optional delays (`"delay": true`), and closed feedback loops (`R` = even number of `"-"` links, `B` = odd number of `"-"` links).

**Source requirement**: every claim, reason, fallacy, and evidence item must carry its source, either a short verbatim quote or a precise location (paragraph number `P1..Pn`, heading, or timestamp). An item without a source does not count.

### 3. Deliverable 1: Complete Structured Markdown Notes

Present the complete, structured analysis in Chinese (directly in the response, or as a downloadable `.md` file when requested):

- Prefix every section heading with a relevant emoji: `## 🎯 核心命题与论证骨架`, `## 🔍 隐含假设与逻辑链条`, `## ⚠️ 论证谬误排查`, `## ⚖️ 论证强度评估`, `## 🧪 证据可信度五维审计`, `## 🔄 系统动力学因果回路 (CLD)`, `## 💡 精准红队反问`.
- Use structured bullet points, bold key terms, and Markdown tables for the fallacy breakdown and 5-dimension evidence audit.
- Keep the notes self-contained so they pair cleanly with the visual diagram.

### 4. Deliverable 2: Downloadable Excalidraw Diagram (.excalidraw)

Build the diagram with `scripts/excalidraw_builder.py`. Never hand-place coordinates when Python execution is available.

1. **Write the diagram as a spec JSON.** Run `python3 scripts/excalidraw_builder.py template` for the exact schema, then populate it from your analysis:
   - `mindmap.root` is the core thesis; `mindmap.branches` contains 5 branches aligning with Ch.1-6: Argument Skeleton (Ch.1-2), Hidden Assumptions (Ch.3), Logical Fallacies (Ch.4), Argument Strength (Ch.5), and 5-Dimension Evidence Audit (Ch.6). Ch.7 counter-questions live in the Markdown notes while the systemic verdict lives in `cld.diagnosis`.
   - `cld.nodes` are measurable causal variables (noun phrases); `cld.edges` are causal links with strict `polarity` (`"+"`, `"-"`, or `""`) and optional `"delay": true`; `cld.loops` must list nodes in exact directed cycle order with `kind` (`"R"` or `"B"`) matching the cycle's negative-edge parity; `cld.diagnosis` states in 1 to 2 sentences which loop dominates and what follows.
2. **Build and validate.**

```sh
python3 scripts/excalidraw_builder.py build spec.json analysis.excalidraw
python3 scripts/excalidraw_builder.py validate analysis.excalidraw
```

`build` enforces CLD semantic validation (closed cycles, R/B parity, strict polarity values) and runs `validate`. Fix any reported errors (and minimize any arrow-crossing warnings) before delivering.
3. **Deliver `analysis.excalidraw`.**

The script optimizes circular node ordering to minimize chord crossings, routes single and opposite-pair arrows around nodes and existing arrows, places polarity signs near arrowheads (78% along the curve), renders clockwise/counter-clockwise loop markers (`↻`/`↺`) inside each loop, draws delay marks (`//`) when specified, and writes native Excalidraw coordinates (`points[0] == [0, 0]`).

**When code execution is unavailable**: write the JSON by hand using the same schema. Every element requires `id`, `type`, `x`, `y`, `width`, `height`, `angle`, `strokeColor`, `backgroundColor`, `fillStyle`, `strokeWidth`, `strokeStyle`, `roughness`, `opacity`, `groupIds`, `frameId`, `roundness`, `seed`, `version`, `versionNonce`, `isDeleted`, `boundElements`, `updated`, `link`, `locked`; text also requires `text`, `fontSize`, `fontFamily`, `textAlign`, `verticalAlign`, `containerId`, `originalText`, `lineHeight`, `autoResize`; arrows also require `points` (starting with `[0, 0]`), `lastCommittedPoint`, `startBinding`, `endBinding`, `startArrowhead`, `endArrowhead`. Top level: `type: "excalidraw"`, `version: 2`, `elements`, `appState`, `files`. Do not add `baseline`, `elbowed`, or `index`. Verify by hand that every loop is closed, R/B parity matches the edge polarities, no arrow crosses an unrelated node, and no label sits on a line.

### 5. Optional: Verify the Render in Obsidian

When the machine has Obsidian running with the Excalidraw plugin (never in a hosted chat), read `references/excalidraw-cli.md` to import, export PNG, and visually inspect the result. Never create an excalidraw.com share link; deliver the local file.

## Gotchas

- **Avoid wall-of-text nodes**: keep diagram node labels concise (under 22 Chinese characters per line, using `\n` for line breaks) while placing deep explanations and quotes in the paired Markdown notes.
- **Check CLD loop math before building**: count the `"-"` edges in each cycle (even = `R`, odd = `B`) and verify every consecutive pair in `loop.nodes` exists in `cld.edges`. The v3 script will reject invalid loops.
- **No superficial summaries**: never skip the 5-dimension evidence audit or merge deduction and induction. Every track of the Three-Track Verification must cite concrete text locations.
