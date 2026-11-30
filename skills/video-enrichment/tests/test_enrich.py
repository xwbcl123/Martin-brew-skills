#!/usr/bin/env python3
"""Unit tests for video-enrichment."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "enrich.py"
EXAMPLE_IN = SKILL_ROOT / "references" / "enrichment-input.example.json"


def _make_rgb_png(out: Path, *, rgba: bool = False, truncate: bool = False) -> None:
    pix = "rgba" if rgba else "rgb24"
    subprocess.run(
        ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=0x172e45:s=1280x720:d=1", "-frames:v", "1", "-pix_fmt", pix, str(out)],
        check=True, capture_output=True,
    )
    if truncate:
        raw = out.read_bytes()
        out.write_bytes(raw[:-20])


class EnrichTests(unittest.TestCase):
    def run_cli(self, *args: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        proc = subprocess.run([sys.executable, str(SCRIPT), *args], capture_output=True, text=True, check=False)
        return proc, json.loads(proc.stdout.strip())

    def test_thumbnail_rgba_and_truncated_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            rgb_p = td_p / "ok.png"
            rgba_p = td_p / "rgba.png"
            trunc_p = td_p / "trunc.png"
            _make_rgb_png(rgb_p)
            _make_rgb_png(rgba_p, rgba=True)
            _make_rgb_png(trunc_p, truncate=True)

            p_ok, r_ok = self.run_cli("thumbnail-check", "--file", str(rgb_p), "--strict")
            self.assertEqual(p_ok.returncode, 0, r_ok)

            p_rgba, r_rgba = self.run_cli("thumbnail-check", "--file", str(rgba_p), "--strict")
            self.assertEqual(p_rgba.returncode, 1)
            self.assertIn("thumbnail_not_rgb", {e["code"] for e in r_rgba["errors"]})

            p_tr, r_tr = self.run_cli("thumbnail-check", "--file", str(trunc_p), "--strict")
            self.assertEqual(p_tr.returncode, 1)
            self.assertTrue({e["code"] for e in r_tr["errors"]} & {"thumbnail_truncated", "thumbnail_decode"})

    def test_build_contract_edges_sorted_tags_and_no_payload_collision(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            cfg_p = td_p / "cfg.json"
            cfg_p.write_text(json.dumps({
                "profiles": {"smoke-test": {"channel_id": "UCxxxxxxxxxxxxxxxxxxxxxx", "privacyStatus": "public"}}
            }), encoding="utf-8")

            vid = td_p / "delivery.mp4"
            subprocess.run(
                ["ffmpeg", "-y", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "color=c=0x172e45:s=1920x1080:r=30:d=40", "-f", "lavfi", "-i", "aevalsrc=0.1*sin(2*PI*440*t)|0.1*sin(2*PI*440*t):s=48000:d=40", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(vid)],
                check=True, capture_output=True,
            )
            thumb = td_p / "thumb.png"
            _make_rgb_png(thumb)
            srt = td_p / "s.srt"
            srt.write_text("1\n00:00:01,000 --> 00:00:03,000\n测试字幕\n", encoding="utf-8")
            read = td_p / "r.md"
            read.write_text("完整阅读稿正文。\n", encoding="utf-8")
            creds = td_p / "c.txt"
            creds.write_text("Original narration | example_author | self-produced | All rights reserved | n/a\n", encoding="utf-8")

            inp = json.loads(EXAMPLE_IN.read_text(encoding="utf-8"))
            inp["tags"] = ["zeta", "alpha", "zeta", "beta"]

            inp_p = td_p / "inp.json"
            inp_p.write_text(json.dumps(inp), encoding="utf-8")
            pkg = td_p / "package"
            asm_out = td_p / "assemble_input.json"

            proc, rep = self.run_cli(
                "build", "--input", str(inp_p), "--video", str(vid), "--srt", str(srt),
                "--reading", str(read), "--credits", str(creds), "--thumbnail", str(thumb),
                "--profile", "smoke-test", "--config", str(cfg_p),
                "--package-dir", str(pkg), "--assemble-input-out", str(asm_out),
            )
            self.assertEqual(proc.returncode, 0, rep)
            # Config privacy escalation ignored with warning
            self.assertIn("config_cannot_escalate", {w["code"] for w in rep["warnings"]})
            # package/ must NOT contain youtube_payload.json before assemble.py runs
            self.assertFalse((pkg / "youtube_payload.json").exists())
            self.assertEqual((pkg / "delivery.mp4").stat().st_nlink, 1)

            asm = json.loads(asm_out.read_text(encoding="utf-8"))
            self.assertEqual(asm["snippet"]["tags"], ["alpha", "beta", "zeta"])
            self.assertEqual(asm["status"]["privacyStatus"], "private")

            # Show notes containing stray timestamp must fail
            inp_bad = dict(inp)
            inp_bad["show_notes"] = "Walkthrough notes.\n12:30 Live Q&A begins."
            bad_p = td_p / "bad_inp.json"
            bad_p.write_text(json.dumps(inp_bad), encoding="utf-8")
            pkg2 = td_p / "package2"
            proc_bad, rep_bad = self.run_cli(
                "build", "--input", str(bad_p), "--video", str(vid), "--srt", str(srt),
                "--reading", str(read), "--credits", str(creds), "--thumbnail", str(thumb),
                "--profile", "smoke-test", "--config", str(cfg_p),
                "--package-dir", str(pkg2), "--assemble-input-out", str(td_p / "asm2.json"),
            )
            self.assertEqual(proc_bad.returncode, 1)
            self.assertIn("description_extra_timestamp", {e["code"] for e in rep_bad["errors"]})

            # Non-empty package dir fails
            proc_ne, rep_ne = self.run_cli(
                "build", "--input", str(inp_p), "--video", str(vid), "--srt", str(srt),
                "--reading", str(read), "--credits", str(creds), "--thumbnail", str(thumb),
                "--profile", "smoke-test", "--config", str(cfg_p),
                "--package-dir", str(pkg), "--assemble-input-out", str(td_p / "asm3.json"),
            )
            self.assertEqual(proc_ne.returncode, 2)
            self.assertEqual(rep_ne["errors"][0]["code"], "package_dir_not_empty")

            # Unsafe default_language traversal must fail exit 2
            inp_lang = dict(inp)
            inp_lang["default_language"] = "../escape"
            lang_p = td_p / "bad_lang.json"
            lang_p.write_text(json.dumps(inp_lang), encoding="utf-8")
            proc_l, rep_l = self.run_cli(
                "build", "--input", str(lang_p), "--video", str(vid), "--srt", str(srt),
                "--reading", str(read), "--credits", str(creds), "--thumbnail", str(thumb),
                "--profile", "smoke-test", "--config", str(cfg_p),
                "--package-dir", str(td_p / "pkg_lang"), "--assemble-input-out", str(td_p / "asm_lang.json"),
            )
            self.assertEqual(proc_l.returncode, 2)
            self.assertEqual(rep_l["errors"][0]["code"], "invalid_language_tag")

            # Missing explicit rights must fail exit 2
            inp_nor = dict(inp)
            inp_nor.pop("rights", None)
            nor_p = td_p / "no_rights.json"
            nor_p.write_text(json.dumps(inp_nor), encoding="utf-8")
            proc_r, rep_r = self.run_cli(
                "build", "--input", str(nor_p), "--video", str(vid), "--srt", str(srt),
                "--reading", str(read), "--credits", str(creds), "--thumbnail", str(thumb),
                "--profile", "smoke-test", "--config", str(cfg_p),
                "--package-dir", str(td_p / "pkg_nor"), "--assemble-input-out", str(td_p / "asm_nor.json"),
            )
            self.assertEqual(proc_r.returncode, 2)
            self.assertEqual(rep_r["errors"][0]["code"], "missing_explicit_rights")

    def test_update_payload_tag_order_noop(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            base = td_p / "readback.json"
            base.write_text(json.dumps({
                "id": "vid123",
                "snippet": {"title": "T", "description": "D", "categoryId": "22", "defaultLanguage": "zh-Hans", "tags": ["a", "b"]},
                "status": {"privacyStatus": "private", "embeddable": True, "license": "youtube", "publicStatsViewable": True, "containsSyntheticMedia": False},
            }), encoding="utf-8")
            new_p = td_p / "new.json"
            new_p.write_text(json.dumps({
                "snippet": {"title": "T", "description": "D", "tags": ["b", "a"]},
                "status": {"privacyStatus": "private"},
            }), encoding="utf-8")
            out_p = td_p / "upd.json"
            proc, rep = self.run_cli("update-payload", "--baseline", str(base), "--new", str(new_p), "--out", str(out_p))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertTrue(rep["metrics"]["noop"])

            # Toggling containsSyntheticMedia when omitted from baseline AND changing embeddable must work without KeyError
            base_omit = td_p / "readback_omit.json"
            base_omit.write_text(json.dumps({
                "id": "vid123",
                "snippet": {"title": "T", "description": "D", "categoryId": "22", "defaultLanguage": "zh-Hans", "tags": ["a", "b"]},
                "status": {"privacyStatus": "private", "embeddable": True, "license": "youtube", "publicStatsViewable": True},
            }), encoding="utf-8")
            new_syn = td_p / "new_syn.json"
            new_syn.write_text(json.dumps({
                "snippet": {"title": "T", "description": "D", "tags": ["a", "b"]},
                "status": {"privacyStatus": "private", "containsSyntheticMedia": True, "embeddable": False},
            }), encoding="utf-8")
            proc_s, rep_s = self.run_cli("update-payload", "--baseline", str(base_omit), "--new", str(new_syn), "--out", str(td_p / "upd_syn.json"))
            self.assertEqual(proc_s.returncode, 0, rep_s)
            self.assertFalse(rep_s["metrics"]["noop"])
            self.assertIn("status.containsSyntheticMedia", rep_s["metrics"]["changed_fields"])
            self.assertIn("status.embeddable", rep_s["metrics"]["changed_fields"])


if __name__ == "__main__":
    unittest.main()
