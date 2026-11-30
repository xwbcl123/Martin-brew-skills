#!/usr/bin/env python3
"""Unit tests for video-edit-color (synthetic FFmpeg media fixtures)."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
ROUGHCUT = SKILL_ROOT / "scripts" / "roughcut.py"
GRADE = SKILL_ROOT / "scripts" / "grade.py"


def _gen_portrait_video(out: Path, *, dur_s: float = 4.0) -> None:
    # Bright background Y~218, dark portrait disk at (1469,647) with Y~124, colored U/V
    # Audio: 300 Hz bursts with 0.30s pause and 0.82s pause
    audio_expr = (
        "0.25*sin(2*PI*300*t)*("
        "between(t,0.4,1.2) + between(t,1.5,2.2) + between(t,3.02,3.7)"
        ")"
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-nostdin", "-v", "error",
            "-f", "lavfi", "-i", f"color=c=0xDADADA:s=1920x1080:r=30:d={dur_s}",
            "-f", "lavfi", "-i", f"aevalsrc='{audio_expr}|{audio_expr}':s=48000:d={dur_s}",
            "-vf", "format=yuv420p,geq=lum='if(lte(hypot(X-1469,Y-647),380),124,218)':cb=120:cr=136",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-r", "30", "-fps_mode", "cfr", "-c:a", "aac", "-b:a", "192k",
            str(out),
        ],
        check=True,
        capture_output=True,
    )


class EditColorTests(unittest.TestCase):
    def run_py(self, script: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        proc = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, check=False)
        return proc, json.loads(proc.stdout.strip())

    def test_roughcut_pause_compression_ng_and_measure(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            raw_dir = td_p / "raw"
            raw_dir.mkdir()
            t1 = raw_dir / "t1.mp4"
            t2 = raw_dir / "t2.mp4"
            _gen_portrait_video(t1, dur_s=4.2)
            _gen_portrait_video(t2, dur_s=2.0)

            takes_p = td_p / "takes.json"
            takes_p.write_text(
                json.dumps({
                    "schema": "video-takes/1",
                    "fps": 30,
                    "takes": [
                        {"id": "take_01", "file": "raw/t1.mp4", "obs_scene": "B-half"},
                        {"id": "take_02", "file": "raw/t2.mp4", "obs_scene": "B-half"},
                    ],
                }),
                encoding="utf-8",
            )
            ng_p = td_p / "ng.json"
            ng_p.write_text(json.dumps({"schema": "video-ng/1", "exclude": [{"take": "take_02", "reason": "aborted take"}]}), encoding="utf-8")

            tl_p = td_p / "timeline.json"
            proc, rep = self.run_py(ROUGHCUT, "plan", "--takes", str(takes_p), "--ng", str(ng_p), "--out", str(tl_p))
            self.assertEqual(proc.returncode, 0, rep)
            tl = json.loads(tl_p.read_text(encoding="utf-8"))
            self.assertEqual([e["take"] for e in tl["excluded"]], ["take_02"])
            self.assertGreaterEqual(len(tl["segments"]), 2)
            self.assertTrue(any(p["to_s"] == 0.35 for s in tl["segments"] for p in s["pauses_tightened"]))

            rc_dir = td_p / "rc"
            proc, rep = self.run_py(ROUGHCUT, "render", "--timeline", str(tl_p), "--out-dir", str(rc_dir), "--per-take")
            self.assertEqual(proc.returncode, 0, rep)
            rough = rc_dir / "rough_cut.mp4"
            self.assertTrue(rough.is_file())
            self.assertTrue((rc_dir / "take_01.mp4").is_file())

            m_rep = td_p / "measure.json"
            proc, rep = self.run_py(ROUGHCUT, "measure", "--video", str(rough), "--timeline", str(tl_p), "--out", str(m_rep))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertEqual(rep["metrics"]["drift_frames"], 0)

    def test_grade_radial_brightening_and_qc_fail_guard(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            src = td_p / "portrait.mp4"
            _gen_portrait_video(src, dur_s=2.0)

            plan_p = td_p / "grade_plan.json"
            proc, rep = self.run_py(GRADE, "analyze", "--video", str(src), "--roi", "circle:1469,647,425", "--out", str(plan_p))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertGreater(rep["metrics"]["gamma"], 1.0)

            graded = td_p / "graded.mp4"
            proc, rep = self.run_py(GRADE, "apply", "--video", str(src), "--plan", str(plan_p), "--out", str(graded))
            self.assertEqual(proc.returncode, 0, rep)

            qc_p = td_p / "grade_report.json"
            proc, rep = self.run_py(GRADE, "qc", "--before", str(src), "--after", str(graded), "--plan", str(plan_p), "--out", str(qc_p))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertGreaterEqual(rep["metrics"]["face_mean_after"], 148.0)
            self.assertLessEqual(abs(rep["metrics"]["bg_mean_drift"]), 2.0)

            # Negative QC test: pass ungraded copy as 'after' -> insufficient lift fail
            proc_fail, rep_fail = self.run_py(GRADE, "qc", "--before", str(src), "--after", str(src), "--plan", str(plan_p), "--out", str(td_p / "bad_qc.json"))
            self.assertEqual(proc_fail.returncode, 1)
            codes = {e["code"] for e in rep_fail["errors"]}
            self.assertIn("grade_insufficient_lift", codes)

            # Reject --scene without --geometry
            proc_nog, rep_nog = self.run_py(GRADE, "analyze", "--video", str(src), "--scene", "B-half", "--out", str(td_p / "bad_plan.json"))
            self.assertEqual(proc_nog.returncode, 2)
            self.assertEqual(rep_nog["errors"][0]["code"], "geometry_missing")

            # Zero-drift regression test with lossless encoding: background pixel delta outside mask must be 0
            graded_lossless = td_p / "graded_lossless.mp4"
            proc_ll, rep_ll = self.run_py(GRADE, "apply", "--video", str(src), "--plan", str(plan_p), "--crf", "0", "--out", str(graded_lossless))
            self.assertEqual(proc_ll.returncode, 0, rep_ll)
            src_ll = td_p / "src_lossless.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-i", str(src), "-c:v", "libx264", "-preset", "ultrafast", "-crf", "0", "-pix_fmt", "yuv420p", "-an", str(src_ll)],
                check=True, capture_output=True,
            )
            def _top_left_yuv(vp: Path) -> bytes:
                return subprocess.run(
                    ["ffmpeg", "-nostdin", "-v", "error", "-i", str(vp), "-frames:v", "1", "-vf", "crop=200:200:0:0,format=yuv420p", "-f", "rawvideo", "-"],
                    check=True, capture_output=True,
                ).stdout
            self.assertEqual(_top_left_yuv(graded_lossless), _top_left_yuv(src_ll))

    def test_roughcut_internal_ng_range_never_bridged(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            vid = td_p / "t1.mp4"
            _gen_portrait_video(vid, dur_s=4.2)
            takes_p = td_p / "takes.json"
            takes_p.write_text(json.dumps({"schema": "video-takes/1", "fps": 30, "takes": [{"id": "take_01", "file": "t1.mp4", "obs_scene": "B-half"}]}), encoding="utf-8")
            # Pause 1.2..1.5 is <=0.35s and would normally merge/keep, but NG range [1.30, 1.38] must prevent bridging
            ng_p = td_p / "ng.json"
            ng_p.write_text(json.dumps({"schema": "video-ng/1", "exclude": [{"take": "take_01", "range_s": [1.30, 1.38], "reason": "bad_mouth_noise"}]}), encoding="utf-8")
            tl_p = td_p / "tl.json"
            proc, rep = self.run_py(ROUGHCUT, "plan", "--takes", str(takes_p), "--ng", str(ng_p), "--out", str(tl_p))
            self.assertEqual(proc.returncode, 0, rep)
            tl = json.loads(tl_p.read_text(encoding="utf-8"))
            segs = tl["segments"]
            self.assertGreaterEqual(len(segs), 3)
            for s in segs:
                s0 = s["src_in_frame"] / s["src_fps"]
                s1 = s["src_out_frame"] / s["src_fps"]
                self.assertFalse(s0 < 1.38 and s1 > 1.30, f"Segment overlaps NG range: {s}")

    def test_roughcut_head_tail_and_subframe_ng_never_readded(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            vid = td_p / "t1.mp4"
            _gen_portrait_video(vid, dur_s=3.0)
            takes_p = td_p / "takes.json"
            takes_p.write_text(json.dumps({"schema": "video-takes/1", "fps": 30, "takes": [{"id": "take_01", "file": "t1.mp4", "obs_scene": "B-half"}]}), encoding="utf-8")
            ng_p = td_p / "ng.json"
            ng_p.write_text(json.dumps({
                "schema": "video-ng/1",
                "exclude": [
                    {"take": "take_01", "range_s": [0.0, 0.08], "reason": "head_noise"},
                    {"take": "take_01", "range_s": [1.01, 1.19], "reason": "mid_subframe_ng"},
                    {"take": "take_01", "range_s": [2.92, 3.0], "reason": "tail_noise"},
                ],
            }), encoding="utf-8")
            tl_p = td_p / "tl.json"
            proc, rep = self.run_py(ROUGHCUT, "plan", "--takes", str(takes_p), "--ng", str(ng_p), "--out", str(tl_p))
            self.assertEqual(proc.returncode, 0, rep)
            segs = json.loads(tl_p.read_text(encoding="utf-8"))["segments"]
            self.assertGreaterEqual(len(segs), 2)
            for s in segs:
                f0, f1, sfps = s["src_in_frame"], s["src_out_frame"], s["src_fps"]
                self.assertGreaterEqual(f0 / sfps, 0.08 - 1e-6)
                self.assertLessEqual(f1 / sfps, 2.92 + 1e-6)
                self.assertFalse((f0 / sfps) < 1.19 - 1e-6 and (f1 / sfps) > 1.01 + 1e-6, f"Subframe NG leak: {s}")

            # 15 fps, 3.0s clip excluding [2.940, 2.945) must NOT include tail frame 44
            vid15 = td_p / "t15.mp4"
            subprocess.run(
                [
                    "ffmpeg", "-y", "-nostdin", "-v", "error",
                    "-f", "lavfi", "-i", "color=c=0xDADADA:s=320x180:r=15:d=3.0",
                    "-f", "lavfi", "-i", "aevalsrc='0.25*sin(2*PI*300*t)|0.25*sin(2*PI*300*t)':s=48000:d=3.0",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", "15", "-c:a", "aac", str(vid15),
                ],
                check=True, capture_output=True,
            )
            t15 = td_p / "takes15.json"
            t15.write_text(json.dumps({"schema": "video-takes/1", "fps": 15, "takes": [{"id": "t15", "file": "t15.mp4"}]}), encoding="utf-8")
            ng15 = td_p / "ng15.json"
            ng15.write_text(json.dumps({"schema": "video-ng/1", "exclude": [{"take": "t15", "range_s": [2.940, 2.945], "reason": "tail_frame_44"}]}), encoding="utf-8")
            tl15 = td_p / "tl15.json"
            p15, r15 = self.run_py(ROUGHCUT, "plan", "--takes", str(t15), "--ng", str(ng15), "--fps", "15", "--out", str(tl15))
            self.assertEqual(p15.returncode, 0, r15)
            for s in json.loads(tl15.read_text(encoding="utf-8"))["segments"]:
                self.assertLessEqual(s["src_out_frame"], 44, f"Tail frame 44 leaked: {s}")


if __name__ == "__main__":
    unittest.main()
