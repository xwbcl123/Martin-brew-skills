---
name: critical-thinking-truth-razor
description: Analyze articles, URLs, arguments and claims in Chinese. Map reasons, intermediate conclusions, linked and independent support, assumptions and analogies. Check fallacies, reasoning strength and evidence credibility. Deliver Markdown notes with five Mermaid diagrams and a four-quadrant Excalidraw presentation with a causal loop diagram (CLD).
---

# critical-thinking-truth-razor

Cut through rhetoric, filler, and hidden assumptions to decompose articles, arguments, or complex questions into a rigorous critical thinking analysis using the 7-chapter Panoramic Mapping methodology (see `references/framework.md`). Delivers a paired Chinese output built on one principle: **Excalidraw shows the panoramic structure (spacious 2x2 Quadrant Presentation + CLD), while the paired Markdown note expands every quadrant's details with dedicated Mermaid sub-diagrams**.

Bundled resources:

- `references/framework.md`: operational criteria for Ch.1 to Ch.7, 5-dimension evidence scoring rubric, 4-quadrant diagram grammar, and CLD modeling rules.
- `scripts/excalidraw_builder.py`: builds and validates the spacious 2x2 Quadrant Presentation + CLD diagram (and supports legacy mindmap specs; Python standard library only, no network).
- `references/excalidraw-cli.md`: optional local render verification via the Obsidian Excalidraw plugin.

The separate `SKILL_slim_v4.2.md` in the source distribution is a standalone sidebar alternative. The full ZIP contains the main instructions, both references and the builder.

## When to Use

- The user shares an article URL, pasted text, document, or claim and asks "what does this say?" or asks for a critical thinking breakdown.
- The user requests an analysis of hidden assumptions, logical chains, fallacies, argument strength, or evidence credibility.
- The user asks for an Excalidraw 4-Phase Presentation diagram + CLD summarizing an article or argument.

## Steps

### 1. Ingest and Verify Input

- If the user provides a URL, fetch and read the full article content first.
- If the URL is blocked by a paywall, login wall, or anti-scraping mechanism, stop immediately and ask the user to paste the text or upload a PDF/Markdown file. Never fabricate or guess article content.
- Always output both the Markdown notes and the Excalidraw diagram in **Chinese**, regardless of the source article's language.

### 2. Run the 5-Step Panoramic Mapping Analysis

Apply the operational criteria in `references/framework.md` systematically:

1. **Phase 1 · Argument structure (Ch.1–3)** — Distinguish explanation from argument. Follow the Q2 rubric in `references/framework.md` for R, IC, C, joint and independent support, per-inference assumptions and analogy tests.
2. **Phase 2: Three-Track Verification (Ch.4-6)**:
   - **Track 1 Red-Team Fallacy Scan (Ch.4)**: identify specific logical fallacies and cite exact source locations.
   - **Track 2 Blue-Team Strength Test (Ch.5)**: classify reasoning type (Deductive vs. Inductive/Analogical) and rate strength (Strong / Moderate / Moderate-Weak / Weak).
   - **Track 3 Evidence Credibility Audit (Ch.6)**: score key evidence across 5 dimensions (Source, Independence, Objectivity, Consistency, Reliability) using the High/Medium/Low rubric.
3. **Phase 3: Audit Verdicts (Ch.5-7 Convergence)**: issue independent verdicts (not fact summaries) on the top 3 mainstream or author claims (Rejected / Partially Supported / Supported) based on the AND/OR convergence of the 3 tracks.
4. **Phase 4: Reader Counter-Questions (Ch.7 Human-AI Calibration)**: craft 4 sharp, falsifiable red-team questions handing judgment back to the reader.
5. **Right Zone: Systems Synthesis (CLD)**: extract 4 to 8 measurable causal variables (noun phrases), causal edges with strict polarities (`"+"` or `"-"`), optional delays (`"delay": true`), and closed feedback loops (`R` = even count of `"-"` links, `B` = odd count of `"-"` links).

**Source requirement**: every claim, reason, fallacy, and evidence item must carry its source (a short verbatim quote or paragraph/section anchor `P1..Pn`). An item without a source does not count.

### 3. Deliverable 1: Detailed Markdown Notes (With Per-Quadrant Mermaid Sub-Diagrams)

Because the Excalidraw canvas prioritizes panoramic clarity, the paired Markdown note MUST carry full analytical depth and expand **every quadrant and the CLD** with its own Mermaid sub-diagram:

