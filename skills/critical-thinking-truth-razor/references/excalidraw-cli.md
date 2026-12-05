# Obsidian Excalidraw CLI (Optional Local Render Verification)

Use this path only on a local machine running Obsidian with the Excalidraw plugin and its native CLI enabled. In a hosted chat (such as Gemini Web), skip this file entirely and deliver the `.excalidraw` file built by `scripts/excalidraw_builder.py`.

## Readiness Check

```sh
command -v obsidian
obsidian vault="<VaultName>" obsidian-excalidraw-plugin:status
```

Both `nativeCLI: true` and `ready: true` are required before running plugin commands.

## Core Rules

- Always place `vault="<VaultName>"` before the command.
- Inspect `:help` and `:schema action=<command>` if command options differ by plugin version. Check `ok`, `mutation`, and `persistence` in the JSON output rather than relying on exit code 0 alone.
- Every write requires a unique `requestId`. Reusing the same `requestId` with different content fails; repeating the identical request returns its receipt.
- Do not hand-edit `compressed-json` blocks in `.excalidraw.md` files, and never create public `excalidraw.com` share links.

## Local Verification Workflow

1. Import the generated `.excalidraw` file into Obsidian (or create a temporary drawing from skeletons via `input=<request.json>`).
2. Read back the drawing (`:read path=<drawing> source=disk detail=summary`) and confirm element counts match.
3. Export a PNG (`:export` with `out=<temp-dir>/preview.png` and `overwrite=true`) and visually inspect for clipping, crossings, or label collisions.
4. Delete the temporary drawing after verification. If disk export fails while syncing, open the drawing (`:open`) and export with `source=live` using the returned `view` ID.
