import json
import os
import stat
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from gemini import Failed, login, main, run

FAKE = """#!/usr/bin/env python3
import json, os, sys
if sys.argv[1] == "login":
    sys.exit(int(os.environ.get("FAKE_SIGNED_OUT", "0")))
open(os.environ["FAKE_SEEN"], "w").write(json.dumps(sys.argv[1:]))
if "FAKE_WRITES" in os.environ:
    open(os.environ["FAKE_WRITES"], "w").write("changed")
if "FAKE_LOG" in os.environ:
    open(os.environ["FAKE_LOG"], os.environ["FAKE_LOG_MODE"]).write("## 1. Gemini, reviewer")
print(os.environ["FAKE_ANSWER"])
sys.exit(int(os.environ.get("FAKE_EXIT", "0")))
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

    def test_a_review_runs_in_plan_mode_with_only_named_commands(self):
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

    def test_a_failing_exit_is_a_failed_run_despite_an_answer(self):
        with mock.patch.dict(os.environ, FAKE_EXIT="1"):
            self.assertRaises(Failed, run, self.folder, "review", [], None, None)

    def test_a_refused_command_exits_with_2(self):
        answer = json.dumps({"status": "SUCCESS", "response": "x", "denied_actions": ["rm"]})
        with mock.patch.dict(os.environ, FAKE_ANSWER=answer), mock.patch.object(sys, "argv", ["gemini.py", "run", "review", str(self.folder)]):
            with self.assertRaises(SystemExit) as stop:
                main()
        self.assertEqual(stop.exception.code, 2)

    def test_a_review_that_changes_the_repo_is_a_failed_run(self):
        repo = self.folder / "repo"
        repo.mkdir()
        (repo / "calc.py").write_text("original")
        self.addCleanup(os.chdir, os.getcwd())
        os.chdir(repo)
        for command in (["init", "-q"], ["add", "."], ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false", "commit", "-q", "-m", "x"]):
            subprocess.run(["git"] + command, check=True)
        with mock.patch.dict(os.environ, FAKE_WRITES=str(repo / "calc.py")):
            self.assertRaises(Failed, run, self.folder, "review", [], None, None)
            (repo / "calc.py").write_text("original")
            self.assertEqual(run(self.folder, "code", [], None, None)[0]["response"], "No faults.")

    def test_nothing_runs_when_signed_out_or_without_a_task(self):
        with mock.patch.dict(os.environ, FAKE_SIGNED_OUT="1"):
            self.assertRaises(Failed, run, self.folder, "review", [], None, None)
            self.assertRaises(Failed, login, None)
        (self.folder / "task.md").unlink()
        self.assertRaises(Failed, run, self.folder, "review", [], None, None)
        self.assertFalse((self.folder / "seen.json").exists())

    def test_a_partner_runs_without_a_command_list_and_must_add_its_turn(self):
        log = self.folder / "log.md"
        log.write_text("## 1. Claude")
        self.assertRaises(Failed, run, self.folder, "partner", [], None, None)
        with mock.patch.dict(os.environ, FAKE_LOG=str(log), FAKE_LOG_MODE="a"):
            run(self.folder, "partner", [], None, None)
        seen = self.seen()
        self.assertEqual((seen["--mode"], json.loads(seen["--settings"])), ("auto", {}))
        with mock.patch.dict(os.environ, FAKE_LOG=str(log), FAKE_LOG_MODE="w"):
            log.write_text("## 1. Claude")
            self.assertRaises(Failed, run, self.folder, "partner", [], None, None)


if __name__ == "__main__":
    unittest.main()
