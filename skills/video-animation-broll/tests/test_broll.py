#!/usr/bin/env python3
"""Unit tests for video-animation-broll."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "broll.py"

GEOM_OBJ = {
    "canvas": {"w": 1920, "h": 1080, "fps": 30},
    "caption_band": {"y0": 950, "y1": 1080},
    "scenes": {
        "B-half": {"safe": [[60, 240, 920, 700]], "avoid": [[1037, 215, 865, 865]], "subject": {"circle": [1469, 647, 425]}}
    },
}
SB_OBJ = {
    "schema": "video-storyboard/1",
    "episode_key": "ep00-smoke",
    "title": "Smoke",
    "language": "zh-Hans",
    "target_duration_s": 10.0,
    "claims": [],
    "beats": [
        {"id": "b01", "t_start_s": 0.0, "t_end_s": 10.0, "col_a": {"spoken": "Hi", "hook": True}, "col_b": {"obs_scene": "B-half", "shot_tag": "M"}}
    ],
}


def _make_alpha_mov(out: Path, *, box_x: int = 120, box_y: int = 300, box_w: int = 200, box_h: int = 200, dur_s: float = 1.0, opaque: bool = False) -> None:
    alpha_val = "255" if opaque else f"if(between(X,{box_x},{box_x+box_w})*between(Y,{box_y},{box_y+box_h}),255,0)"
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=0x1E88E5:s=1920x1080:r=30:d={dur_s}",
            "-vf", f"format=rgba,geq=r='30':g='140':b='220':a='{alpha_val}',format=yuva444p10le",
            "-c:v", "prores_ks", "-profile:v", "4444", "-pix_fmt", "yuva444p10le",
            "-r", "30", str(out),
        ],
        check=True,
        capture_output=True,
    )


def _make_base_mp4(out: Path, *, dur_s: float = 2.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=0xDADADA:s=1920x1080:r=30:d={dur_s}",
            "-f", "lavfi", "-i", f"aevalsrc=0.1*sin(2*PI*300*t)|0.1*sin(2*PI*300*t):s=48000:d={dur_s}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", "30", "-fps_mode", "cfr",
            "-c:a", "aac", "-b:a", "192k", str(out),
        ],
        check=True,
        capture_output=True,
    )


class BrollTests(unittest.TestCase):
    def run_cli(self, *args: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
        return proc, json.loads(proc.stdout.strip())

    def test_alpha_validate_safezone_lock_and_composite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            mov = td_p / "S01_alpha.mov"
            intro = td_p / "intro.mp4"
            base = td_p / "base.mp4"
            _make_alpha_mov(mov, box_x=120, box_y=300, box_w=240, box_h=240, dur_s=1.0)
            _make_base_mp4(intro, dur_s=1.0)
            _make_base_mp4(base, dur_s=2.0)

            man = td_p / "broll_manifest.json"
            man.write_text(json.dumps({
                "schema": "video-broll-manifest/1",
                "episode_key": "ep00-smoke",
                "canvas": {"w": 1920, "h": 1080, "fps": 30},
                "slices": [
                    {
                        "id": "S01",
                        "storyboard_beat": "b01",
                        "priority": "P0",
                        "canvas": "B-half",
                        "kind": "overlay_alpha",
                        "file": "S01_alpha.mov",
                        "expected_frames": 30,
                        "insert": {"base": "rough_cut", "start_frame": 10},
                        "safe_zone": {"mode": "contain", "rects": [[60, 240, 920, 700]], "avoid": [[1037, 215, 865, 865]], "caption_band_free": True},
                        "first_30s": True,
                        "first_30s_locked": False,
                        "sha256": None,
                    },
                    {
                        "id": "intro",
                        "priority": "P2",
                        "canvas": "full",
                        "kind": "fullframe",
                        "file": "intro.mp4",
                        "expected_frames": 30,
                        "allow_audio": True,
                        "sha256": None,
                    },
                ],
                "program": {"prepend": ["intro"], "append": []},
            }), encoding="utf-8")

            geom_p = td_p / "geom.json"
            geom_p.write_text(json.dumps(GEOM_OBJ), encoding="utf-8")
            sb_p = td_p / "sb.json"
            sb_p.write_text(json.dumps(SB_OBJ), encoding="utf-8")

            proc, rep = self.run_cli("validate", "--manifest", str(man))
            self.assertEqual(proc.returncode, 0, rep)

            proc, rep = self.run_cli("safezone", "--manifest", str(man), "--geometry", str(geom_p))
            self.assertEqual(proc.returncode, 0, rep)

            proc, rep = self.run_cli("lock", "--manifest", str(man), "--storyboard", str(sb_p))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertIn("S01", rep["metrics"]["locked_slices"])

            comp = td_p / "composited.mp4"
            mtl = td_p / "master_timeline.json"
            proc, rep = self.run_cli("composite", "--base", str(base), "--manifest", str(man), "--out", str(comp), "--timeline-out", str(mtl))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertEqual(rep["metrics"]["program_offset_frames"], 30)
            self.assertEqual(rep["metrics"]["program_frames"], 90)

            # Mutating locked slice must fail BOTH validate and composite without invoking ffmpeg
            _make_alpha_mov(mov, box_x=140, box_y=300, box_w=240, box_h=240, dur_s=1.0)
            proc2, rep2 = self.run_cli("validate", "--manifest", str(man))
            self.assertEqual(proc2.returncode, 1)
            self.assertEqual(rep2["errors"][0]["code"], "locked_slice_changed")

            comp2 = td_p / "composited_should_not_exist.mp4"
            proc_c2, rep_c2 = self.run_cli("composite", "--base", str(base), "--manifest", str(man), "--out", str(comp2), "--timeline-out", str(td_p / "mtl2.json"))
            self.assertEqual(proc_c2.returncode, 1)
            self.assertEqual(rep_c2["errors"][0]["code"], "locked_slice_changed")
            self.assertFalse(comp2.exists())

    def test_opaque_and_safezone_violation_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            mov_opaque = td_p / "opaque.mov"
            mov_badzone = td_p / "badzone.mov"
            _make_alpha_mov(mov_opaque, dur_s=0.5, opaque=True)
            _make_alpha_mov(mov_badzone, box_x=1200, box_y=350, box_w=200, box_h=200, dur_s=0.5)

            man = td_p / "m1.json"
            man.write_text(json.dumps({
                "schema": "video-broll-manifest/1",
                "episode_key": "ep00",
                "canvas": {"w": 1920, "h": 1080, "fps": 30},
                "slices": [{"id": "op", "kind": "overlay_alpha", "file": "opaque.mov", "expected_frames": 15}],
            }), encoding="utf-8")
            proc, rep = self.run_cli("validate", "--manifest", str(man))
            self.assertEqual(proc.returncode, 1)
            self.assertIn("alpha_absent", {e["code"] for e in rep["errors"]})

            man2 = td_p / "m2.json"
            man2.write_text(json.dumps({
                "schema": "video-broll-manifest/1",
                "episode_key": "ep00",
                "canvas": {"w": 1920, "h": 1080, "fps": 30},
                "slices": [{"id": "bad", "kind": "overlay_alpha", "file": "badzone.mov", "expected_frames": 15,
                            "safe_zone": {"mode": "contain", "rects": [[60, 240, 920, 700]], "avoid": [[1037, 215, 865, 865]]}}],
            }), encoding="utf-8")
            geom_p2 = td_p / "geom2.json"
            geom_p2.write_text(json.dumps(GEOM_OBJ), encoding="utf-8")
            proc2, rep2 = self.run_cli("safezone", "--manifest", str(man2), "--geometry", str(geom_p2))
            self.assertEqual(proc2.returncode, 1)
            self.assertIn("safe_zone_violation", {e["code"] for e in rep2["errors"]})

    def test_gflow_credit_guard_and_fake_exec(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            prompt = td_p / "p.txt"
            prompt.write_text("Cinematic glowing compass on desk", encoding="utf-8")
            out = td_p / "req.json"

            # Missing max-credits -> exit 2
            proc, rep = self.run_cli("gflow-plan", "--prompt-file", str(prompt), "--kind", "video", "--out", str(out))
            self.assertEqual(proc.returncode, 2)

            # Execute without approve cap -> exit 4
            proc, rep = self.run_cli("gflow-plan", "--prompt-file", str(prompt), "--kind", "video", "--max-credits", "20", "--execute", "--out", str(out))
            self.assertEqual(proc.returncode, 4)

            # Fake gflow verifying --max-credits injected and dry-run never spawns gflow or writes request files
            fake_gf = td_p / "fake_gflow.py"
            marker = td_p / "gflow_called.txt"
            fake_gf.write_text(f"#!/usr/bin/env python3\nimport sys\nfrom pathlib import Path\nPath({str(marker)!r}).write_text('called')\nprint('ARGV:', ' '.join(sys.argv[1:]))\n", encoding="utf-8")
            os.chmod(fake_gf, 0o755)

            dry_out = td_p / "dry_req.json"
            proc_dv, rep_dv = self.run_cli(
                "gflow-plan", "--prompt-file", str(prompt), "--kind", "video",
                "--max-credits", "20", "--execute", "--approve-credit-cap", "20",
                "--gflow", str(fake_gf), "--out", str(dry_out), "--dry-run",
            )
            self.assertEqual(proc_dv.returncode, 0, rep_dv)
            self.assertFalse(dry_out.exists())
            self.assertFalse(marker.exists())

            dry_music = td_p / "dry_music.json"
            proc_dm, _ = self.run_cli(
                "gflow-plan", "--prompt-file", str(prompt), "--kind", "music",
                "--max-credits", "20", "--out", str(dry_music), "--dry-run",
            )
            self.assertEqual(proc_dm.returncode, 4)
            self.assertFalse(dry_music.exists())

            proc, rep = self.run_cli(
                "gflow-plan", "--prompt-file", str(prompt), "--kind", "video",
                "--max-credits", "20", "--execute", "--approve-credit-cap", "20",
                "--gflow", str(fake_gf), "--out", str(out),
            )
            self.assertEqual(proc.returncode, 0, rep)
            req = json.loads(out.read_text(encoding="utf-8"))
            self.assertIn("--max-credits 20", req["stdout_tail"])


if __name__ == "__main__":
    unittest.main()
