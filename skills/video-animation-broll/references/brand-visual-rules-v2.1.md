# Cyber-Tintin visual rules (summary of guide v1.1 + tokens v2.1)

Source of truth: the channel's brand guide (Cyber-Tintin v1.1) and `../tokens/`. This page is a working summary; when they differ, they win.

- **Mood:** bright sunny dopamine, clean storybook vector, small luminous cyber accents. Warm, curious, concrete.
- **Channel:** 赛博丁丁的漫游指南 · @Martin-Lanse · "Don't Panic. Stay Curious!"
- **Surfaces:** `sunlit` open and warm; `deepTeal` pressure, risk or the inside of a mechanism. Keep the surface while the mood stays.
- **Bright shapes** that carry information on a light surface need an ink outline or a label.
- **Motifs:** open book, compass, sun, layered hills, circuit lines, preferably from the icon library.
- **Character:** the cyan cube, see `SKILL.md` section 3.

## Corrections against Brief v2.1

| Brief v2.1 | Use instead | Why |
|---|---|---|
| B-half area y 220–890 | **y 260–890** | guide v1.1 and current tokens reserve the channel name on the backdrop |
| "reuse the 44 icons first" | library first, then generated HD assets, then code shapes ([asset pipeline](asset-pipeline.md)) | flat code-drawn shapes alone look like paper cut-outs |
| spring as a motion primitive | icons and stickers only; cards, text, camera use the bezier | guide v1.1; the token spring overshoots slightly |

## Icons

`assets/icons-44/` holds 44 transparent PNGs at 512 px with `manifest.json` (index, category, Chinese and English label). Originals at 1024 px are in the channel's brand kit; use them if an icon must be drawn larger than about 512 px.
