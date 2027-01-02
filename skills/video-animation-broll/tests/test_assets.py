#!/usr/bin/env python3
"""check_asset.py: real alpha passes, painted backgrounds fail, a flat key colour can be removed."""
import subprocess, sys, tempfile, unittest
from pathlib import Path

try:
    import numpy as np
    from PIL import Image
except ImportError:  # optional authoring layer
    np = None

SKILL = Path(__file__).resolve().parents[1]


def run(*args):
    return subprocess.run([sys.executable, str(SKILL / "scripts/check_asset.py"), *map(str, args)], capture_output=True, text=True)


@unittest.skipUnless(np, "numpy and Pillow are optional")
class AssetTests(unittest.TestCase):
    @unittest.skipUnless((SKILL / "assets/icons-44").is_dir(), "text-only install: no icon library")
    def test_library_icon_passes(self):
        self.assertEqual(run(SKILL / "assets/icons-44/25_ai_companion_cube.png").returncode, 0)

    def test_painted_background_fails_and_keying_fixes_it(self):
        with tempfile.TemporaryDirectory() as t:
            raw, out = Path(t) / "raw.png", Path(t) / "out.png"
            a = np.zeros((600, 600, 3), np.uint8)
            a[:] = (255, 0, 255)
            a[150:450, 150:450] = (20, 180, 200)
            Image.fromarray(a).save(raw)
            self.assertEqual(run(raw).returncode, 1)
            p = run("--key", "FF00FF", "--out", out, raw)
            self.assertEqual(p.returncode, 0, p.stdout + p.stderr)
            k = np.array(Image.open(out))
            self.assertEqual((k[0, 0, 3], k[300, 300, 3]), (0, 255))


if __name__ == "__main__":
    unittest.main()
