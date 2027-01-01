import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rewrite import Refused, Repo, rewrite


class RewriteTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name) / "repo"
        remote = Path(folder.name) / "remote.git"
        subprocess.run(["git", "init", "-q", "--bare", str(remote)], check=True)
        subprocess.run(["git", "init", "-q", "-b", "main", str(self.folder)], check=True)
        self.repo = Repo(self.folder)
        for key, value in {"user.name": "me", "user.email": "me@x.org", "commit.gpgsign": "false"}.items():
            self.git("config", key, value)
        self.git("remote", "add", "origin", str(remote))
        self.commit("a", "one")
        self.git("push", "-q", "origin", "main")
        self.git("switch", "-q", "-c", "feat/x")
        self.commit("b", "two")

    def git(self, *args):
        return self.repo.read(*args)

    def commit(self, name, text, *options):
        (self.folder / name).write_text(text + "\n", encoding="utf-8")
        self.git("add", name)
        self.git("commit", "-qm", "change " + name, *options)

    def head(self):
        return self.git("rev-parse", "HEAD")

    def refuses(self, reason, *args, **options):
        before = self.head()
        with self.assertRaisesRegex(Refused, reason):
            rewrite(self.repo, *args, **options)
        self.assertEqual(self.head(), before)

    def go_back(self, report):
        self.git("reset", "--hard", report[-1].split()[-1])

    def test_each_rewrite_works_and_can_be_undone(self):
        self.commit("c", "three")
        old = self.head()
        self.git("switch", "-q", "main")
        self.commit("d", "four")
        self.git("switch", "-q", "feat/x")
        for args in (["rebase", "main"], ["reset", "main"], ["amend", None, "better message"]):
            report = rewrite(self.repo, *args)
            self.assertNotEqual(self.head(), old)
            self.go_back(report)
            self.assertEqual(self.head(), old)

    def test_amend_takes_staged_changes_only(self):
        (self.folder / "b").write_text("staged\n", encoding="utf-8")
        self.git("add", "b")
        (self.folder / "a").write_text("not staged\n", encoding="utf-8")
        rewrite(self.repo, "amend")
        self.assertEqual(self.git("show", "HEAD:b"), "staged")
        self.assertEqual((self.folder / "a").read_text(encoding="utf-8"), "not staged\n")
        self.refuses("nothing is staged", "amend")

    def test_pushed_commits_are_refused(self):
        self.git("push", "-q", "origin", "feat/x")
        for args in (["amend", None, "new"], ["reset", "HEAD~1"]):
            self.refuses("already pushed", *args)

    def test_commits_of_others_are_refused(self):
        self.commit("c", "three", "--author", "you <you@x.org>")
        self.refuses("another author", "reset", "main")

    def test_commits_on_another_branch_are_refused(self):
        self.git("branch", "feat/stacked")
        self.refuses("feat/stacked", "amend", message="new")

    def test_uncommitted_and_untracked_files_are_kept(self):
        self.git("rm", "-q", "--cached", "b")
        self.git("commit", "-qm", "untrack b")
        self.refuses("untracked file 'b'", "reset", "HEAD~1")
        (self.folder / "a").write_text("mine or not\n", encoding="utf-8")
        for action in ("reset", "rebase"):
            self.refuses("uncommitted", action, "main")
        self.assertEqual((self.folder / "a").read_text(encoding="utf-8"), "mine or not\n")

    def write(self, name, text="local"):
        path = self.folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def test_untracked_files_are_kept_from_a_subfolder_too(self):
        self.write("sub/n", "old")
        self.write("top n\u00e9", "old")
        self.git("add", "-A")
        self.git("commit", "-qm", "add both")
        self.git("rm", "-q", "--cached", "sub/n", "top n\u00e9")
        self.git("commit", "-qm", "untrack both")
        self.write("sub/other", "x")
        self.refuses("untracked file 'sub/n'", "reset", "HEAD~1")
        (self.folder / "sub" / "n").unlink()
        self.repo = Repo(self.folder / "sub")
        self.refuses("untracked file 'top n", "reset", "HEAD~1")

    def test_a_folder_in_the_place_of_a_file_is_kept(self):
        for tracked, local in (("d", "d/p"), ("e/p", "e")):
            with self.subTest(tracked=tracked):
                self.write(tracked, "old")
                self.git("add", "-A")
                self.git("commit", "-qm", "add")
                self.git("rm", "-q", tracked)
                self.git("commit", "-qm", "remove")
                kept = self.write(local)
                self.refuses("untracked file", "reset", "HEAD~1")
                self.assertEqual(kept.read_text(encoding="utf-8"), "local")
                kept.unlink()
                self.git("reset", "-q", "--hard", "HEAD~2")
                if (self.folder / "d").is_dir():
                    (self.folder / "d").rmdir()

    def test_a_nested_repo_is_kept(self):
        self.write("n/p", "old")
        self.git("add", "-A")
        self.git("commit", "-qm", "add")
        self.git("rm", "-q", "n/p")
        self.git("commit", "-qm", "remove")
        subprocess.run(["git", "init", "-q", str(self.folder / "n")], check=True)
        self.write("n/p")
        self.refuses("untracked file 'n'", "reset", "HEAD~1")

    def test_ignored_files_survive_a_rebase(self):
        self.git("switch", "-q", "main")
        self.write("data.csv", "theirs")
        self.write(".gitignore", "*.csv\n")
        self.git("add", "-f", "data.csv", ".gitignore")
        self.git("commit", "-qm", "force add data")
        self.git("switch", "-q", "feat/x")
        kept = self.write("data.csv")
        self.refuses("untracked file 'data.csv'", "rebase", "main")
        self.assertEqual(kept.read_text(encoding="utf-8"), "local")

    def test_an_ignored_file_survives_a_folder_rename(self):
        self.git("switch", "-q", "main")
        self.write("old/a", "1\n2\n3\n")
        self.write("old/b", "4\n5\n6\n")
        self.write(".gitignore", "*.csv\n")
        self.git("add", "-A")
        self.git("commit", "-qm", "add old")
        self.git("switch", "-q", "-c", "feat/y")
        self.write("old/n.csv", "branch")
        self.git("add", "-f", "old/n.csv")
        self.git("commit", "-qm", "add data")
        self.git("switch", "-q", "main")
        self.git("mv", "old", "new")
        self.git("commit", "-qm", "rename old to new")
        self.git("switch", "-q", "feat/y")
        kept = self.write("new/n.csv")
        rewrite(self.repo, "rebase", "main")
        self.assertEqual(kept.read_text(encoding="utf-8"), "local")
        self.assertEqual(self.git("show", "HEAD:old/n.csv"), "branch")

    def test_edits_in_a_submodule_are_seen(self):
        origin = self.folder.parent / "module"
        subprocess.run(["git", "clone", "-q", str(self.folder.parent / "remote.git"), str(origin)], check=True)
        subprocess.run(["git", "-C", str(origin), "switch", "-q", "main"], check=True)
        self.git("-c", "protocol.file.allow=always", "submodule", "--quiet", "add", str(origin), "s")
        self.git("commit", "-qm", "add module")
        self.commit("c", "three")
        self.git("config", "submodule.s.ignore", "dirty")
        self.git("config", "submodule.recurse", "true")
        self.write("s/a", "edited")
        self.refuses("uncommitted", "reset", "HEAD~1")
        self.git("-C", "s", "restore", "a")
        self.refuses("submodule changes", "reset", "HEAD~2")

    def test_a_push_the_clone_does_not_track_is_found(self):
        self.git("config", "remote.origin.fetch", "+refs/heads/main:refs/remotes/origin/main")
        self.git("push", "-q", "origin", "feat/x")
        self.assertEqual(self.git("for-each-ref", "refs/remotes/origin/feat"), "")
        self.refuses("already pushed", "amend", message="new")
        self.assertEqual(self.git("for-each-ref", "refs/rewrite-check"), "")
        self.git("remote", "set-url", "origin", "/no/such/remote")
        self.refuses("can't check what is pushed", "amend", message="new")

    def test_an_unfinished_cherry_pick_is_refused(self):
        (self.folder / ".git" / "sequencer").mkdir()
        self.refuses("unfinished", "amend", message="new")

    def test_a_conflict_leaves_everything_as_it_was(self):
        self.git("switch", "-q", "main")
        self.commit("b", "other")
        self.git("switch", "-q", "feat/x")
        self.refuses("nothing changed", "rebase", "main")
        self.assertEqual(self.git("status", "--porcelain"), "")


if __name__ == "__main__":
    unittest.main()
