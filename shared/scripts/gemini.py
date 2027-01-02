#!/usr/bin/env python3
"""Hand a review to Gemini through the Antigravity CLI, on a PC or in a cloud session."""
import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
INSTALLER = "https://antigravity.google/cli/install.sh"
SCREEN = "agy-login"
READ_COMMANDS = ("git diff", "git log", "git show", "git status", "ls")
RUN_LIMIT_S = 1800
STOP_LIMIT_S = 15
KINDS = {"review": ("plan", "gemini-4-neon-high")}


class Failed(Exception):
    """A reason why Gemini can't do the task now."""


def in_cloud():
    return os.environ.get("CLAUDE_CODE_REMOTE") == "true"


def agy():
    """Path of the program, or None."""
    folders = [os.environ.get("PATH", ""), str(Path.home() / ".local/bin"), str(Path.home() / ".gemini/bin")]
    return shutil.which("agy", path=os.pathsep.join(folders))


def call(*args, **options):
    """Run a command and return it with its output as text. `env` adds to the environment. A command that takes too long
    gets time to stop what it started itself."""
    env = dict(os.environ, **options.pop("env", {}))
    if in_cloud():
        env["AGY_CLI_FORCE_FILE_TOKEN_STORAGE"] = "1"  # a container has no keyring
    given, limit = options.pop("input", None), options.pop("timeout", 300)
    options.setdefault("stdin", subprocess.DEVNULL if given is None else subprocess.PIPE)
    with subprocess.Popen(list(args), env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding="utf-8", errors="surrogateescape", **options) as running:
        try:
            out, err = running.communicate(given, timeout=limit)
        except subprocess.TimeoutExpired:
            running.terminate()
            try:
                running.wait(STOP_LIMIT_S)
            except subprocess.TimeoutExpired:
                running.kill()
            raise Failed("%s did not stop within %d seconds." % (args[0], limit))
        except BaseException:
            running.kill()
            raise
    return subprocess.CompletedProcess(args, running.returncode, out, err)


def tracked_state():
    """The commit and the uncommitted changes to tracked files of the current repo."""
    return call("git", "rev-parse", "HEAD").stdout, call("git", "diff", "--binary", "HEAD").stdout


def signed_in():
    return call(agy(), "login", "--status").returncode == 0


def setup():
    """Install agy in a cloud session and link the rules there. A PC is set up by SETUP.md."""
    if not in_cloud():
        if not agy():
            raise Failed("agy is not installed on this PC: SETUP.md, case D")
        return
    if not agy():
        script = call("curl", "-fsSL", INSTALLER)
        done = call("bash", "-s", input=script.stdout) if script.returncode == 0 else script
        if done.returncode or not agy():
            raise Failed("agy could not be installed. SETUP.md, case E, names the sites to allow.\n" + (done.stdout + done.stderr)[-600:])
    config = Path.home() / ".gemini/config"
    links = {Path.home() / ".gemini/GEMINI.md": REPO / "agy/GEMINI.md", config / "plugins/personal-workflow": REPO / "agy/personal-workflow"}
    links.update({config / "skills" / path.name: path for path in (REPO / "agy/skills").iterdir() if path.is_dir()})
    for link, target in links.items():
        link.parent.mkdir(parents=True, exist_ok=True)
        if link.is_symlink() or not link.exists():
            link.unlink() if link.is_symlink() else None
            link.symlink_to(target)


def screen():
    return call("tmux", "capture-pane", "-p", "-J", "-t", SCREEN).stdout


def wait_for(found, seconds):
    """The first true answer of `found`, or None after that many seconds."""
    end = time.time() + seconds
    while time.time() < end:
        answer = found()
        if answer:
            return answer
        time.sleep(1)
    return None


