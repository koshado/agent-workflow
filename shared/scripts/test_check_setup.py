import contextlib
import io
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import check_setup as c


class CheckSetupTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name).resolve()
        self.claude = self.home / ".claude"
        self.claude.mkdir()

    def link(self, root, rest):
        links = {"skills/" + p.name: root / "shared/skills" / p.name for p in (c.REPO / "shared/skills").iterdir()}
        links.update({"agents/" + p.name: root / "claude/agents" / p.name for p in (c.REPO / "claude/agents").iterdir()})
        links.update(rest)
        for name, target in links.items():
            (self.claude / name).parent.mkdir(exist_ok=True)
            (self.claude / name).symlink_to(target)

    def set_up_pc(self):
        self.link(c.REPO, {"CLAUDE.md": c.REPO / "CLAUDE.md",
                           "hooks/handover_guard.py": c.REPO / "shared/hooks/handover_guard.py"})
        hook = [{"hooks": [{"type": "command", "command": "python3 handover_guard.py"}]}]
        (self.claude / "settings.json").write_text(json.dumps({"hooks": {"UserPromptSubmit": hook, "Stop": hook}}))
        c.apply_settings.apply(self.home, c.apply_settings.load(c.REPO / "claude"))

    def problems(self, **env):
        """Run the check in the test's home and return its FIX lines."""
        clean = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_REMOTE", "CLAUDE_CODE_SESSION_ID")}
        out = io.StringIO()
        with mock.patch.dict(os.environ, dict(clean, **env), clear=True), mock.patch.object(Path, "home", lambda: self.home):
            with contextlib.redirect_stdout(out):
                code = c.main()
        lines = [line for line in out.getvalue().splitlines() if line.startswith("FIX") and "misses" not in line]
        self.assertTrue(code == 1 or not lines)
        return lines

    def test_a_complete_pc_has_no_problem(self):
        self.set_up_pc()
        self.assertEqual(self.problems(), [])

    def test_a_missing_skill_a_foreign_link_and_old_settings_are_found(self):
        self.set_up_pc()
        (self.claude / "skills/gemini").unlink()
        (self.claude / "CLAUDE.md").unlink()
        (self.claude / "CLAUDE.md").write_text("mine")
        (self.claude / "settings.json").write_text("{}")
        found = "\n".join(self.problems())
        for text in ("skills/gemini is missing", "CLAUDE.md leads to", "settings are old", "handover hook is missing"):
            self.assertIn(text, found)

    def test_antigravity_is_checked_when_it_is_there(self):
        self.set_up_pc()
        (self.home / ".gemini").mkdir()
        self.assertIn("GEMINI.md is missing", "\n".join(self.problems()))

    def test_a_cloud_session_without_the_setup_script(self):
        self.assertIn("has not run here", self.problems(CLAUDE_CODE_REMOTE="true")[0])

    def test_a_cloud_session_and_its_guard(self):
        root = self.claude / "agent-md"
        for part in ("shared/skills", "claude/agents"):
            shutil.copytree(str(c.REPO / part), str(root / part))
        self.link(root, {})
        text = (c.REPO / "claude/cloud/settings.json").read_text().replace("@HOME@", str(self.home))
        (self.claude / "settings.json").write_text(text)
        cloud = {"CLAUDE_CODE_REMOTE": "true", "CLAUDE_CODE_SESSION_ID": "s1"}
        log = self.claude / "usage-guard.jsonl"
        log.write_text('{"session":"other","event":"guard loaded"}\n')
        self.assertEqual(len(self.problems(**cloud)), 1)
        log.write_text('{"session":"s1","event":"guard loaded"}\n')
        self.assertEqual(self.problems(**cloud), [])

    def run_check(self, **env):
        """Run the check in the test's home and return (exit_code, output_lines)."""
        clean = {k: v for k, v in os.environ.items() if k not in ("CLAUDE_CODE_REMOTE", "CLAUDE_CODE_SESSION_ID")}
        out = io.StringIO()
        with mock.patch.dict(os.environ, dict(clean, **env), clear=True), mock.patch.object(Path, "home", lambda: self.home):
            with contextlib.redirect_stdout(out):
                code = c.main()
        return code, out.getvalue().splitlines()

    def git(self, repo, *args, date=None):
        """Run git inside `repo` with an optional fixed commit date."""
        env = dict(os.environ)
        if date:
            env["GIT_AUTHOR_DATE"] = date
            env["GIT_COMMITTER_DATE"] = date
        subprocess.run(["git", "-C", str(repo)] + list(args), check=True, env=env,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def set_up_shallow_cloud(self, date="2026-04-10T12:00:00Z"):
        """Create a local remote repo and a depth-1 cloud copy cloned from it."""
        remote = self.home / "remote"
        remote.mkdir()
        self.git(remote, "init", "-q")
        self.git(remote, "symbolic-ref", "HEAD", "refs/heads/main")
        self.git(remote, "config", "user.name", "tester")
        self.git(remote, "config", "user.email", "tester@example.com")
        self.git(remote, "config", "commit.gpgsign", "false")
        for part in ("shared/skills", "claude/agents"):
            shutil.copytree(str(c.REPO / part), str(remote / part))
        self.git(remote, "add", ".")
        self.git(remote, "commit", "-q", "-m", "initial", date=date)
        root = self.claude / "agent-md"
        subprocess.run(["git", "clone", "-q", "--depth", "1", remote.as_uri(), str(root)],
                       check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        self.assertTrue((root / ".git" / "shallow").is_file())
        self.link(root, {})
        text = (c.REPO / "claude/cloud/settings.json").read_text(encoding="utf-8").replace("@HOME@", str(self.home))
        (self.claude / "settings.json").write_text(text, encoding="utf-8")
        return remote, root

    def test_an_older_shallow_cloud_copy_prints_one_note_not_a_fix(self):
        remote, root = self.set_up_shallow_cloud(date="2026-04-10T12:00:00Z")
        self.git(remote, "branch", "main-old")
        for n, day in ((1, "2026-04-11T12:00:00Z"), (2, "2026-04-12T12:00:00Z")):
            (remote / ("later%d.txt" % n)).write_text("newer\n", encoding="utf-8")
            self.git(remote, "add", "later%d.txt" % n)
            self.git(remote, "commit", "-q", "-m", "newer %d" % n, date=day)
        self.git(remote, "checkout", "-q", "main-old")
        code, lines = self.run_check(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(code, 0)
        self.assertIn("Set up correctly.", lines)
        self.assertEqual([line for line in lines if line.startswith("FIX")], [])
        notes = [line for line in lines if line.startswith("NOTE")]
        self.assertEqual(len(notes), 1)
        self.assertIn("2026-04-10", notes[0])
        self.assertIn("setup script", notes[0])
        self.assertIn("two days", notes[0])
        self.assertFalse((root / ".git" / "FETCH_HEAD").exists())

    def test_settings_are_compared_with_the_containers_own_copy(self):
        remote, root = self.set_up_shallow_cloud()
        own = root / "claude/cloud/settings.json"
        own.parent.mkdir(parents=True)
        own.write_text('{"env": {"A": "@HOME@/old"}}')
        for live, code in (('{"env": {"A": "%s/old"}}' % self.home, 0), ('{"env": {}}', 1)):
            (self.claude / "settings.json").write_text(live)
            self.assertEqual(self.run_check(CLAUDE_CODE_REMOTE="true")[0], code)

    def test_a_current_cloud_copy_prints_no_note(self):
        self.set_up_shallow_cloud()
        code, lines = self.run_check(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(code, 0)
        self.assertIn("Set up correctly.", lines)
        self.assertEqual([line for line in lines if line.startswith(("FIX", "NOTE"))], [])

    def test_an_unreachable_remote_prints_no_note_in_a_cloud_session(self):
        remote, root = self.set_up_shallow_cloud()
        self.git(remote, "branch", "-m", "main", "other")
        code, lines = self.run_check(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(code, 0)
        self.assertEqual([line for line in lines if line.startswith(("FIX", "NOTE"))], [])
        self.git(root, "remote", "set-url", "origin", (self.home / "missing").as_uri())
        code, lines = self.run_check(CLAUDE_CODE_REMOTE="true")
        self.assertEqual(code, 0)
        self.assertEqual([line for line in lines if line.startswith(("FIX", "NOTE"))], [])
        real_run = subprocess.run
        timed_out = []

        def slow_ls_remote(cmd, *args, **kwargs):
            if "ls-remote" in cmd:
                timed_out.append(cmd)
                raise subprocess.TimeoutExpired(cmd, kwargs.get("timeout", 15))
            return real_run(cmd, *args, **kwargs)

        with mock.patch.object(c.subprocess, "run", side_effect=slow_ls_remote):
            code, lines = self.run_check(CLAUDE_CODE_REMOTE="true")
        self.assertTrue(timed_out)
        self.assertEqual(code, 0)
        self.assertEqual([line for line in lines if line.startswith(("FIX", "NOTE"))], [])


if __name__ == "__main__":
    unittest.main()
