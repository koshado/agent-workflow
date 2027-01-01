import contextlib
import io
import json
import os
import shutil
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


if __name__ == "__main__":
    unittest.main()
