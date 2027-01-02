#!/usr/bin/env python3
"""Check a generated or library image before it goes into a scene; optionally key out a flat background.

check_asset.py asset.png [more.png ...]
check_asset.py --key FF00FF --out asset.png raw.jpg     # for tools that cannot output alpha

Fails (exit 1) when there is no real transparency: no alpha, opaque corners, a painted checkerboard,
or a subject that is mostly see-through. Needs numpy and Pillow.
"""
import argparse, sys
import numpy as np
from PIL import Image


def key_out(path, colour, out, near=60, far=150):
    """Alpha from colour distance to a flat key colour, with despill on the soft edge."""
    rgb = np.array(Image.open(path).convert("RGB"), dtype=np.float32)
    key = np.array([int(colour[i:i + 2], 16) for i in (0, 2, 4)], dtype=np.float32)
    alpha = np.clip((np.linalg.norm(rgb - key, axis=2) - near) / (far - near), 0, 1)
    a = alpha[..., None]
    soft = (alpha > 0) & (alpha < 1)
    rgb[soft] = np.clip((rgb[soft] - (1 - a[soft]) * key) / np.maximum(a[soft], 1e-3), 0, 255)
    Image.fromarray(np.dstack([rgb, alpha * 255]).round().astype(np.uint8), "RGBA").save(out)


def check(path):
    im = Image.open(path)
    fails = []
    if "A" not in im.mode and "transparency" not in im.info:
        return [f"no alpha channel (mode {im.mode}); a checkerboard or white background is painted in"]
    a = np.array(im.convert("RGBA"))[:, :, 3]
    h, w = a.shape
    corners = [a[:8, :8], a[:8, w - 8:], a[h - 8:, :8], a[h - 8:, w - 8:]]
    if max(float(c.mean()) for c in corners) > 8:
        fails.append("corners are not transparent")
    visible = a[a > 15]
    if visible.size == 0:
        fails.append("empty image")
    elif np.median(visible) < 235:
        fails.append("subject is mostly see-through")
    if max(w, h) < 512:
        fails.append(f"too small: {w}x{h}")
    return fails


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--key", help="flat background colour as RRGGBB"); ap.add_argument("--out")
    a = ap.parse_args()
    files = a.files
    if a.key:
        if len(files) != 1 or not a.out:
            ap.error("--key takes one input and --out")
        key_out(files[0], a.key.lstrip("#"), a.out)
        files = [a.out]
    bad = 0
    for f in files:
        fails = check(f)
        print(f"{f}: {'ok' if not fails else '; '.join(fails)}")
        bad += bool(fails)
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
