import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gemini import Failed, login, run

FAKE = """#!/usr/bin/env python3
import json, os, sys
if sys.argv[1] == "login":
    sys.exit(int(os.environ.get("FAKE_SIGNED_OUT", "0")))
open(os.environ["FAKE_SEEN"], "w").write(json.dumps(sys.argv[1:]))
print(os.environ["FAKE_ANSWER"])
"""


class GeminiTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        (self.folder / "task.md").write_text("Review it.")
        fake = self.folder / "agy"
        fake.write_text(FAKE)
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        env = {
            "PATH": "%s:%s" % (self.folder, os.environ["PATH"]),
            "FAKE_SEEN": str(self.folder / "seen.json"),
            "FAKE_ANSWER": json.dumps({"status": "SUCCESS", "response": "No faults.", "conversation_id": "c1"}),
            "CLAUDE_CODE_REMOTE": "false",
        }
        patch = mock.patch.dict(os.environ, env)
        patch.start()
        self.addCleanup(patch.stop)

    def seen(self):
        args = json.loads((self.folder / "seen.json").read_text())
        return {args[i]: args[i + 1] for i in range(1, len(args) - 1)}

    def test_a_review_is_read_only_and_may_run_only_named_commands(self):
        answer, model = run(self.folder, "review", ["python3 -m pytest"], None, None)
        seen = self.seen()
        allowed = json.loads(seen["--settings"])["permissions"]["allow"]
        self.assertEqual((answer["response"], seen["--mode"], seen["--model"]), ("No faults.", "plan", model))
        self.assertIn("command(python3 -m pytest)", allowed)
        self.assertNotIn("command(*)", allowed)

    def test_every_answer_is_kept_and_a_follow_up_goes_to_the_same_conversation(self):
        run(self.folder, "code", [], None, None)
        run(self.folder, "code", [], None, "c1")
        self.assertEqual(self.seen()["--conversation"], "c1")
        self.assertEqual(len(list(self.folder.glob("answer-*.json"))), 2)

    def test_an_empty_or_broken_answer_is_a_failed_run(self):
        for answer in ("", "oops", json.dumps({"status": "SUCCESS", "response": " "}), json.dumps({"status": "ERROR", "response": "x"})):
            with self.subTest(answer=answer), mock.patch.dict(os.environ, FAKE_ANSWER=answer):
                self.assertRaises(Failed, run, self.folder, "review", [], None, None)

    def test_nothing_runs_when_signed_out_or_without_a_task(self):
        with mock.patch.dict(os.environ, FAKE_SIGNED_OUT="1"):
            self.assertRaises(Failed, run, self.folder, "review", [], None, None)
            self.assertRaises(Failed, login, None)
        (self.folder / "task.md").unlink()
        self.assertRaises(Failed, run, self.folder, "review", [], None, None)
        self.assertFalse((self.folder / "seen.json").exists())


if __name__ == "__main__":
    unittest.main()
