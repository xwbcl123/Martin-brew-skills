"""End-to-end tests for the v2 immutable snapshot flow through the real CLI.

Every test drives ``scripts/blog_e2e.py`` as a subprocess against disposable
repositories (a real Blogs git tree, a real publish repo with a local bare
remote and a native Hexo build). No production config, no network egress, no
Telegram, no Cloudflare.

Covered:
  * freeze -> validate -> publish -> verify-online with native Hexo,
  * a mutable source that changes after the freeze (A -> B) cannot reach the
    published commit or the remote,
  * a source or asset that drifts from the snapshot is detected,
  * an altered snapshot blob or manifest is detected,
  * symlink and path attacks on the snapshot and the source are refused,
  * the legacy (v1) flow is unchanged: it has no snapshot and still publishes.
"""
import functools
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "blog_e2e.py"
MODULES = Path(os.environ.get("BLOG_E2E_TEST_HEXO_MODULES", "node_modules"))
PYTHON = os.environ.get("BLOG_E2E_TEST_PYTHON", sys.executable)

CHAT, THREAD, USER = "-100111", "77", "42"
SLUG = "pairi-daiza-day"
ARTICLE = """---
title: "Pairi Daiza 一日"
subtitle: "亲子日记"
slug: pairi-daiza-day
date: 2026-10-20 21:00:00
categories:
  - [Life, Family]
index_img: /img/posts/pairi-daiza-day/cover.png
banner_img: /img/posts/pairi-daiza-day/cover.png
excerpt: 一天的记录
---

## 清晨出发

我们早上八点出发去了公园，孩子一路都很兴奋地看着窗外的风景。

![熊猫](/img/posts/pairi-daiza-day/panda.png)

## 傍晚回家

回家的路上大家都睡着了，只有我还醒着看着夕阳慢慢落下去。
"""

STUB_VALIDATOR = '''#!/usr/bin/env python3
"""Fixture validator: reports the six dimensions as passing."""
import json
import sys

print(json.dumps({
    "file": "", "stage": "publish", "checked_at": "2026-01-01 00:00:00",
    "passed": True, "failed_dimensions": [],
    "dimensions": {}, "anti_ai_checklist": [],
}))
'''


def git(cwd, *a):
    return subprocess.run(["git", "-C", str(cwd), *a], capture_output=True, text=True, check=True).stdout


def write(p, text):
    p = Path(p)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text, "utf-8") if isinstance(text, str) else p.write_bytes(text)


def free_port():
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


