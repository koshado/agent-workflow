# agent-workflow

My working setup for Claude Code and Antigravity (AGY): one set of rules, skills and agents for a PC with one or two
accounts and for cloud sessions from a phone. It is made for robotics and ML work in C++ and Python, where several repos
depend on each other and the code runs on older computers than the one it is written on.

What it adds to a plain install:

- `feature`: a code change from request to merge, with one independent review and no edits to existing tests.
- `usage-guard`: near a plan limit, sessions stop their agents and write a handover instead of dying in the middle.
- `no-ai-slop`, `research`, `research-auto`: writing, and work with papers.
- `gemini`: say "Gemini reviews" or "Gemini codes" in a task, and Claude hands that step to Antigravity, on the PC or
  from the phone. In "partner mode" both are masters that code and review for each other. Off otherwise.
- `gate.py`: builds and tests a repo with one command.

**Agents:** when the user points you to this repo, first run `python3 shared/scripts/check_setup.py`. It changes nothing and
says whether this machine is set up. `SETUP.md` repairs what it finds.

**To use it,** clone it, then change what is about me: the first paragraph of `CLAUDE.md` and `agy/GEMINI.md`, and the author
in `claude/cloud/CLAUDE.md`. The rules expect one private notes repo per workspace at `<ws>/src/md_files`, with open work in
`actions/` and handovers in `handover/`. Then tell an agent: "Set up this PC with `SETUP.md`". That file holds the commands for
a new PC, a move, an update, Gemini and cloud sessions. The tables below show what gets linked: each harness reads the files
through a symlink at the path it expects.

## Claude Code

| File | Linked from |
|---|---|
| `CLAUDE.md` | `~/.claude/CLAUDE.md` |
| `shared/skills/<name>`: `feature`, `gemini`, `no-ai-slop`, `research`, `research-auto` | `~/.claude/skills/<name>` |
| `claude/agents/*.md` | `~/.claude/agents/<name>.md` |
| `shared/hooks/handover_guard.py` | `~/.claude/hooks/handover_guard.py` |
| `claude/settings.json` | not linked, because Claude Code writes to the live file: run `python3 claude/apply_settings.py` |

Read by path, not linked: `guides/CODING_RULES.md` (coding rules from past mistakes) and `shared/scripts/gate.py`.

**Private parts** stay in the notes repo:

| File in the notes repo | How it joins |
|---|---|
| `workspaces/<ws>/AGENTS.md`: a workspace's own rules, its gate and which repos depend on which | linked from `<ws>/src/AGENTS.md`, imported by a one-line `CLAUDE.md` beside it |
| `claude/settings.json`: settings that name hosts or projects | linked as `claude/settings.private.json` (not in git); `apply_settings.py` merges it |
| `private_words.txt`: one pattern per line that must never be published | `git config gate.privateWords <path>` in this repo |

## The gate

`python3 shared/scripts/gate.py <repo>` builds, then runs the tests side by side; `--quick` leaves out the slow ones. It
prints one line per step and the output of those that fail. A step whose program is missing counts as not run, never as
passed.

