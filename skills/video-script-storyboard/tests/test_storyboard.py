#!/usr/bin/env python3
"""Unit tests for video-script-storyboard."""

from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPT = SKILL_ROOT / "scripts" / "storyboard.py"
FIXTURES = SKILL_ROOT / "tests" / "fixtures"


class StoryboardTests(unittest.TestCase):
    def run_cli(self, *args: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        proc = subprocess.run(
            [sys.executable, str(SCRIPT), *args],
            capture_output=True,
            text=True,
            check=False,
        )
        return proc, json.loads(proc.stdout.strip())

    def test_valid_lint_gate1_render_and_export(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_path = Path(td)
            proc, rep = self.run_cli("lint", "--storyboard", str(FIXTURES / "storyboard.valid.json"))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertTrue(rep["ok"])

            proc, rep = self.run_cli("gate1", "--storyboard", str(FIXTURES / "storyboard.valid.json"))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertGreaterEqual(rep["metrics"]["visual_transitions"], 2)

            md_out = td_path / "script.md"
            proc, rep = self.run_cli("render-md", "--storyboard", str(FIXTURES / "storyboard.valid.json"), "--out", str(md_out))
            self.assertEqual(proc.returncode, 0, rep)
            text = md_out.read_text(encoding="utf-8")
            self.assertIn("OBS Scene Rhythm", text)
            self.assertIn("1 -> 2 -> 3", text)

            broll_out = td_path / "broll_plan.json"
            proc, rep = self.run_cli("export-broll", "--storyboard", str(FIXTURES / "storyboard.valid.json"), "--out", str(broll_out))
            self.assertEqual(proc.returncode, 0, rep)
            plan = json.loads(broll_out.read_text(encoding="utf-8"))
            self.assertEqual(len(plan["slices"]), 3)
            self.assertTrue(all(s["first_30s"] for s in plan["slices"]))

    def test_gate1_insufficient_transitions_fails(self) -> None:
        proc, rep = self.run_cli("gate1", "--storyboard", str(FIXTURES / "storyboard.gate1_fail.json"))
        self.assertEqual(proc.returncode, 1)
        codes = {e["code"] for e in rep["errors"]}
        self.assertIn("gate1_insufficient_transitions", codes)

    def test_unsourced_fact_and_missing_priority_fail(self) -> None:
        proc, rep = self.run_cli("lint", "--storyboard", str(FIXTURES / "storyboard.fact_unsourced.json"))
        self.assertEqual(proc.returncode, 1)
        codes = {e["code"] for e in rep["errors"]}
        self.assertIn("fact_without_source", codes)
        self.assertIn("motion_priority_missing", codes)

    def test_init_no_overwrite(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            out_dir = Path(td) / "ep"
            proc, _ = self.run_cli("init", "--episode-key", "ep01-test", "--title", "Ep01 Test", "--out", str(out_dir))
            self.assertEqual(proc.returncode, 0)
            proc2, rep2 = self.run_cli("init", "--episode-key", "ep01-test", "--title", "Ep01 Test", "--out", str(out_dir))
            self.assertEqual(proc2.returncode, 2)
            self.assertEqual(rep2["errors"][0]["code"], "target_exists")


if __name__ == "__main__":
    unittest.main()
