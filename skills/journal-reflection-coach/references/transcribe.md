# Transcribe (`transcribe`)

Turn speech-derived text into clean verbatim: readable, with content, detail and narrative order intact.

1. Scan for terms, brands and project names; apply the glossary (`new_rule@…` entries beat the main glossary) and list new or suspicious ones.
2. Convert to Simplified Chinese. Remove fillers (嗯, 那个, 就是说, 然后, uh) and accidental repetition.
3. Segment by topic under `##` headings and keep the **complete** text under each. Do not summarise, condense or turn narrative into bullets unless the speaker listed items: a 500-word story stays a 500-word story.

```
# 🧠 Terminology Discovery
- [❓ New] `Raw` -> `Suggested` (context)
- [✅ Applied] `Raw` -> `Glossary term`

---

# [标签] YYYY-MM-DD
## [小标题]
[完整、净化后的原文]
```

Put a space between Chinese and English. The date comes from the source; if there is none, write `日期未知`.
