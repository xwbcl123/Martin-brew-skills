import json
from pathlib import Path
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import blog_writer_herdr as herdr


class TestBloggerWriter(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.workspace = self.root / "writer"
        (self.workspace / "jobs").mkdir(parents=True)
        self.state = self.root / "state"
        self.state.mkdir(mode=0o700)
        self.bound = dict(core="test-core", pid=42, address="t1", created_ms=13, identity="test")
        config = self.root / "writer.json"
        herdr.write_json(config, dict(workspace=str(self.workspace), state=str(self.state),
                                      model="gemini-4-neon-high", seat=self.bound))
        config.chmod(0o600)
        self.writer = herdr.Writer(config)
        self.seat = dict(self.bound, turn=1, status="done")
        self.seat_mock = self.patch("seat", return_value=self.seat)
        self.controller = self.patch("controller", return_value="context-sha")
        brief = self.root / "brief.md"
        brief.write_text("Synthetic source material.")
        self.args = SimpleNamespace(run="r-000000000001", stage="draft", base_revision=0,
                                    context_id="abc", request="source:7", prompt_file=brief,
                                    writer=self.writer.name)
        response = dict(started=True, status="done", turn=1)
        self.hc = self.patch("hc", return_value=subprocess.CompletedProcess([], 0, json.dumps(response), ""))

    def patch(self, name, **kwargs):
        patcher = patch.object(self.writer, name, **kwargs)
        self.addCleanup(patcher.stop)
        return patcher.start()

    def result(self, job):
        folder = self.workspace / "jobs" / job
        entry = herdr.object_file(self.writer.ledger(job))
        expected = entry["expected"]
        herdr.write_json(folder / "consumed.json", expected)
        herdr.write_json(folder / "result.json", dict(expected, status="done", candidate="candidate.md",
                                                     editor_note="editor-note.md"))
        (folder / "candidate.md").write_text("Draft")
        (folder / "editor-note.md").write_text("Grounded in fixture.")
        self.seat_mock.return_value = dict(self.seat, turn=2)
        return folder

    def test_completed_turn_sends_once_and_collects_once(self):
        submit = self.writer.submit(self.args)
        self.assertEqual(self.writer.submit(self.args), submit)
        self.assertEqual(self.hc.call_count, 1)
        self.assertNotIn("--force", self.hc.call_args.args)
        self.assertNotIn("--if", self.hc.call_args.args)
        self.result(submit["job_id"])
        received = self.writer.collect(submit["job_id"])
        self.assertEqual(received["state"], "received")
        self.assertEqual(self.writer.collect(submit["job_id"]), received)
        path = Path(received["receipt"]["candidate_path"])
        self.assertEqual(path.parent, self.state.resolve())
        path.write_text("Changed")
        with self.assertRaisesRegex(herdr.Refused, "accepted_candidate_changed"):
            self.writer.collect(submit["job_id"])

    def test_unknown_stops_replay_and_operator_takeover(self):
        self.hc.side_effect = subprocess.TimeoutExpired("hc", 70)
        first = self.writer.submit(self.args)
        self.assertEqual(first["state"], "delivery_unknown")
        self.assertEqual(self.writer.submit(self.args), first)
        self.assertEqual(self.hc.call_count, 1)
        self.args.request = "source:new"
        with self.assertRaisesRegex(herdr.Refused, "writer_has_unsettled_job"):
            self.writer.submit(self.args)
        with self.assertRaisesRegex(herdr.Refused, "writer_has_unsettled_job"):
            self.writer.manual("hold")

    def test_abandon_requires_same_finished_instance(self):
        self.hc.side_effect = subprocess.TimeoutExpired("hc", 70)
        job = self.writer.submit(self.args)["job_id"]
        with patch.object(self.writer, "json_call", side_effect=[
                {"core": {"id": self.bound["core"]}}, dict(self.bound, state="live")]):
            with self.assertRaisesRegex(herdr.Refused, "original_terminal_not_isolated"):
                self.writer.abandon(job)
        with patch.object(self.writer, "json_call", side_effect=[
                {"core": {"id": self.bound["core"]}}, dict(self.bound, state="finished")]):
            self.assertEqual(self.writer.abandon(job)["state"], "abandoned")

    def test_takeover_and_seat_change_fail_before_typing(self):
        self.writer.manual("hold")
        with self.assertRaisesRegex(herdr.Refused, "writer_manual_hold"):
            self.writer.submit(self.args)
        self.writer.manual("release")
        self.seat_mock.side_effect = [self.seat, dict(self.seat, turn=2)]
        with self.assertRaisesRegex(herdr.Refused, "seat_changed_before_send"):
            self.writer.submit(self.args)
        self.hc.assert_not_called()

    def test_stale_result_and_symlink_are_rejected(self):
        job = self.writer.submit(self.args)["job_id"]
        folder = self.result(job)
        candidate = folder / "candidate.md"
        candidate.unlink()
        candidate.symlink_to(folder / "editor-note.md")
        with self.assertRaisesRegex(herdr.Refused, "not_regular_file"):
            self.writer.collect(job)
        candidate.unlink()
        candidate.write_text("Still a fixture")
        self.controller.side_effect = herdr.Refused("stale_blog_revision")
        with self.assertRaisesRegex(herdr.Refused, "stale_blog_revision"):
            self.writer.collect(job)
        self.assertEqual(herdr.object_file(self.writer.ledger(job))["state"], "stale_result")


if __name__ == "__main__":
    unittest.main()
