# Assets: brand library first, then generated art

Objects a viewer looks at (characters, tools, things, scenery) come from real artwork. Code draws what is information: text, cards, data, lines, trails, shadows and glows.

## Order

1. **Brand library.** `assets/icons-44/` (`manifest.json` has Chinese and English labels), then other assets of the brand guide.
2. **Generate** what the library does not have. Pass one or two library icons as the style reference.
3. **Code-drawn shapes** only for information and simple supports (a plinth, a ground line), or when generation is unavailable; say so in the hand-over.

Generate before animating: the Hero Still uses the real assets. One object per image, no ground, no text, 1024 px or larger. States that must match (wilted and in bloom, closed and open) are asked for in one request, same size and position.

## Where to generate

Work in a `gen/` folder **beside** `scene/`: `ref.png` (a copy of a library icon), raw output and rejects stay there. Copy only finished assets into `scene/assets/`; everything under `scene/` is hashed into the recipe, and lint rejects `ref*` and `raw*` images there.

## Codex (default: real alpha)

Run in `gen/`.

```bash
codex exec -m gpt-6-luna -s workspace-write --skip-git-repo-check -i ref.png -- \
  "Use your image generation tool (do not draw with code). Create ONE asset: <object>, in exactly the illustration style of ref.png. Single object, centred, no ground, no text, TRANSPARENT background with a real alpha channel, 1024x1024 PNG. Save as ./<name>.png." </dev/null
```

Verified 2027-01-02 (codex-cli 0.180.0): the PNG had real alpha and matched the icon style.

## agy (Nano Banana: no alpha, key it)

Its image tool returned a JPG with no transparency. Ask for a flat key colour that the object does not contain, then remove it:

```bash
# <abs> is the absolute path of gen/
agy -p "Use your image generation tool to create <object> in the style of <abs>/ref.png, on a completely flat solid pure magenta #FF00FF background, no shadow, no glow. Copy the generated image unchanged to <abs>/raw.jpg." --model gemini-4-neon-medium --add-dir <abs> --mode accept-edits </dev/null
python3 scripts/check_asset.py --key FF00FF --out <name>.png raw.jpg
```

Verified 2027-01-02. Semi-transparent glows do not survive keying; use Codex for those.

Both tools run on the user's own subscriptions. Do not call a paid image API for this.

## Check every asset

`python3 scripts/check_asset.py scene/assets/*.png`, then open them together on a coloured surface and look: same treatment, no painted checkerboard, no colour fringe.

## In the scene

- Keep them in `scene/assets/` with `assets.json`: file, source (library or generated), tool and model, reference, prompt. The export recipe hashes the whole folder.
- Decode before the first frame:

```js
const IMG = {};
window.ready = Promise.all(Object.entries(FILES).map(async ([k, f]) => { IMG[k] = new Image(); IMG[k].src = `assets/${f}.png`; await IMG[k].decode(); }));
```

- Library icons at 128 px or more (SKILL.md §3).
- Move, scale, rotate, squash and cross-fade them with `seek(t)`. Add contact shadows and a light glow in code so they sit on the card instead of floating.
- Glows and soft shadows count as pixels in the safe-zone check.
