# Structure, Navigation & Closing Loop

Applies to every multi-slide deck produced with `martin-pptx-skill` unless the user explicitly asks for a single-page brief or a specific template overrides the coordinates.

## 1. Three-Part Architecture Loop

Every formal or stakeholder deck must establish a clear **"Forecast → Navigate → Close"** loop:

```text
[Cover / Exec Summary] → [TOC / Agenda (≤ 5 modules)] → [Body Slides + Top-Right Breadcrumbs (+ Chapter Dividers if > 20p)] → [Closing: Thank You + 2–3 Takeaways]
```

### 1.1 Table of Contents (TOC / Content / Agenda)

- **Requirement**: Place a dedicated TOC / Content / Agenda slide immediately after the Cover (or after a 1-slide Executive Summary).
- **Module budget**: Target **3–4 modules**; hard cap **≤ 5 modules**.
  - Never put appendices into the main TOC module list; keep appendices as a compact note or separate appendix divider when needed.
  - If a brief lists 6–7+ sections, group them into 3–5 logical chapters before building.
- **Per-module fields**: Module badge (`①..⑤` or circular badge), short module title, scope/sub-topics (2–3 concise items), and slide range (or logical stage).
- **Slide ranges must match the built deck**: each range starts at its chapter divider (when dividers exist), ranges ascend without overlap, and every body slide after the TOC falls inside one range. Re-check after any page is added or removed.

### 1.2 Top-Right Section Breadcrumb (页内角标联动)

- **Requirement**: Every body content slide (excluding Cover, TOC, Chapter Dividers, and Closing) must display a lightweight top-right section indicator synced **1-to-1** with the TOC module titles.
- **Design rules**:
  - Highlight only the active module (brand accent fill + bold white text); keep inactive modules muted (outline pill / light grey).
  - Keep it lightweight and non-intrusive: never push the H1 action title off-axis or overlap footer/logo chrome.
  - **Default 16:9 widescreen coordinates** (`13.333 × 7.50 in` canvas): place breadcrumbs at `y = 0.07 in`, `h = 0.26 in`, right-aligned to `R = 12.60 in`; nudge the H1 title placeholder to `top = 0.40 in`, `height = 0.90 in`, `size = 26 pt` (`1`–`2` lines max).

### 1.3 Dynamic Chapter / Section Divider Threshold (章节页动态触发机制)

Do not guess when to insert chapter divider slides; apply this length-driven rule:

| Total Deck Length | Chapter Divider Rule | Navigation Behavior |
|---|---|---|
| **Short (`≤ 12` slides)** | **Omit** chapter divider pages | Rely on TOC + top-right breadcrumbs to avoid over-designing short decks. |
| **Mid-length (`13–20` slides)** | **Optional** (default: breadcrumbs only) | Add dividers only if the deck crosses sharply distinct audiences/phases or exceeds 4 modules. |
| **Long (`> 20` slides)** | **Mandatory** chapter divider pages | Insert a dedicated divider before each major chapter; top-right breadcrumbs inside each chapter show both **active chapter + sub-segment** (e.g., `② 核心需求 ｜ 2.1 字段`). In template specs, set `"sub_section": "2.1 字段"` on each body slide; the pill stays `≤ 35` characters and `0.26 in` high. |

- **Divider Visual Paradigm (Template Reference)**:
  - Reuse the selected template's section divider layout (e.g., `Section Header` / `节标题`) or the **`Icon + Separation Line + Text`** pattern:
    1. **Icon / Chapter Badge**: Brand-accent circular numeric badge or gradient line icon anchoring the chapter identity.
    2. **Separation Line**: Clean horizontal or vertical brand-accent / slate separation rule visually splitting chapter index from body takeaway.
    3. **Text**: Chapter title (`28–32 pt` Bold), concise 1-line chapter lead/thesis (`16–18 pt`), and optional scope chips (`≤ 35` chars, `height <= 0.38 in`).
  - **Core Claim Expansion Exception**: High-priority selling points, strategic highlights, or model + original-figure insights may expand cleanly as **"1 Overview + N Focused Pages"** (e.g., 1 summary + 4 highlight pages, or `Model Page + Original Figure Page`, or `Official Understanding + Scenario Application`) rather than cramming two claims onto one dense slide.

### 1.4 Closing Page: `Thank You` + `Takeaway / Summary`

- **Hard rule**: Never end a deck with a bare "Thank You / 谢谢" page, and never merge the Closing Thank You onto the final "Next Steps" action slide.
- **Required elements**:
  1. **Thank You / 致谢** mark and closing line.
  2. **2–3 Core Takeaways / Summary statements** synthesizing the central thesis, key blocking premise (if any), and core strategic message.
  3. Optional next-action owner/channel pointer and clean visual accent (kept within safe bottom margin `top + height <= 6.45 in` on 7.50 in high decks).
- **Appendix after closing**: Appendix / Annex / Backup slides may follow the Thank You + Takeaway page. They stay out of the main TOC, carry a heading that starts with `附录` / `Appendix`, and are not counted as the closing page.

### 1.5 Divider labels

- Never print build-process words such as `章节过渡` on a slide. A divider shows only the chapter badge/icon, separation line, chapter title, lead and scope chips; an optional kicker must be audience-facing (e.g. `Chapter 2`). `scan_external_traces.py` and `eval_deck_quality.py` both flag `章节过渡` on slide text and in the PDF text layer. Speaker notes may keep it as a presenter cue (e.g. `章节过渡页：第 1 部分…`), and Outlines / specs may use it as planning vocabulary.

## 2. Anti-Confusion List Numbering

- On slides containing legal articles (`Art. 12(4)`, `第 8(2) 条`), years (`2027-12-11`), counts, or financial metrics, **ban bare Arabic list numerals** (`1 `, `2 `, `3 `, `1. `, `2) `) at the start of list items, steps, or cards.
- **Required replacement**: Use circled numerals (**`① ② ③ ④ ⑤`**) or native circular numeric badges (`badge()`). Keep `1 2 3` strictly for actual quantities, dates, money, and legal citations.
