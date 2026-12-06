# Critical Thinking & CLD Operations Reference (v4 · Ch.1-7)

Operational rubric distilled from *Critical Thinking for Students* (Ch.1-7), 4-Quadrant Presentation Architecture, and System Dynamics CLD standards (Sterman / Meadows). Treat every article, report, or AI output as raw discourse to be audited before acceptance.

## 1. Panoramic vs. Detail Division of Labor

- **Excalidraw Canvas (Panoramic Structure)**: spacious 2x2 Four-Quadrant Presentation on the left (920x560px per Frame, clockwise `Q2 -> Q1 -> Q4 -> Q3`) + System Dynamics CLD on the right. Every quadrant uses a structural diagram grammar rather than isolated bullet lists.
- **Paired Markdown Notes (Full Analytical Depth)**: expands **each of the 4 quadrants + the CLD** with a dedicated Mermaid sub-diagram, verbatim/paragraph citations (`P1..Pn`), fallacy tables, and the full 5-dimension evidence audit table.

## 2. Four-Quadrant Diagram Grammar & Ch.1-7 Rubric

### Q2 · Phase 1: `1 · 论证骨架 (Ch.1-3)` (Argument + Dashed Hidden-CoT Graph)
- **Explaining vs. Arguing**: flag articles disguising a contested argument as a smooth explanation.
- **Visual Grammar**: 3 solid explicit Reason boxes (left) --dashed CoT arrows--> 3 dashed Hidden Assumption boxes (middle) --dashed arrows--> 1 strong Core Conclusion box (right).
- **Hidden Assumption Types**: representativeness, causal exclusivity, static environment, unstated value priority.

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
