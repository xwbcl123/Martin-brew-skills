---
name: video-enrichment
description: Build SEO/AEO video enrichment packs, pre-sorted YouTube metadata payloads, 1280x720 RGB thumbnails checks, and exact assemble_input.json bundles feeding video-release-contract without relaxing Referee gates.
---

# Video Enrichment

Standalone portable Skill for Stage `08` (`enrichment` — Player layer). Uses Python stdlib only (no Pillow/jsonschema dependencies) and hands off cleanly to `video-release-contract`.

## CLI

```bash
python3 scripts/enrich.py chapters --input enrichment_input.json --duration-s 150.0 [--from-srt subtitles_clean.srt]
python3 scripts/enrich.py thumbnail-check --file thumbnail.png [--strict]
python3 scripts/enrich.py build --input enrichment_input.json --video delivery.mp4 --srt subtitles_clean.srt \
  --reading reading_transcript.md --credits credits.txt --thumbnail thumbnail.png --profile smoke-test \
  [--config C] --package-dir package/ --assemble-input-out assemble_input.json
python3 scripts/enrich.py update-payload --baseline youtube-readback.json --new youtube_payload.json --out update_payload.json
```

## Core Invariants

1. **Contract-Aligned Description & Chapters (G05/G06/G11)**: Read [references/enrichment-contract.md](references/enrichment-contract.md). `description` must fit `<= 5000` UTF-8 bytes, contain no `<>\0`, and `parse_chapters(description)` must equal `chapters` exactly (zero accidental `HH:MM` / `M:SS` timestamps in Show Notes or prose). Chapters require `>= 3` entries starting at `0:00` with every span `>= 10s`.
2. **RGB Non-Animated Thumbnail (G09)**: Validates PNG (`IHDR` 8-bit RGB, rejects RGBA color type 6 and APNG `acTL`, checks `IEND` completeness) or JPEG (`SOF0/1/2` 3 components, checks `EOI` marker `FFD9`). Strict mode requires `1280x720` and `<= 2 MiB`.
3. **Clean Package Staging (G01/G02)**: Copies only the 6 ASCII-named assets into a fresh `0o700` `--package-dir` as `0o600` regular files (`st_nlink == 1`), and writes `assemble_input.json` **outside** `--package-dir`. Never pre-writes `youtube_payload.json` inside `package/` (reserved for `video-release-contract` exclusive creation).
4. **YouTube Tag Sorting & Privacy Defaults**: Pre-sorts unique `snippet.tags` to prevent YouTube Data API v3 alphabetical tag-reordering readback mismatches; defaults `privacyStatus: "private"` and `notifySubscribers: false`; ignores any escalation inside config (`config_cannot_escalate` warning).
