---
name: gemini
description: >
  Let Gemini (the Antigravity CLI, `agy`) review or write code inside a Claude
  session. Use only when the user asks for it in the task, such as "Gemini
  reviews", "Gemini codes" or "use AGY". Never start it on your own.
---

# Gemini as reviewer or coder

Follow the `feature` skill. Only the step named below changes, and only for this task. You stay in charge: you branch, run
the gate, commit, merge and push. Gemini reads and edits files, nothing else.

If `agy` isn't installed (cloud sessions), isn't signed in or is out of quota, say so in one line and do the step the normal
way. If a run fails for another reason, case D of `<agent-md>/SETUP.md` tests the setup.

## Run it
1. Make a folder `<scratchpad>/gemini-<topic>` and write `task.md` in it. Gemini knows nothing about this session, so the file
   holds everything it needs.
2. Run this from the repo or worktree, in the background:
   ```
   agy --no-server --model <model> --mode <mode> --add-dir <folder> --output-format json --print-timeout 1800s -p "Read <folder>/task.md and do what it says." < /dev/null > <folder>/answer.json
   ```
3. Read `response` in `answer.json`. Keep `conversation_id`: the same command with `--conversation <id>` asks a follow-up.

- An empty answer, a timeout or a refused tool is a failed run, not an approval. Try once more, then do the step the normal
  way and tell the user.
- If `agy` refuses an option, look at `agy --help`. Never add `--dangerously-skip-permissions`.

## "Gemini reviews"
Replaces `diff-reviewer` in section 4 of `feature`. Mode `plan`, model `gemini-4-neon-high` (`gemini-4-neon-medium` if that name
is refused).

- Copy `diff-reviewer.md` from `~/.claude/agents/`, `CODING_RULES.md` and the diff into the folder. `task.md` says to review as
  `diff-reviewer.md` describes, and holds what section 4 gives a reviewer. Leave out your opinion of the code.
- Treat the answer like any review: check each BLOCKER and MAJOR in the code, fix those that hold, and send the fix diff to
  the same conversation if product logic changed.
- To review a whole repo instead of a change, `task.md` holds the user's request and asks for findings with file, line and
  what goes wrong. Check each finding before you act on it.

## "Gemini codes"
Replaces the writing in section 2 of `feature`. Mode `accept-edits`, model `gemini-4-neon-medium`.

- You do section 1. `task.md` holds what counts as done, the files to start from, the interfaces that must not change and the
  tests to add. It also says: edit only files in this repo, don't change existing tests, and don't commit, switch branches
  or push.
- Don't write the code yourself meanwhile. Afterwards check with `git status` and `git diff --stat` that only expected files
  changed, run the gate and commit.
- Send a failing test's output back to the same conversation. After two failed attempts, stop and tell the user, as
  section 2 says.
- Then `diff-reviewer` reviews as usual. Gemini fixes the findings that hold, and you run the gate again.

## Log it
End the line in `review_log.md` with `| reviewer: Gemini` or `| coder: Gemini, <n> rounds`, so that we can see how good it is.
