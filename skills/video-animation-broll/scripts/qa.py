#!/usr/bin/env python3
"""Pixel QA on a rendered clip: safe zone on every frame (alpha), 5 keyframes, broll.py validate + safezone.

qa.py --clip clip.webm --scene B-half --report render.json --dir qa/
"""
import argparse, json, subprocess, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

SKILL = Path(__file__).resolve().parent.parent
TOKENS = json.loads((SKILL / "tokens/cyber-tintin-brand-tokens-v2.1.json").read_text(encoding="utf-8"))
MIN_FONT = 32
ALPHA_VISIBLE = 8  # same threshold as broll.py safezone, so faint shadows count too
A_FULL_RIGHT = 474  # guide v1.1: stay left of the host until a real recording confirms the tokens box


def rect(r):
    return [r["x"], r["y"], r["width"], r["height"]]


def area(scene):
    z = TOKENS["safeZones"][scene]
    if scene != "A-full":
        return rect(z["brollSafeArea"])
    x, y, w, h = rect(z["allowedLowerThird"])
    return [x, y, min(w, A_FULL_RIGHT - x), h]


def allowed_mask(scene):
    m = np.zeros((1080, 1920), bool)
    z = TOKENS["safeZones"][scene]
    x, y, w, h = area(scene)
    m[y:y + h, x:x + w] = True
    if scene == "C-pip":
        x, y, w, h = rect(z["excludedCorner"])
        m[y:y + h, x:x + w] = False
    m[TOKENS["safeZones"]["subtitleReserve"]["y"]:] = False
    return m


def decoder(clip):
    return ["-c:v", "libvpx-vp9"] if clip.suffix == ".webm" else []


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--clip", required=True, type=Path); ap.add_argument("--scene", required=True)
    ap.add_argument("--report", required=True, type=Path); ap.add_argument("--dir", required=True, type=Path)
    a = ap.parse_args()
    a.dir.mkdir(parents=True, exist_ok=True)
    rep = json.loads(a.report.read_text())
    n, fails = rep["frames"], []
    if not rep["end_hold_still"]:
        fails.append("end_hold: last 0.5 s is not still")
    if rep["min_font_px"] is not None and rep["min_font_px"] < MIN_FONT:
        fails.append(f"font: {rep['min_font_px']}px < {MIN_FONT}px")
    if rep["nondeterministic_frames"]:
        fails.append(f"determinism: frames {rep['nondeterministic_frames']}")
    overlay = a.scene != "FULL"
    if overlay:
        mask, worst, seen = allowed_mask(a.scene), (0, None), 0
        p = subprocess.Popen(["ffmpeg", "-v", "error", *decoder(a.clip), "-i", str(a.clip), "-vf", "alphaextract,format=gray",
                              "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
        while True:
            buf = p.stdout.read(1920 * 1080)
            if len(buf) < 1920 * 1080:
                break
            out = (np.frombuffer(buf, np.uint8).reshape(1080, 1920) > ALPHA_VISIBLE) & ~mask
            if out.sum() > worst[0]:
                ys, xs = np.nonzero(out)
                worst = (int(out.sum()), {"frame": seen, "bbox": [int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())]})
            seen += 1
        if p.wait() or seen != n:
            fails.append(f"alpha: decoded {seen}/{n} frames")
        if worst[0] > 16:
            fails.append(f"safe_zone: {worst[0]} px outside {a.scene} at {worst[1]}")
    thumbs = []
    for i, f in enumerate([0, n // 4, n // 2, 3 * n // 4, n - 1]):
        png = a.dir / f"key_{i}.png"
        subprocess.run(["ffmpeg", "-y", "-v", "error", *decoder(a.clip), "-i", str(a.clip), "-vf", f"select=eq(n\\,{f})",
                        "-frames:v", "1", str(png)], check=True)
        im = Image.open(png).convert("RGBA")
        bg = Image.new("RGBA", im.size, (205, 208, 212, 255))
        d = ImageDraw.Draw(bg)
        for y in range(0, 1080, 60):
            for x in range((y // 60 % 2) * 60, 1920, 120):
                d.rectangle([x, y, x + 59, y + 59], fill=(170, 175, 182, 255))
        thumbs.append(Image.alpha_composite(bg, im).convert("RGB").resize((640, 360)))
    sheet = Image.new("RGB", (640 * 5 + 16, 360), (14, 42, 54))
    for i, t in enumerate(thumbs):
        sheet.paste(t, (i * 644, 0))
    sheet.save(a.dir / "keyframes.png")

    broll = {}
    if overlay:
        z = TOKENS["safeZones"][a.scene]
        if a.scene == "C-pip":
            c = z["hostCircle"]
            zone = {"mode": "full_bleed_with_hole", "hole": {"circle": [c["x"] + c["width"] / 2, c["y"] + c["height"] / 2, c["width"] / 2]}}
        else:
            zone = {"mode": "contain", "rects": [area(a.scene)],
                    "avoid": [rect(TOKENS["safeZones"]["subtitleReserve"])], "caption_band_free": True}
        man, geo = a.dir / "broll_manifest.json", a.dir / "obs-scene-geometry.json"
        man.write_text(json.dumps({"canvas": {"w": 1920, "h": 1080, "fps": rep["fps"]}, "slices": [
            {"id": a.clip.stem, "kind": "overlay_alpha", "file": str(a.clip.resolve()), "expected_frames": n, "safe_zone": zone}]}, indent=2))
        geo.write_text(json.dumps({"caption_band": {"y0": TOKENS["safeZones"]["subtitleReserve"]["y"]}}))
        for cmd in (["validate", "--manifest", str(man)], ["safezone", "--manifest", str(man), "--geometry", str(geo), "--samples", "16"]):
            p = subprocess.run([sys.executable, str(SKILL / "scripts/broll.py"), *cmd], capture_output=True, text=True)
            broll[cmd[0]] = p.returncode
            if p.returncode:
                fails.append(f"broll {cmd[0]}: {p.stdout.strip()[-400:]}")
    result = {"pass": not fails, "fails": fails, "broll": broll, "keyframes": "keyframes.png"}
    (a.dir / "qa.json").write_text(json.dumps(result, ensure_ascii=False, indent=2))
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not fails else 1


if __name__ == "__main__":
    sys.exit(main())
