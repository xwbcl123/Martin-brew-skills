# Gemini notes

Checked 2026-12-31 against Google's pages; re-check when models change.

| Practice used here | Source |
| --- | --- |
| Role, persona and critical constraints first; all material next; the specific task **last**, after a bridge such as "Based on the journals above" | ai.google.dev/gemini-api/docs/prompting-strategies (Gemini 3 section); /docs/long-context |
| One delimiter style (XML tags) | prompting-strategies |
| Direct, precise instructions; ask explicitly for long or detailed output, the default is terse | prompting-strategies |
| Include a short positive example of the wanted shape | prompting-strategies, few-shot section |
| No `temperature` / `top_p` / `top_k`; do not ask for the reasoning to be written out; "think very hard" is enough | whats-new-gemini-4-carbon, -neon; prompting-strategies |
| Gemini 4 shares one 1,048,576-token window between input, thinking and output, so keep headroom | /docs/long-context |
| Recall drops when many facts must be found at once: sweep a long period month by month internally before synthesising | /docs/long-context (limitations), inference |

Model: **Gemini Neon** (`gemini-4-neon-high` in `agy models`; the API also has `xhigh`). It is the default because Carbon, the stronger reasoner, is too slow for routine reflection. Pass `--model gemini-4-carbon-high` only when the user asks for it. Google's strict grounding clause is deliberately not used: it forbids inference, and reflection needs labelled inference.

## agy facts measured here (2026-12-31, not from documentation)
- One message is cut at about 190 KB, silently for the user; the model may then go looking for the rest with tools. Several turns in one conversation are kept in full. `scripts/run_gemini.py` therefore splits the pack and verifies a code per part.
- `toolPermission: request-review` still let a read-only `ls` run in print mode. The runner adds `--sandbox`, runs from an empty directory and fails on any tool step; treat this as detection, not as a guarantee that no tool can run.

The runner uses `agy` with its own sign-in, never an API key.
