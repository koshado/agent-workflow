# Vehicle trial

**Branch.** Vehicles pull from remote `dev_` branches. Small or medium work starts from an existing one other than
`dev_stable` and merges back into it. Work that needs days of trials, or would break that branch
for others, gets its own `dev_<topic>`, cut from the branch it will return to; note that branch in `actions/`, and ask
before its first push, because that creates a remote branch. Ask when no `dev_` branch clearly fits.

**Before the trial.** Do sections 3 and 4, then merge and push to the `dev_` branch. Keep the local branch. Until the
user reports a pass, keep the trial and the local branch's commit in `actions/`, and list the point under "Not
checked".

**Message to the user.** Real values, one simple command per block:
1. One login that saves everything on the laptop: `ssh <user@address> | tee <laptop path>`. tmux goes in a second
   login.
2. For each changed repo: `cd`, `git status -sb` (stop if it lists changes), `git log -1` (the version to go back to),
   `git fetch`, `git checkout <dev_branch>`, `git pull --ff-only`. If the vehicle has no git, copy its folder to the
   laptop first, then `scp` the new one in.
3. Build and run, what a pass looks like, when to stop, what to record, and how to go back and rebuild.

**If it fails.** Work from pasted text, that file or a photo. If the first error isn't visible, ask for the pane's
full text: `ssh <user@address> 'tmux capture-pane -p -J -S - -t <session>:<window>.<pane>' > <laptop path>`.
- Fix on the local branch, build the package and run its tests with the gate, merge into the `dev_`
  branch, push and send the next commands. If it failed while running, replay that recording before and after the fix.
- Review a fix that touches vehicle motion before its trial. The other fixes wait for the review after the pass.
- If the user drops the change, `git revert -m 1` its merges on a shared `dev_` branch, newest first, and push.

**After a pass**, in this order:
1. For `dev_<topic>`, fetch and merge `origin/dev_<topic>` into the local branch, so colleagues' pushes aren't lost.
2. If there were fix rounds, review them together once, as the diff from the commit of the first trial in `actions/`
   to the local branch. Then repeat section 3.
3. Merge and push whatever the `dev_` branch doesn't have yet.
4. If the code differs from what the vehicle ran, stop here and ask for another trial. Docs don't count, and neither
   do commits from the base that don't touch the same code.
5. Shared `dev_` branch: delete the local branch. The user decides when it goes to a stable branch. If `actions/`
   still lists a pending trial on it then, say so and wait for their answer.
   `dev_<topic>`: merge it into the branch it came from as in section 5, and give the command that deletes the remote
   one.
6. Give the commands that put the vehicle back on its usual branch and rebuild.
