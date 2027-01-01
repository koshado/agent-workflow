#!/usr/bin/env python3
"""Merge settings.json and settings.private.json into the live settings of every Claude account on this PC."""
import json
import shutil
import sys
from pathlib import Path

ACCOUNTS = (".claude", ".claude-2")
GUARD = "claude/mods/usage-guard"
PLUGINS = "CLAUDE_CODE_PLUGIN_DIRS"
RETIRED = (
    "Bash(git *push* feat/*)",
    "Bash(git *push* fix/*)",
    "Bash(git push *feat/*)",
    "Bash(git push *fix/*)",
    "Bash(git -C * push *feat/*)",
    "Bash(git -C * push *fix/*)",
)


def merge(live, ours):
    """Ours wins, except that lists only gain entries and keys we don't set stay."""
    if isinstance(live, dict) and isinstance(ours, dict):
        return {**live, **{key: merge(live.get(key), value) for key, value in ours.items()}}
    if isinstance(live, list) and isinstance(ours, list):
        return live + [entry for entry in ours if entry not in live]
    return ours


def drop_retired(live, ours):
    """The live settings without the ask and deny rules that this repo has replaced or moved."""
    rules = dict(live.get("permissions") or {})
    wanted = ours.get("permissions") or {}
    for name in ("ask", "deny"):
        if name in rules:
            rules[name] = [entry for entry in rules[name] if entry not in RETIRED or entry in wanted.get(name, [])]
    return {**live, "permissions": rules}


def load(folder):
    """The shared settings, with the private ones merged in when that file exists."""
    settings = json.loads((folder / "settings.json").read_text(encoding="utf-8"))
    private = folder / "settings.private.json"
    return merge(settings, json.loads(private.read_text(encoding="utf-8"))) if private.exists() else settings


def plugin_dirs(live, ours, guard):
    """The account's own plugin folders and ours, then the usage guard."""
    raw = ":".join((settings.get("env") or {}).get(PLUGINS, "") for settings in (live, ours))
    dirs = [d.strip() for d in raw.replace(",", ":").split(":") if d.strip()]
    return ":".join([d for d in dict.fromkeys(dirs) if Path(d).name != Path(guard).name] + [guard])


def wanted(live, ours, guard):
    """The settings an account should have: the live ones with ours merged in and the usage guard's path set."""
    new = merge(drop_retired(live, ours), ours)
    new["env"][PLUGINS] = plugin_dirs(live, ours, guard)
    return new


def guard_folder(home):
    """The usage guard in the checkout that ~/.claude/CLAUDE.md links to, or else in this one."""
    link = home / ".claude" / "CLAUDE.md"
    checkout = link.resolve().parent if link.is_symlink() else Path(__file__).resolve().parents[1]
    return checkout / GUARD


def apply(home, ours):
    """Update each account's settings.json and return one line per account."""
    guard = str(guard_folder(home))
    report = []
    for name in ACCOUNTS:
        path = home / name / "settings.json"
        if not path.parent.is_dir():
            report.append(f"{name}: no such account on this PC")
            continue
        text = path.read_text(encoding="utf-8") if path.is_file() else ""
        try:
            live = json.loads(text or "{}")
        except ValueError as error:
            report.append(f"{name}: NOT updated, settings.json is not valid JSON: {error}")
            continue
        new = wanted(live, ours, guard)
        if new == live:
            report.append(f"{name}: up to date")
            continue
        if text:
            shutil.copy(path, path.with_name("settings.json.bak"))
        path.write_text(json.dumps(new, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        report.append(f"{name}: updated" + (", old file kept as settings.json.bak" if text else ""))
    return report


if __name__ == "__main__":
    if not guard_folder(Path.home()).is_dir():
        sys.exit(f"Nothing changed: no usage guard at {guard_folder(Path.home())}. Check where ~/.claude/CLAUDE.md links to.")
    settings = load(Path(__file__).parent)
    print("\n".join(apply(Path.home(), settings)))
