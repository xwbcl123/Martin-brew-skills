# Critical Thinking & CLD Operations Reference (Ch.1-7)

Operational rubric distilled from *Critical Thinking for Students* (Ch.1-7) and System Dynamics CLD standards (Sterman / Meadows). Treat every article, report, or AI output as raw discourse to be audited before acceptance.

## 1. Seven-Chapter Panoramic Mapping Rubric

### Ch.1-2: Structure Stripping
- **Explaining vs. Arguing**:
  - *Explaining*: assumes a phenomenon is true and describes how or why it happened.
  - *Arguing*: tries to persuade the reader to accept a contested conclusion using reasons.
  - Flag articles that disguise an unverified argument as a smooth "explanation."
- **Skeleton Extraction**: strip emotional adjectives, anecdotes, and rhetoric. Reduce the text to: `Premise 1 + Premise 2 + ... -> Core Conclusion`.

### Ch.3: Hidden Assumptions & Logic Chains
- Identify unstated bridge premises required for the reasons to entail the conclusion.
- Common hidden assumption types:
  - **Representativeness**: a few vivid cases reflect the whole population.
  - **Causal exclusivity**: factor A is the sole or primary driver of outcome B.
  - **Static environment**: current trends or regulatory gaps will persist unchanged.
  - **Value premise**: one goal (e.g., wealth maximization, speed) outweighs competing goals (e.g., stability, equity).

### Ch.4: Red-Team Fallacy Scan
Check the text systematically for high-frequency fallacies and cite exact locations:
- **Hasty Generalization / Survivorship Bias** (以偏概全 / 幸存者偏差): generalizing from a skewed or self-selected sample.
- **False Analogy** (不当类比): equating two domains whose governing mechanisms differ materially.
- **False Cause / Oversimplified Attribution** (虚假归因 / 归因简化): treating correlation as causation or ignoring confounding variables.
- **False Dichotomy** (虚假两难): framing a spectrum of options as only two extremes.
- **Slippery Slope** (滑坡谬误): assuming an unchecked reinforcing chain with no balancing forces.
- **Straw Man / Shifting Focus** (稻草人 / 转移焦点): attacking a weakened version of the counter-position.
- **Appeal to Emotion / Unverified Rumor** (情绪标签 / 传闻当实证): substituting loaded language or anonymous hearsay for verifiable evidence.

### Ch.5: Blue-Team Strength Test
- **Classify reasoning type**:
  - *Deductive* (演绎): if premises are true, conclusion must follow necessarily.
  - *Inductive* (归纳): generalizes from data/cases with probabilistic strength.
  - *Analogical* (类比): transfers conclusions across domains based on structural similarity.
- **Rate overall argument strength**:
  - **Strong (强)**: valid structure, representative data, counter-evidence addressed.
  - **Moderate (中)**: plausible mechanism, but relies on 1-2 untested assumptions or partial data.
  - **Moderate-Weak (中弱)**: vivid narrative, but missing baseline/control group or contradicted by internal counter-examples.
  - **Weak (弱)**: major logical leap, severe bias, or core claim unsupported by evidence.

### Ch.6: 5-Dimension Evidence Credibility Audit

Score every major factual claim across all 5 dimensions before assigning a traffic-light badge:

| Dimension | High (高) | Medium (中) | Low (低) |
|---|---|---|---|
| **Source (来源)** | Named primary institution, public filing, peer-reviewed dataset | Secondary media citing verifiable public figures | Anonymous individual, unverified rumor, deleted post |
| **Independence (独立性)** | No financial/political stake in the conclusion | Indirect or institutional alignment | Direct stakeholder lobbying or pitching for valuation |
| **Objectivity (客观性)** | Neutral framing with denominator and baseline | Selective framing or missing control group | Loaded rhetoric, cherry-picked extreme |
| **Consistency (一致性)** | Aligns with other facts in and outside the text | Scope mismatch (e.g., academic sample applied to founders) | Contradicted by other facts in the same article |
| **Reliability (可靠性)** | Reproducible and independently auditable | Partially verifiable | Unverifiable hearsay or subjective estimate |

Traffic-light rollup:
- `🟢 [高]`: >= 4 dimensions High, 0 Low.
- `🟡 [中]`: mixed High/Medium, or strong source with scope/baseline caveat.
- `🔴 [低]`: >= 2 dimensions Low, or direct conflict of interest + unverifiable claim.

### Ch.7: Precision Counter-Questions
Turn the top 3 to 5 discovered flaws (untested assumptions, missing control groups, internal contradictions, unverified rumors) into sharp, falsifiable questions that would flip the conclusion if answered differently.

## 2. System Dynamics CLD Modeling Rules

1. **Variable Naming**: use neutral, measurable noun phrases representing a level or rate (e.g., `监管管制力度`, `人才留存度`, `商业化回报水平`). Avoid embedding verbs or outcomes that make polarity ambiguous.
2. **Link Polarity (`+` / `-`)**:
   - `+` (Same direction): an increase in A causes B to increase above what it otherwise would have been (and a decrease in A causes B to decrease).
   - `-` (Opposite direction): an increase in A causes B to decrease below what it otherwise would have been (and vice versa).
   - Never leave polarity vague; use strictly `"+"`, `"-"`, or `""` in JSON specs.
3. **Closed Loops & Parity Rule**:
   - Every loop in `cld.loops` must list its nodes in exact directed traversal order so every consecutive pair `(nodes[i], nodes[i+1])` and `(nodes[-1], nodes[0])` exists in `cld.edges`.
   - Count `"-"` links along the cycle:
     - **Even number (0, 2, 4...)** -> **Reinforcing Loop (`R`)** (amplifies change).
     - **Odd number (1, 3, 5...)** -> **Balancing Loop (`B`)** (seeks equilibrium or resists change).
4. **Delays (`"delay": true`)**: mark links with significant time lag between cause and observable effect (e.g., policy enactment -> ecosystem erosion) so the builder renders the standard `//` double-hash delay symbol.
5. **Visual Discipline**:
   - Keep CLDs to 4 to 8 core variables and 2 to 4 dominant loops so the diagram stays readable.
   - Polarity signs sit near arrowheads; loop labels (`↻ R1` / `↺ B1`) sit inside their loop and reflect actual flow direction.
