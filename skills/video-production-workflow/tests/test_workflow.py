#!/usr/bin/env python3
"""Unit tests for video-production-workflow (startup, DAG, run, /learn flywheel, privacy scan, vskit parity)."""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = SKILL_ROOT / "scripts"


class WorkflowTests(unittest.TestCase):
    def run_py(self, name: str, *args: str) -> tuple[subprocess.CompletedProcess[str], dict]:
        proc = subprocess.run([sys.executable, str(SCRIPTS / name), *args], capture_output=True, text=True, check=False)
        return proc, json.loads(proc.stdout.strip())

    def test_vskit_byte_parity_across_present_siblings(self) -> None:
        sr = SKILL_ROOT.parent
        base = (SCRIPTS / "vskit.py").read_bytes()
        for sib in (
            "video-script-storyboard",
            "video-edit-color",
            "video-animation-broll",
            "video-audio-mastering",
            "video-transcription",
            "video-enrichment",
        ):
            p = sr / sib / "scripts" / "vskit.py"
            if p.is_file():
                self.assertEqual(p.read_bytes(), base, f"vskit.py drift in {sib}")

    def test_startup_setup_and_offline_check(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            cfg = td_p / "config.json"
            proc, rep = self.run_py("startup.py", "setup", "--non-interactive", "--out", str(cfg))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertEqual(oct(cfg.stat().st_mode & 0o777), "0o600")

            proc2, rep2 = self.run_py("startup.py", "check", "--offline", "--config", str(cfg), "--profile", "smoke-test")
            self.assertEqual(proc2.returncode, 0, rep2)
            self.assertTrue(rep2["metrics"]["vskit_parity"])

    def test_dag_enrichment_vs_mastering_vs_grading(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            run_dir = td_p / "run"
            for sub in ("01_raw", "02_script", "03_pass1", "03_pass2", "04_rough_cut", "05_color_grade", "06_broll", "06_composited", "07_audio", "08_enrichment", "09_release/package"):
                (run_dir / sub).mkdir(parents=True, exist_ok=True)
            (run_dir / "08_enrichment/enrichment_input.json").write_text('{"v":1}', encoding="utf-8")
            (run_dir / "05_color_grade/grade_policy.json").write_text('{"g":1}', encoding="utf-8")
            (run_dir / "07_audio/mastering_policy.json").write_text('{"m":1}', encoding="utf-8")

            l1 = td_p / "l1.json"
            l2 = td_p / "l2.json"
            l3 = td_p / "l3.json"
            self.run_py("dag.py", "lock", "--run-dir", str(run_dir), "--out", str(l1))

            # Change grade_policy -> pass2_raw NOT invalidated
            (run_dir / "05_color_grade/grade_policy.json").write_text('{"g":2}', encoding="utf-8")
            self.run_py("dag.py", "lock", "--run-dir", str(run_dir), "--out", str(l2))
            _, p1 = self.run_py("dag.py", "plan", "--previous", str(l1), "--current", str(l2), "--out", str(td_p / "p1.json"))
            self.assertIn("graded_video", p1["metrics"]["invalidated_nodes"])
            self.assertNotIn("pass2_raw", p1["metrics"]["invalidated_nodes"])

            # Change mastering_policy -> pass2_raw IS invalidated
            (run_dir / "07_audio/mastering_policy.json").write_text('{"m":2}', encoding="utf-8")
            self.run_py("dag.py", "lock", "--run-dir", str(run_dir), "--out", str(l3))
            _, p2 = self.run_py("dag.py", "plan", "--previous", str(l2), "--current", str(l3), "--out", str(td_p / "p2.json"))
            self.assertIn("pass2_raw", p2["metrics"]["invalidated_nodes"])

            # Replacing referenced raw media under unchanged takes.json must invalidate raw_takes & rough_cut
            media_p = td_p / "outside_take.mp4"
            media_p.write_bytes(b"take-v1")
            (run_dir / "01_raw/takes.json").write_text(json.dumps({"schema": "video-takes/1", "takes": [{"id": "t1", "file": str(media_p)}]}), encoding="utf-8")
            l4 = td_p / "l4.json"
            l5 = td_p / "l5.json"
            self.run_py("dag.py", "lock", "--run-dir", str(run_dir), "--out", str(l4))
            media_p.write_bytes(b"take-v2-changed")
            self.run_py("dag.py", "lock", "--run-dir", str(run_dir), "--out", str(l5))
            _, p3 = self.run_py("dag.py", "plan", "--previous", str(l4), "--current", str(l5), "--out", str(td_p / "p3.json"))
            self.assertIn("raw_takes", p3["metrics"]["changed_roots"])
            self.assertIn("rough_cut", p3["metrics"]["invalidated_nodes"])

    def test_learn_flywheel_containment_and_referee_block(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            run_dir = td_p / "run"
            run_dir.mkdir()
            (run_dir / "bad_rep.json").write_text(json.dumps({
                "schema": "video-skills.report/1",
                "skill": "video-release-contract",
                "command": "validate",
                "ok": False,
                "errors": [{"code": "loudness_or_true_peak", "detail": "Request to relax gate tolerance"}],
                "warnings": [],
                "digest": "abc123",
            }), encoding="utf-8")
            corr = td_p / "corr.jsonl"
            corr.write_text(json.dumps({"code": "relax_contract", "target_skill": "video-release-contract", "what": "relax limit", "suggested_change": "bypass gate"}) + "\n", encoding="utf-8")

            # Output outside run_dir, inside skills root, or --report/--dry-run outside boundary must be refused
            proc_bad, rep_bad = self.run_py("learn_flywheel.py", "propose", "--run-dir", str(run_dir), "--skills-root", str(SKILL_ROOT.parent), "--out-dir", str(SKILL_ROOT / "tmp_out"))
            self.assertEqual(proc_bad.returncode, 2)
            self.assertEqual(rep_bad["errors"][0]["code"], "forbidden_output_dir")

            proc_esc, rep_esc = self.run_py("learn_flywheel.py", "scan", "--run-dir", str(run_dir), "--skills-root", str(SKILL_ROOT.parent), "--out-dir", str(td_p / "escaped_out"))
            self.assertEqual(proc_esc.returncode, 2)
            self.assertEqual(rep_esc["errors"][0]["code"], "forbidden_output_dir")

            out_dir = run_dir / "learn"
            dry_ext_rep = td_p / "outside_dry_rep.json"
            proc_dry_rep, rep_dry_rep = self.run_py("learn_flywheel.py", "scan", "--run-dir", str(run_dir), "--skills-root", str(SKILL_ROOT.parent), "--out-dir", str(out_dir), "--report", str(dry_ext_rep), "--dry-run")
            self.assertEqual(proc_dry_rep.returncode, 2)
            self.assertEqual(rep_dry_rep["errors"][0]["code"], "forbidden_output_dir")
            self.assertFalse(dry_ext_rep.exists())

            proc_bad_rep, rep_bad_rep = self.run_py("learn_flywheel.py", "propose", "--run-dir", str(run_dir), "--skills-root", str(SKILL_ROOT.parent), "--out-dir", str(out_dir), "--report", str(SKILL_ROOT / "bad_rep.json"))
            self.assertEqual(proc_bad_rep.returncode, 2)
            self.assertEqual(rep_bad_rep["errors"][0]["code"], "forbidden_output_dir")

            proc_ok, rep_ok = self.run_py("learn_flywheel.py", "propose", "--run-dir", str(run_dir), "--corrections", str(corr), "--skills-root", str(SKILL_ROOT.parent), "--out-dir", str(out_dir))
            self.assertEqual(proc_ok.returncode, 0, rep_ok)
            frep = json.loads((out_dir / "flywheel_report.json").read_text(encoding="utf-8"))
            self.assertEqual(frep["applied_changes"], [])
            self.assertTrue(all(p["status"] == "blocked_out_of_scope" for p in frep["proposals"]))

            sym_ledger = out_dir / "ledger_link.jsonl"
            sym_ledger.symlink_to(SKILL_ROOT / "escaped_ledger.jsonl")
            proc_bad_sym, rep_bad_sym = self.run_py(
                "learn_flywheel.py", "record-decision",
                "--flywheel-report", str(out_dir / "flywheel_report.json"),
                "--proposal", frep["proposals"][0]["id"],
                "--decision", "reject", "--by", "operator",
                "--skills-root", str(SKILL_ROOT.parent),
                "--ledger", str(sym_ledger),
            )
            self.assertEqual(proc_bad_sym.returncode, 2)
            self.assertIn(rep_bad_sym["errors"][0]["code"], ("forbidden_output_symlink", "forbidden_output_dir"))

    def test_privacy_scan_catches_leaks_and_passes_clean_tree(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            sk = td_p / "demo-skill"
            sk.mkdir()
            (sk / "SKILL.md").write_text("---\nname: demo-skill\ndescription: clean\n---\n", encoding="utf-8")
            proc_ok, rep_ok = self.run_py("privacy_scan.py", "--skill-dir", str(sk), "--strict")
            self.assertEqual(proc_ok.returncode, 0, rep_ok)

            (sk / "bad.txt").write_text(f"contact private_user{'@'}gmail.com at {'/Users'}/alice/docs\n", encoding="utf-8")
            proc_fail, rep_fail = self.run_py("privacy_scan.py", "--skill-dir", str(sk), "--strict")
            self.assertEqual(proc_fail.returncode, 1)
            codes = {e["code"] for e in rep_fail["errors"]}
            self.assertIn("real_email", codes)
            self.assertIn("workstation_home_path", codes)

    def test_run_status_and_resume_with_failed_stage_recovery(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            run_dir = td_p / "ep_run"
            (run_dir / "02_script").mkdir(parents=True)
            proc, rep = self.run_py("run.py", "status", "--run-dir", str(run_dir))
            self.assertEqual(proc.returncode, 0, rep)
            self.assertEqual(rep["metrics"]["next_stage"], "01-storyboard")

            # Use real sibling storyboard CLI when present, otherwise a tiny standalone stub so tests remain portable
            sib_root = SKILL_ROOT.parent
            if not (sib_root / "video-script-storyboard/scripts/storyboard.py").is_file():
                sib_root = td_p / "mock_skills"
                stub_dir = sib_root / "video-script-storyboard/scripts"
                stub_dir.mkdir(parents=True)
                (stub_dir / "storyboard.py").write_text(
                    "import json, sys\nfrom pathlib import Path\n"
                    "sb = Path(sys.argv[sys.argv.index('--storyboard')+1])\n"
                    "rep = Path(sys.argv[sys.argv.index('--report')+1])\n"
                    "ok = json.loads(sb.read_text()).get('schema') == 'video-storyboard/1'\n"
                    "rep.write_text(json.dumps({'digest':'stub'}))\n"
                    "sys.exit(0 if ok else 1)\n",
                    encoding="utf-8",
                )

            # Test stage failure then fix & stage pass
            (run_dir / "02_script/storyboard.json").write_text('{"schema":"bad"}', encoding="utf-8")
            proc_f, _ = self.run_py("run.py", "stage", "01-storyboard", "--run-dir", str(run_dir), "--skills-root", str(sib_root))
            self.assertNotEqual(proc_f.returncode, 0)
            shutil.copy2(SKILL_ROOT / "references/smoke-storyboard.json", run_dir / "02_script/storyboard.json")
            proc_p, rep_p = self.run_py("run.py", "stage", "01-storyboard", "--run-dir", str(run_dir), "--skills-root", str(sib_root))
            self.assertEqual(proc_p.returncode, 0, rep_p)
            wf = json.loads((run_dir / "workflow_run.json").read_text(encoding="utf-8"))
            self.assertEqual(wf["stages"][-1]["attempt"], 2)

            # All stages previously completed: resume MUST still detect DAG upstream invalidation and re-run invalidated stages
            rd2 = td_p / "ep_dag_resume"
            (rd2 / "08_enrichment").mkdir(parents=True)
            enr_in = rd2 / "08_enrichment/enrichment_input.json"
            enr_in.write_text('{"v":1}', encoding="utf-8")
            stub_enr_dir = td_p / "mock_enr/video-enrichment/scripts"
            stub_enr_dir.mkdir(parents=True)
            (stub_enr_dir / "enrich.py").write_text(
                "import json, sys\nfrom pathlib import Path\n"
                "rep = Path(sys.argv[sys.argv.index('--report')+1])\n"
                "rep.parent.mkdir(parents=True, exist_ok=True)\n"
                "rep.write_text(json.dumps({'digest':'stub-enr'}))\n",
                encoding="utf-8",
            )
            all_stages = ("01-storyboard","03-pass1","04-roughcut-plan","04-roughcut-render","05-grade-analyze","05-grade-apply","06-broll-validate","06-broll-composite","07-credits","07-master","07-mux","07-verify","03b-pass2","03b-normalize","08-enrich")
            (rd2 / "workflow_run.json").write_text(json.dumps({
                "schema": "video-workflow-run/1", "episode_key": "ep_dag_resume", "profile": "smoke-test",
                "stages": [{"stage": st, "skill": "stub", "exit_code": 0, "attempt": 1} for st in all_stages],
            }), encoding="utf-8")
            self.run_py("dag.py", "lock", "--run-dir", str(rd2), "--out", str(rd2 / "artifact-lock.json"))
            enr_in.write_text('{"v":2}', encoding="utf-8")
            # First rerun of invalidated 08-enrich fails -> next resume MUST still retry 08-enrich (never mask by attempt 1)
            (stub_enr_dir / "enrich.py").write_text("import sys\nsys.exit(1)\n", encoding="utf-8")
            proc_fail2, _ = self.run_py("run.py", "resume", "--run-dir", str(rd2), "--skills-root", str(td_p / "mock_enr"))
            self.assertEqual(proc_fail2.returncode, 1)

            (stub_enr_dir / "enrich.py").write_text(
                "import json, sys\nfrom pathlib import Path\n"
                "rep = Path(sys.argv[sys.argv.index('--report')+1])\n"
                "rep.parent.mkdir(parents=True, exist_ok=True)\n"
                "rep.write_text(json.dumps({'digest':'stub-enr'}))\n",
                encoding="utf-8",
            )
            proc_res, rep_res = self.run_py("run.py", "resume", "--run-dir", str(rd2), "--skills-root", str(td_p / "mock_enr"))
            self.assertEqual(proc_res.returncode, 0, rep_res)
            self.assertIn("08-enrich", rep_res["metrics"]["ran_stages"])


if __name__ == "__main__":
    unittest.main()
