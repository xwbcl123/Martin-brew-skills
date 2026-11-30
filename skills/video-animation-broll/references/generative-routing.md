# Generative Video & BGM Routing (`gflow` CLI + `ego-browser` HITL)

1. **`gflow` CLI Guarded Route** (Videos/Images via Google Flow):
   - Always generate a JSON request plan first (`gflow-plan` without `--execute`).
   - Every generative execution MUST pass `--max-credits N` explicitly AND require explicit matching `--approve-credit-cap N` (`exit 4` otherwise).
   - Valid `gflow video t2v` flags include `--aspect 16:9|9:16`, `--model omni-1.2-flash|veo-lite|...`, `--duration`, `--max-credits N`, `--out-dir DIR`.
   - Record before/after `gflow credits user` values in task receipts.
2. **`ego-browser` HITL Fallback**:
   - If `gflow` hits exit 31 / `"Confirm it's you"` verification or if generating standalone BGM on `flowmusic.app`, stop CLI retries (`exit 4`, `0 credits spent`) and switch to `ego-browser` in a unique TaskSpace.
   - Tier-3 actions (login, project creation if persistent, final Generate/Submit spending credits) MUST pause via `await task.handOff()` for Martin's confirmation.
