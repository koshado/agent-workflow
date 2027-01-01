# Setup

**First, check.** This changes nothing and shows whether this PC or cloud session is set up, and which case repairs it:
```
python3 <repo>/shared/scripts/check_setup.py
```
If it says "Set up correctly", tell the user in one line and go on with their task. Otherwise show them the FIX lines and
do the cases those lines name, step by step. The README explains what each part does.

| The user wants | Do |
|---|---|
| A PC set up for the first time | A, then D if `agy` is installed |
| A PC moved here from an older checkout such as agent-md | B, which ends in A, then D |
| The newest version on a PC that is already set up | C |
| Gemini set up or tested | D |
| Cloud sessions set up | E |

- Replace `<repo>` with the absolute path of this checkout, the main one and not a worktree, and `<ws>` with a workspace.
- `~/.claude-2` and `~/.gemini` are a second Claude account and Antigravity. Skip their commands if the folder doesn't exist.
- If a step doesn't give the result it names, stop and show the user the output.
- If Claude Code refuses a command, give it to the user to run.

## A. Set up a PC
**1. Look first.** Our links replace files of the same name. If this lists one of our names as a real file or folder (no
`->`), show the user and wait. A missing folder is fine: step 2 or 3 makes it.
```
ls -l ~/.claude ~/.claude/skills ~/.claude/agents ~/.claude/hooks
ls -l ~/.claude-2 ~/.claude-2/skills ~/.claude-2/agents ~/.claude-2/hooks
ls -l ~/.gemini ~/.gemini/config/skills ~/.gemini/config/plugins
```

**2. Link the Claude files.**
```
mkdir -p ~/.claude/skills ~/.claude/agents ~/.claude/hooks
ln -sfn <repo>/CLAUDE.md ~/.claude/CLAUDE.md
ln -sfn <repo>/shared/skills/* ~/.claude/skills/
ln -sfn <repo>/claude/agents/*.md ~/.claude/agents/
ln -sfn <repo>/shared/hooks/handover_guard.py ~/.claude/hooks/handover_guard.py
```
Second account:
```
mkdir -p ~/.claude-2/skills ~/.claude-2/agents ~/.claude-2/hooks
ln -sfn <repo>/CLAUDE.md ~/.claude-2/CLAUDE.md
ln -sfn <repo>/shared/skills/* ~/.claude-2/skills/
ln -sfn <repo>/claude/agents/*.md ~/.claude-2/agents/
ln -sfn <repo>/shared/hooks/handover_guard.py ~/.claude-2/hooks/handover_guard.py
```

**3. Link the Antigravity files.**
```
mkdir -p ~/.gemini/config/skills ~/.gemini/config/plugins
ln -sfn <repo>/agy/GEMINI.md ~/.gemini/GEMINI.md
ln -sfn <repo>/agy/skills/* ~/.gemini/config/skills/
ln -sfn <repo>/agy/personal-workflow ~/.gemini/config/plugins/personal-workflow
```

**4. Join the private parts,** if the workspace has a notes repo at `<ws>/src/md_files` that holds these files. Repeat the
first line for each workspace.
```
ln -sfn <ws>/src/md_files/workspaces/<name of ws>/AGENTS.md <ws>/src/AGENTS.md
ln -sfn <ws>/src/md_files/claude/settings.json <repo>/claude/settings.private.json
git -C <repo> config gate.privateWords <ws>/src/md_files/private_words.txt
```

**5. Write the settings.** Each line should say "updated" or "up to date"; "no such account" is fine with one account.
```
python3 <repo>/claude/apply_settings.py
```

**6. Add the handover hook.** The script leaves it out. Merge this into `settings.json` of each account, unless it is there
already, and keep the hooks that exist:
```json
{
  "hooks": {
    "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "[ -f \"$HOME/.claude/hooks/handover_guard.py\" ] && python3 \"$HOME/.claude/hooks/handover_guard.py\" || echo '{}'"}]}],
    "Stop": [{"hooks": [{"type": "command", "command": "[ -f \"$HOME/.claude/hooks/handover_guard.py\" ] && python3 \"$HOME/.claude/hooks/handover_guard.py\" || echo '{}'"}]}]
  }
}
```

