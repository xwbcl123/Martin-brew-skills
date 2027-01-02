# Motion grammar and starting patterns

Patterns, not layouts. Change them to fit the sentence. A single-card pattern is one picture that changes state per beat; "a new picture per beat" is for multi-beat films.

## Grammar

- **Layers:** background, then the subject artwork (library or generated) with its contact shadow, then particles. Particles are few, seeded, and gone before text is read.
- **Easing:** `cubic-bezier(0.22, 1, 0.36, 1)` for arrivals. Write it as a function of `t`; do not use CSS transitions.
- **Impact:** short run-up, contact on the spoken word, recoil, a mark that stays.
- **Exits:** leave toward where the next thing comes from, or turn into it.

## Patterns

| Need | Pattern |
|---|---|
| Knowledge card (3–6 s, overlay) | card rises on a `pure` or `deepTeal` plate → one headline → the mechanism acts underneath → one key figure lands → hold 0.5 s or more |
| Comparison | two things on one baseline at true proportion; the change happens to them, not to labels |
| Growth or decline | one body that stretches, fills or sinks; one number that belongs to it |
| Flow or pipeline | one object travels and is changed at each station; at most four stations per frame |
| Constraint or risk | the moving thing meets something that does not give way; show what bends |

## Deterministic helpers

```js
const clamp = (v, a = 0, b = 1) => Math.min(b, Math.max(a, v));
const span = (t, start, dur) => clamp((t - start) / dur);          // 0..1 progress
const out = (k) => 1 - Math.pow(1 - k, 4);                          // close to the token bezier
const rand = (n) => { const x = Math.sin(n * 127.1 + 311.7) * 43758.5453; return x - Math.floor(x); };
```
