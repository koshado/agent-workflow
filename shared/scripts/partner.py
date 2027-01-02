#!/usr/bin/env python3
"""Let Claude and Gemini code and review for each other. This script passes the turns, so neither leads the other."""
from __future__ import annotations

import argparse
import json
import shutil
import sys
import time
from datetime import date
from pathlib import Path

from gemini import REPO, Failed, agy, call, in_cloud, signed_in

PAGE = REPO / "shared/skills/gemini/partner.md"
TURN_LIMIT_S = 1800
MAX_ROUNDS = 4
NOT_DONE = "coder, not done"
VERDICTS = ("I agree", "I do not agree yet")
MODELS = {"claude": "opus", "gemini": "gemini-4-neon"}
EFFORTS = {"claude": {"coder": "high", "reviewer": "medium"}, "gemini": {"coder": "medium", "reviewer": "high"}}
CLAUDE_TURN = {"env": {"CLAUDE_CODE_PLUGIN_DIRS": "", "CLAUDE_CODE_DISABLE_BACKGROUND_TASKS": "1", "BASH_MAX_TIMEOUT_MS": "1500000"}}
NO_PUSH = ("feat/", "fix/", "docs/", "chore/", "refactor/", "test/", "perf/", "build/", "ci/", "style/", "revert/")
BLOCKED = "Blocked, so not run:"


def git(folder, *args):
    done = call("git", "-C", str(folder), *args)
    if done.returncode:
        raise Failed("git %s failed: %s" % (args[0], done.stderr.strip()[-300:]))
    return done.stdout.strip()


def tried(folder, *args):
    """The output of a git command that may fail, or None if it did."""
    try:
        done = call("git", "-C", str(folder), *args)
    except Failed:
        return None
    return None if done.returncode else done.stdout.strip()


def backup(work):
    """The remote branch that keeps a cloud set's work until the merge."""
    return "feat/%s-unfinished" % work.name


def last_line(text):
    return text.splitlines()[-1].strip(" *.`")


def unchecked(review):
    """Whether a reviewer agreed although some of its commands were refused."""
    return review.startswith(BLOCKED) and last_line(review) == VERDICTS[0]


def other(name):
    return "gemini" if name == "claude" else "claude"


def ask(name, work, prompt, model, effort, conversation, allow):
    """Give one prompt to a fresh or continued agent in its own clone. Return its text, conversation and that
    conversation's cost so far. `allow` names the commands that Gemini may run without asking. Actions that the agent was
    refused stand in the text's first line."""
    program = shutil.which("claude") if name == "claude" else agy()
    if not program:
        raise Failed("%s is not installed" % name)
    if name == "claude":
        args = [program, "--model", model, "--effort", effort, "--settings", json.dumps(CLAUDE_TURN),
                "--permission-mode", "auto", "--add-dir", str(work), "--output-format", "json"]
        args += ["--resume", conversation] if conversation else []
    else:
        args = [program, "--no-server", "--model", model, "--mode", "auto", "--add-dir", str(work), "--output-format", "json",
                "--print-timeout", "%ds" % TURN_LIMIT_S,
                "--settings", json.dumps({"permissions": {"allow": ["command(%s)" % c for c in allow]}})]
        args += ["--conversation", conversation] if conversation else []
    try:
        done = call(*(args + ["-p", prompt]), cwd=str(work / name), timeout=TURN_LIMIT_S + 60, env={"PARTNER_TURN": "1"})
        answer = json.loads(done.stdout)
    except ValueError:
        raise Failed("%s gave no answer: %s" % (name, (done.stdout + done.stderr)[-400:]))
    parts = (answer.get("earlier_results") or []) + [answer.get("result") or answer.get("response") or ""]
    text = "\n\n".join(parts).strip()
    if done.returncode or answer.get("is_error") or answer.get("status", "SUCCESS") != "SUCCESS" or not text:
        raise Failed("%s failed: %s" % (name, (text or done.stderr)[-400:]))
    denied = answer.get("denied_actions") or answer.get("permission_denials")
    if denied:
        text = "%s %s\n\n%s" % (BLOCKED, json.dumps(denied)[:600], text)
    return text, answer.get("session_id") or answer.get("conversation_id"), answer.get("total_cost_usd") or 0


