#!/usr/bin/env python3
"""Amend, rebase or hard-reset local commits: refuse what could lose work, and keep a backup."""
import argparse
import os
import subprocess
import sys
import time
from pathlib import Path

UNFINISHED = ("rebase-merge", "rebase-apply", "sequencer", "MERGE_HEAD", "CHERRY_PICK_HEAD", "REVERT_HEAD")
REMOTE_HEADS = "refs/rewrite-check"
SUBMODULE_MODE = "160000"


class Refused(Exception):
    """A reason not to touch the repo."""


class Repo:
    def __init__(self, path):
        self.path = str(path)
        self.path = self.read("rev-parse", "--show-toplevel")

    def run(self, *args):
        return subprocess.run(
            ["git", "-C", self.path, "-c", "submodule.recurse=false"] + list(args),
            env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            encoding="utf-8",
            errors="surrogateescape",
        )

    def read(self, *args):
        done = self.run(*args)
        if done.returncode:
            raise Refused((done.stderr or done.stdout).strip())
        return done.stdout.strip("\n")

    def lines(self, *args):
        return self.read(*args).splitlines()

    def paths(self, *args):
        return {path.rstrip("/") for path in self.read(*args).split("\0") if path}


def check_state(repo, action):
    """Return the branch, or refuse an unfinished git operation and uncommitted changes."""
    for name in UNFINISHED:
        if Path(repo.path, repo.read("rev-parse", "--git-path", name)).exists():
            raise Refused("another git operation is unfinished (%s)" % name)
    branch = repo.read("rev-parse", "--abbrev-ref", "HEAD")
    if branch == "HEAD":
        raise Refused("no branch is checked out")
    if action != "amend" and repo.read("status", "--porcelain", "--untracked-files=no", "--ignore-submodules=none"):
        raise Refused("tracked files have uncommitted changes: commit them first if they are yours")
    return branch


def drop_remote_heads(repo):
    for ref in repo.lines("for-each-ref", "--format=%(refname)", REMOTE_HEADS):
        repo.read("update-ref", "-d", ref)


def fetch_remote_heads(repo):
    """Fetch every branch of every remote, because a clone may track only some of them."""
    for remote in repo.lines("remote"):
        done = repo.run("fetch", "--quiet", remote, "+refs/heads/*:%s/%s/*" % (REMOTE_HEADS, remote))
        if done.returncode:
            raise Refused("can't check what is pushed to %s: %s" % (remote, done.stderr.strip()))


def check_commits(repo, branch, commits):
    """Refuse commits that are on a remote or another branch, or by another author."""
    me = repo.read("config", "user.email")
    for commit in commits:
        name = repo.read("log", "-1", "--format=%h %s", commit)
        if repo.read("for-each-ref", "--contains", commit, REMOTE_HEADS, "refs/remotes", "refs/tags"):
            raise Refused("already pushed or tagged: " + name)
        holders = repo.lines("for-each-ref", "--contains", commit, "--format=%(refname:lstrip=2)", "refs/heads")
        others = [holder for holder in holders if holder != branch]
        if others:
            raise Refused("also on the branch %s: %s" % (others[0], name))
        if repo.read("log", "-1", "--format=%ae", commit) != me:
            raise Refused("by another author: " + name)


def parents(path):
    parts = path.split("/")
    return {"/".join(parts[:n]) for n in range(1, len(parts))}


def check_files(repo, target):
    """Refuse when git would write over a file it doesn't track, ignored ones included, or change a submodule."""
    changes = repo.lines("diff", "--raw", "HEAD", target) + repo.lines("log", "--raw", "-m", "--format=", "%s..HEAD" % target)
    if any(SUBMODULE_MODE in line.split("\t")[0] for line in changes):
        raise Refused("a submodule changes between the two commits")
    written = repo.paths("ls-tree", "-r", "-z", "--name-only", target)
    written |= repo.paths("log", "-z", "-m", "--name-only", "--format=", "%s..HEAD" % target)
    folders = set().union(*(parents(path) for path in written))
    for path in sorted(repo.paths("ls-files", "--others", "-z")):
        if path in written or path in folders or parents(path) & written:
            raise Refused("would overwrite the untracked file " + ascii(path))


def summary(repo, action, target, backup):
    if action == "rebase":
        return repo.lines("range-diff", "--no-color", "--no-patch", "%s...HEAD" % backup)
    if action == "reset":
        return ["dropped " + line for line in repo.lines("log", "--format=%h %s", "%s..%s" % (target, backup))]
    return repo.lines("diff", "--stat", backup, "HEAD") or ["only the message changed"]


def rewrite(repo, action, target=None, message=None):
    """Check, back up, run git, and return the lines to report."""
    branch = check_state(repo, action)
    old = repo.read("rev-parse", "HEAD")
    if action == "amend":
        if not message and not repo.read("diff", "--cached", "--name-only"):
            raise Refused("nothing is staged and there is no new message")
        commits = [old]
        command = ["commit", "--amend"] + (["-m", message] if message else ["--no-edit"])
    else:
        target = repo.read("rev-parse", "--verify", target + "^{commit}")
        commits = repo.lines("rev-list", "%s..HEAD" % target)
        # With directoryRenames on, git moves files to paths that check_files can't know.
        rebase = ["-c", "merge.directoryRenames=false", "rebase", target]
        command = ["reset", "--hard", target] if action == "reset" else rebase
    try:
        fetch_remote_heads(repo)
        check_commits(repo, branch, commits)
    finally:
        drop_remote_heads(repo)
    if action != "amend":
        check_files(repo, target)
    if action == "rebase" and repo.read("rev-list", "--merges", "%s..HEAD" % target):
        raise Refused("the branch holds merge commits, which a rebase would flatten")

    backup = "refs/rewrite-backup/%s/%d" % (branch, time.time_ns())
    repo.read("update-ref", backup, old)
    done = repo.run(*command)
    if done.returncode:
        if action == "rebase":
            repo.run("rebase", "--abort")
        back = repo.read("rev-parse", "HEAD") == old
        state = "nothing changed" if back else "go back with the backup " + backup
        raise Refused("git failed, %s\n%s" % (state, (done.stdout + done.stderr).strip()))
    try:
        report = summary(repo, action, target, backup)
    except Refused as error:
        report = ["done, but without a summary: %s" % error]
    return report + ["To go back: git -C %s reset --hard %s" % (repo.path, backup)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("amend", help="add the staged changes to the last commit").add_argument("-m", dest="message")
    actions.add_parser("rebase", help="move the branch's commits onto a commit").add_argument("target")
    actions.add_parser("reset", help="drop the commits after a commit").add_argument("target")
    args = vars(parser.parse_args())
    try:
        print("\n".join(rewrite(Repo(args.pop("repo")), **args)))
    except Refused as reason:
        sys.exit("Refused: %s" % reason)


if __name__ == "__main__":
    main()
