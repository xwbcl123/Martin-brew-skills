# Critical Thinking & CLD Operations Reference (v4.2 · Ch.1-7)

Operational rubric distilled from *Critical Thinking for Students* (Ch.1-7), 4-Quadrant Presentation Architecture, and System Dynamics CLD standards (Sterman / Meadows). Treat every article, report, or AI output as raw discourse to be audited before acceptance.

## 1. Panoramic vs. Detail Division of Labor

- **Excalidraw Canvas (Panoramic Structure)**: spacious 2x2 Four-Quadrant Presentation on the left (920x560px minimum per Frame, clockwise `Q2 -> Q1 -> Q4 -> Q3`) + System Dynamics CLD on the right. Every quadrant uses a structural diagram grammar rather than isolated bullet lists.
- **Paired Markdown Notes (Full Analytical Depth)**: expands **each of the 4 quadrants + the CLD** with a dedicated Mermaid sub-diagram, verbatim/paragraph citations (`P1..Pn`), fallacy tables, and the full 5-dimension evidence audit table.

## 2. Four-Quadrant Diagram Grammar & Ch.1-7 Rubric

### Q2 · Phase 1 · 论证骨架、假设与类比 (Ch.1–3)

Use the same IDs in Notes, Mermaid and Excalidraw. Keep the article's scope, modality and source anchors. Mark **原文明说 / 合理重建 / 未定推测** separately, including reconstructed links between explicit claims.

- **骨架** — `节点 ID | 命题与限定 | 原文定位 | 身份`. R1… are explicit reasons. An IC must receive support and feed a later inference towards C. Cite its wording or mark a warranted reconstruction with anchors. Go directly to C when appropriate. For an explanation alone, state that there is no argument. Never invent steps or fill quotas.
- **支持** — `E编号 | 输入 → 输出 | 联结或独立 | 抽掉一项的影响`. Group premises at a ＋ junction if removing one breaks that particular inference. Draw separate arrows for reasons that retain weight independently. Independence does not imply sufficiency. Repeated IDs denote the same claim. Reserve causal polarity for CLD.
- **假设** — `E / A编号 | 依据与身份 | 条件 | 缺失后果 | 优先级与验证`. Check each key inference and joint group, including critical inputs. Test definitions/facts, causality, scope/representativeness and value trade-offs when triggered. Distinguish explicit conditions from missing ones. Note when no extra assumption is needed. Prioritize a consequential uncertain bridge and a concrete check. Keep speculation off the graph. Never claim completeness.
- **类比** — If removal only costs vividness, cite its rhetorical role. For argumentative comparisons use `G编号 / E → 结论 | 原文位置与身份 | 源域 → 目标域 | 相似与关键不同 | 相关性（差异如何削弱映射） | 充分性（最多能推出什么、缺什么证据）`. Qualify ambiguous readings. Write “无论证性类比” when absent. Only pivotal G IDs belong on the graph.

Illustrative support paths only. Replace the example with sourced material.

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

E1 needs a matching class roster (A1), E2 a matching event (A2), E3 a pass valid for this event (A3). Check the pass separately. Losing that route leaves E2 intact. 无论证性类比。

### Q1 · Phase 2: `2 · 三轨判定 (Ch.4-6)` (Diamond Gate + 3 Parallel Tracks + AND/OR Gate)
- **Visual Grammar**: top Diamond Decision Gate -> 3 spacious parallel track columns (Ch.4 Red, Ch.5 Amber, Ch.6 Green) -> bottom `AND / OR` Convergence Gate (all 3 pass = supported; any track fails = downgraded or rejected).
- **Track 1 Fallacies (Ch.4)**: hasty generalization / survivorship bias, false analogy, false cause / omitted variables, false dichotomy, slippery slope, straw man, appeal to emotion / unverified rumor.
- **Track 2 Strength (Ch.5)**: classify Deductive vs. Inductive / Analogical; rate **强 / 中 / 中弱 / 弱**.
- **Track 3 5-Dimension Evidence Audit (Ch.6)**:

| Dimension | High (高) | Medium (中) | Low (低) |
|---|---|---|---|
| **Source (来源)** | Named primary institution, public filing, peer-reviewed data | Secondary media citing verifiable public figures | Anonymous source, unverified rumor, deleted post |
| **Independence (独立性)** | No financial/political stake in conclusion | Indirect alignment | Direct stakeholder lobbying or pitching |
| **Objectivity (客观性)** | Neutral framing with denominator and baseline | Selective framing or missing control group | Loaded rhetoric, cherry-picked extreme |
| **Consistency (一致性)** | Aligns with facts inside and outside the text | Scope mismatch (e.g., narrow benchmark generalized) | Contradicted by facts in the same text |
| **Reliability (可靠性)** | Reproducible and independently auditable | Partially verifiable | Unverifiable hearsay or subjective guess |

Traffic-light rollup: `🟢 [高]` (>=4 High, 0 Low); `🟡 [中]` (mixed or scope caveat); `🔴 [低]` (>=2 Low or conflict of interest + unverifiable).

### Q4 · Phase 3: `3 · 审计结论` (Claim-to-Verdict Routing Lanes)
- **Visual Grammar**: 3 horizontal lanes: Left gray box (mainstream or author claim) --labeled arrow (key audit basis)--> Right color-coded Verdict box (`❌ 否决` / `⚠️ 部分成立` / `✅ 成立`).
- Must express independent analytical verdicts, never mere fact restatement.

### Q3 · Phase 4: `4 · 读者反问` (Radial Mindmap · Ch.7 Human-AI Calibration)
- **Visual Grammar**: central purple ellipse hub (`AI 审视 ↔ 人做判断`) radiating out to 4 corner falsifiable question boxes (boundary conditions, second-order effects, dominant loop, personal belief calibration).

## 3. System Dynamics CLD Modeling Rules (Right Zone)

1. **Variable Naming**: neutral, measurable noun phrases (4 to 8 nodes, 2 to 4 loops).
2. **Strict Polarity**: `"+"` (same direction), `"-"` (opposite direction), or `""`.
3. **Closed Loops & Parity Rule**: every `loop.nodes` list must form a closed directed cycle in `cld.edges`. Count `"-"` links: even (0, 2, 4) = **Reinforcing (`R`)**; odd (1, 3, 5) = **Balancing (`B`)**.
4. **Delays (`"delay": true`)**: renders standard double-hash `//` delay marks on lagged causal links.
5. **Visual Conventions**: polarity signs near arrowheads (78% along curve); auto `↻`/`↺` loop direction badges placed inside each loop; native `points[0] == [0, 0]`.
