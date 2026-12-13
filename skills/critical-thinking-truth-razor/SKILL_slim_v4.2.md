---
name: critical-thinking-truth-razor-slim
description: Standalone v4.2 critical thinking skill for Chrome Gemini sidebars. Analyze articles and claims in Chinese. Deliver a downloadable Markdown report with five Mermaid diagrams, evidence tables and a short chat summary.
---

# critical-thinking-truth-razor-slim

Use this single file as SKILL.md. Give the full report as a downloadable Markdown file and keep the chat reply short.

## When to Use

- The user shares an article URL, pasted text, or claim in Chrome Gemini AI and asks for a critical thinking breakdown.
- The user wants hidden assumptions, logical fallacies, argument strength, evidence credibility, or a Causal Loop Diagram (CLD) audited.

## Steps

### 1. Ingest and Verify Input

- If given a URL, read the full article first. If blocked by a paywall or login wall, stop and ask the user to paste the text; never guess or fabricate content.
- Always write all outputs in **Chinese**, regardless of the source language.
- Number paragraphs (`P1..Pn`) or cite section headings / short verbatim quotes for every claim, reason, fallacy, and evidence item. Items without a source do not count.

### 2. Run the 4-Quadrant + CLD Analysis (Ch.1-7)

1. **Q2 · Phase 1 论证骨架与推理检查 (Ch.1–3)** — Distinguish explanation from argument. Apply the Q2 rules below.
2. **Q1 · Phase 2 三轨判定 (Ch.4-6)**:
   - **Track 1 Fallacies (Ch.4)**: hasty generalization / survivorship bias, false analogy, false cause, false dichotomy, slippery slope, straw man, appeal to emotion / unverified rumor.
   - **Track 2 Strength (Ch.5)**: classify Deductive vs. Inductive / Analogical; rate **强 / 中 / 中弱 / 弱**.
   - **Track 3 5-Dimension Evidence Audit (Ch.6)**: score **来源、独立性、客观性、一致性、可靠性** and assign `🟢 [高]` (>=4 High, 0 Low), `🟡 [中]` (mixed/caveated), or `🔴 [低]` (>=2 Low or conflict + unverifiable).
   - Apply **AND / OR convergence**: all 3 tracks pass -> supported; any track fails -> downgraded or rejected.
3. **Q4 · Phase 3 审计结论**: issue 3 independent verdicts (`❌ 否决` / `⚠️ 部分成立` / `✅ 成立`) on the top mainstream or author claims (not mere fact restatement).
4. **Q3 · Phase 4 读者反问 (Ch.7)**: craft 4 sharp, falsifiable red-team questions handing judgment back to the reader (boundary conditions, second-order effects, dominant loop, belief calibration).
5. **Right Zone · Systems Synthesis (CLD)**: extract 4 to 7 measurable variables (neutral noun phrases), strict `+`/`-` polarities, optional `//` delays, and 2 to 4 closed directed loops.
   - **Mandatory Edge-by-Edge Parity Audit**: write out every edge sign in the loop in order (e.g., `(+)(+)(+)(-)(+) -> count of '-' = 1 -> B`) and verify the exact count of `"-"` links. Even (0, 2, 4) = Reinforcing (`R`); odd (1, 3, 5) = Balancing (`B`). If the count contradicts the intended loop type, check the evidence for each sign and correct the loop label or any misread sign. Never force a sign to fit a desired label.

### 3. Deliverable 1: Downloadable Full Markdown Report (.md)

Create and provide a downloadable `.md` file named `YYYYMMDD_<short-topic-slug>_Truth_Razor_Brief.md` containing:

- **YAML Frontmatter**: `title`, `source_url` (if applicable), `source_title`, `date`, `framework: "Critical Thinking Truth Razor (4-Quadrant + CLD)"`.
- **Header Meta**: source link, core topic, date.
- **5 Structured Sections with Dedicated Mermaid Sub-Diagrams**:
  - `## 🎯 象限二（Phase 1）：论证骨架、假设与类比 (Ch.1–3)` + Mermaid `flowchart LR` and the Q2 analysis below.
  - `## ⚖️ 象限一（Phase 2）：三轨判定流程 (Ch.4-6)` + `mermaid` `flowchart TD` (`Diamond Gate -> 3 Parallel Tracks -> AND/OR Gate`) + fallacy table + full 5-dimension evidence audit table.
  - `## ✅ 象限四（Phase 3）：审计结论` + `mermaid` `flowchart LR` (`Mainstream Claims --[Audit Basis]--> Verdicts`) + independent verdict reasoning.
  - `## 💡 象限三（Phase 4）：读者反问 (Ch.7 人机互练)` + `mermaid` `mindmap` radiating 4 sharp questions from the Human-AI calibration hub + expanded questions.
  - `## 🔄 右区：系统动力学因果回路 (CLD)` + `mermaid` `flowchart LR` with `(+)`/`(-)` and `//` delay labels + edge-by-edge `R`/`B` parity verification + systemic diagnosis.