- The steps come from the repo's `gate.json`: lists of commands under `build`, `quick` and `full`. `{"run": …, "needs":
  "<program>"}` marks a step that needs a program. This repo's own file is an example.
- Without that file it builds a configured CMake `build/` folder, runs `ctest`, and runs the Python tests in `tests/`.
- With `gate.privateWords` set, it also fails when a pattern appears in a tracked file, a commit message or an author.
  Run it before every push of this repo.

**After every pull or patch that changes `claude/settings.json`,** run this in the main checkout, not in a worktree:

```
python3 claude/apply_settings.py
```

It merges the entries into `~/.claude/settings.json` and `~/.claude-2/settings.json` (the second account, `claude2`),
keeps everything else in them, removes rules that this repo has replaced, and sets the path of the usage guard. Each
line of its output should say "updated" or "up to date"; "no such account" is fine on a PC with one account. Sessions that
are already open keep the old settings, so they run without a newly added usage guard until you restart them. A guard that
fails to load gives no warning. If Claude Code refuses to run it, give me the command.

The second account reads its own folder, so it needs the links in the table in `~/.claude-2` too.

`claude/settings.json`:

- The usual forms of a force, delete, prune or mirror push ask first, and so do `ssh`, `scp`, `sftp` and `rsync`; `sudo` is
  denied. The rules match command text, so they miss `git push origin :<branch>`, joined or shortened
  options (`-qf`, `--forc`), a script and `bash -c '…'`. Auto mode's own check and branch protection on GitHub are the guard there.
- Pushing a `feat/` or `fix/` branch asks first, and so does `git push -u`, because it usually creates a remote branch.
- Sets a 400K context window (agents, and sessions without the usage guard, compact before that; `handover_guard.py` reminds
  at 300K; its 600K limit matters only for AGY), leaves out AI attribution in commits, and turns auto memory off, so notes live only in `<ws>/src/md_files`, where AGY and
  both Claude accounts can read them.
- Agents started without a model run on Sonnet. `diff-reviewer` names Opus itself.
- Loads the mod `claude/mods/usage-guard`. From 75% of the 5-hour or 95% of the weekly limit, no new agents start and
  running ones carry on. At 85% or 97%, each running session stops its agents, writes a handover and ends the turn. Your
  next message lets it carry on, new agents included, until one last stop at 95% or 99%. A session that waits for its
  agents gets the request with the next agent's report. Idle sessions are not woken, because that would re-send their
  whole context.
  Every stop is logged in `~/.claude/usage-guard.jsonl`, for both accounts: guard loaded, agent stopped or refused,
  handover asked and written, and how the turn ended. A session without a "guard loaded" line ran unguarded.
  At 300K tokens of context, or three quarters of a smaller model's window, it stops a session the same way, also in the
  middle of a turn. Your next message doesn't lift this stop: it gives Claude 5 tool calls to hand over, and Claude has to tell
  you that the session is full. The guard also refuses every automatic compaction of a main session. Agents still compact,
  and you can still run `/compact` yourself.

`apply_settings.py` doesn't add the handover hook: step 6 of case A in `SETUP.md` does.

## Amend, rebase and reset

`python3 shared/scripts/rewrite.py <repo> amend [-m "<message>"]`, `rebase <onto>` or `reset <target>` rewrites local commits
without losing any. It refuses when a commit to be rewritten is on a remote, on another branch or by another author, when
tracked files have uncommitted changes, or when a reset would overwrite an untracked file. Otherwise it saves the old
state under `refs/rewrite-backup/`, runs git, undoes a rebase that conflicts, and prints what changed and how to go back.
It fetches every remote's branches first, so it needs the network. It can't see a push to an address that isn't a remote.

## Cloud sessions (phone)

They don't read this PC's `~/.claude`. `claude/cloud/setup.sh` copies this repo into the container and gives the session the
same `CLAUDE.md`, skills, agents and usage guard as the PC. `claude/cloud/CLAUDE.md` holds the rules that differ there, and
`claude/cloud/settings.json` the settings.

- **Install, once per account:** case E in `SETUP.md`. Repeat it only when `setup.sh` changes. It applies to new sessions only.
- **Updates:** a container keeps its copy for about two days, so a pushed rule change can take that long to arrive. Any edit
  to the setup script fetches it at once.
- **If the script can't fetch this repo,** the session gets a few basic rules and says that the others are missing.
- **Check:** `/context` lists `~/.claude/CLAUDE.md` and its two imports.

## Antigravity

Everything only AGY uses is under `agy/`.

| File | Linked from |
|---|---|
| `agy/GEMINI.md` | `~/.gemini/GEMINI.md` |
| `agy/personal-workflow/` (plugin: agents, skills, hooks) | `~/.gemini/config/plugins/personal-workflow` |
| `agy/skills/<name>` | `~/.gemini/config/skills/<name>` |

`feature`, `no-ai-slop`, `research`, `research-auto` and `handover_guard.py` are shared: the plugin links to the copies
in `shared/`.
`agy/personal-workflow/hooks/command_guard.py` is AGY's `PreToolUse` guard: it denies `sudo`, `dd`, `mkfs`, git commands
that lose work (a force push, `clean`, `checkout`, `stash drop`, a forced branch delete), feature-branch pushes and AI
attribution in commits, and asks (`force_ask`) on `git push -u`, `ssh`, `sshpass`, `scp`, `sftp` and `rsync`.

## Testing a change to the rules

`evals/ab.py` shows whether a change to the rules, skills or agents helps. It gives Claude the same tasks with two versions
of this repo, several times each. The tasks replay real changes, and hidden tests check the result, including bugs that a
review caught at the time. My tasks come from private repos, so `evals/tasks/` is not in git: add your own.

1. Ask a fresh agent what to cut from the idea, what an existing command already does, and what contradicts another rule.
   Then put it on a branch of this repo. Test one idea at a time. Many small ones can share a branch: if the branch
   doesn't help, drop them all, otherwise take them out one by one to see which mattered.
2. `python3 evals/ab.py run <ws>/data/agent-md-evals/<name> --b <branch>` compares it with `main` (pass `--harness agy`
   and `--model gemini-4-neon-medium` to run on Antigravity CLI instead of Claude Code). Above 75% of the 5-hour limit
   (85% weekly) it tapers to one run at a time, and stops starting runs at 88% of the 5-hour limit or 90% of the weekly
   one. Claude eval sandboxes disable `usage-guard` so runs aren't cut off at 75%.
   Don't run it beside normal sessions, which stop at 85%. The same command carries on later;
   `score <folder>` re-scores saved runs without starting new ones.
3. Read `report.md` in that folder. Decide on "hidden tests passed": with seven measures, one of them often looks different
   by luck. The difference has to be larger than "chance stays under", which two equal versions reach by luck 1 time in 20.
   Compare cost and time only when the hidden tests come out equal.

- The runs can't see the real repos, `~/.ssh` or old sessions of either account, and they push to a throwaway remote.
  `~/.claude/settings.json` is not part of a version: both sides use the live one.
- A new task is a folder in `evals/tasks/` with `task.json`, `prompt.md` and `hidden_test.py`. `python3 evals/ab.py check` must
  show that its hidden tests fail on the old code and pass on the real fix. A task that every version solves tells nothing.
- Each task is one repo with one branch and no vehicle, so it can't show whether a rule about branches, colleagues'
  pushes or vehicle trials helps.
- It doesn't judge writing. For that, read pairs of texts without knowing which version wrote which.

## Upkeep

- Tests: `python3 shared/scripts/gate.py`.
- After a new model, run `/doctor prompt-audit`, then send the makers' articles with "Follow `UPDATE.md`" in the same
  session. That is one session with one round of questions.
- Otherwise these rules are frozen. Change them only when real work shows a problem: a bug in `review_log.md`, the same
  friction twice, or a tool update that breaks something. Fix it with a test, hook, deny rule or script check where one can
  catch it, and with a sentence only where none can. Remove a rule that no longer changes what Claude does.
- `review_log.md` in the private notes repo holds one line per change and one per bug found after merge, for every repo. No
  project holds a log.
- `shared/skills/research/fields/` (local, not in git) holds the field guides that `research` reads, because they can contain
  unpublished results.
- `research` and `research-auto` start only when you type `/research` or `/research-auto`.
- The live links point into this checkout, so do work on this repo in a separate worktree.
