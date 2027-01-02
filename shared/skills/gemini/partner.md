# Claude and Gemini as equal partners

One codes, the other reviews. A script passes the turns, so neither leads the other. Each is the master of its own side: it makes its own
plan, follows the user's rules, and picks its own skills, agents and models.

## For the chat that starts a set
You only start the script and report. Don't code, review, or add your own view of the work.
1. Take one task that the user agreed to and that no other session works on. Ask your questions first, because the agents can't ask during a
   turn. A turn stops after 30 minutes, so split long work into parts that each can be tested and merged, and run one set after the other.
   Write the user's words and answers to a file, with no hints or opinion.
2. Run it in the background with `timeout` 7200000, because the default ends it after 30 minutes. The script keeps its state, so
   `partner.py go <work>` continues a set that stopped:
   ```
   python3 <agent-md>/shared/scripts/partner.py start <scratchpad>/<topic> --repo <checkout> --base <branch> --task <file> --first claude
   ```
   `--first gemini` lets Gemini code. The script sets the efforts: Claude codes on High and reviews on Medium, Gemini codes on Medium and
   reviews on High. These are provisional until the test in `<agent-md>/TODO.md` is done. `--existing <from>..<to>` reviews a change that is already on the base. If the set stops because it
   needs the user, ask them and pass their words on with `go <work> --say "<words>"`. In a cloud session, the
   script pushes the coder's work after each of its turns and whenever a set stops, and tries to delete those remote branches after the merge. GitHub access
   in cloud sessions refuses that, so give the user the names it prints, also when you finish a set alone. Give the user `log.md` as a file then, because the container can vanish. If a
   stop has no clear reason, run `go` once more.
3. Give the user the result and the log. Without agreement after 4 rounds, show both views and let the user decide. If Gemini is
   out of quota before the start, or not signed in, say so and work alone. If it runs out during a set and resets within an hour, wait and
   run `go`. Otherwise finish the set alone: commit what is still uncommitted in the coder's clone (`<work>/claude` or `<work>/gemini`), fetch
   its branch into your checkout and go on with `feature`, review included. Add "finished by Claude" to the log line, because such a set
   doesn't count in the trial.
4. The script commits the log only in a trial, and only to a project that has a `partner_log/` folder, such as agent-workflow. Never add
   that folder to another project. After a trial elsewhere, copy `<work>/log.md` to `partner_log/<date>-<project>-<topic>.md` in the private
   notes repo and push it. Without that repo, give the user the file.
5. Add the coder's closing line to `review_log.md` as section 4 of `feature` says. Then delete `<work>`.

**Trial:** use the other order for each next task, and try both orders on each kind of work (C++, Python, web, ML, design).
**Normal work, after the conclusion:** add `--fast`, with the better order. It stops after code, review and fix.

## Both
If your clone has its own `CLAUDE.md` or `AGENTS.md`, read it first: it may not load by itself. The usage guard and the
handover hook are off in your turns on purpose, so ignore a check that calls the guard missing. Claude can't run anything in the background in
its turns: a command may take up to 25 minutes, so give a long one a long timeout.

## Coder
- First turn: follow `feature`, sections 1 to 3, on a new branch in your clone. Commit, don't push, also in a cloud session: the
  script does that. Reply with what counts as done, the
  commands you ran with their results, and whether the tests passed the first time.
- Before `Done`, `git status` must show nothing: commit new files, and remove what your tests left behind.
  Only the script's own file in `partner_log/` may stay.
- End each turn with a last line that is only `Done`. If you need the user's decision or OK (`feature` names the cases), or a guard stops
  you before the work is finished, commit what you have, say what is open, and end with `I need the user` instead.
- Later turns: for each finding, fix it or reject it with proof: a run or a line of code. Commit, and reply with what you did.
  Never amend or rebase a commit that was reviewed.
- Finish: merge back and push to the base as in section 5 of `feature`. Commit the log of the turns only if the
  script says so. Put this line directly above `Done`:
  `date | repo | partner | <kind of work> | <the numbers you got> | tests first time: yes or no | held: n serious, n small | wrong: n | after the fix: n`
  "After the fix" counts the real problems that the reviewer still found after your first fix, or `not checked` in fast mode.

## Reviewer
This replaces section 4 of `feature`. Judge the commit against the task and the checklist of `diff-reviewer`, and run what you need. Also judge
what the coder says counts as done. Don't fix the code. If refused commands kept you from checking the change, say which, and don't agree. Give each finding a severity, a file, a line and a case that goes wrong. End with a last
line that is only `I agree` or `I do not agree yet`. Agreeing to be polite is a fault, and so is a finding you can't prove. What the user said in
the log is settled.

## Conclusion
The question is which order to use for normal work: Claude first or Gemini first. Write a conclusion when the user says "enough logs",
or offer it when a project has 4 finished sets, 2 in each order. If they are close, run a third set in each order. Before that, say what
is missing. For all projects together, use at least 2 projects.

Read every `partner` and `escaped` line and the logs behind them, also those in the notes repo. Claude and Gemini each write a conclusion
without seeing the other's. Show both, then one table that compares the two orders by the numbers in those lines and bugs found later. Name
the better order, overall and for each kind of work, and say how sure it is. Write "no difference seen" where the numbers are close. So few
tasks show a direction, not proof.

Once the user has chosen, write the order into "Normal work" above, delete the trial text on this page, and delete `partner_log/` here and in
the notes repo. Without that folder the script commits no logs at all.
