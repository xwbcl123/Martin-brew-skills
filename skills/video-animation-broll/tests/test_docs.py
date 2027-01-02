#!/usr/bin/env python3
"""Every documented script command uses only options the script accepts. Behaviour, not source text."""
import os, re, shlex, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

SKILL = Path(__file__).resolve().parents[1]
NODE = shutil.which("node")
REJECTED = ("unknown option", "unrecognized arguments", "the following arguments are required", "invalid choice")


def documented():
    """(file, script, args) for each command in inline code or a fenced block."""
    for md in [SKILL / "SKILL.md", *sorted((SKILL / "references").glob("*.md"))]:
        text = md.read_text(encoding="utf-8")
        fenced = [line for block in re.findall(r"^```[a-z]*\n(.*?)^```", text, re.S | re.M) for line in block.splitlines()]
        inline = re.findall(r"`([^`\n]+)`", re.sub(r"^```.*?^```", "", text, flags=re.S | re.M))
        for cmd in fenced + inline:
            m = re.search(r"scripts/([\w]+\.(?:mjs|py|sh))(.*)", cmd)
            if m and "--" in m.group(2):
                args = shlex.split(m.group(2).replace("[", " ").replace("]", " "), comments=True)
                # never run a command that can spend money: parse it without --execute
                yield md.name, m.group(1), [a for a in args if a != "--execute"]


def run(script, args):
    runner = {"mjs": [NODE], "py": [sys.executable], "sh": ["bash"]}[script.rsplit(".", 1)[1]]
    # empty cwd and a bare PATH: input files are missing, and nothing external (gflow) can start
    env = {**os.environ, "PATH": os.pathsep.join(filter(None, [NODE and str(Path(NODE).parent), "/usr/bin", "/bin"])),
           "PYTHONDONTWRITEBYTECODE": "1"}
    if script == "broll.py":
        env["PATH"] = "/usr/bin:/bin"
    with tempfile.TemporaryDirectory() as d:
        p = subprocess.run([*runner, str(SKILL / "scripts" / script), *args], cwd=d, env=env, capture_output=True, text=True, timeout=60)
    return p


def usable(script):
    if script.endswith(".py"):
        if script in ("broll.py",):
            return True
        try:
            import numpy, PIL  # noqa: F401
            return True
        except ImportError:
            return False
    return bool(NODE)


class DocCommandTests(unittest.TestCase):
    def test_documented_commands_are_accepted(self):
        commands = list(documented())
        self.assertGreater(len(commands), 8, "extraction found too little to mean anything")
        for md, script, args in commands:
            if not usable(script):
                continue
            with self.subTest(file=md, command=f"{script} {' '.join(args)}"):
                err = run(script, args).stderr
                self.assertFalse([r for r in REJECTED if r in err], err[-600:])

    @unittest.skipUnless(NODE, "node not installed")
    def test_node_scripts_reject_unknown_options(self):
        for script in ("render.mjs", "render_hero_still.mjs", "export.mjs", "export_for_filmora.sh", "lint_scene.mjs"):
            with self.subTest(script=script):
                p = run(script, ["--no-such-option", "x"])
                self.assertEqual(p.returncode, 2, p.stderr[-600:])
                self.assertIn("unknown option", p.stderr)


if __name__ == "__main__":
    unittest.main()
