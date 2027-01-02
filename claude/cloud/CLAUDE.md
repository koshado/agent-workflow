# Cloud sessions (phone)

You run in a temporary cloud container. Where these rules differ from the ones above or from a skill, these win.

- **Paths:** repos are in `/home/user/<repo>`, and `<agent-md>` is `~/.claude/agent-md` (`readlink` doesn't find it here).
  Read `<ws>/src/md_files` as `/home/user/md_files`. If that repo isn't attached, keep notes in the repo's own plan file, or `PROJECT.md`, and say so once. Commit and push notes too.
- **Git:** name every branch `feat/<feature>`, never `claude/...`, also when the session was given one. No worktrees. Once
  the work is finished, tested and reviewed, merge it back and push the base, as on the PC. The container is temporary,
  so also push the feature branch when you must stop before the merge: a handover, a question that blocks it, or a check
  that can't run here. Delete it after the merge. As an agent in a
  partner set, follow `partner.md` instead: its script does these pushes, also when you end a turn.
- **Account:** a Claude account is connected to one GitHub account. Before the first push, run `gh api user --jq .login`. In
  a `koshado` repo it must say `koshado`, and the repo's `user.name` and `user.email` must be `koshado` and
  `62848437+koshado@users.noreply.github.com`. In another repo, use the name and email of its earlier commits. Don't
  amend when a hook calls commits unverified.
- **Not here:** vehicles, GPU, the workspace's own build tools and gate, recordings, datasets. Run the tests that work here,
  and list the rest under "Not checked" with the PC commands.
- **Questions:** use the question tool if there is one, at most 3 at a time, short options, your pick first. Keep replies to
  one phone screen, without wide tables. Pictures must be readable on a phone.
- **Waiting:** the container pauses after a few idle minutes, so no job survives a wait. Push before you end a turn.
- **Handover, context full (300K tokens, or a compaction):** the guard blocks further work, and my next message doesn't
  lift that. Stop your agents, push, write the handover, then start a new session with `create_session` (this repo as
  `source_url`, the pushed branch as `source_revision`). If you wrote in
  md_files, its prompt first says to attach that repo with `add_repo`. It also holds the goal, what is done, what is left, the next step
  and the files to read. Give me its link. If that fails, give me the prompt to paste.
- **Handover, plan limit:** a new session shares the same limit, so don't start one. Stop your agents, push, write and push
  the handover, tell me when the limit resets, and end the turn.
- **Guard log:** in a handover, and in the first reply after a limit, copy `~/.claude/usage-guard.jsonl` to
  `/home/user/md_files/usage_guard/<date>-<topic>.jsonl` and push it. Without md_files, paste its lines in your reply.