class Set:
    """One task from the first turn to the merge. Its state is saved after every turn."""

    def __init__(self, work):
        self.work = Path(work).resolve()
        self.file = self.work / "state.json"
        if not self.file.exists():
            raise Failed("%s holds no set. Use `start`." % self.work)
        self.state = json.loads(self.file.read_text(encoding="utf-8"))

    def save(self):
        """Write the state, and the log that both agents read, from this script's own copy."""
        new = self.file.with_suffix(".new")
        new.write_text(json.dumps(self.state, indent=1), encoding="utf-8")
        new.replace(self.file)
        (self.work / "log.md").write_text(self.log(), encoding="utf-8")

    def log(self):
        turns = ["## %d. %s, %s\n\n%s" % (t["round"], t["name"].title(), t["role"], t["text"]) for t in self.state["turns"]]
        return "\n\n".join(["# Task\n\n" + self.state["task"]] + turns) + "\n"

    def leftovers(self, name):
        """Uncommitted and new files in an agent's clone, without the log that this script writes there."""
        return git(self.work / name, "status", "--porcelain", "--untracked-files=normal", "--", ".", ":!partner_log/*-%s.md" % self.work.name)

    def turn(self, role, job, allow=()):
        """Let one agent work, trying twice. The second try starts a fresh conversation."""
        s = self.state
        name = s["first"] if role == "coder" else other(s["first"])
        prompt = ("You are %s, the %s. Read %s, then the task and all turns so far in %s/log.md. %s Your clone is the current folder. "
                  "Your reply is saved word for word as your turn.") % (name.title(), role, PAGE, self.work, job)
        started = time.time()
        for attempt in (1, 2):
            talk = s["talks"].get(name) if attempt == 1 else None
            note = " The uncommitted changes in your clone are your own, from a turn that was cut off: check them, then finish or remove them."
            if role == "reviewer":
                note = " The uncommitted changes in your clone come from your own earlier checks and are not part of the change."
            try:
                text, s["talks"][name], cost = ask(name, self.work, prompt + (note if self.leftovers(name) else ""), s["models"][name], EFFORTS[name][role], talk, allow)
                break
            except Failed as reason:
                print("%s, try %d: %s" % (name, attempt, reason), flush=True)
                if attempt == 2:
                    self.save()
                    raise Failed("Stopped. Run `go %s` to continue." % self.work)
        s["seconds"] += time.time() - started
        known = s.setdefault("costs", {})
        s["claude_usd"] += cost - known.get(talk, 0)
        known[s["talks"][name]] = cost
        if text.startswith(BLOCKED):
            print("WARNING, %s, %s: %s" % (name, role, text.splitlines()[0]), flush=True)
        return name, text

    def add(self, role, job):
        name, text = self.turn(role, job)
        turns = self.state["turns"]
        number = 1 + sum(t["role"] == role for t in turns)
        turns.append({"round": number, "name": name, "role": role, "text": text})
        self.save()
        print("round %d, %s, %s: done" % (number, name, role), flush=True)
        return text

    def say(self, words):
        """Add the user's own words as a turn. The coder goes next."""
        self.state["turns"].append({"round": 1 + sum(t["role"] == "user" for t in self.state["turns"]), "name": "user", "role": "user", "text": words})
        self.save()

    def stop(self, text):
        """Keep an unfinished coder's answer in the log, so that the user's words make sense there."""
        self.state["turns"].append({"round": 1, "name": self.state["first"], "role": NOT_DONE, "text": text})
        self.save()
        raise Failed("The coder is not done. Its answer was:\n%s\nRun `go %s`, with `--say` to answer it." % (text[-1500:], self.work))

    def finished(self):
        """The turns without unfinished ones at the end, which decide who goes next."""
        turns = list(self.state["turns"])
        while turns and turns[-1]["role"] == NOT_DONE:
            turns.pop()
        return turns

    def has_work(self):
        """Whether the coder's clone holds the last accepted commit."""
        known = self.state.get("commit")
        return not known or not call("git", "-C", str(self.work / self.state["first"]), "merge-base", "--is-ancestor", known, "HEAD").returncode

    def return_to_work(self):
        """Go back to the accepted commit if a stopped finish left the clone without it."""
        if not self.has_work():
            git(self.work / self.state["first"], "checkout", "-q", "--detach", self.state["commit"])

    def save_online(self, refs):
        """Push refs of the coder's clone, and remember the remote branches that this made."""
        clone = self.work / self.state["first"]
        for ref in refs:
            name = ref.split("refs/heads/")[-1]
            new = tried(clone, "ls-remote", "origin", "refs/heads/" + name) == ""
            if tried(clone, "push", "-q", "origin", ref) is None:
                print("Could not push %s." % name, flush=True)
                continue
            if new:
                self.state["online"] = sorted({name, *self.state.get("online", [])})
                self.save()
            print("Pushed %s." % name, flush=True)

    def clean_online(self, merged):
        """Delete the remote branches that `save_online` made, if the merged commit holds all their work."""
        clone = self.work / self.state["first"]
        for name in self.state.get("online", []):
            found = tried(clone, "ls-remote", "origin", "refs/heads/" + name)
            if found == "":
                continue
            if found is None:
                print("%s could not be checked and may still be on the remote." % name)
                continue
            held = tried(clone, "merge-base", "--is-ancestor", found.split()[0], merged) is not None
            if not held or tried(clone, "push", "-q", "origin", "--delete", "refs/heads/" + name) is None:
                print("%s is still on the remote: %s." % (name, "its work is merged, so the user can delete it on GitHub" if held else "it may hold work that is not merged"))

    def code(self):
        clone = self.work / self.state["first"]
        self.return_to_work()
        first = not any(t["role"] == "coder" for t in self.state["turns"])
        text = self.add("coder", "Take your turn as the coder.")
        if last_line(text).lower() != "done":
            self.state["turns"].pop()
            self.stop(text)
        left = self.leftovers(self.state["first"])
        if left or first and not git(clone, "log", "-1", "origin/%s..HEAD" % self.state["base"]):
            self.state["turns"].pop()
            self.save()
            what = "left these files uncommitted:\n%s\n" % left[:600] if left else "committed nothing. "
            raise Failed("The coder %sIts answer was:\n%s" % (what, text[-600:]))
        if not self.has_work():
            self.state["turns"].pop()
            self.save()
            raise Failed("The coder's commit does not contain its earlier work, %s. Run `go %s` to try again." % (self.state["commit"], self.work))
        self.state["commit"] = git(clone, "rev-parse", "HEAD")
        self.save()
        if in_cloud():
            self.save_online(["HEAD:refs/heads/" + backup(self.work)])

    def review(self):
        clone = self.work / other(self.state["first"])
        git(clone, "fetch", "-q", str(self.work / self.state["first"]), "HEAD")
        git(clone, "checkout", "-q", "-f", "--detach", "FETCH_HEAD")
        job = "The coder's last commit is checked out, and the base is `origin/%s`. Take your turn as the reviewer." % self.state["base"]
        text = self.add("reviewer", job)
        if unchecked(text):
            refused = text.splitlines()[0]
            self.state["turns"].pop()
            self.save()
            text = self.add("reviewer", job + " You agreed before, but some commands were refused. %s Check the change without them, and agree only if that is enough." % refused)
            if unchecked(text):
                self.state["turns"].pop()
                self.save()
                raise Failed("The reviewer agreed twice although checks were refused. %s\nRun them yourself, then `go %s` with `--say` and the results." % (text.splitlines()[0], self.work))
            self.state["turns"][-1]["text"] = "%s\n\n%s" % (refused, text)
            self.save()
        if last_line(text) not in VERDICTS:
            self.state["turns"].pop()
            self.save()
            raise Failed("The review did not end with a verdict. It ended with: " + text[-200:])

    def agreed(self):
        turns = self.finished()
        return bool(turns) and turns[-1]["role"] == "reviewer" and last_line(turns[-1]["text"]) == VERDICTS[0]

    def go(self):
        """Run the set. If it stops in a cloud session, push the coder's work that no remote branch holds yet, because the
        container can vanish."""
        try:
            self.run()
        except Failed:
            clone = self.work / self.state["first"]
            branches = git(clone, "for-each-ref", "--format=%(refname:short)", "refs/heads").split()
            refs = ["HEAD:refs/heads/" + backup(self.work)] + [b for b in branches if b != self.state["base"]]
            for ref in refs if in_cloud() else ():
                if not git(clone, "branch", "-r", "--contains", ref.split(":")[0]):
                    self.save_online([ref])
            raise

    def run(self):
        """Run turns until both agree, or in fast mode until the coder has answered the review. Then merge."""
        s = self.state
        while not self.agreed():
            turns = self.finished()
            roles = [t["role"] for t in turns]
            if not turns or roles[-1] != "coder":
                since = roles[::-1].index("user") if "user" in roles else len(roles)
                if roles[len(roles) - since:].count("reviewer") >= MAX_ROUNDS:
                    raise Failed("No agreement after %d rounds. Read %s/log.md, then `go` with `--say` and the user's decision." % (MAX_ROUNDS, self.work))
                self.code()
            elif s["fast"] and "reviewer" in roles:
                break
            else:
                self.review()
        self.merge()

    def merge(self):
        s = self.state
        clone = self.work / s["first"]
        self.return_to_work()
        commit = s.setdefault("commit", git(clone, "rev-parse", "HEAD"))
        rounds = sum(t["role"] == "reviewer" for t in s["turns"])
        log = "partner_log/%s-%s.md" % (date.today(), self.work.name)
        keep = not s["fast"] and not call("git", "-C", str(clone), "cat-file", "-e", "origin/%s:partner_log" % s["base"]).returncode
        if keep:
            (clone / "partner_log").mkdir(exist_ok=True)
            (clone / log).write_text(self.log(), encoding="utf-8")
        numbers = "coder: %s | %s | rounds: %d | minutes: %d | claude: $%.2f" % (
            s["first"].title(), "fast" if s["fast"] else "trial", rounds, round(s["seconds"] / 60), s["claude_usd"])
        rule = "Commit %s as it is." % log if keep else "Don't commit the log of the turns."
        push = "git push origin %s" % s["base"]
        _, text = self.turn("coder", "The turns are over. Finish as the page says, into `%s`, and push with exactly `%s`. %s "
                            "The numbers for the line: `%s`." % (s["base"], push, rule, numbers), [push])
        if last_line(text).lower() != "done":
            self.stop(text)
        git(clone, "fetch", "-q", "origin", s["base"])
        checks = [("The work", ("merge-base", "--is-ancestor", commit, "FETCH_HEAD"))]
        if keep:
            checks.append((log, ("cat-file", "-e", "FETCH_HEAD:" + log)))
        for what, check in checks:
            if call("git", "-C", str(clone), *check).returncode:
                raise Failed("%s is not on %s. The coder said:\n%s" % (what, s["base"], text[-800:]))
        blocked = ["Round %d, %s, %s. %s" % (t["round"], t["name"].title(), t["role"], t["text"].splitlines()[0])
                   for t in s["turns"] if t["text"].startswith(BLOCKED)]
        print("\n".join(["Merged into %s. %s" % (s["base"], numbers)] + blocked + ["\n%s\n\nLog: %s" % (text, log if keep else self.work / "log.md")]))
        self.clean_online(git(clone, "rev-parse", "FETCH_HEAD"))


