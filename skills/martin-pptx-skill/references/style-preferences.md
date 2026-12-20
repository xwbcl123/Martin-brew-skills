# Owner style preferences for native decks

These are the owner's review preferences, learned across multi-round deck reviews. **They apply to every native-route deck (planning, insight, requirements, regulatory, progress, and summary)** unless the current request or the selected brand template explicitly overrides them. The selected template still governs font family, base sizes, logo, and slide master geometry.

For structural navigation (TOC `≤ 5`, top-right breadcrumbs, `≤ 12` vs `> 20` chapter dividers, `Thank You + Takeaway`, `①②③` numbering) and 4-dimension narrative QA, also follow [Structure & Navigation](structure-navigation.md) and [Narrative & Language QA](narrative-language-qa.md).

## Colour and surfaces

- Do not use near-black flat fills for cards, bars, nodes or bands (exclude purposeful photo overlays/masks). Use the reference "insight" look instead:
  - Header bars: slate gradient (`343B45 → 606A77`) or brand-red gradient (`9F0C16 → CC3B43`).
  - Content areas: light vertical gradients (grey `F0F2F5 → FFFFFF`, red tint `FBEDEF → FFFFFF`).
- If diagram nodes still read as black, switch them to silver (`606A77 → 8C96A3`, or light silver with dark text).
- When a page shows owners or roles, colour-code the annotations by business module. Give each module one distinct fill, and use the same colour for that module's icons and lead-ins elsewhere on the page.

## Icons, visuals and text

- **Visual-First baseline**: Every body slide carries purposeful visual support (generated illustration/infographic/diagram/architecture visual, evidence photo/figure, native chart, or structured icon-anchored diagram/table)—never a dry wall of plain bullets or a "website-style" text card grid.
- Every header bar carries a small line icon, and so does every bullet.
- Write bullets as a red bold lead-in followed by a full sentence, with an owner and timing where relevant (`① Lead: sentence · owner · Q2`). Telegraph style is rejected.
- On slides with legal citations, years, or numeric KPIs, number lists/steps/topics with `① ② ③ ④ ⑤` or native circular numeric badges rather than bare `1 2 3`.
- Aim for high density with a clear hierarchy (sub-headings in each column). The template's body floor (e.g. 14 pt) limits density, so add a build-time guard that estimates line counts per box and fails on overflow or label collisions.
- **Chinese typesetting**: Set `eaLnBrk="1" hangingPunct="1"` on every paragraph and `lang="zh-CN" altLang="en-US"` on every run.

## Bottom key-message band

- Use a light red-tint gradient band with a brand-red pill (icon plus label), dark text, and the key words in red bold.
- Use two distinct labels with two different icons—never one generic meaningless label everywhere (e.g., `"关键"`):
  - Insight / analysis pages: **启示** (insight), with a `bulb` icon.
  - Business design, key initiative, summary, and closing pages: **总结** (summary), with a `check` icon.

## Genre patterns (Insight, Regulatory, Planning)

- **Insight pages**: Cite the source event/brief and page on every insight page. When one page cannot carry both, split into two pages: (1) abstracted model drawn natively with reading for us, (2) original figures (full source pages with classification marks intact) with a short reading. Use source numbers verbatim; tag talk-only figures as `"现场讲述"`.
- **Regulatory / compliance explainers**: Present the organization's understanding anchored to official sources (Regulation text, official guidance, national authority guidance) **first** (`Knowledge`), then apply it to the concrete scenario (`Application`).
- **Planning pages**: Top strip with `problem / goal / measure` + smaller textless visual with anchored native labels; right column for key initiatives (sub-heading + full sentences); lower left for core deliverables and dependencies. Do not list field units or core countries when a schematic suffices.
- **Next steps**: List only the presenting group's own actionable commitments; never format next steps as an `"N questions / N asks"` page.

## Deck frame (Cover, TOC, Breadcrumbs, Chapter Dividers, Closing)

- **Cover**: Receives a textless generated visual, transparent cutout (white background removed) so it sits cleanly on the template cover art.
- **TOC**: `3–4` modules (max `5`) right after cover/executive summary; appendices stay out of the main TOC.
- **Breadcrumbs**: Every body slide carries a lightweight top-right section indicator synced to the TOC.
- **Chapter Dividers**: Omit when total slides `≤ 12`; mandatory when `> 20` using `Icon + Separation Line + Text`.
- **Closing**: Every deck ends with a dedicated `Thank You` page carrying **2–3 core Takeaways / Summary statements** (and next-step pointers when relevant), separate from the Next Steps slide.
- **Role vocabulary check**: Verify all names, titles, acronyms and listing order (e.g. supervisor before staff) against the owner's lexicon before finalizing. Lexicon resolution: project private lexicon → host memory org/terminology lexicon → ask the owner.