- **Q2 (Phase 1) `## 🎯 象限二：论证骨架、假设与类比 (Ch.1–3)`** — Include the cited node and support tables, E/A checks and G analysis in the reference. Draw a Mermaid `flowchart LR` with the same IDs. Use one ＋ junction per linked group and separate direct arrows for independent reasons. Include IC only if supported and reused. Keep assumptions as edge references.
- **Q1 (Phase 2) `## ⚖️ 象限一：三轨判定流程 (Ch.4-6)`**: include a `mermaid` `flowchart TD` showing `Diamond Gate -> 3 Parallel Tracks -> AND/OR Convergence Gate`, plus the fallacy breakdown table and full 5-dimension evidence audit table.
- **Q4 (Phase 3) `## ✅ 象限四：审计结论`**: include a `mermaid` `flowchart LR` mapping `Mainstream Claims --[Audit Basis]--> Independent Verdicts`, plus nuanced verdict commentary.
- **Q3 (Phase 4) `## 💡 象限三：读者反问 (Ch.7 人机互练)`**: include a `mermaid` `mindmap` radiating 4 sharp counter-questions from the central Human-AI calibration hub.
- **Right Zone `## 🔄 右区：系统动力学因果回路 (CLD)`**: include a `mermaid` `flowchart LR` with `(+)`/`(-)` and `//` delay labels, verified `R`/`B` loop inventory, and 1-2 sentence systemic diagnosis.

### 4. Deliverable 2: Downloadable Excalidraw Diagram (.excalidraw)

Build the diagram with `scripts/excalidraw_builder.py`. Never hand-place coordinates when Python execution is available.

1. **Write the spec JSON.** Run `python3 scripts/excalidraw_builder.py template` for the v4.2 schema (default `"quadrants"` mode):
   - **Left Zone (Spacious 2x2 Quadrant Presentation, 920x560px minimum per Frame, 90px gaps, clockwise `Q2 -> Q1 -> Q4 -> Q3`)**:
     - `1 · 论证骨架 (Ch.1-3)` (Q2 Top-Left) — Use `quadrants.p1.argument.nodes` keyed by R1…, IC1… and C with `text` and short `source` (e.g. P4 or 重建 P2–4). In `edges`, each E has a unique `id`, `from` array, one `to`, and optional short `refs` such as “A2 · G1”. Multiple inputs in one E meet at a yellow ＋. For a single input the source displays the outgoing E. Prefer a sparse graph. The first frame grows if needed. Use the same graph under top-level `argument` for a `mindmap` spec. Old specs without this graph retain their layout. For purely descriptive material, use a mindmap without an argument graph and note the absence of an argument.
     - `2 · 三轨判定 (Ch.4-6)` (Q1 Top-Right): top diamond gate -> 3 spacious parallel track columns (Ch.4 Red, Ch.5 Amber, Ch.6 Green) -> bottom AND/OR convergence gate.
     - `3 · 审计结论` (Q4 Bottom-Right): 3 horizontal claim-to-verdict lanes with labeled arrows.
     - `4 · 读者反问` (Q3 Bottom-Left): central purple ellipse hub radiating to 4 corner question boxes.
     - Inter-frame clockwise progression arrows (`1->2->3->4`) plus a dashed `4->1` human-AI calibration arrow use independent coordinates (never bound to frames).
   - **Right Zone (System Dynamics CLD)**: `cld.nodes`, `cld.edges` (strict `polarity` in `"+", "-", ""`, optional `"delay": true`), `cld.loops` (closed directed cycles with exact R/B parity), and `cld.diagnosis`.
2. **Build and validate.**

```sh
python3 scripts/excalidraw_builder.py build spec.json analysis.excalidraw
python3 scripts/excalidraw_builder.py validate analysis.excalidraw
```

`build` enforces CLD semantic validation, Frame containment, zero overlaps, and native Excalidraw `points[0] == [0, 0]` coordinates. Fix any reported errors before delivering. Trace each E/A/G back to the corresponding Notes entry and source. Inspect a local render for legibility when available. Disclose any missing visual verification.
3. **Deliver `analysis.excalidraw`** and include the 4-frame `excalidraw-anchors` YAML snippet so Obsidian Presentation can play `1 -> 2 -> 3 -> 4` immediately.

**When code execution is unavailable**: write the Excalidraw v2 JSON by hand following the same 2x2 Quadrant + CLD layout (920x560 Frames, `frameId` set on all child elements, independent inter-frame arrows, `points[0] == [0, 0]`, omit `baseline`/`elbowed`/`index`), and verify loop closure, R/B parity, and zero overlaps by hand.

### 5. Optional: Verify the Render in Obsidian

When the machine has Obsidian running with the Excalidraw plugin (never in a hosted chat), read `references/excalidraw-cli.md` to import, export PNG, and visually inspect the result. Never create an excalidraw.com share link; deliver the local file.

## Gotchas

- **Give every node room to breathe**: use the spacious 920x560 Frame layout so Track 1-3 and Verdict cards stay crisp and self-explanatory (under 24 Chinese characters per line, 3 to 5 lines max), while putting deep quotes and full tables in the paired Markdown note.
- **Check CLD loop math before building**: count `"-"` edges in each cycle (even = `R`, odd = `B`) and verify every consecutive pair in `loop.nodes` exists in `cld.edges`.
- **Never bind arrows to Frames**: inter-frame progression arrows must use independent coordinates (`startBinding: null`, `endBinding: null`).
