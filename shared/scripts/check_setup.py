#!/usr/bin/env python3
"""Check, without changing anything, whether this PC or cloud session is set up as SETUP.md describes."""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "claude"))
import apply_settings  # noqa: E402


def read_json(path):
    """The file's content, or an empty dict when it is missing or not valid JSON."""
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def check_links(folder, root, step):
    """Compare the links of one Claude account with the files of the checkout `root`."""
    links = {"skills/" + p.name: p for p in (REPO / "shared/skills").iterdir() if p.is_dir()}
    links.update({"agents/" + p.name: p for p in (REPO / "claude/agents").glob("*.md")})
    return compare(folder, {name: root / path.relative_to(REPO) for name, path in links.items()}, step)


def compare(folder, links, step):
    """One FIX line for each link that is missing or leads elsewhere, or one OK line."""
    wrong = []
    for name, target in sorted(links.items()):
        path = folder / name
        if not path.exists():
            wrong.append(("FIX", "%s is missing or broken: %s" % (path, step)))
        elif not target.exists() or path.resolve() != target.resolve():
            wrong.append(("FIX", "%s leads to %s, not to %s: %s" % (path, path.resolve(), target, step)))
    return wrong or [("OK", "%s: %d links" % (folder, len(links)))]


def check_pc(home):
    """Check both Claude accounts, Antigravity and this checkout."""
    found = []
    guard = str(apply_settings.guard_folder(home))
    ours = apply_settings.load(REPO / "claude")
    for account in apply_settings.ACCOUNTS:
        folder = home / account
        if not folder.is_dir():
            found.append(("NOTE", "%s: no such account on this PC" % account))
            continue
        found += check_links(folder, REPO, "case A, step 2")
        rest = {"CLAUDE.md": REPO / "CLAUDE.md", "hooks/handover_guard.py": REPO / "shared/hooks/handover_guard.py"}
        found += compare(folder, rest, "case A, step 2")
        live = read_json(folder / "settings.json")
        same = bool(live) and apply_settings.wanted(live, ours, guard) == live
        found.append(("OK", account + ": settings") if same else ("FIX", account + ": settings are old: case A, step 5"))
        hooks = live.get("hooks") or {}
        if not all("handover_guard.py" in json.dumps(hooks.get(name, "")) for name in ("UserPromptSubmit", "Stop")):
            found.append(("FIX", account + ": the handover hook is missing: case A, step 6"))
    if (home / ".gemini").is_dir():
        links = {"GEMINI.md": REPO / "agy/GEMINI.md", "config/plugins/personal-workflow": REPO / "agy/personal-workflow"}
        links.update({"config/skills/" + p.name: p for p in (REPO / "agy/skills").iterdir() if p.is_dir()})
        found += compare(home / ".gemini", links, "case A, step 3")
    if not shutil.which("agy"):
        found.append(("NOTE", "`agy` is not on the PATH, so \"Gemini reviews\" and \"Gemini codes\" don't work: case D"))
    git = ["git", "-C", str(REPO)]
    quiet = dict(stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, universal_newlines=True)
    fetched = subprocess.run(git + ["fetch", "-q", "origin", "main"], **quiet).returncode == 0
    behind = subprocess.run(git + ["rev-list", "--count", "HEAD..FETCH_HEAD"], **quiet).stdout.strip()
    if not fetched:
        found.append(("NOTE", "could not ask GitHub for a newer version"))
    elif behind != "0":
        found.append(("FIX", "this checkout misses %s commits: case C" % behind))
    return found


def check_cloud_age(root):
    """One NOTE line when the shallow cloud copy is not at its remote's newest main."""
    if not (root / ".git").exists():
        return []
    git = ["git", "-C", str(root)]
    opts = dict(
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        universal_newlines=True,
        env=dict(os.environ, GIT_TERMINAL_PROMPT="0"),
        timeout=15,
    )
    try:
        head = subprocess.run(git + ["log", "-1", "--date=short", "--format=%H %cd"], **opts)
        parts = head.stdout.strip().split()
        if head.returncode != 0 or len(parts) != 2:
            return []
        listed = subprocess.run(git + ["ls-remote", "origin", "refs/heads/main"], **opts)
    except (OSError, subprocess.TimeoutExpired):
        return []
    if listed.returncode != 0:
        return []
    local, date = parts
    remote = ""
    for line in listed.stdout.splitlines():
        fields = line.split()
        if len(fields) == 2 and fields[1] == "refs/heads/main":
            remote = fields[0]
            break
    if not remote or remote == local:
        return []
    return [(
        "NOTE",
        "this copy of the rules is from %s, not the newest main: "
        "editing the setup script or a new session after about two days brings the new rules" % date,
    )]


def check_cloud(home):
    """Check what setup.sh installs in a cloud session."""
    folder = home / ".claude"
    root = folder / "agent-md"
    if not root.is_dir():
        return [("FIX", "the setup script has not run here: case E")]
    found = check_links(folder, root, "case E")
    text = (REPO / "claude/cloud/settings.json").read_text(encoding="utf-8").replace("@HOME@", str(home))
    live = read_json(folder / "settings.json")
    same = all(live.get(key) == value for key, value in json.loads(text).items())
    found.append(("OK", "settings") if same else ("FIX", "settings are old: case E"))
    found += check_cloud_age(root)
    return found


def check_guard(home, session):
    """Look in the usage guard's log for this session."""
    path = home / ".claude" / "usage-guard.jsonl"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else []
    if any(session in line and '"guard loaded"' in line for line in lines):
        return [("OK", "the usage guard runs in this session")]
    return [("FIX", "the usage guard does NOT run in this session: repair the rest, then start a new session")]


def main():
    home = Path.home()
    found = check_cloud(home) if os.environ.get("CLAUDE_CODE_REMOTE") == "true" else check_pc(home)
    session = os.environ.get("CLAUDE_CODE_SESSION_ID")
    found += check_guard(home, session) if session else []
    for state, text in found:
        print("%-5s %s" % (state, text))
    broken = any(state == "FIX" for state, _ in found)
    print("\nNot set up correctly. The cases are in %s" % (REPO / "SETUP.md") if broken else "\nSet up correctly.")
    return int(broken)


if __name__ == "__main__":
    sys.exit(main())