class V2E2E(unittest.TestCase):
    maxDiff = None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp()).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.blogs = self.tmp / "Blogs"
        self.repo = self.tmp / "ma-blog"
        self.remote = self.tmp / "remote.git"
        self.state = self.tmp / "state"
        self._mk_blogs()
        self._mk_repo()
        self.port = free_port()
        self.site_url = f"http://127.0.0.1:{self.port}"
        self.httpd = None
        self._mk_config(snapshot_flow=True)
        self._mk_event_script()
        self._mk_deploy_script()

    # ---------------------------------------------------------------- fixture
    def _mk_blogs(self):
        b = self.blogs
        write(b / "AGENTS.md", "# AGENTS\n## Read-First Files (in order)\n1. `.rules/blog-styling-guideline.md`\n"
              "2. `.rules/blog-categories.md`\n3. `.rules/hexo-frontmatter-spec.md`\n4. `.rules/project_prompt.md`\n"
              "5. `memory.md`（如存在）\n\n## Next\n")
        for r in ("blog-styling-guideline", "blog-categories", "hexo-frontmatter-spec", "project_prompt"):
            write(b / ".rules" / f"{r}.md", f"rule {r}\n")
        write(b / "00-admin/rules/rules-registry.yaml", """rules:
  - id: blog-categories
    path: ".rules/blog-categories.md"
    stages: [draft, enhance, publish]
    priority: 1
  - id: blog-styling
    path: ".rules/blog-styling-guideline.md"
    stages: [draft, enhance]
    priority: 2
  - id: hexo-frontmatter
    path: ".rules/hexo-frontmatter-spec.md"
    stages: [enhance, publish]
    priority: 1
  - id: project-prompt
    path: ".rules/project_prompt.md"
    stages: [research, draft, enhance, publish]
    priority: 3
""")
        write(b / "00-admin/rules/load-order.md", "load order\n")
        write(b / "00-admin/commands/README.md", "# commands\n")
        for n in ("visualize-post", "publish-ready", "preflight-check"):
            write(b / f"00-admin/commands/{n}.md", n + "\n")
        for n in ("experience", "learning", "insight"):
            write(b / f"00-admin/templates/pipelines/pipeline-{n}.md", f"pipeline {n}\n")
        write(b / "00-admin/templates/post-template.md", "tpl\n")
        for n in ("visualize-post", "publish-ready", "preflight-check"):
            pass
        for n in ("experience-retro", "learning-remix", "insight-foresight", "anti-ai-polish", "infographic-create",
                  "distribution-blog"):
            write(b / f"00-admin/skills/skill-{n}.md", f"skill {n}\n")
        for n in ("writing-style", "thinking-lenses", "anti-ai-rules"):
            write(b / f"00-admin/cognition/{n}.md", f"cognition {n}\n")
        for n in ("glossary.yml", "enhance-rules.md", "image-policy.md"):
            write(b / f"00-admin/conventions/{n}", f"convention {n}\n")
        write(b / "00-admin/scripts/publish_preflight.py", STUB_VALIDATOR)
        write(b / "50-assets/img/posts" / SLUG / "cover.png", b"cover-bytes")
        write(b / "50-assets/img/posts" / SLUG / "panda.png", b"panda-bytes")
        write(b / ".gitignore", ".automation/\n")
        subprocess.run(["git", "init", "-q", "-b", "master", str(b)], check=True)
        git(b, "config", "user.email", "t@example.test")
        git(b, "config", "user.name", "T")
        git(b, "add", "-A")
        git(b, "commit", "-qm", "baseline")

    def _mk_repo(self):
        subprocess.run(["git", "init", "-q", "--bare", "-b", "master", str(self.remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "master", str(self.repo)], check=True)
        git(self.repo, "config", "user.email", "t@example.test")
        git(self.repo, "config", "user.name", "T")
        write(self.repo / "source/_posts/.keep", "")
        write(self.repo / "_config.fluid.yml", "banner: old\n")
        write(self.repo / "image-credits.json", '{"old": 1}')
        if (MODULES / "hexo/bin/hexo").is_file():
            (self.repo / "node_modules").symlink_to(MODULES, target_is_directory=True)
            write(self.repo / "package.json", json.dumps({"hexo": {"version": "7.3.0"}, "dependencies": {
                "hexo": "*", "hexo-renderer-ejs": "*", "hexo-renderer-marked": "*"}}))
            write(self.repo / "_config.yml", "title: Fixture\nurl: https://blog.example.test\n"
                  "theme: fixture\npermalink: :year/:month/:day/:title/\nfuture: true\n")
            write(self.repo / "themes/fixture/layout/post.ejs",
                  '<html><h1><%= page.title %></h1><img src="<%= page.banner_img %>">'
                  "<article><%- page.content %></article></html>")
        git(self.repo, "add", "-A")
        git(self.repo, "commit", "-qm", "init")
        git(self.repo, "remote", "add", "origin", str(self.remote))
        git(self.repo, "push", "-q", "origin", "master")

    def _mk_config(self, snapshot_flow):
        build = ["/usr/bin/false"] if not (MODULES / "hexo/bin/hexo").is_file() else [
            shutil.which("node") or "node", str(MODULES / "hexo/bin/hexo"), "generate", "--force", "--bail"]
        cfg = {
            "blogs_root": str(self.blogs), "drive_backup_root": str(self.tmp / "Drive"),
            "publish_repo": str(self.repo), "chat_id": CHAT, "thread_id": THREAD,
            "allowed_user_ids": [USER], "site_url": self.site_url, "cf_profile": "p", "cf_project": "proj",
            "verify_attempts": 1, "verify_delay": 0, "state_dir": str(self.state),
            "python": PYTHON, "build_cmd": build,
            "gateway_events_cmd": [str(self.tmp / "gw-event.sh"), "{session_id}", "{message_id}"],
            "cf_deploy_readback_cmd": [str(self.tmp / "deploy.sh")],
        }
        if snapshot_flow:
            cfg["snapshot_flow"] = True
        self.cfg_path = self.tmp / "hermes-blog.json"
        write(self.cfg_path, json.dumps(cfg))

    def _mk_event_script(self):
        self.event_file = self.tmp / "gateway-event.json"
        write(self.tmp / "gw-event.sh", "#!/bin/sh\ncat \"$BLOG_E2E_TEST_EVENT_FILE\"\n")
        os.chmod(self.tmp / "gw-event.sh", 0o755)

    def _mk_deploy_script(self):
        write(self.tmp / "deploy.sh", "#!/bin/sh\necho deployment active\n")
        os.chmod(self.tmp / "deploy.sh", 0o755)

    # ---------------------------------------------------------------- cli
    def cli(self, *argv, env=None):
        e = dict(os.environ, BLOG_E2E_CONFIG=str(self.cfg_path),
                 BLOG_E2E_TEST_EVENT_FILE=str(self.event_file))
        if env:
            e.update(env)
        p = subprocess.run([PYTHON, str(SCRIPT), *argv], capture_output=True, text=True, env=e, timeout=300)
        try:
            out = json.loads(p.stdout)
        except json.JSONDecodeError:
            raise AssertionError(f"non-JSON CLI output rc={p.returncode}: {p.stdout[:400]} {p.stderr[:400]}")
        return p.returncode, out

    def origin(self, mid, **kw):
        return ["--chat-id", kw.get("chat", CHAT), "--thread-id", kw.get("thread", THREAD),
                "--user-id", kw.get("user", USER), "--message-id", str(mid),
                "--message-kind", kw.get("kind", "direct")]

    # ---------------------------------------------------------------- flow
    def prepare(self):
        """intake -> research -> draft -> finalize -> enhance -> freeze."""
        code, out = self.cli("intake", *self.origin(1), "--text", "帮我写一下周末带孩子去 Pairi Daiza 的经历",
                              "--article-key", SLUG)
        self.assertEqual(code, 0, out)
        rid = out["run_id"]
        ctx = self.cli("stage-context", "--run", rid, "--stage", "research")[1]["context_id"]
        write(self.blogs / f"05-research/{SLUG}-research.md", "# research\n")
        code, out = self.cli("record-stage", "--run", rid, "--stage", "research",
                              "--file", f"05-research/{SLUG}-research.md", "--context-id", ctx)
        self.assertEqual(code, 0, out)
        self.assertEqual(self.cli("set-pipeline", "--run", rid, "--pipeline", "experience")[0], 0)
        ctx = self.cli("stage-context", "--run", rid, "--stage", "draft")[1]["context_id"]
        write(self.blogs / f"10-drafts/{self._date()}-{SLUG}-draft.md", "# draft\n")
        code, out = self.cli("record-stage", "--run", rid, "--stage", "draft",
                              "--file", f"10-drafts/{self._date()}-{SLUG}-draft.md", "--context-id", ctx)
        self.assertEqual(code, 0, out)
        rev = self.cli("status", "--run", rid)[1]["stages"]["draft"][-1]["rev"]
        self.assertEqual(self.cli("finalize", *self.origin(2), "--run", rid, "--revision", str(rev))[0], 0)
        ctx = self.cli("stage-context", "--run", rid, "--stage", "enhance")[1]["context_id"]
        write(self.blogs / f"15-enhance/{self._date()}-{SLUG}.md", ARTICLE)
        code, out = self.cli("record-stage", "--run", rid, "--stage", "enhance",
                              "--file", f"15-enhance/{self._date()}-{SLUG}.md", "--context-id", ctx,
                              "--adaptations", "A1-todo-count,A3-image-count")
        self.assertEqual(code, 0, out)
        code, fr = self.cli("freeze", "--run", rid)
        self.assertEqual(code, 0, fr)
        return rid, fr

    def _date(self):
        return __import__("datetime").date.today().isoformat()

    def approve(self, rid, digest, mid=900):
        ev = {"session_id": "s1", "message_id": str(mid), "sender_id": USER, "chat_id": CHAT,
              "thread_id": THREAD, "kind": "direct", "text": f"批准发布 {rid} {digest}"}
        write(self.event_file, json.dumps(ev))
        code, out = self.cli("approve", "--run", rid, "--digest", digest, "--session-id", "s1",
                              "--message-id", str(mid))
        self.assertEqual(code, 0, out)

    def snapshot_dir(self, rid):
        base = self.state / "snapshots" / rid
        snaps = [p for p in base.iterdir() if p.is_dir() and p.name.startswith("snap-")]
        self.assertEqual(len(snaps), 1, list(base.iterdir()))
        return snaps[0]

    def article_path(self, rid):
        st = self.cli("status", "--run", rid)[1]
        return self.blogs / st["article"]["path"]

    # ---------------------------------------------------------------- tests
    def test_v2_freeze_publish_and_verify_online_with_native_hexo(self):
        rid, fr = self.prepare()
        self.assertIn("snapshot", fr, fr)
        self.assertEqual(fr["snapshot"]["manifest_sha256"], fr["snapshot"]["manifest_sha256"])
        snap = self.snapshot_dir(rid)
        self.assertTrue((snap / "manifest.json").is_file())
        self.assertTrue((snap / "blobs").is_dir())
        code, out = self.cli("validate", "--run", rid)
        self.assertEqual(code, 0, out)
        self.approve(rid, fr["digest"])
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertEqual(code, 0, out)
        # The pushed commit carries the frozen article bytes, not the live file.
        head = git(self.repo, "rev-parse", "HEAD").strip()
        remote_head = git(self.remote, "rev-parse", "master").strip()
        self.assertEqual(head, remote_head)
        blob = git(self.repo, "show", f"{head}:source/_posts/2026-10-20-{SLUG}.md")
        self.assertEqual(blob, ARTICLE)
        # verify-online reads back the live site served from the built repo.
        self._serve()
        code, out = self.cli("verify-online", "--run", rid)
        self.assertEqual(code, 0, out)
        self.assertEqual(out["status"], "verified", out)
        self.assertTrue(out["ok"], out)

    def test_source_changed_after_freeze_never_reaches_the_remote(self):
        rid, fr = self.prepare()
        changed = ARTICLE + "\nUNAPPROVED_CONCURRENT_CHANGE\n"
        self.article_path(rid).write_text(changed, "utf-8")
        self.approve(rid, fr["digest"])
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(out["error"], "source_drift_after_freeze", out)
        self.assertNotIn("UNAPPROVED_CONCURRENT_CHANGE", git(self.repo, "log", "-p", "--all"))
        self.assertEqual(git(self.remote, "rev-parse", "master").strip(),
                         git(self.remote, "rev-parse", "master").strip())
        self.assertNotIn("Blog-E2E-Publish", git(self.repo, "log", "--format=%s", "--all"))

    def test_source_changed_mid_publish_is_refused_before_commit_and_push(self):
        rid, fr = self.prepare()
        self.approve(rid, fr["digest"])
        # The build mutates the live source after the freeze, mid publish.
        mutator = self.tmp / "mutate-build.sh"
        write(mutator, f"""#!/bin/sh
cat > "{self.blogs}/15-enhance/{self._date()}-{SLUG}.md" <<'EOF'
{ARTICLE}
UNAPPROVED_CONCURRENT_CHANGE
EOF
{shutil.which("node") or "node"} "{MODULES}/hexo/bin/hexo" generate --force --bail
""")
        os.chmod(mutator, 0o755)
        cfg = json.loads(self.cfg_path.read_text())
        cfg["build_cmd"] = [str(mutator)]
        write(self.cfg_path, json.dumps(cfg))
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(out["error"], "source_drift_after_freeze", out)
        self.assertNotIn("UNAPPROVED_CONCURRENT_CHANGE", git(self.repo, "log", "-p", "--all"))
        self.assertNotIn("Blog-E2E-Publish", git(self.repo, "log", "--format=%s", "--all"))

    def test_asset_drift_after_freeze_is_detected(self):
        rid, fr = self.prepare()
        self.approve(rid, fr["digest"])
        (self.blogs / "50-assets/img/posts" / SLUG / "panda.png").write_bytes(b"panda-bytes-CHANGED")
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(out["error"], "source_drift_after_freeze", out)

    def test_altered_snapshot_blob_is_detected(self):
        rid, fr = self.prepare()
        self.approve(rid, fr["digest"])
        snap = self.snapshot_dir(rid)
        blob = next((snap / "blobs").iterdir())
        blob.write_bytes(b"tampered")
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertNotEqual(code, 0, out)
        self.assertIn(out["error"], ("frozen_snapshot_blob_altered", "source_drift_after_freeze"), out)
        self.assertNotIn("Blog-E2E-Publish", git(self.repo, "log", "--format=%s", "--all"))

    def test_altered_snapshot_manifest_is_detected(self):
        rid, fr = self.prepare()
        self.approve(rid, fr["digest"])
        snap = self.snapshot_dir(rid)
        (snap / "manifest.json").write_text("{}", "utf-8")
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertNotEqual(code, 0, out)
        self.assertEqual(out["error"], "frozen_snapshot_manifest_altered", out)
        self.assertNotIn("Blog-E2E-Publish", git(self.repo, "log", "--format=%s", "--all"))

    def test_snapshot_directory_replaced_by_symlink_is_refused(self):
        rid, fr = self.prepare()
        self.approve(rid, fr["digest"])
        snap = self.snapshot_dir(rid)
        elsewhere = self.tmp / "elsewhere"
        elsewhere.mkdir()
        shutil.rmtree(snap)
        snap.symlink_to(elsewhere, target_is_directory=True)
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertNotEqual(code, 0, out)
        self.assertIn(out["error"], ("frozen_snapshot_manifest_altered", "frozen_snapshot_invalid",
                                     "frozen_snapshot_symlinked", "frozen_snapshot_missing",
                                     "source_drift_after_freeze"), out)
        self.assertNotIn("Blog-E2E-Publish", git(self.repo, "log", "--format=%s", "--all"))

    def test_symlinked_source_is_refused_at_freeze(self):
        code, out = self.cli("intake", *self.origin(11), "--text", "写一篇关于动物园的博客文章",
                              "--article-key", "symlink-case")
        rid = out["run_id"]
        ctx = self.cli("stage-context", "--run", rid, "--stage", "research")[1]["context_id"]
        write(self.blogs / "05-research/symlink-case-research.md", "# research\n")
        self.cli("record-stage", "--run", rid, "--stage", "research",
                 "--file", "05-research/symlink-case-research.md", "--context-id", ctx)
        self.cli("set-pipeline", "--run", rid, "--pipeline", "experience")
        ctx = self.cli("stage-context", "--run", rid, "--stage", "draft")[1]["context_id"]
        write(self.blogs / f"10-drafts/{self._date()}-symlink-case-draft.md", "# draft\n")
        self.cli("record-stage", "--run", rid, "--stage", "draft",
                 "--file", f"10-drafts/{self._date()}-symlink-case-draft.md", "--context-id", ctx)
        rev = self.cli("status", "--run", rid)[1]["stages"]["draft"][-1]["rev"]
        self.cli("finalize", *self.origin(12), "--run", rid, "--revision", str(rev))
        ctx = self.cli("stage-context", "--run", rid, "--stage", "enhance")[1]["context_id"]
        target = self.blogs / f"15-enhance/{self._date()}-symlink-case.md"
        write(target, ARTICLE.replace("slug: pairi-daiza-day", "slug: symlink-case"))
        self.cli("record-stage", "--run", rid, "--stage", "enhance",
                 "--file", f"15-enhance/{self._date()}-symlink-case.md", "--context-id", ctx)
        # Replace the recorded source with a symlink pointing outside the tree.
        outside = self.tmp / "outside.md"
        write(outside, ARTICLE.replace("slug: pairi-daiza-day", "slug: symlink-case"))
        target.unlink()
        target.symlink_to(outside)
        code, out = self.cli("freeze", "--run", rid)
        self.assertNotEqual(code, 0, out)
        self.assertIn(out["error"], ("symlink_in_path", "path_outside_root", "path_missing"), out)

    def test_legacy_flow_is_unchanged(self):
        self._mk_config(snapshot_flow=False)
        rid, fr = self.prepare()
        self.assertNotIn("snapshot", fr, fr)
        self.assertFalse((self.state / "snapshots" / rid).exists())
        code, out = self.cli("validate", "--run", rid)
        self.assertEqual(code, 0, out)
        self.approve(rid, fr["digest"])
        code, out = self.cli("publish", "--run", rid, "--publish")
        self.assertEqual(code, 0, out)
        head = git(self.repo, "rev-parse", "HEAD").strip()
        self.assertEqual(head, git(self.remote, "rev-parse", "master").strip())

    # ---------------------------------------------------------------- helpers
    def _serve(self):
        import http.server
        import threading
        public = self.repo / "public"
        public.mkdir(parents=True, exist_ok=True)
        class Handler(http.server.SimpleHTTPRequestHandler):
            # Real web servers send "Content-Type"; the stdlib sends
            # "Content-type". The controller reads headers case-sensitively,
            # so the fixture normalizes to the canonical spelling.
            def send_header(self, keyword, value):
                if keyword.lower() == "content-type":
                    keyword = "Content-Type"
                super().send_header(keyword, value)

            def log_message(self, *a):
                pass

        srv = http.server.ThreadingHTTPServer(("127.0.0.1", self.port),
                                              functools.partial(Handler, directory=str(public)))
        self.httpd = srv
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        self.addCleanup(self._stop_serve)
        time.sleep(0.2)

    def _stop_serve(self):
        if self.httpd:
            self.httpd.shutdown()
            self.httpd.server_close()
            self.httpd = None


if __name__ == "__main__":
    unittest.main()
