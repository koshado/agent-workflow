# Claude and Gemini as equal partners

Claude and Gemini both read this page. One codes, the other reviews. Each is the master of its own side: it makes its own plan,
follows the user's rules, and picks its own skills, agents and models. Neither gives the other orders.

`<work>` is the folder of one task, outside every repo. It holds `task.md` (the user's words), `log.md` (all turns), and `claude/`
and `gemini/`, a clone of the project for each. Write only in your own clone and at the end of `log.md`.

## Start (Claude, who passes the turns on)
1. Take one task from the project's open work that the user agreed to. No other session may be working on it.
2. Write `task.md`: the user's request word for word, then the base branch and who codes. Add nothing else, no hints and no opinion.
   What counts as done is the coder's first entry.
3. Each task is one set, in one of two orders. Use the other order for the next task:
   - **Claude first:** Claude codes, Gemini reviews, Claude fixes, Gemini checks, and so on until both agree.
   - **Gemini first:** Gemini codes, Claude reviews, Gemini fixes, Claude checks, and so on until both agree.
   In a project, try both orders on each kind of work (C++, Python, web, ML, design) where possible.
4. Clone the project's GitHub address twice into `<work>`, and set the commit name and email that the project uses.
5. Gemini's turn, run in `<work>/gemini` in the background. Use `--conversation <id>` from its second turn on:
   ```
   <gemini> run partner <work>
   ```
   Don't summarise, correct or soften what it wrote. If a run fails twice, write that in the log and tell the user.

## Turns
Add each turn to the end of `log.md` under `## <round>. <Claude or Gemini>, <coder or reviewer>`. Never change an earlier turn.

- **Coder:** follow `feature`, sections 1 to 3, in your clone. Commit, don't push. Write down what counts as done, the branch and commit,
  the commands you ran with their results, and whether the tests passed the first time.
- **Reviewer:** this replaces section 4 of `feature`. Fetch the coder's branch from its clone. Judge it against `task.md` and the
  checklist of `diff-reviewer`, and run what you need. Give each finding a file, a line and a case that goes wrong. Also
  judge what the coder says counts as done. End with `I agree` or `I do not agree yet`.
- **Coder again:** fix each finding, or reject it with proof: a run or a line of code. End with `I agree` or `I do not agree yet`.
- A round is one turn of each. It is finished when both agree on the same commit. After 4 rounds without that, stop and ask the user.
- Agreeing to be polite is a fault. So is a finding you can't prove.

## Finish
1. Each adds a last entry: what the other did better, what it did worse, and what it missed itself.
2. The coder copies `log.md` to `partner_log/<date>-<topic>.md` in the project, adds this line to `review_log.md`, and merges back
   and pushes as in section 5 of `feature`:
   `date | repo | partner | <kind of work> | coder: <name> | rounds | tests first time: yes or no | held: n serious, n small | wrong: n | after the fix: n | minutes: n`
   "After the fix" counts the real problems that the reviewer still found after the coder's first fix. Minutes run from the first turn
   to the agreement, without waits for the user.
3. Claude gives the user the result, both verdicts and the log. Delete `<work>` after the push.
4. A bug found later gets the `escaped` line of `feature`, with the names of the coder and the reviewer.

## Conclusion
The question is which order to use for normal work: Claude first or Gemini first. Write a conclusion when the user says "enough logs",
or offer it when a project has 4 finished sets, 2 in each order. If they are close, run a third set in each order. Before that, say what
is missing. For all projects together, use at least 2 projects.

Read every `partner` and `escaped` line and the logs behind them. Claude and Gemini each write a conclusion without seeing the other's.
Show both, then one table that compares the two orders: rounds, tests passed the first time, findings that held and that were wrong, problems
left after the first fix, minutes, and bugs found later. Name the better order, overall and for each kind of work, and say how sure it is. Write "no difference seen" where the
numbers are close. So few tasks show a direction, not proof.

## Normal work, after the conclusion
Work fast: use the better order and stop after three steps. One codes, the other reviews, the coder fixes what holds and rejects the
rest with proof. Then the coder runs the tests, merges and goes on to the next task. Skip the reviewer's final check, the repeated
rounds and the last entries. The `review_log.md` line stays, with 1 round.