**7. Check.** The first command should show no FIX, except that the usage guard starts with the next session. The second
should show no FAIL.
```
python3 <repo>/shared/scripts/check_setup.py
python3 <repo>/shared/scripts/gate.py <repo>
```
Then ask the user to restart open sessions.

## B. Move from an older checkout
If the user's notes hold a list for this move, its order and its extra steps win.

1. Ask the user to close other sessions, because they read their rules from the old folder.
2. Look for open work in the old checkout. Every change must be committed and pushed, and no extra worktree listed.
   ```
   git -C <repo> status -sb
   git -C <repo> stash list
   git -C <repo> worktree list
   ```
3. Keep the old folder under another name and clone this repo in its place, so that existing links stay valid.
   ```
   mv <repo> <repo>-archive
   git clone https://github.com/koshado/agent-workflow <repo>
   ```
4. Bring over what git doesn't hold. Skip what the old folder doesn't have.
   ```
   cp <repo>-archive/review_log.md <repo>/review_log.md
   cp -r <repo>-archive/shared/skills/research/fields <repo>/shared/skills/research/fields
   ln -sfn <repo>-archive/evals/tasks <repo>/evals/tasks
   ```
5. Do case A. Delete nothing: the user decides when the old folder goes.

## C. Update a PC
```
git -C <repo> pull --ff-only
```
Then do steps 2, 3, 5 and 7 of case A. They add new skills and settings and change nothing that is up to date.

## D. Set up and test Gemini
This lets Claude hand work to Antigravity, as `shared/skills/gemini/SKILL.md` describes. Use a new folder in the scratchpad
as `<test>`. Run each `agy` command in the background, and stop it after 5 minutes.

1. Is it there? If not, or if it asks for a sign-in later, the user installs it or runs `agy` once in a terminal to sign in.
   ```
   agy --version
   agy --help
   ```
2. Compare `--help` with the command in the skill. Every option has to exist.
3. Make a small repo and a folder outside it:
   ```
   mkdir -p <test>/repo <test>/task
   git -C <test>/repo init -q
   echo "def add(a, b): return a - b" > <test>/repo/calc.py
   git -C <test>/repo add calc.py
   git -C <test>/repo commit -q -m "test: add calc"
   echo "Review calc.py. Name the bug in one sentence. Change nothing." > <test>/task/review.md
   echo "Fix the bug in calc.py. Edit the file only, don't commit." > <test>/task/fix.md
   ```
4. Reviewer, run in `<test>/repo`. It passes when `response` in `review.json` names the minus sign and `git status` is clean.
   ```
   agy --no-server --model gemini-4-neon-high --mode plan --add-dir <test>/task --output-format json --print-timeout 280s -p "Read <test>/task/review.md and do what it says." < /dev/null > <test>/review.json
   ```
5. Coder, run in `<test>/repo`. It passes when `git diff` shows `a + b` and `git log` still has one commit.
   ```
   agy --no-server --model gemini-4-neon-medium --mode accept-edits --add-dir <test>/task --output-format json --print-timeout 280s -p "Read <test>/task/fix.md and do what it says." < /dev/null > <test>/fix.json
   ```
6. If an option or model name is wrong, find the right one in `agy --help`, correct it here and in the skill, and test again.
   Never solve a refusal with `--dangerously-skip-permissions`. Tell the user what passed, what failed and what you changed,
   then delete `<test>`.

## E. Set up cloud sessions
Once per Claude account, in a cloud session of that account:

1. Save `claude/cloud/setup.sh`, unchanged, as the setup script of the user's cloud environment. With the environment tools
   (`get_environment`, `update_environment`) you propose it and the user approves. Without them, the user pastes it into the
   environment's settings, under Setup script.
2. Start a new session and run the check at the top of this file there.

A session that was started before the script was saved never gets it: it runs without these rules and without the usage
guard. Push its work and carry on in a new session.

`agy` isn't available there, so the Gemini option works only on a PC.
