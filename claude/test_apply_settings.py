import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import apply_settings as a

OURS = json.loads(Path(__file__).with_name("settings.json").read_text(encoding="utf-8"))


class ApplySettingsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        (self.home / "checkout").mkdir()
        (self.home / "checkout" / "CLAUDE.md").touch()
        for name in a.ACCOUNTS:
            (self.home / name).mkdir()
        (self.home / ".claude" / "CLAUDE.md").symlink_to(self.home / "checkout" / "CLAUDE.md")

    def write(self, name, data):
        (self.home / name / "settings.json").write_text(json.dumps(data), encoding="utf-8")

    def read(self, name):
        return json.loads((self.home / name / "settings.json").read_text(encoding="utf-8"))

    def test_both_accounts_get_the_settings_and_keep_their_own(self):
        hooks = {"Stop": [{"hooks": [{"type": "command", "command": "mine"}]}]}
        self.write(".claude", {"model": "opus", "autoMemoryEnabled": True, "hooks": hooks,
                               "permissions": {"allow": ["Bash(ls *)"], "deny": ["Bash(sudo *)", "Bash(dd *)"]}})
        a.apply(self.home, OURS)
        live = self.read(".claude")
        self.assertEqual((live["model"], live["hooks"], live["autoMemoryEnabled"]), ("opus", hooks, False))
        self.assertEqual(live["permissions"]["allow"], ["Bash(ls *)"])
        self.assertEqual(live["permissions"]["deny"][:2], ["Bash(sudo *)", "Bash(dd *)"])
        self.assertEqual(live["permissions"]["deny"].count("Bash(sudo *)"), 1)
        self.assertEqual(self.read(".claude-2")["permissions"], OURS["permissions"])

    def test_usage_guard_comes_from_the_live_checkout_and_other_plugins_stay(self):
        self.write(".claude", {"env": {a.PLUGINS: "/old/usage-guard:/mine/other"}})
        a.apply(self.home, OURS)
        guard = str((self.home / "checkout").resolve() / a.GUARD)
        self.assertEqual(self.read(".claude")["env"][a.PLUGINS], "/mine/other:" + guard)

    def test_second_run_changes_nothing_and_keeps_the_first_backup(self):
        self.write(".claude", {"model": "opus"})
        a.apply(self.home, OURS)
        self.assertEqual(a.apply(self.home, OURS), [".claude: up to date", ".claude-2: up to date"])
        backup = (self.home / ".claude" / "settings.json.bak").read_text(encoding="utf-8")
        self.assertEqual(json.loads(backup), {"model": "opus"})

    def test_retired_rules_leave_and_own_rules_stay(self):
        self.write(".claude", {"permissions": {"deny": ["Bash(git *push* feat/*)", "Bash(dd *)"]}})
        a.apply(self.home, OURS)
        deny = self.read(".claude")["permissions"]["deny"]
        self.assertNotIn("Bash(git *push* feat/*)", deny)
        self.assertEqual(deny[0], "Bash(dd *)")
        self.assertIn("Bash(git push *feat/*)", self.read(".claude")["permissions"]["ask"])

    def test_a_rule_that_moved_to_ask_leaves_deny(self):
        self.write(".claude", {"permissions": {"deny": ["Bash(git push *feat/*)"]}})
        a.apply(self.home, OURS)
        self.assertEqual(self.read(".claude")["permissions"], OURS["permissions"])
        self.assertEqual(a.apply(self.home, OURS)[0], ".claude: up to date")

    def test_invalid_json_is_reported_and_the_other_account_is_updated(self):
        broken = self.home / ".claude" / "settings.json"
        broken.write_text('{"model": "opus",}', encoding="utf-8")
        self.write(".claude-2", {"env": None})
        first, second = a.apply(self.home, OURS)
        self.assertIn("NOT updated", first)
        self.assertEqual(broken.read_text(encoding="utf-8"), '{"model": "opus",}')
        self.assertIn(".claude-2: updated", second)
        self.assertIn(a.GUARD, self.read(".claude-2")["env"][a.PLUGINS])

    def test_the_backup_keeps_private_permissions(self):
        self.write(".claude", {"env": {"KEY": "x"}})
        (self.home / ".claude" / "settings.json").chmod(0o600)
        a.apply(self.home, OURS)
        self.assertEqual((self.home / ".claude" / "settings.json.bak").stat().st_mode & 0o777, 0o600)

    def test_private_settings_are_added_when_the_file_exists(self):
        folder = self.home / "checkout"
        (folder / "settings.json").write_text('{"permissions": {"deny": ["a"]}}', encoding="utf-8")
        self.assertEqual(a.load(folder), {"permissions": {"deny": ["a"]}})
        private = '{"permissions": {"deny": ["b"]}, "autoMode": {"environment": ["robots"]}}'
        (folder / "settings.private.json").write_text(private, encoding="utf-8")
        expected = {"permissions": {"deny": ["a", "b"]}, "autoMode": {"environment": ["robots"]}}
        self.assertEqual(a.load(folder), expected)

    def test_private_rules_and_plugins_keep_ours(self):
        folder = self.home / "checkout"
        (folder / "settings.json").write_text(json.dumps(OURS), encoding="utf-8")
        private = {"permissions": {"ask": ["Bash(mine *)"]}, "env": {a.PLUGINS: "/private/plugin"}}
        (folder / "settings.private.json").write_text(json.dumps(private), encoding="utf-8")
        ours = a.load(folder)
        self.assertEqual(ours["permissions"]["ask"], OURS["permissions"]["ask"] + ["Bash(mine *)"])
        self.write(".claude", {"env": {a.PLUGINS: "/live/plugin"}, "permissions": {"allow": ["Bash(git push *feat/*)"]}})
        a.apply(self.home, ours)
        live = self.read(".claude")
        self.assertEqual(live["permissions"]["allow"], ["Bash(git push *feat/*)"])
        guard = str((self.home / "checkout").resolve() / a.GUARD)
        self.assertEqual(live["env"][a.PLUGINS], "/live/plugin:/private/plugin:" + guard)
        self.assertEqual(a.apply(self.home, ours)[0], ".claude: up to date")

    def test_a_missing_account_is_skipped(self):
        (self.home / ".claude-2").rmdir()
        self.assertEqual(a.apply(self.home, OURS)[1], ".claude-2: no such account on this PC")
        self.assertFalse((self.home / ".claude-2").exists())


if __name__ == "__main__":
    unittest.main()