def start(args):
    work = Path(args.work).resolve()
    if (work / "state.json").exists():
        raise Failed("%s already holds a set. Use `go`." % work)
    if not agy() or not signed_in():
        raise Failed("Gemini is not ready. Run gemini.py `setup`, then `login`.")
    url, name, email = (git(args.repo, "config", key) for key in ("remote.origin.url", "user.name", "user.email"))
    if email == "noreply@anthropic.com":
        raise Failed("Set the user's commit name and email in %s first." % args.repo)
    if args.base.startswith(NO_PUSH):
        raise Failed("The agents may not push to a branch like %s, so the set could not finish. Start from a base such as main or dev_stable." % args.base)
    if in_cloud() and tried(args.repo, "ls-remote", url, "refs/heads/" + backup(work)):
        raise Failed("The remote still has %s from an earlier set. Give <work> another name." % backup(work))
    task = Path(args.task).read_text(encoding="utf-8").strip()
    for who in MODELS:
        git(args.repo, "clone", "-q", "-b", args.base, url, str(work / who))
        git(work / who, "config", "user.name", name)
        git(work / who, "config", "user.email", email)
    gemini = args.gemini_model or "%s-%s" % (MODELS["gemini"], EFFORTS["gemini"]["coder" if args.first == "gemini" else "reviewer"])
    turns = []
    if args.existing:
        git(work / args.first, "rev-parse", *args.existing.split(".."))
        turns = [{"round": 1, "name": args.first, "role": "coder", "text": "The change exists already: `git diff %s`." % args.existing}]
    state = {"task": task, "first": args.first, "base": args.base, "fast": args.fast, "turns": turns, "talks": {}, "seconds": 0,
             "claude_usd": 0, "models": {"claude": args.claude_model, "gemini": gemini}}
    (work / "state.json").write_text(json.dumps(state), encoding="utf-8")
    one = Set(work)
    one.save()
    one.go()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parts = parser.add_subparsers(dest="part", required=True)
    new = parts.add_parser("start", help="run one task from the first turn to the merge")
    new.add_argument("work", help="a new folder, named after the task, outside every repo")
    new.add_argument("--repo", required=True, help="a checkout of the project, for its address and commit name")
    new.add_argument("--base", required=True, help="branch to start from and to merge into")
    new.add_argument("--task", required=True, help="file with the user's words")
    new.add_argument("--first", required=True, choices=sorted(MODELS), help="who codes")
    new.add_argument("--fast", action="store_true", help="stop after code, review and fix")
    new.add_argument("--existing", help="commit range on the base that only needs a review, such as a1b2..c3d4")
    new.add_argument("--claude-model", default=MODELS["claude"])
    new.add_argument("--gemini-model", help="replaces the model and its effort, such as gemini-4-neon-high")
    more = parts.add_parser("go", help="continue a set that stopped")
    more.add_argument("work")
    more.add_argument("--say", help="the user's answer or decision, in their own words")
    args = parser.parse_args()
    try:
        if args.part == "start":
            start(args)
            return
        one = Set(args.work)
        if args.say is not None:
            if not args.say.strip():
                raise Failed("`--say` needs the user's words.")
            one.say(args.say)
        one.go()
    except Failed as reason:
        sys.exit(str(reason))


if __name__ == "__main__":
    main()