def login(code):
    """Without a code, open the sign-in and return its link. With the code, finish it."""
    if signed_in():
        return "Already signed in."
    if not in_cloud():
        raise Failed("Run `agy login` in a terminal on this PC. It opens the browser.")
    if code:
        if call("tmux", "has-session", "-t", SCREEN).returncode:
            raise Failed("The sign-in has stopped, so this code is useless. Run `login` again for a new link.")
        call("tmux", "send-keys", "-t", SCREEN, "-l", code)
        time.sleep(1)
        call("tmux", "send-keys", "-t", SCREEN, "Enter")
        if not wait_for(signed_in, 30):
            raise Failed("The code was not accepted. Run `login` again for a new link.\n" + screen()[-300:])
        call("tmux", "kill-session", "-t", SCREEN)
        return "Signed in."
    call("tmux", "kill-session", "-t", SCREEN)
    call("tmux", "new-session", "-d", "-s", SCREEN, "-x", "1500", "-y", "50", "env", "AGY_CLI_FORCE_FILE_TOKEN_STORAGE=1", agy())
    if not wait_for(lambda: "Continue with Google" in screen(), 30):
        raise Failed("agy did not show its sign-in.\n" + screen()[-600:])
    call("tmux", "send-keys", "-t", SCREEN, "Enter")
    link = wait_for(lambda: re.search(r"https://accounts\.google\.com/\S+", screen()), 30)
    if not link:
        raise Failed("agy did not show a link.\n" + screen()[-600:])
    return link.group(0)


def run(folder, kind, allow, model, conversation):
    """Let Gemini do `task.md` in `folder`, save the answer there and return it."""
    if not agy() or not signed_in():
        raise Failed("Gemini is not ready. Run `setup`, then `login`.")
    folder = Path(folder).resolve()
    if not (folder / "task.md").exists():
        raise Failed("%s has no task.md" % folder)
    mode, usual = KINDS[kind]
    commands = list(READ_COMMANDS) + allow
    readable = (REPO, Path.home() / ".gemini/GEMINI.md", Path.home() / ".gemini/config")
    settings = {"permissions": {"allow": ["command(%s)" % c for c in commands] + ["read_file(%s)" % path for path in readable]}}
    prompt = ("Read %s/task.md with your file tool and do what it says. Read and search with your file tools. In the shell only these "
              "commands work, one at a time, without pipes or cd: %s. Anything else ends this "
              "run, and so does reading a file outside the current folder, %s and %s.") % (
                  folder, ", ".join(commands), folder, ", ".join(map(str, readable)))
    args = [agy(), "--no-server", "--model", model or usual, "--mode", mode, "--add-dir", str(folder), "--settings", json.dumps(settings),
            "--output-format", "json", "--print-timeout", "%ds" % RUN_LIMIT_S]
    if conversation:
        args += ["--conversation", conversation]
    before = tracked_state()
    if not before[0]:
        raise Failed("Start a review inside a git repo that has a commit.")
    done = call(*(args + ["-p", prompt]), timeout=RUN_LIMIT_S + 60)
    number = len(list(folder.glob("answer-*.json"))) + 1
    (folder / ("answer-%d.json" % number)).write_text(done.stdout, encoding="utf-8", errors="surrogateescape")
    if tracked_state() != before:
        raise Failed("The review changed files in this repo. Look at `git status` and `git log` before you go on.")
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        raise Failed("Gemini gave no answer.\n" + (done.stdout + done.stderr)[-600:])
    if done.returncode or answer.get("status") != "SUCCESS" or not (answer.get("response") or "").strip():
        raise Failed("The run failed: %s\n%s" % (answer.get("status"), done.stderr[-600:]))
    return answer, model or usual


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parts = parser.add_subparsers(dest="part", required=True)
    parts.add_parser("setup", help="install in a cloud session, and say whether you are signed in")
    parts.add_parser("login", help="get the sign-in link, or finish with the code").add_argument("code", nargs="?")
    task = parts.add_parser("run", help="let Gemini do FOLDER/task.md in the current repo")
    task.add_argument("kind", choices=sorted(KINDS))
    task.add_argument("folder")
    task.add_argument("--allow", action="append", default=[], help="a command Gemini may run, such as 'python3 -m pytest'")
    task.add_argument("--model")
    task.add_argument("--conversation", help="go on with an earlier run")
    args = parser.parse_args()
    try:
        if args.part == "run":
            answer, model = run(args.folder, args.kind, args.allow, args.model, args.conversation)
            print("%s\n\nmodel: %s\nconversation: %s" % (answer["response"], model, answer.get("conversation_id")))
            if answer.get("denied_actions"):
                print("REFUSED: %s. The answer may be unfinished." % answer["denied_actions"])
                sys.exit(2)
            return
        setup()
        if args.part == "login":
            print(login(args.code))
        else:
            print("Ready." if signed_in() else "Installed, not signed in. Run `login`.")
    except Failed as reason:
        sys.exit(str(reason))


if __name__ == "__main__":
    main()
