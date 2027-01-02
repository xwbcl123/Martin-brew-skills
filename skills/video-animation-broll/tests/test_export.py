#!/usr/bin/env python3
"""End-to-end and negative tests for the shot.json -> WebM pipeline. Needs node + puppeteer-core + Chrome."""
import importlib.util, json, shutil, subprocess, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
PAGE = """<!doctype html><meta charset="utf-8"><body style="margin:0"><canvas width="1920" height="1080"></canvas>
<script>const g=document.querySelector('canvas').getContext('2d'),S=window.SHOT,P=S.params;
window.seek=t=>{g.clearRect(0,0,1920,1080);const k=Math.min(t/P.settle,1);g.fillStyle='#FFFFFF';g.fillRect(100,P.y,600,200*k+20);
g.fillStyle=P.color;g.font='700 '+P.font+'px NotoSC';g.fillText('测试 109:1',140,P.y+120)}</script>"""


def run(dirpath, **override):
    d = Path(dirpath)
    (d / "scene").mkdir(exist_ok=True)
    (d / "scene/index.html").write_text(PAGE, encoding="utf-8")
    params = {"y": 400, "font": 64, "color": "#0E2A36", "settle": 0.3, **override}
    (d / "shot.json").write_text(json.dumps({"id": "t", "duration": 1.2, "obs_scene": "B-half", "params": params,
                                             "sfx": override.get("sfx", [{"t": 0.1, "type": "pop"}])}))
    p = subprocess.run(["bash", str(SKILL / "scripts/export_for_filmora.sh"), "--shot", str(d / "shot.json"), "--outdir", str(d / "out")],
                       capture_output=True, text=True, timeout=600)
    return p, d / "out"


def missing_layer():
    """The authoring layer (Node, Chrome, numpy, Pillow) is optional; broll.py does not need it."""
    if not shutil.which("node"):
        return "node not installed"
    if not all(importlib.util.find_spec(m) for m in ("numpy", "PIL")):
        return "numpy and Pillow not installed"
    p = subprocess.run(["node", str(SKILL / "scripts/render.mjs"), "--probe"], capture_output=True, text=True)
    return "" if p.returncode == 0 else "puppeteer-core or headless Chrome not installed"


@unittest.skipIf(missing_layer(), missing_layer() or "")
class ExportTests(unittest.TestCase):
    def test_good_shot_passes_and_leaves_recipe(self):
        with tempfile.TemporaryDirectory() as t:
            p, out = run(t)
            self.assertEqual(p.returncode, 0, p.stdout[-1500:] + p.stderr[-1500:])
            recipe = json.loads((out / "t.webm.json").read_text())
            self.assertTrue(recipe["qa"]["pass"])
            self.assertEqual(recipe["qa"]["broll"], {"validate": 0, "safezone": 0})
            self.assertEqual({k.lower(): v for k, v in recipe["probe"]["streams"][0]["tags"].items()}["alpha_mode"], "1")
            self.assertTrue((out / "t.wav").is_file())

    def check_fails(self, needle, **override):
        with tempfile.TemporaryDirectory() as t:
            p, _ = run(t, **override)
            self.assertNotEqual(p.returncode, 0)
            self.assertIn(needle, p.stdout + p.stderr)

    def test_above_channel_name_line_fails(self):
        self.check_fails("safe_zone", y=230)

    def test_caption_band_intrusion_fails(self):
        self.check_fails("safe_zone", y=800)

    def test_small_font_fails(self):
        self.check_fails("font:", font=24)

    def test_missing_end_hold_fails(self):
        self.check_fails("end_hold", settle=5)

    def test_faint_shadow_in_caption_band_fails(self):
        self.check_fails("safe_zone", color="rgba(14,42,54,0.09)", font=64, y=800)

    def test_sfx_cue_without_captions_fails(self):
        self.check_fails("sfx cue 0", sfx=[{"caption": 0, "type": "pop"}])

    def test_forbidden_colour_fails(self):
        self.check_fails("forbidden colour", color="#2B2118")


if __name__ == "__main__":
    unittest.main()
