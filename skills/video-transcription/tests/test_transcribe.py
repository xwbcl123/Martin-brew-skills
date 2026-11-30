#!/usr/bin/env python3
"""Unit tests for video-transcription (offline mock Whisper + real FFmpeg signals)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "transcribe.py"
FAKE_WHISPER = SKILL_ROOT / "tests" / "fake_whisper_cli.py"


class TranscribeTests(unittest.TestCase):
    def setUp(self) -> None:
        os.chmod(FAKE_WHISPER, 0o755)

    def run_cli(self, *args: str, env: dict[str, str] | None = None) -> tuple[subprocess.CompletedProcess[str], dict]:
        merged = os.environ.copy()
        if env:
            merged.update(env)
        proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, env=merged, check=False)
        return proc, json.loads(proc.stdout.strip())

    def test_pass1_and_pass2_clean_vs_hallucination_negative_control(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            # Clean vocal: 300Hz bursts
            clean_wav = td_p / "voice_clean.wav"
            v_expr = "0.25*sin(2*PI*300*t)*(between(t,0.2,2.2)+between(t,2.5,4.8))"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='{v_expr}|{v_expr}':s=48000:d=5.2", str(clean_wav)],
                check=True, capture_output=True,
            )
            # Master audio with 2.0s 2200Hz music intro before 300Hz speech
            master_wav = td_p / "master_audio.wav"
            m_expr = "0.2*sin(2*PI*2200*t)*between(t,0.0,1.9)+0.25*sin(2*PI*300*t)*between(t,2.2,4.5)"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"aevalsrc='{m_expr}|{m_expr}':s=48000:d=5.0", str(master_wav)],
                check=True, capture_output=True,
            )

            script_lines = td_p / "lines.json"
            script_lines.write_text(json.dumps([
                "呃欢迎大家来到AI工作流实战分享，今天我们把所有步骤全部串起来。",
                "这是SARS测试词以及博客节目体验。",
            ], ensure_ascii=False), encoding="utf-8")
            glossary = td_p / "glossary.json"
            glossary.write_text(json.dumps({
                "replacements": [{"from": "博客", "to": "播客", "context_any": ["节目"]}],
                "casing": ["AI"],
            }, ensure_ascii=False), encoding="utf-8")

            env = {"FAKE_WHISPER_SCRIPT": str(script_lines)}

            # Pass 1 check
            p1_dir = td_p / "p1"
            proc1, rep1 = self.run_cli("pass1", "--input", str(clean_wav), "--out-dir", str(p1_dir), "--whisper-cli", str(FAKE_WHISPER), env=env)
            self.assertEqual(proc1.returncode, 0, rep1)
            self.assertEqual(rep1["metrics"]["purpose"], "roughcut_reference_only")

            # Pass 2 positive: clean vocal + 3000ms offset + 100ms trim
            p2_dir = td_p / "p2_clean"
            proc2, rep2 = self.run_cli(
                "pass2", "--voice", str(clean_wav), "--offset-ms", "3000", "--trim-start-ms", "100",
                "--video-duration-s", "10.0", "--glossary", str(glossary),
                "--whisper-cli", str(FAKE_WHISPER), "--out-dir", str(p2_dir), env=env,
            )
            self.assertEqual(proc2.returncode, 0, rep2)
            self.assertEqual(rep2["metrics"]["stages"]["hallucinations_dropped"], 0)
            self.assertGreaterEqual(rep2["metrics"]["stages"]["filler_removed"], 1)
            self.assertGreaterEqual(rep2["metrics"]["stages"]["glossary_hits"], 2)
            self.assertLessEqual(rep2["metrics"]["cues"]["max_graphemes"], 18)

            srt_txt = (p2_dir / "subtitles_clean.srt").read_text(encoding="utf-8")
            self.assertIn("SZTFH", srt_txt)
            self.assertIn("播客", srt_txt)
            self.assertNotIn("SARS", srt_txt)
            self.assertNotIn("呃", srt_txt)

            # Standalone normalize must refuse Pass 1 raw JSON
            proc_p1n, rep_p1n = self.run_cli("normalize", "--raw", str(p1_dir / "voice_clean.json"), "--glossary", str(glossary), "--out-dir", str(td_p / "p1_norm_bad"))
            self.assertEqual(proc_p1n.returncode, 2)
            self.assertEqual(rep_p1n["errors"][0]["code"], "pass1_raw_forbidden_for_subtitles")

            # Standalone normalize rerun preserves offset/trim/duration without whisper-cli
            norm_dir = td_p / "p2_norm"
            proc_n, rep_n = self.run_cli("normalize", "--raw", str(p2_dir / "asr_raw.json"), "--voice", str(clean_wav), "--glossary", str(glossary), "--out-dir", str(norm_dir))
            self.assertEqual(proc_n.returncode, 0, rep_n)
            self.assertEqual((norm_dir / "subtitles_clean.srt").read_text(encoding="utf-8"), srt_txt)

            # Mismatched --voice or unapproved --offset-ms override must be refused exit 2
            proc_vm, rep_vm = self.run_cli("normalize", "--raw", str(p2_dir / "asr_raw.json"), "--voice", str(master_wav), "--glossary", str(glossary), "--out-dir", str(td_p / "p2_badv"))
            self.assertEqual(proc_vm.returncode, 2)
            self.assertEqual(rep_vm["errors"][0]["code"], "voice_binding_mismatch")

            proc_oo, rep_oo = self.run_cli("normalize", "--raw", str(p2_dir / "asr_raw.json"), "--offset-ms", "4500", "--glossary", str(glossary), "--out-dir", str(td_p / "p2_badoff"))
            self.assertEqual(proc_oo.returncode, 2)
            self.assertEqual(rep_oo["errors"][0]["code"], "offset_override_forbidden")

            # Negative control: master_audio containing 2200Hz music intro triggers hallucination -> dropped in stage 1
            neg_dir = td_p / "p2_master"
            proc_neg, rep_neg = self.run_cli(
                "pass2", "--voice", str(master_wav), "--offset-ms", "0",
                "--video-duration-s", "6.0", "--glossary", str(glossary),
                "--whisper-cli", str(FAKE_WHISPER), "--out-dir", str(neg_dir), env=env,
            )
            self.assertEqual(proc_neg.returncode, 0, rep_neg)
            self.assertGreaterEqual(rep_neg["metrics"]["stages"]["hallucinations_dropped"], 1)

            # Lint pass check
            proc_l, _ = self.run_cli("lint", "--srt", str(p2_dir / "subtitles_clean.srt"), "--reading", str(p2_dir / "reading_transcript.md"), "--video-duration-s", "10.0")
            self.assertEqual(proc_l.returncode, 0)


if __name__ == "__main__":
    unittest.main()
