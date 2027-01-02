#!/usr/bin/env python3
"""Build and test a repo with one command: everything, or with --quick only the fast part."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

JOBS = min(8, max(1, (os.cpu_count() or 2) // 2))
NO_TESTS = re.compile(r"^(?:Ran 0 tests|No tests were found|no tests ran|=+ no tests ran)", re.MULTILINE)


def load_steps(repo):
    """The repo's gate.json, or steps for the build and test files it has."""
    config = repo / "gate.json"
    if config.is_file():
        return json.loads(config.read_text(encoding="utf-8"))
    steps = {"build": [], "quick": [], "full": []}
    if (repo / "build" / "CMakeCache.txt").is_file():
        steps["build"].append("cmake --build build --parallel %d" % JOBS)
        steps["quick"].append("cd build && ctest --output-on-failure")
    for folder in ("tests", "test"):
        if any((repo / folder).glob("test_*.py")):
            steps["quick"].append("python3 -m unittest discover -s %s" % folder)
    return steps


def run_step(repo, step):
    """Run one shell command; a missing `needs` program means not run, and a run without tests fails."""
    step = {"run": step} if isinstance(step, str) else step
    if step.get("needs") and not shutil.which(step["needs"]):
        return {"name": step["run"], "state": "NOT RUN", "seconds": 0.0, "lines": ["%s is missing here" % step["needs"]]}
    start = time.perf_counter()
    done = subprocess.run(
        step["run"], cwd=str(repo), shell=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, universal_newlines=True
    )
    lines = [line for line in done.stdout.splitlines() if line.strip()]
    passed = done.returncode == 0
    if passed and NO_TESTS.search(done.stdout):
        passed = False
        lines.append("no test ran")
    return {
        "name": step["run"],
        "state": "PASS" if passed else "FAIL",
        "seconds": time.perf_counter() - start,
        "lines": lines[-2:] if passed else lines[-25:],
    }


def git(repo, *args, **env):
    """Return git's output, run with `env` added to the environment; raise OSError when it fails."""
    command = ["git", "-C", str(repo)] + list(args)
    done = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=dict(os.environ, **env))
    if done.returncode:
        raise OSError("git %s: %s" % (args[0], done.stderr.decode("utf-8", "replace").strip()))
    return done.stdout.decode("utf-8", "surrogateescape")


def find_in_file(root, name, pattern):
    """Places where `pattern` occurs in a file's name, link target or text."""
    path = root / name
    if path.is_symlink():
        lines = [name, os.readlink(str(path))]
    elif path.is_file():
        lines = [name] + path.read_text(encoding="utf-8", errors="replace").splitlines()
    else:
        lines = [name]
    return ["%s:%d" % (name, n) for n, line in enumerate(lines) if pattern.search(line)]


def find_private_words(repo, words):
    """Search staged files, their working copies, commit messages and authors."""
    pattern = re.compile("|".join("(?:%s)" % word for word in words), re.IGNORECASE)
    top = Path(git(repo, "rev-parse", "--show-toplevel").rstrip("\n"))
    if git(top, "rev-parse", "--is-shallow-repository").strip() != "false":
        raise OSError("the clone is shallow, so older commits can't be checked")
    hits = []
    tree = git(top, "write-tree").strip()
    with tempfile.TemporaryDirectory() as folder:
        staged, index = Path(folder) / "files", str(Path(folder) / "index")
        git(top, "read-tree", tree, GIT_INDEX_FILE=index)
        git(top, "checkout-index", "--all", "--prefix=%s/" % staged, GIT_INDEX_FILE=index)
        for name in filter(None, git(top, "ls-files", "-z").split("\0")):
            found = find_in_file(staged, name, pattern) + find_in_file(top, name, pattern)
            hits += sorted(set(found), key=found.index)
    for commit in git(top, "log", "--format=%h %an %ae %cn %ce %B%x00").split("\0"):
        if pattern.search(commit):
            hits.append("commit " + commit.split()[0])
    return hits


def check_private_words(repo):
    """Fail when a pattern from the file in `git config gate.privateWords` occurs, or when that can't be checked."""
    command = ["git", "-C", str(repo), "config", "--get", "gate.privateWords"]
    path = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True).stdout.strip()
    if not path:
        return None
    try:
        words = [line for line in Path(path).expanduser().read_text(encoding="utf-8").splitlines() if line.strip()]
        hits = find_private_words(repo, words) if words else ["%s is empty" % path]
    except (OSError, re.error) as error:
        hits = ["not checked: %s" % error]
    return {"name": "private words", "state": "FAIL" if hits else "PASS", "seconds": 0.0, "lines": hits[:25]}


def run_gate(repo, quick=False):
    """Build first, then run the tests side by side; a failed build ends the run."""
    steps = load_steps(repo)
    results = []
    for step in steps.get("build", []):
        results.append(run_step(repo, step))
        if results[-1]["state"] == "FAIL":
            return results
    tests = steps.get("quick", []) + ([] if quick else steps.get("full", []))
    with ThreadPoolExecutor(JOBS) as pool:
        results += pool.map(lambda step: run_step(repo, step), tests)
    words = check_private_words(repo)
    return results + ([words] if words else [])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", nargs="?", default=".", help="the repo's folder (default: this one)")
    parser.add_argument("--quick", action="store_true", help="per commit: build and fast tests only")
    args = parser.parse_args()
    results = run_gate(Path(args.repo).resolve(), args.quick)
    for result in results:
        print("%-7s %5.1fs  %s" % (result["state"], result["seconds"], result["name"]))
        for line in result["lines"] if result["state"] != "PASS" else []:
            print("        " + line)
    if not any(result["state"] == "PASS" for result in results):
        print("Nothing passed: add a gate.json or run the repo's own checks.")
        return 2
    return 1 if any(result["state"] == "FAIL" for result in results) else 0


if __name__ == "__main__":
    sys.exit(main())
