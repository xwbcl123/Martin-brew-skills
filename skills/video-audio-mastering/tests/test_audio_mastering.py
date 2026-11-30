#!/usr/bin/env python3
"""Unit tests for video-audio-mastering."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
BGM = SKILL_ROOT / "scripts" / "bgm.py"
MASTER = SKILL_ROOT / "scripts" / "master.py"


def _band_rms_db(wav_path: Path, freq_hz: int, start_s: float, end_s: float) -> float:
    proc = subprocess.run(
        [
            "ffmpeg", "-nostdin", "-hide_banner", "-v", "info", "-i", str(wav_path),
            "-af", f"atrim=start={start_s}:end={end_s},bandpass=f={freq_hz}:width_type=h:w=80,astats=metadata=0:reset=0",
            "-f", "null", "-",
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    m = re.findall(r"RMS level dB:\s*(-?[\d.inf]+)", proc.stderr)
    vals = [float(x) for x in m if x != "-inf"]
    return vals[-1] if vals else -120.0


class AudioMasteringTests(unittest.TestCase):
    def run_py(self, script: Path, *args: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        proc = subprocess.run([sys.executable, str(script), *args], capture_output=True, text=True, check=False)
        return proc, json.loads(proc.stdout.strip())

    def test_bgm_credits_and_rejections(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            bed = td_p / "bed.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "aevalsrc=0.1*sin(2*PI*880*t)|0.1*sin(2*PI*880*t):s=48000:d=5", str(bed)],
                check=True,
                capture_output=True,
            )
            pool = td_p / "pool.json"
            proc, _ = self.run_py(
                BGM, "add", "--pool", str(pool), "--id", "bgm_01", "--file", str(bed),
                "--title", "Chill Bed", "--author", "Artist A", "--source", "openverse",
                "--license", "CC0-1.0", "--url", "https://example.org/bgm/1",
            )
            self.assertEqual(proc.returncode, 0)

            # Reject NC license
            proc_nc, rep_nc = self.run_py(
                BGM, "add", "--pool", str(pool), "--file", str(bed),
                "--title", "NC Track", "--author", "Artist B", "--source", "openverse",
                "--license", "CC-BY-NC-4.0", "--url", "https://example.org/bgm/2",
            )
            self.assertEqual(proc_nc.returncode, 1)
            self.assertEqual(rep_nc["errors"][0]["code"], "disallowed_license")

            # Reject pipe in field
            proc_pipe, rep_pipe = self.run_py(
                BGM, "add", "--pool", str(pool), "--file", str(bed),
                "--title", "Bad|Title", "--author", "Artist", "--source", "openverse",
                "--license", "CC0-1.0", "--url", "https://example.org/bgm/3",
            )
            self.assertEqual(proc_pipe.returncode, 2)
            self.assertEqual(rep_pipe["errors"][0]["code"], "credit_field_pipe")

            cr_out = td_p / "credits.txt"
            proc_cr, _ = self.run_py(BGM, "credits", "--pool", str(pool), "--used", "bgm_01", "--out", str(cr_out))
            self.assertEqual(proc_cr.returncode, 0)
            lines = cr_out.read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 2)
            for ln in lines:
                self.assertFalse(ln.startswith("#"))
                self.assertGreaterEqual(len([p for p in ln.split("|") if p.strip()]), 5)

    def test_master_ducking_voice_clean_and_verify(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            # Voice: 1.0s lead silence then 4.0s of 300Hz tone (6s total)
            voice_wav = td_p / "voice.wav"
            v_expr = "0.25*sin(2*PI*300*t)*between(t,1.0,5.0)"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='{v_expr}|{v_expr}':s=48000:d=6.0", str(voice_wav)],
                check=True,
                capture_output=True,
            )
            # BGM: 2200Hz continuous pad 9s
            bgm_wav = td_p / "bgm.wav"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "aevalsrc=0.2*sin(2*PI*2200*t)|0.2*sin(2*PI*2200*t):s=48000:d=9.0", str(bgm_wav)],
                check=True,
                capture_output=True,
            )
            # Video: 9s progressive 1080p 30fps (3s intro offset -> 90 frames + 6s voice -> 180 frames = 270 frames)
            comp_vid = td_p / "composited.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=0x172e45:s=1920x1080:r=30:d=9.0", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p", "-r", "30", "-fps_mode", "cfr", str(comp_vid)],
                check=True,
                capture_output=True,
            )

            pool = td_p / "pool.json"
            self.run_py(BGM, "add", "--pool", str(pool), "--id", "bgm_01", "--file", str(bgm_wav), "--title", "Bed", "--author", "Auth", "--source", "openverse", "--license", "CC0-1.0", "--url", "https://example.org/1")
            mtl = td_p / "master_timeline.json"
            mtl.write_text(json.dumps({"schema": "video-master-timeline/1", "fps": 30, "program_offset_frames": 90, "program_frames": 270, "segments": [], "overlays": []}), encoding="utf-8")
            bplan = td_p / "bgm_plan.json"
            bplan.write_text(json.dumps({"tracks": [{"asset_id": "bgm_01", "program_start_s": 0.0, "program_end_s": 9.0, "gain_lufs": -24.0, "fade_in_s": 0.2, "fade_out_s": 0.3, "loop": True}]}), encoding="utf-8")

            m_dir = td_p / "master_out"
            proc, rep = self.run_py(
                MASTER, "run", "--voice-audio", str(voice_wav), "--master-timeline", str(mtl),
                "--bgm-plan", str(bplan), "--bgm-pool", str(pool), "--out-dir", str(m_dir),
            )
            self.assertEqual(proc.returncode, 0, rep)
            # Intro 3000ms + speech at 1000ms - 150ms lead = ~3850ms
            self.assertGreaterEqual(rep["metrics"]["vocal_offset_ms"], 3600)
            self.assertLessEqual(rep["metrics"]["vocal_offset_ms"], 4100)

            master_wav = m_dir / "master_audio.wav"
            clean_wav = m_dir / "voice_clean.wav"
            self.assertTrue(master_wav.is_file())
            self.assertTrue(clean_wav.is_file())

            # Check voice_clean has virtually zero 2200Hz BGM band energy vs master
            bgm_in_master = _band_rms_db(master_wav, 2200, 0.5, 2.5)
            bgm_in_clean = _band_rms_db(clean_wav, 2200, 0.5, 2.0)
            self.assertGreater(bgm_in_master - bgm_in_clean, 30.0)

            deliv = td_p / "delivery.mp4"
            proc_mux, _ = self.run_py(MASTER, "mux", "--video", str(comp_vid), "--audio", str(master_wav), "--out", str(deliv))
            self.assertEqual(proc_mux.returncode, 0)

            ver_rep = td_p / "mastering_report.json"
            proc_ver, rep_v = self.run_py(MASTER, "verify", "--media", str(deliv), "--meta", str(m_dir / "master_meta.json"), "--out", str(ver_rep))
            self.assertEqual(proc_ver.returncode, 0, rep_v)
            self.assertLessEqual(abs(rep_v["metrics"]["integrated_lufs"] + 14.0), 1.0)
            self.assertLessEqual(rep_v["metrics"]["true_peak_dbtp"], -1.0)

            # Negative mux check: audio stream missing duration metadata must fail instead of falling back to container duration
            fake_ffprobe = td_p / "fake_ffprobe.py"
            fake_ffprobe.write_text(
                "#!/usr/bin/env python3\n"
                "import json, shutil, subprocess, sys\n"
                "real = shutil.which('ffprobe')\n"
                "p = subprocess.run([real, *sys.argv[1:]], capture_output=True, text=True, check=True)\n"
                "doc = json.loads(p.stdout)\n"
                "for st in doc.get('streams', []):\n"
                "    if st.get('codec_type') == 'audio':\n"
                "        st.pop('duration', None)\n"
                "print(json.dumps(doc))\n",
                encoding="utf-8",
            )
            fake_ffprobe.chmod(0o755)
            proc_bad_mux, rep_bad_mux = self.run_py(
                MASTER, "mux", "--video", str(comp_vid), "--audio", str(master_wav),
                "--ffprobe", str(fake_ffprobe), "--out", str(td_p / "bad_deliv.mp4"),
            )
            self.assertEqual(proc_bad_mux.returncode, 1)
            self.assertEqual(rep_bad_mux["errors"][0]["code"], "mux_audio_duration_missing")


if __name__ == "__main__":
    unittest.main()