#### Q2 · Support and evidence

Use the same IDs in Notes, Mermaid and Excalidraw. Keep the article's scope, modality and source anchors. Mark **原文明说 / 合理重建 / 未定推测** separately, including reconstructed links between explicit claims.

- **骨架** — `节点 ID | 命题与限定 | 原文定位 | 身份`. R1… are explicit reasons. An IC must receive support and feed a later inference towards C. Cite its wording or mark a warranted reconstruction with anchors. Go directly to C when appropriate. For an explanation alone, state that there is no argument. Never invent steps or fill quotas.
- **支持** — `E编号 | 输入 → 输出 | 联结或独立 | 抽掉一项的影响`. Group premises at a ＋ junction if removing one breaks that particular inference. Draw separate arrows for reasons that retain weight independently. Independence does not imply sufficiency. Repeated IDs denote the same claim. Reserve causal polarity for CLD.
- **假设** — `E / A编号 | 依据与身份 | 条件 | 缺失后果 | 优先级与验证`. Check each key inference and joint group, including critical inputs. Test definitions/facts, causality, scope/representativeness and value trade-offs when triggered. Distinguish explicit conditions from missing ones. Note when no extra assumption is needed. Prioritize a consequential uncertain bridge and a concrete check. Keep speculation off the graph. Never claim completeness.
- **类比** — If removal only costs vividness, cite its rhetorical role. For argumentative comparisons use `G编号 / E → 结论 | 原文位置与身份 | 源域 → 目标域 | 相似与关键不同 | 相关性（差异如何削弱映射） | 充分性（最多能推出什么、缺什么证据）`. Qualify ambiguous readings. Write “无论证性类比” when absent. Only pivotal G IDs belong on the graph.

Adapt this synthetic example to the text. A1 checks the roster date, A2 the event, A3 the pass scope. 无论证性类比。

```mermaid
flowchart LR
  R1["R1 全班报名 P1"] --> E1["＋ 联结 E1 · A1"]
  R2["R2 小林在该班 P2"] --> E1
  E1 --> IC1["IC1 小林已报名 P3"]
  IC1 --> E2["＋ 联结 E2 · A2"]
  R3["R3 报名者可入场 P4"] --> E2
  E2 --> C["C 小林可入场 P6"]
  R4["R4 另持有效通行证 P5"] -->|"E3 · A3"| C
```

### 4. Chat Sidebar Output Contract (Concise Executive Brief)

After generating the downloadable `.md` file, **DO NOT dump the full report, wide tables, or Mermaid blocks into the Chrome chat sidebar**. Instead, output a crisp executive brief (under 250 Chinese characters / 8 to 12 lines) in chat:

- **文件已生成**：提示下载完整 `.md` 简报（含 5 张分象限 Mermaid 子图与五维审计表）。
- **核心命题与评级**：1 句话概括核心论点，并标出 `论证强度` 与 `五维证据综合评级`（🟢/🟡/🔴）。
- **三条核心裁决**：3 条极简 bullet（`❌ 否决` / `⚠️ 部分成立` / `✅ 成立` + 10 字以内核心依据）。
- **CLD 一句话诊断**：点出主导回路（`R` vs `B`）及核心张力。
- **最锋利的 1–2 个红队反问**：直接抛给用户思考。

*(Fallback: only if file creation/download is unavailable in the current browser session, output the full `.md` content directly in chat.)*

### 5. Optional Deliverable 2: Excalidraw JSON (On Request Only)

Only when the user explicitly asks for an `.excalidraw` file, generate a downloadable `.excalidraw` v2 JSON following the spacious 2x2 Quadrant Presentation (`920x560` Frames, `90px` gaps, clockwise `Q2 -> Q1 -> Q4 -> Q3`, independent unbound inter-frame arrows) + Right Zone CLD layout, with `points[0] == [0, 0]`, `~18px/CJK char + 24px` box sizing, and no `baseline`/`elbowed`/`index`.

In Q2 use blue R, purple IC, green C, and amber ＋ junctions with E IDs. Direct arrows stay separate. Attach short E/A/G references, match Notes and source locations, and enlarge Q2 if needed. Check arrow direction, legibility and overlap.

## Gotchas

- **Use plain Unicode `→` in Markdown prose**: never write LaTeX `$\rightarrow$` inside regular text or bullet lists, as `\r` can get corrupted in generated files.
- **Count every `"-"` sign explicitly in CLD loops**: never assume a loop is `B` without verifying the exact odd count of `"-"` edges.
- **Sidebar** — Keep tables, quotes and diagrams in the file.
