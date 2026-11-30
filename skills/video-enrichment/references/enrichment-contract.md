# Enrichment & Release-Contract Handshake Rules

1. **Required G11 Markdown Sections**: `enrichment_pack.md` always emits exact `##` headings: `## 标题候选` (`>= 2` bullets), `## Chapters`, `## Show Notes`, and `## 推广文案`.
2. **Timestamp Hygiene (`STAMP` Drift Trap)**: `video-release-contract` parses every line in `snippet.description` and `## Chapters` matching `^\d{1,4}:\d\d(?::\d\d)?\s+.+$`. Never include schedule times like `12:30 Live` or stray timestamps in Show Notes/footer.
3. **Sorted Tags & Baseline Preservation (`videos update`)**: YouTube Data API returns `snippet.tags` sorted lexicographically and requires `update` requests to supply all writable fields present in the target parts. `update-payload` merges baseline writable fields and sorts `tags` before diffing.
4. **Package Boundary**: `--package-dir` holds strictly the 6 asset files copied via `copy_exact` (`nlink==1`); `assemble_input.json` and `enrichment_report.json` live outside `--package-dir`.
