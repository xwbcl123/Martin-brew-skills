# Generative Video & BGM Routing (`gflow` CLI + `ego-browser` HITL)

See the host `tool-gflow-cli.md` guide for commands, limits, and the full capability table. `gflow` and `gflow-cli` are the same program.

1. **Flow image/video: default `gflow` CLI (`0.126.0+`), fallback `ego-browser`**:
   - `gflow-plan` runs the installed `gflow video t2v`. Releases before `0.123.0` leak session secrets into logs, and `0.108.0` cannot generate; do not downgrade.
   - Always write a request plan first (`gflow-plan` without `--execute`).
   - Every execution MUST pass `--max-credits N` and a matching `--approve-credit-cap N` (`exit 4` otherwise).
   - Model defaults to `veo-lite` (8s, 10 credits, 720p; `--duration` is refused on accounts without duration support). Aspect `16:9` verified; `9:16` untested.
   - Record `gflow credits user` before and after in task receipts.
   - Still images (0 credits when measured): `gflow image t2i` / `i2i --ref`, see the host tool guide.
   - **Fallback**: on exit 31 (`Confirm it's you`), exit 23 (selector drift), or unverified CLI capabilities (`video i2v`, `r2v`, `extend`), stop CLI retries and switch to `ego-browser`.
2. **Flow Music BGM: default `ego-browser`, fallback `gflow audio generate`** (`gflow-plan --kind music` exits 4 by design):
   - Default: `flowmusic.app` Producer chat in `ego-browser`, then library row → Download → WAV (48 kHz). Use a unique TaskSpace.
   - **Fallback**: if `ego-browser` fails, `gflow audio generate` with `source = "flow-music"` is available (unstable: failed 2 of 3 runs on 2027-01-02; requires explicit operator credit approval and `--allow-public-clips`, which makes the clip publicly reachable).
3. **`ego-browser` HITL guardrail**:
   - Tier-3 actions (login, persistent project creation, final Generate spending credits) MUST pause via `await task.handOff()` for operator confirmation.
