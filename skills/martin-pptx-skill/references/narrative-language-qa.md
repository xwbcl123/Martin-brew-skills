# Audience-First Narrative, Data Authority & Language QA

Decks fail most often not from missing boxes, but from broken logic, blurred stakeholder authority, unverified numbers, and unnatural language. Apply these four gates at **Outline**, **Draft**, and **Final Render** stages.

## 1. Four-Dimension Audience QA Gate

### Dimension 1 — Cross-Slide Logical Consistency (逻辑自洽)
- **Count & dimension parity**: Every count, tier, total, or step list introduced on an earlier slide must reconcile with later slides.
- **Explicit dimension bridges**: When shifting dimensions (e.g., 6 legal obligation categories → 7 statutory data fields; 5 lifecycle checkpoints → 3 execution phases), add an explicit bridging subtitle or lead-in explaining the mapping so readers never feel an arbitrary number jump.
- **Single authoritative fact table**: Before drafting slides, build a **Fact & Boundary Table** in the Outline: `metric / claim | locked wording | authoritative source | conflict resolution`. When dictated/oral input (ASR) conflicts with an authoritative document/minutes, **never silently pick one**—flag the conflict to the owner and lock the chosen wording.

### Dimension 2 — Structural Clarity & Occam's Razor (结构清晰)
- **Layout matches logic**: Choose one pattern per slide that mirrors the underlying reasoning. Never stack mismatched grids (e.g., 5 top steps over 3 unrelated bottom cards).
- **What vs. How boundary**: In requirements, alignment, or executive decks, focus body slides on **What** and **Why**; defer premature IT implementation details (table schemas, internal field-owner guesses) and unresolved internal TBCs to `sources-tbc.md` or an Appendix.
- **Core-point separation**: Give each major highlight, decision block, or `Model + Original Evidence` pair sufficient space rather than forcing two unrelated points into one cramped slide.

### Dimension 3 — Causal Rigor, Role Boundaries & Genre Skeletons (因果推导与角色边界)
- **Actor + Action + Basis triad**: Every process step, workflow stage, or compliance duty must explicitly name:
  1. **执行主体 (Actor)** — who actually performs or enforces it;
  2. **核心动作 (Action)** — concrete action or preventive check;
  3. **依据 (Basis)** — statutory article, audit finding, or empirical precedent.
- **Stakeholder Authority Boundary (`Advise vs. Decide`)**:
  - Match phrasing strictly to the audience's authority:
    - **Technical / Domain Expert (顾问/专家)**: Use **"请您审视 / 请从专家视角提供建议 / 待确认依赖"** (*advise*). **Ban** `"请某某拍板 / 决定是否承载 / 定夺 / 把关 / 请示"`.
    - **Decision Owner / Executive (决策主管)**: State the explicit recommendation, options, tradeoffs, and pending owner (`decide`).
  - **Next-Steps Ownership Boundary**: A "Next Steps" slide lists **only the presenting group's own actions**; do not claim other teams' internal milestones (e.g., PMO appointments) as your action items.
- **Genre-Specific Narrative Skeletons**:
  - **Regulatory / Compliance Explainer**: Always state **① The organization's reading anchored to official sources** (Regulation text, official guidance, or national authority guidance) **→ ② Scenario / Product Application** (tagged `Knowledge` vs `Application`).
  - **Analogy / Mechanism Explainer**: **Real Fact / Problem → Analogy / Visual Metaphor → Explicit 1-to-1 Mapping Back to Real System & Fix**.
  - **Tone Calibration by Genre**:
    - *Milestone / Good-News Report (喜报)*: Objective, grounded, restrained energy—never cold, never hype.
    - *Strategy / Executive Decision*: Calm, crisp, plainspoken—zero inflated adjectives or alarmist buzzwords.
    - *Self-Assessment / Progress*: Proportionate, phase-accurate, evidence-cited—zero exaggeration.
- **Zero Process Leakage (过程痕迹零外泄)**:
  - Never leak internal scaffolding into slide text or speaker notes: e.g., `"仅供输入 / 不纳入本报告 / 口误已校准 / 已删除 / 按你要求 / 关键(无义标签) / 故事线"`.

### Dimension 4 — Language Fluency & CJK Typography Hygiene (语言流畅与中文排版)
- **Subject & verb completeness**: Inspect every bullet and title for missing subjects ("谁在做?"), missing verbs, broken coordination, or colloquial fragments ("基本全部", "车轱辘话").
- **Concrete attribution**: Replace vague attribution (`"项目分析认为…"` / `"内部评估觉得…"`) with concrete authority (`"据《通用合规指引 2025》Sec. 4.2…"` / `"《示例法规 A》Art. 19(4) 规定…"`).
- **Name, Title & Lexicon Verification**: Before writing any organization name, executive title, or system acronym, verify exact spelling and hierarchy against the project's authoritative source / lexicon (never rely on phonetic ASR guesses or unverified abbreviations).
- **CJK Line-Break Hygiene (`python-pptx`)**: Chinese slides must set `eaLnBrk="1" hangingPunct="1"` on `a:pPr` and `lang="zh-CN" altLang="en-US"` on `a:rPr` on every text paragraph/run so PowerPoint does not strand `，` at line start or `（` at line end.

## 2. Canonical Anti-Pattern Reference (Before → After Remediation)

| Defect Pattern | Before (Causes Rework) | After (Target Standard) |
|---|---|---|
| **Advise vs. Decide Overreach** | `"请外部专家判断 7 个问题，决定核心需求是否承载"` | `"请合规专家从专业视角审视 3 个核心议题，为承载与推进提供建议"` |
| **Vague Attribution** | `"项目分析认为电子方式不能替代邮政地址"` | `"合规风险（据官方适用指南）：网址只能作为补充，不能替代物理邮政地址 → 需法务书面定论（一号前提，高亮）"` |
| **Missing Subject & Misaligned Layout** | 上 5 步（缺主语）+ 下 3 卡（对不齐） | 重构为 3 阶段生命周期，每阶段统一列出 `① 执行主体 ② 核心动作 ③ 法规依据` |
| **Count Jump Without Bridge** | 前页 `"6 类法律义务"` → 后页突然 `"7 项字段"` | 标题显性衔接：`"从三类角色法律义务落地：法规明确要求的标识字段与留档清单"` |
| **Premature How-To & TBC Clutter** | 正页右侧整栏 `"待确认主数据 Owner/IT 字段映射"` | 移出正页至 `sources-tbc.md`，正页聚焦法规 What 与关键合规边界 |
| **Bare Numerals Near Citations** | `"1. ... 2. ... 3. ..."` 与 `Art. 12(4)`、`10 年` 混排 | 改用 `① ② ③` 或原生圆形数字徽章 |
| **Oral / ASR & Next-Step Drift** | `"基本全部"`、`"60→600"`、把 PMO 任命写入本组下一步 | 书面严谨化、回查权威源 `≈70→≈350`、下一步只列本组可落地动作 |
