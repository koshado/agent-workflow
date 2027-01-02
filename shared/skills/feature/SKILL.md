---
name: feature
description: >
  How a code change goes from request to merged (feature, fix, port, refactor).
  Use whenever you implement or change code beyond a typo, comment or
  formatting fix.
---

# Feature workflow

One session does the whole change. Stop only for what needs the user.

**Tiny fix:** about 100 changed lines of code or fewer (tests and docs don't count), no interface, schema, default,
threading, vehicle motion or existing test touched, and no code that runs on a vehicle (install scripts included; if
unsure, it does). Do the `git status` check and branch as in section 1, fix, run the tests that cover it, add the
review log line of section 4, commit, merge back as in section 5, and report in two or three lines. Skip the other sections.

**Docs, comments and guides** on their own never get `diff-reviewer`, wherever they are, and need no
build. Check them yourself. On a clean checkout that is on its base and up to date, commit them directly there and push;
otherwise use a branch or worktree as in section 1.

## 1. Start
- Write down what counts as done, each point observable, with its proof: a test, a replay of a named recording or a
  vehicle trial. For a bug, reproduce it first, with a test that fails before the fix if this PC can run
  one, otherwise with a recording. For a port, a refactor or a behaviour change that tests don't cover, record the old
  output so you can compare it.
- If `<ws>/src/md_files/NEVER_BREAK.md` exists and has a section for the repo, read it. If the change would break one of its rules,
  stop and ask. When the user asks for a repo's never-break rules, follow `never-break.md` next to this file.
- The base is the remote branch this work belongs to, such as `main` or `dev_stable`.
- If a point can't be proven on this PC, or the user reports how a vehicle trial or build went, read `vehicle-trial.md`
  next to this file before you go on. It decides the base and what happens after the push.
- `git -C <repo> status` and `git -C <repo> fetch` first. If the checkout holds changes you didn't make, or another
  session works in that repo, use a worktree; otherwise
  `git -C <repo> switch --no-track -c <type>/<topic> origin/<base>`.
- Worktree:
  `git -C <repo> worktree add --no-track -b <type>/<topic> <ws>/worktrees/<topic>/src/<repo> origin/<base>`.
  Work there and run the gate there too.
- **The gate** builds and tests a repo with one command. Use the one `<ws>/src/AGENTS.md` names, with its rules for
  worktrees and for packages that all others build against. Otherwise use
  `python3 <agent-md>/shared/scripts/gate.py <repo>`.

## 2. Change
- Build and test when a logical unit is finished, not after every edit. Commit it once its own tests pass (the gate
  with `--quick`).
- Existing tests are read-only: never edit, loosen, skip or delete one without the user's OK, even when the request
  contradicts it. Stop, name the test and show the edit it would need.
- If the same check still fails after two attempts to fix it, stop. Show the user the test, what it expects, what the
  code does, and which of the two you think is wrong.
- Training code: do a short trial on a small sample before handing over or starting a full run. The data loads, the
  loss falls, a checkpoint saves and loads back. Write to a new output folder.

## 3. Check once, when finished
- Merge new commits from the remote base into the branch. Then build and run all fast tests (the gate
  without `--quick`). Don't repeat a passing check unless its code changed.
- Run `git -C <repo> diff --numstat origin/<base>...HEAD -- '*test*'`. The second number counts removed lines. If it's
  above 0, look at them: an import line that only gained names is fine. Anything else changed an existing test and
  needs the user's OK before you merge.
- A test that passes only on a re-run, or can't run here, is not a pass. Name it in the report. If it covers what you
  changed, leave the branch unmerged and give the user the command.
- Port, refactor, a change to a live rate or message size, or a behaviour change that tests don't cover: compare old and
  new on the same recording.
- This PC doesn't show whether code builds on a vehicle, or its speed and memory use there. List what the change could
  affect under "Not checked", with the oldest target's versions from `PACKAGES.md`.

## 4. Review once
- Commit, then start `diff-reviewer`. Use `effort: "high"` for C++, interfaces, threading, vehicle motion or modified
  tests, otherwise `"medium"`. Give it what counts as done, the interfaces that must not change, the test changes the
  user approved, the repo and base, the absolute path of `CODING_RULES.md`, and `git -C <repo> diff <merge-base>` (a file
  path when over 400 lines). Don't give it your opinion of the code.
- Check each BLOCKER and MAJOR in the code. Fix those that hold, everywhere the same mistake appears, and run the checks
  again. Drop the others with one line why. If the fix changed product logic, send the same reviewer the fix diff with
  `SendMessage`; don't start a third round.
- Add one line to `<ws>/src/md_files/review_log.md`, in the private notes repo, and push it:
  `date | repo | tiny, normal or cross-repo | lines | findings that held`. Never put a log in
  the changed repo, except for agent-workflow, whose own lines go into its `review_log.md`. That repo is public, so no
  other repo's lines go there. Without the notes repo, give the line in your report.
  A tiny fix has `not reviewed` as its findings. When a bug turns up after merge, add
  `date | repo | escaped: <bug> | <what missed it>`. When the user corrects or redoes your work, add
  `date | repo | friction: <what>`.

## 5. Merge back
- Bring the local base up to date first: `git -C <repo> merge --ff-only origin/<base>` while on it. If it holds commits
  you didn't make that aren't on the remote, don't publish them: merge your branch in a detached worktree of
  `origin/<base>`, `push origin HEAD:<base>` from there, leave the local base as it is, and tell the user. AGY's guard
  refuses that push, so there leave the branch unmerged and ask.
- In the main checkout: `git -C <repo> switch <base>`, `merge --no-ff <type>/<topic>`, `branch -d <type>/<topic>`.
- From a worktree, don't switch the main checkout's branch:
  - Main checkout on another branch: inside the worktree, `switch <base>`, merge and `branch -d`; then `worktree remove`.
  - Main checkout on the base and clean: merge there, `worktree remove`, then `branch -d`.
  - Main checkout on the base with changes that aren't yours: leave the branch unmerged and say so.
- While a vehicle trial is pending, skip `branch -d` and `worktree remove`: `vehicle-trial.md` says when to delete them.
- Check again only if the base moved in code this change builds or tests.
- Resolve a conflict when both sides' intent is clear; otherwise `git merge --abort` and ask.
- Leave the branch unmerged when the user said to keep the work local, or when it needs them: a decision, a check only
  they can judge, an existing test that would have to change, or a serious bug from the second review that you can't fix and test. A
  pending vehicle trial doesn't stop the merge and push to its `dev_` branch.
- Push once the checks pass, the review is done and nothing waits on the user: fetch, merge the remote base if it moved
  and check again, then `git -C <repo> push origin <base>`.
- Delete what the task left behind: trial runs, scratch copies, and the `<ws>/worktrees/<topic>` folder once every
  worktree in it is merged and removed.

## Across repos
1. Before editing, write the interface change, the repos in order (provider first) and the merge order in `actions/`.
2. Change the provider first and keep the old interface working until every user of it has moved. If it can't stay, ask
   before breaking it.
3. Build and test each repo that uses it. While a package that all others build against changes, nothing else
   builds.
4. Run the changed producer's build and its consumers' builds together on one offline replay, or give the user the
   commands. Compiling alone doesn't show that they agree on topics, names or values.
5. Review all the diffs together, looking for places where the repos disagree. Merge and push in the written order.
