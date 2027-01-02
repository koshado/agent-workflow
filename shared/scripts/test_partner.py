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
import partner
from partner import Failed, Set, main

FAKE = """#!/usr/bin/env python3
import json, os, subprocess, sys
from pathlib import Path
if "login" in sys.argv:
    sys.exit(0)
me = Path(sys.argv[0]).name
prompt = sys.argv[sys.argv.index("-p") + 1]
box = Path(os.environ["FAKE_BOX"])
plan = json.loads((box / "plan.json").read_text())
def git(*a): subprocess.run(["git", *a], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
text = "done"
if plan.get("dead") and ("--resume" in sys.argv or "--conversation" in sys.argv):
    text = "CRASH"
elif "as the reviewer" in prompt:
    text = plan["reviews"].pop(0)
elif "as the coder" in prompt:
    if plan.get("idle"):
        text = "nothing to do" if plan["idle"] is True else plan["idle"]
    elif plan.get("dirty"):
        git("commit", "--allow-empty", "-m", "feat: half"); Path("partner_log/old.md").write_text("changed")
    elif plan.get("asks"):
        git("commit", "--allow-empty", "-m", "feat: half"); text = plan["asks"].pop(0)
    elif plan.get("drops") and Path("work.txt").exists():
        git("checkout", "--detach", "origin/main"); git("commit", "--allow-empty", "-m", "fix: other")
    elif "late" not in plan or not Path("work.txt").exists():
        with open("work.txt", "a") as f: f.write(me)
        git("add", "work.txt"); git("commit", "-m", "feat: work")
    if plan.get("late"):
        plan["late"] -= 1
        text = "CRASH"
elif plan.get("finish"):
    text = plan["finish"].pop(0); git("checkout", "--detach", "origin/main")
elif plan.get("merge", True):
    git("add", "-A"); git("commit", "--allow-empty", "-m", "docs: log"); git("push", "origin", "HEAD:main")
(box / "plan.json").write_text(json.dumps(plan))
with open(box / "calls", "a") as f: f.write(me + "\\n")
with open(box / "flags", "a") as f: f.write(" ".join([me, *sys.argv[1:sys.argv.index("-p")]]) + "\\n")
if text == "CRASH": sys.exit(1)
print(json.dumps({"result" if me == "claude" else "response": text, "session_id": me, "total_cost_usd": None}))
"""


def sh(*args):
    return subprocess.run(args, check=True, stdout=subprocess.PIPE, universal_newlines=True).stdout


class PartnerTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.box = Path(folder.name)
        for name in ("claude", "agy"):
            fake = self.box / name
            fake.write_text(FAKE)
            fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        patch = mock.patch.dict(os.environ, {"PATH": "%s:%s" % (self.box, os.environ["PATH"]), "FAKE_BOX": str(self.box),
                                            "GIT_CONFIG_GLOBAL": os.devnull})
        patch.start()
        self.addCleanup(patch.stop)
        sh("git", "init", "-q", "--bare", "-b", "main", str(self.box / "origin"))
        self.repo = self.box / "repo"
        sh("git", "clone", "-q", str(self.box / "origin"), str(self.repo))
        for key, value in (("user.name", "me"), ("user.email", "me@example.com")):
            sh("git", "-C", str(self.repo), "config", key, value)
        sh("git", "-C", str(self.repo), "commit", "-q", "--allow-empty", "-m", "start")
        sh("git", "-C", str(self.repo), "push", "-q", "origin", "HEAD:main")
        (self.box / "task.md").write_text("Do it.")

    def run_set(self, first, *more, **plan):
        (self.box / "plan.json").write_text(json.dumps(plan))
        args = ["partner.py", "start", str(self.box / "set"), "--repo", str(self.repo), "--base", "main", "--task", str(self.box / "task.md")]
        with mock.patch.object(sys, "argv", args + ["--first", first, *more]), mock.patch("builtins.print"):
            main()

    def calls(self):
        return (self.box / "calls").read_text().split()

    def test_both_orders_run_until_the_reviewer_agrees_and_reach_the_base(self):
        for first, second, name in (("claude", "agy", "claude"), ("gemini", "claude", "agy")):
            with self.subTest(first=first):
                self.setUp()
                self.add_log_folder()
                self.run_set(first, reviews=["A fault.\nI do not agree yet", "Good.\n**I agree**"])
                self.assertEqual(self.calls(), [name, second, name, second, name])
                log = sh("git", "-C", str(self.box / "origin"), "show", "main:partner_log/%s" % self.log_name())
                self.assertIn("A fault.", log)
                self.assertIn("## 2. %s, coder" % first.title(), log)

    def test_each_agent_gets_the_effort_of_its_role(self):
        for first, claude, gemini in (("claude", "high", "high"), ("gemini", "medium", "medium")):
            with self.subTest(first=first):
                self.setUp()
                self.run_set(first, reviews=["Good.\nI agree"])
                for line in (self.box / "flags").read_text().splitlines():
                    self.assertIn("--effort %s " % claude if line.startswith("claude") else "--model gemini-4-neon-%s " % gemini, line)

    def test_a_given_gemini_model_replaces_the_usual_one(self):
        self.run_set("claude", "--gemini-model", "other", reviews=["Good.\nI agree"])
        self.assertIn("--model other ", (self.box / "flags").read_text())

    def log_name(self):
        return sh("git", "-C", str(self.box / "origin"), "ls-tree", "--name-only", "main:partner_log").split()[0]

    def test_fast_mode_skips_the_final_check(self):
        self.run_set("claude", "--fast", reviews=["A fault.\nI do not agree yet"])
        self.assertEqual(self.calls(), ["claude", "agy", "claude", "claude"])

    def add_log_folder(self):
        (self.repo / "partner_log").mkdir()
        (self.repo / "partner_log/old.md").write_text("old")
        sh("git", "-C", str(self.repo), "add", "partner_log")
        sh("git", "-C", str(self.repo), "commit", "-q", "-m", "docs: log")
        sh("git", "-C", str(self.repo), "push", "-q", "origin", "HEAD:main")

    def test_only_a_trial_in_a_project_with_a_log_folder_commits_the_log(self):
        for folder, more, logs in ((False, [], 0), (False, ["--fast"], 0), (True, ["--fast"], 1), (True, [], 2)):
            with self.subTest(folder=folder, more=more):
                self.setUp()
                if folder:
                    self.add_log_folder()
                self.run_set("claude", *more, reviews=["Good.\nI agree"])
                files = sh("git", "-C", str(self.box / "origin"), "ls-tree", "-r", "--name-only", "main").split()
                self.assertIn("work.txt", files)
                self.assertEqual(sum("log" in f for f in files), logs)
                self.assertIn("Good.", (self.box / "set/log.md").read_text())

    def test_it_stops_after_four_rounds_without_a_merge(self):
        self.assertRaises(SystemExit, self.run_set, "claude", reviews=["No.\nI do not agree yet"] * 9)
        self.assertEqual(len(self.calls()), 8)
        self.assertRaises(Failed, Set(self.box / "set").go)
        self.assertEqual(len(self.calls()), 8)

    def go(self, *more):
        with mock.patch.object(sys, "argv", ["partner.py", "go", str(self.box / "set"), *more]), mock.patch("builtins.print"):
            main()

    def test_a_coder_that_is_not_done_waits_for_the_users_words(self):
        for more in ([], ["--fast"]):
            with self.subTest(more=more):
                self.setUp()
                self.assertRaises(SystemExit, self.run_set, "claude", *more, asks=["Which one?\nI need the user"], reviews=["No.\nI do not agree yet", "I agree"])
                self.assertEqual(self.calls(), ["claude"])
                self.go("--say", "The blue one.")
                self.assertEqual(self.calls(), ["claude", "claude", "agy", "claude"] + ([] if more else ["agy"]) + ["claude"])
                log = (self.box / "set/log.md").read_text()
                self.assertIn("The blue one.", log)
                self.assertIn("Which one?", log)

    def test_a_finish_that_is_not_done_is_never_reported_as_merged(self):
        for more in (["--fast"], [], ["--existing", "HEAD..HEAD"]):
            with self.subTest(more=more):
                self.setUp()
                stop = "A conflict.\nI need the user"
                self.assertRaises(SystemExit, self.run_set, "claude", *more, finish=[stop, stop], reviews=["I agree"] * 3)
                agreed = json.loads((self.box / "set/state.json").read_text())["commit"]
                turns = len(self.calls())
                self.assertRaises(SystemExit, self.go)
                self.assertEqual(len(self.calls()), turns + 1)
                self.assertNotIn("work.txt", sh("git", "-C", str(self.box / "origin"), "ls-tree", "--name-only", "main"))
                self.go("--say", "Take ours.")
                self.assertIn("work.txt", sh("git", "-C", str(self.box / "origin"), "ls-tree", "--name-only", "main"))
                sh("git", "-C", str(self.box / "origin"), "merge-base", "--is-ancestor", agreed, "main")
                self.assertIn("A conflict.", (self.box / "set/log.md").read_text())

    def test_a_finish_that_crashed_after_leaving_the_branch_still_checks_the_agreed_commit(self):
        self.assertRaises(SystemExit, self.run_set, "claude", finish=["CRASH", "CRASH", "Done"], reviews=["I agree"])
        self.assertRaises(SystemExit, self.go)

    def test_a_finish_that_stops_after_the_last_round_only_finishes_again(self):
        self.assertRaises(SystemExit, self.run_set, "claude", finish=["No.\nI need the user"],
                          reviews=["No.\nI do not agree yet"] * 3 + ["I agree"])
        plan = json.loads((self.box / "plan.json").read_text())
        del plan["finish"]
        (self.box / "plan.json").write_text(json.dumps(plan))
        self.go()
        self.assertEqual(len(self.calls()), 10)
        self.assertIn("work.txt", sh("git", "-C", str(self.box / "origin"), "ls-tree", "--name-only", "main"))

    def test_a_turn_that_drops_the_accepted_work_is_a_failure(self):
        self.assertRaises(SystemExit, self.run_set, "claude", drops=True, reviews=["No.\nI do not agree yet", "I agree"])
        self.assertEqual(self.calls(), ["claude", "agy", "claude"])

    def test_done_without_a_clean_commit_is_a_failure(self):
        for plan in ({"idle": "Done"}, {"dirty": True}):
            with self.subTest(plan=plan):
                self.setUp()
                self.add_log_folder()
                self.assertRaises(SystemExit, self.run_set, "claude", reviews=["I agree"], **plan)
                self.assertEqual(self.calls(), ["claude"])

    def test_a_log_folder_that_only_the_clone_has_is_ignored(self):
        self.assertRaises(SystemExit, self.run_set, "claude", reviews=["CRASH", "CRASH", "I agree"])
        (self.box / "set/claude/partner_log").mkdir()
        self.go()
        self.assertNotIn("partner_log", sh("git", "-C", str(self.box / "origin"), "ls-tree", "--name-only", "main"))

    def test_empty_words_start_no_turn(self):
        self.assertRaises(SystemExit, self.run_set, "claude", reviews=["CRASH", "CRASH"])
        before = self.calls()
        self.assertRaises(SystemExit, self.go, "--say", " ")
        self.assertEqual(self.calls(), before)

    def test_the_users_decision_reopens_a_set_without_agreement(self):
        self.assertRaises(SystemExit, self.run_set, "claude", reviews=["No.\nI do not agree yet"] * 4 + ["I agree"])
        self.go("--say", "Keep it as it is.")
        self.assertEqual(self.calls()[8:], ["claude", "agy", "claude"])

    def test_a_stopped_set_continues_where_it_was(self):
        self.assertRaises(SystemExit, self.run_set, "claude", reviews=["CRASH", "CRASH", "Good.\nI agree"])
        with mock.patch("builtins.print"):
            Set(self.box / "set").go()
        self.assertEqual(self.calls(), ["claude", "agy", "agy", "agy", "claude"])

    def test_a_turn_without_a_commit_a_verdict_or_a_merge_is_a_failure(self):
        for plan in ({"idle": True, "reviews": []}, {"reviews": ["Looks fine."]}, {"reviews": ["I agree"], "merge": False}):
            with self.subTest(plan=plan):
                self.setUp()
                self.assertRaises(SystemExit, self.run_set, "claude", **plan)

    def test_gemini_may_push_only_the_base_and_only_when_it_finishes(self):
        with mock.patch("partner.call", wraps=partner.call) as seen:
            self.run_set("gemini", reviews=["Good.\nI agree"])
        turns = [c.args for c in seen.call_args_list if c.args[0].endswith("agy") and "-p" in c.args]
        allowed = [json.loads(a[a.index("--settings") + 1])["permissions"]["allow"] for a in turns]
        self.assertEqual(allowed, [[], ["command(git push origin main)"]])

    def test_a_conversations_cost_counts_once(self):
        self.run_set("claude", "--fast", reviews=["A fault.\nI do not agree yet"])
        one = Set(self.box / "set")
        one.state.update(talks={}, costs={}, claude_usd=0)
        for total, talk in ((1, "a"), (3, "a"), (2, "b")):
            with mock.patch("partner.ask", return_value=("Done", talk, total)):
                if talk == "b":
                    one.state["talks"] = {}
                one.turn("coder", "Work.")
        self.assertEqual(one.state["claude_usd"], 5)

    def test_a_stop_in_the_cloud_saves_the_coders_branch_on_the_remote(self):
        for cloud, heads in (("true", ["feat/set-unfinished", "main"]), ("false", ["main"])):
            with self.subTest(cloud=cloud), mock.patch.dict(os.environ, CLAUDE_CODE_REMOTE=cloud):
                self.setUp()
                self.assertRaises(SystemExit, self.run_set, "claude", reviews=["Looks fine."])
                sh("git", "-C", str(self.box / "set/claude"), "switch", "-q", "-c", "feat/x")
                with mock.patch("builtins.print"):
                    (self.box / "plan.json").write_text(json.dumps({"reviews": ["Looks fine."]}))
                    self.assertRaises(Failed, Set(self.box / "set").go)
                self.assertEqual(sh("git", "-C", str(self.box / "origin"), "for-each-ref", "--format=%(refname:short)").split(), heads)

    def change_agents(self, old, new):
        for name in ("claude", "agy"):
            self.assertIn(old, (self.box / name).read_text())
            (self.box / name).write_text((self.box / name).read_text().replace(old, new))

    def record_prompts(self):
        self.change_agents('text = "done"\n', 'text = "done"\nwith open(box / "prompts", "a") as f: f.write(prompt + "\\n")\n')

    def prompts(self):
        return (self.box / "prompts").read_text().splitlines()

    def heads(self):
        return sh("git", "-C", str(self.box / "origin"), "for-each-ref", "--format=%(refname:short)").split()

    def test_refused_actions_reach_the_log_and_the_final_message(self):
        self.change_agents('"total_cost_usd": None}', '"total_cost_usd": None, **({"denied_actions": [{"action": "run_command"}]} if me == "agy" and "You agreed before" not in prompt else {})}')
        (self.box / "plan.json").write_text(json.dumps({"reviews": ["Good.\nI agree"] * 2}))
        args = ["partner.py", "start", str(self.box / "set"), "--repo", str(self.repo), "--base", "main", "--task", str(self.box / "task.md"), "--first", "claude"]
        with mock.patch.object(sys, "argv", args), mock.patch("builtins.print") as shown:
            main()
        lines = [str(c.args[0]) for c in shown.call_args_list]
        self.assertTrue(any(line.startswith("WARNING, gemini, reviewer") and "run_command" in line for line in lines))
        merged = [line for line in lines if line.startswith("Merged into main")]
        self.assertIn('Round 1, Gemini, reviewer. Blocked, so not run: [{"action": "run_command"}]', merged[0])
        self.assertIn("Blocked, so not run", (self.box / "set/log.md").read_text())

    def test_a_reviewer_that_agrees_twice_without_its_checks_stops_the_set(self):
        self.change_agents('"total_cost_usd": None}', '"total_cost_usd": None, **({"denied_actions": ["pytest"]} if me == "agy" else {})}')
        with self.assertRaises(SystemExit) as stop:
            self.run_set("claude", reviews=["I agree"] * 2)
        self.assertIn("pytest", str(stop.exception))
        self.assertEqual(self.calls(), ["claude", "agy", "agy"])
        self.assertEqual([t["role"] for t in json.loads((self.box / "set/state.json").read_text())["turns"]], ["coder"])

    def test_an_unchecked_agreement_is_not_merged_after_an_interruption(self):
        self.change_agents('"total_cost_usd": None}', '"total_cost_usd": None, **({"denied_actions": ["pytest"]} if me == "agy" and "You agreed before" not in prompt else {})}')
        ask = partner.ask
        def interrupted(name, work, prompt, *more):
            if "You agreed before" in prompt:
                raise KeyboardInterrupt
            return ask(name, work, prompt, *more)
        with mock.patch("partner.ask", interrupted):
            self.assertRaises(KeyboardInterrupt, self.run_set, "claude", reviews=["I agree"])
        self.assertFalse(Set(self.box / "set").agreed())
        self.assertEqual([t["role"] for t in Set(self.box / "set").state["turns"]], ["coder"])

    def test_a_try_after_a_cut_off_one_hears_that_the_changes_are_its_own(self):
        self.record_prompts()
        self.change_agents('if text == "CRASH"', 'if not (box / "cut").exists():\n    (box / "cut").write_text(""); Path("half.txt").write_text("x"); text = "CRASH"\nelse:\n    Path("half.txt").unlink(missing_ok=True)\nif text == "CRASH"')
        self.run_set("claude", reviews=["Good.\nI agree"])
        self.assertEqual(["are your own" in p for p in self.prompts()], [False, True, False, False])

    def test_the_log_of_the_turns_is_no_leftover(self):
        self.add_log_folder()
        self.record_prompts()
        self.assertRaises(SystemExit, self.run_set, "claude", finish=["A conflict.\nI need the user"], reviews=["I agree"] * 2)
        self.go("--say", "Take ours.")
        self.assertFalse(any("are your own" in p for p in self.prompts()))

    def test_a_new_file_that_was_not_committed_stops_the_coder(self):
        self.change_agents('git("add", "work.txt")', 'Path("new_test.py").write_text("x"); git("add", "work.txt")')
        (self.box / "plan.json").write_text(json.dumps({"reviews": ["I agree"]}))
        with self.assertRaises(SystemExit) as stop:
            self.run_set("claude", reviews=["I agree"])
        self.assertIn("new_test.py", str(stop.exception))
        self.assertEqual(self.calls(), ["claude"])

    def test_both_agents_know_that_they_are_in_a_partner_turn_and_the_reviewer_knows_the_base(self):
        self.record_prompts()
        self.change_agents('text = "done"\n', 'text = "done"\nassert os.environ["PARTNER_TURN"] == "1"\n')
        self.run_set("claude", reviews=["Good.\nI agree"])
        self.assertIn("`origin/main`", self.prompts()[1])

    def test_a_cloud_set_saves_each_coder_turn_and_cleans_up_after_the_merge(self):
        self.change_agents('text = "done"\n', 'text = "done"\nif "as the reviewer" in prompt:\n    with open(box / "seen", "a") as f: f.write(subprocess.run(["git", "ls-remote", "origin", "refs/heads/feat/set-unfinished"], stdout=subprocess.PIPE, universal_newlines=True).stdout.split()[0] + " " + subprocess.run(["git", "rev-parse", "HEAD"], stdout=subprocess.PIPE, universal_newlines=True).stdout)\n')
        with mock.patch.dict(os.environ, CLAUDE_CODE_REMOTE="true"):
            self.run_set("claude", reviews=["A fault.\nI do not agree yet", "I agree"])
        rounds = [line.split() for line in (self.box / "seen").read_text().splitlines()]
        self.assertEqual([saved == reviewed for saved, reviewed in rounds], [True, True])
        self.assertEqual(self.heads(), ["main"])

    def test_a_remote_branch_with_work_that_is_not_merged_stays(self):
        with mock.patch.dict(os.environ, CLAUDE_CODE_REMOTE="true"):
            self.assertRaises(SystemExit, self.run_set, "claude", reviews=["CRASH", "CRASH"])
            self.assertEqual(self.heads(), ["feat/set-unfinished", "main"])
            sh("git", "-C", str(self.repo), "fetch", "-q", "origin", "feat/set-unfinished")
            sh("git", "-C", str(self.repo), "checkout", "-q", "FETCH_HEAD")
            sh("git", "-C", str(self.repo), "commit", "-q", "--allow-empty", "-m", "more")
            sh("git", "-C", str(self.repo), "push", "-q", "origin", "HEAD:feat/set-unfinished")
            (self.box / "plan.json").write_text(json.dumps({"reviews": ["I agree"]}))
            self.go()
        self.assertEqual(self.heads(), ["feat/set-unfinished", "main"])

    def test_a_remote_branch_that_was_there_before_the_set_is_never_deleted(self):
        sh("git", "-C", str(self.repo), "push", "-q", "origin", "HEAD:refs/heads/shared")
        with mock.patch.dict(os.environ, CLAUDE_CODE_REMOTE="true"):
            self.assertRaises(SystemExit, self.run_set, "claude", reviews=["CRASH", "CRASH", "CRASH", "CRASH", "I agree"])
            sh("git", "-C", str(self.box / "set/claude"), "branch", "-q", "shared", "origin/shared")
            self.assertRaises(SystemExit, self.go)
            self.go()
        self.assertEqual(self.heads(), ["main", "shared"])

    def test_a_stop_in_the_cloud_also_saves_work_that_only_another_branch_holds(self):
        with mock.patch.dict(os.environ, CLAUDE_CODE_REMOTE="true"):
            self.assertRaises(SystemExit, self.run_set, "claude", reviews=["CRASH"] * 4)
            clone = str(self.box / "set/claude")
            sh("git", "-C", clone, "switch", "-q", "-c", "feat/other")
            sh("git", "-C", clone, "commit", "-q", "--allow-empty", "-m", "other")
            sh("git", "-C", clone, "switch", "-q", "--detach", "HEAD~1")
            self.assertRaises(SystemExit, self.go)
        self.assertEqual(self.heads(), ["feat/other", "feat/set-unfinished", "main"])

    def test_a_cloud_set_refuses_a_name_whose_backup_is_still_on_the_remote(self):
        sh("git", "-C", str(self.repo), "push", "-q", "origin", "HEAD:refs/heads/feat/set-unfinished")
        with mock.patch.dict(os.environ, CLAUDE_CODE_REMOTE="true"):
            with self.assertRaises(SystemExit) as stop:
                self.run_set("claude", reviews=["I agree"])
        self.assertIn("another name", str(stop.exception))
        self.assertFalse((self.box / "set").exists())

    def test_a_remote_that_does_not_answer_is_not_called_unmerged_work(self):
        self.run_set("claude", reviews=["I agree"])
        one = Set(self.box / "set")
        one.state["online"] = ["feat/set-unfinished"]
        sh("git", "-C", str(self.box / "set/claude"), "remote", "set-url", "origin", str(self.box / "gone"))
        with mock.patch("builtins.print") as shown:
            one.clean_online("HEAD")
        self.assertIn("could not be checked", shown.call_args.args[0])

    def test_a_feature_branch_as_base_is_refused_before_any_turn(self):
        (self.box / "plan.json").write_text("{}")
        for base in ("feat/x", "fix/x"):
            args = ["partner.py", "start", str(self.box / "set"), "--repo", str(self.repo), "--base", base, "--task", str(self.box / "task.md"), "--first", "claude"]
            with self.subTest(base=base), mock.patch.object(sys, "argv", args), self.assertRaises(SystemExit) as stop:
                main()
            self.assertIn("may not push", str(stop.exception))
        self.assertFalse((self.box / "set").exists())

    def test_claudes_earlier_answers_and_refused_commands_are_kept(self):
        self.change_agents('"total_cost_usd": None}', '"total_cost_usd": None, "earlier_results": ["A fault."], "permission_denials": [{"tool_name": "Bash", "tool_input": {"command": "pytest" + "x" * 2000}}]}')
        self.run_set("gemini", "--fast", reviews=["Bad.\nI do not agree yet"])
        review = json.loads((self.box / "set/state.json").read_text())["turns"][1]["text"]
        self.assertTrue(review.startswith("Blocked, so not run:"))
        self.assertIn("pytest", review.splitlines()[0])
        self.assertLess(len(review), 1000)
        self.assertIn("A fault.\n\nBad.\nI do not agree yet", review)

    def test_claude_runs_nothing_in_the_background(self):
        self.run_set("claude", reviews=["I agree"])
        self.assertIn('"CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1"', (self.box / "flags").read_text().splitlines()[0])

    def test_a_reviewer_is_not_told_to_finish_what_its_tests_left(self):
        self.record_prompts()
        self.change_agents('if text == "CRASH"', 'if "as the reviewer" in prompt: Path("left.txt").write_text("x")\nif text == "CRASH"')
        self.run_set("claude", reviews=["No.\nI do not agree yet", "I agree"])
        self.assertFalse(any("are your own" in p for p in self.prompts()))
        self.assertEqual(["not part of the change" in p for p in self.prompts()], [False, False, False, True, False])

    def test_a_turn_that_takes_too_long_may_stop_its_own_commands_first(self):
        slow = """#!/usr/bin/env python3
import pathlib, signal, subprocess, sys, time
child = subprocess.Popen(["sleep", "60"], start_new_session=True)
def stop(*_):
    child.kill(); child.wait(); pathlib.Path("stopped").write_text(""); sys.exit(1)
signal.signal(signal.SIGTERM, stop)
time.sleep(60)
"""
        (self.box / "claude").write_text(slow)
        with mock.patch.object(partner, "TURN_LIMIT_S", -58):
            self.assertRaises(SystemExit, self.run_set, "claude")
        self.assertTrue((self.box / "set/claude/stopped").exists())

    def test_an_existing_change_goes_straight_to_the_reviewer(self):
        self.run_set("claude", "--existing", "HEAD..HEAD", reviews=["I agree"])
        self.assertEqual(self.calls()[0], "agy")

    def test_a_log_that_did_not_reach_the_base_is_a_failure(self):
        self.add_log_folder()
        self.assertRaises(SystemExit, self.run_set, "claude", "--existing", "HEAD..HEAD", reviews=["I agree"], merge=False)

    def test_a_dead_conversation_is_replaced_by_a_fresh_one(self):
        for first, name, second in (("claude", "claude", "agy"), ("gemini", "agy", "claude")):
            with self.subTest(first=first):
                self.setUp()
                self.run_set(first, "--fast", reviews=["A fault.\nI do not agree yet"], dead=True)
                self.assertEqual(self.calls(), [name, second, name, name, name, name])

    def test_a_commit_made_before_a_crash_counts(self):
        self.assertRaises(SystemExit, self.run_set, "claude", reviews=["Good.\nI agree"], late=2)
        with mock.patch("builtins.print"):
            Set(self.box / "set").go()
        self.assertEqual(self.calls(), ["claude", "claude", "claude", "agy", "claude"])

    def test_a_missing_program_stops_the_set_with_a_reason(self):
        for first, program in (("claude", "partner.agy"), ("gemini", "partner.shutil.which")):
            with self.subTest(first=first):
                self.setUp()
                self.assertRaises(SystemExit, self.run_set, first, reviews=["CRASH", "CRASH"])
                with mock.patch(program, return_value=None), mock.patch("builtins.print"):
                    self.assertRaises(Failed, Set(self.box / "set").go)


if __name__ == "__main__":
    unittest.main()
