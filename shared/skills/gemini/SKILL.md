---
name: gemini
description: >
  Work with Gemini (the Antigravity CLI, `agy`): as equal partners that code and
  review for each other, or as the reviewer of one change. Use only when the user
  asks for it, such as "partner mode", "Claude and Gemini together", "Gemini
  codes", "Gemini reviews", "use AGY", or "enough logs" for the conclusion.
  Never start it on your own. For a long or hard coding task, offer partner mode
  in one line.
---

# Gemini as partner or reviewer

**Partner mode** ("partner mode", "Claude and Gemini together", "Gemini codes", "enough logs"): do "Get ready" below, then follow
`partner.md` next to this file instead of the rest of this page. "Gemini codes" is partner mode with `--first gemini`. The rest is for "Gemini reviews".

Follow the `feature` skill. Only its review step changes, and only for this task. You stay in charge: you branch, run
the gate, commit, merge and push. Gemini only reads files.

It works on the PC and in cloud sessions (phone). `<gemini>` below is `python3 <agent-md>/shared/scripts/gemini.py`, where
`<agent-md>` is `readlink -f ~/.claude/agent-md` in a cloud session.

## Get ready
Run `<gemini> setup`. It changes nothing when all is there.
- **"Ready."**: go on.
- **"not signed in", in a cloud session:** `<gemini> login` prints a Google link. Give it to the user as a tappable link and
  ask for the code. Keep the container awake meanwhile with a background `sleep 7000` (`timeout` 7200000), or the link dies. Then
  `<gemini> login '<code>'`. Each new container needs this once.
- **"not signed in", on a PC:** the user runs `agy login` in a terminal.
- **A site is blocked:** case E of `<agent-md>/SETUP.md` lists the sites.
- **Still not ready, or out of quota** (`agy usage`): say so in one line and do the step the normal way.

## Run it
1. Make a folder `<scratchpad>/gemini-<topic>` and write `task.md` in it. Gemini knows nothing about this session, so the file
   holds everything it needs. Quote the user's request word for word. Leave out who wrote the code and what you think of it.
2. Run this from the repo or worktree, in the background with `timeout` 7200000. Name each command that Gemini may run, such as the tests:
   ```
   <gemini> run review <folder> --allow "python3 -m pytest"
   ```
3. It prints the answer, the model and the conversation. `--conversation <id>` asks a follow-up in the same task. A new task
   always starts a new conversation.

- Commit before a review. The run ends with an error on an empty answer, a timeout or a review that changed tracked files. It
  prints `REFUSED` when Gemini tried a command it may not use. All of these are failed runs, not an approval. Try once more,
  then do the step the normal way and tell the user.
- Never add `--dangerously-skip-permissions`.

## "Gemini reviews"
Replaces `diff-reviewer` in section 4 of `feature`. Use `run review`.

- Copy `diff-reviewer.md` from `~/.claude/agents/`, `CODING_RULES.md` and the diff into the folder. `task.md` says to review as
  `diff-reviewer.md` describes, and holds what section 4 gives a reviewer. Leave out your opinion of the code.
- Treat the answer like any review: check each BLOCKER and MAJOR in the code, fix those that hold, and send the fix diff to
  the same conversation if product logic changed.
- To review a whole repo instead of a change, `task.md` holds the user's request and asks for findings with file, line and
  what goes wrong. Check each finding before you act on it.

## Log it
End the line in `review_log.md` with `| reviewer: Gemini`, so that we can see how good it is.
