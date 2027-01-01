import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import gate


class GateTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.repo = Path(folder.name) / "repo"
        self.repo.mkdir()

    def config(self, **steps):
        (self.repo / "gate.json").write_text(json.dumps(steps), encoding="utf-8")

    def states(self, **options):
        return [result["state"] for result in gate.run_gate(self.repo, **options)]

    def git(self, *args):
        subprocess.run(["git", "-C", str(self.repo)] + list(args), check=True, stdout=subprocess.DEVNULL)

    def test_quick_leaves_out_the_full_steps(self):
        self.config(quick=["true"], full=["false"])
        self.assertEqual(self.states(quick=True), ["PASS"])
        self.assertEqual(self.states(), ["PASS", "FAIL"])

    def test_a_failed_build_ends_the_run(self):
        self.config(build=["false"], quick=["true"])
        self.assertEqual(self.states(), ["FAIL"])

    def test_a_missing_program_is_not_a_pass(self):
        self.config(quick=[{"run": "true", "needs": "no-such-program"}])
        self.assertEqual(self.states(), ["NOT RUN"])
        script = str(Path(gate.__file__))
        self.assertEqual(subprocess.run([sys.executable, script, str(self.repo)], stdout=subprocess.DEVNULL).returncode, 2)

    def test_python_tests_are_found_without_a_config(self):
        (self.repo / "tests").mkdir()
        test = self.repo / "tests" / "test_a.py"
        test.write_text("import unittest\nclass T(unittest.TestCase):\n    def test_a(self):\n        self.fail('why')\n")
        result = gate.run_gate(self.repo)[0]
        self.assertEqual(result["state"], "FAIL")
        self.assertIn("why", "\n".join(result["lines"]))

    def test_a_run_without_tests_is_not_a_pass(self):
        for output in ("Ran 0 tests in 0.0s", "No tests were found!!!"):
            self.config(quick=["echo '%s'" % output])
            self.assertEqual(self.states(), ["FAIL"])

    def make_git_repo(self):
        words = self.repo.parent / "words.txt"
        words.write_text("acme\n", encoding="utf-8")
        self.git("init", "-q")
        for key, value in {"user.name": "me", "user.email": "me@x.org", "commit.gpgsign": "false"}.items():
            self.git("config", key, value)
        return words

    def test_private_words_are_found_where_they_hide(self):
        words = self.make_git_repo()
        (self.repo / "sub").mkdir()
        (self.repo / "top.txt").write_text("acme\n", encoding="utf-8")
        (self.repo / "link").symlink_to("/acme/gone")
        self.git("add", "-A")
        (self.repo / "top.txt").write_text("clean\n", encoding="utf-8")
        self.git("commit", "-qm", "add files")
        self.git("config", "gate.privateWords", str(words))
        self.assertEqual(gate.check_private_words(self.repo / "sub")["lines"], ["link:1", "top.txt:1"])
        self.git("commit", "-q", "--allow-empty", "-m", "second")
        clone = self.repo.parent / "clone"
        subprocess.run(["git", "clone", "-q", "--depth", "1", "file://%s" % self.repo, str(clone)], check=True)
        subprocess.run(["git", "-C", str(clone), "config", "gate.privateWords", str(words)], check=True)
        self.assertIn("shallow", gate.check_private_words(clone)["lines"][0])

    def test_private_words_are_found_in_a_sparse_checkout(self):
        words = self.make_git_repo()
        (self.repo / "a.txt").write_text("acme\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "add a")
        self.git("update-index", "--skip-worktree", "a.txt")
        (self.repo / "a.txt").unlink()
        self.git("config", "gate.privateWords", str(words))
        self.assertEqual(gate.check_private_words(self.repo)["lines"], ["a.txt:1"])

    def test_a_git_error_is_not_a_pass(self):
        words = self.make_git_repo()
        self.git("config", "gate.privateWords", str(words))
        self.assertEqual(gate.check_private_words(self.repo)["state"], "FAIL")

    def test_private_words_are_found_in_files_names_and_commits(self):
        words = self.make_git_repo()
        (self.repo / "a.txt").write_text("one\nfor ACME\n", encoding="utf-8")
        self.git("add", "-A")
        self.git("commit", "-qm", "ask acme")
        self.config(quick=["true"])
        self.assertEqual(self.states(), ["PASS"])
        self.git("config", "gate.privateWords", str(words))
        result = gate.run_gate(self.repo)[-1]
        self.assertEqual(result["state"], "FAIL")
        self.assertEqual(result["lines"][0], "a.txt:2")
        self.assertTrue(result["lines"][1].startswith("commit "))
        self.git("config", "gate.privateWords", "/no/such/file")
        self.assertEqual(self.states(), ["PASS", "FAIL"])


if __name__ == "__main__":
    unittest.main()
