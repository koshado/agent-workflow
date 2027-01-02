# Open: check the workflow on the PC and the laptops

**For the agent:** tell the user in one line that this is open. On each computer that is not ticked, do these checks in order, write the result below, and delete this part
when all three computers pass. The user runs the `sudo` commands. So far everything was tested only in a cloud container.

| Computer | Ubuntu | Passed |
|---|---|---|
| PC | 26 | no |
| Laptop | 22.04 | no |
| Laptop | 20.04 | no |

1. **Setup:** do case C of `SETUP.md`, or case A on a computer without the setup. Then `python3 shared/scripts/gate.py` passes. On Ubuntu 20.04, git 2.25 doesn't know `git init -b`, which
   the partner tests use, so they may fail there without a fault in the scripts [not tried].
2. **Gemini's sandbox:** partner mode needs it. Without it, Gemini can't run commands or commit. Ubuntu 24.04 and later can block it, so expect this on the PC.
   ```
   unshare --user --map-root-user true
   ```
   No output is a pass. With `Operation not permitted`, the user adds the AppArmor profile for `agy` only, as the
   [sandbox page](https://antigravity.google/docs/sandbox) describes under "Ubuntu AppArmor user namespace restriction". An `agy` update can move the program, and then the profile needs the new path.
3. **Does `agy` start on Ubuntu 20.04?** Its docs name no oldest version. Claude Code supports 20.04.
4. **Gemini alone:** do case D of `SETUP.md`.
5. **Skills:** ask `agy` which skills it has. `feature` must be among them, because `agy plugin list` showed none for our plugin in a container.
6. **One real set in each order:** use a throwaway repo with a bare `origin`, and a small task with a test. Pass: both sets merge, and no line starts with `WARNING`. Gemini's
   log must show that it ran the test. Also check that the handover hook stayed quiet in Gemini's turns, which shows that `agy` passes `PARTNER_TURN` on to its hooks.

# Open: test the two partner pairs on the PC

**For the agent:** tell the user in one line that this test is open. Start it only when they ask, and say the cost first. Delete this part when
the test is concluded, and the file with its links when nothing else is left in it.

## What to find out
Which pair leaves the fewest faults at the end, for each kind of work and each difficulty:

| Pair | Coder | Reviewer | Expected best for | Start with |
|---|---|---|---|---|
| A | Gemini Medium | Claude Medium | normal tasks | `partner.py start … --first gemini` |
| B | Claude High | Gemini High | hard or risky tasks | `partner.py start … --first claude` |

`EFFORTS` in `shared/scripts/partner.py` sets these efforts. They come from a first test in January 2027: 4 settings, 3 runs each, on coding and reviewing apart. It had few tasks, and no
pair was tested together. No review of Gemini's code was tested either. Results, scripts and every run: `effort_test/` in the private notes repo, `results.md` first.

## 1. Make the tasks
The user gives you a codebase of several repos. Read its notes and recent commits, then propose about 8 tasks that someone on this project would really need. Take them from two sources:

- **A past commit:** start from the commit before it. The tests and later fixes of that work are the hidden checks.
- **The code as it is now:** a real fault, a missing case or a small feature that you find there. Write the hidden checks and a reference solution first.

Spread them over these three, without trying every combination:

- **Kind:** perception, inference engine, drivers, messages between repos, planning and control, model training, data tools, and what else the codebase holds.
- **Difficulty:** easy, normal, hard. Prefer normal and hard: in the first test every setting solved the easy tasks, so they showed nothing.
- **Scope:** one function, one repo, several repos that must agree.

Show the user one table: task, kind, difficulty, scope, source, hidden checks, and what can't be checked on this PC. Add the cost. A guess from the first test: $2 to 5 of Claude for each pair
and task, so $30 to 80 for 8 tasks with both pairs. Wait for their yes.

## 2. Prepare each task
- Freeze the task text and the start commit. The text names everything that the hidden checks ask for, and nothing about how to solve it.
- Run the hidden checks on the old code, where they must fail, and on the reference, where they must pass.
- Make a copy with one commit and no history, without notes, reviews or later fixes that hold the answer. Push it to a bare repo in a throwaway folder and give `partner.py` a clone of
  that, because a set ends with a push to its `origin`. For several repos, put the copies in one repo as folders.
- Never push to a real remote, and run nothing on a vehicle or on real hardware. Replace a driver's device with a recording or a fake one.

## 3. Run
- First read "For the chat that starts a set" in `shared/skills/gemini/partner.md`. A turn stops after 30 minutes, so choose tasks that fit.
- Run every task once with each pair, the same text and start commit for both. Where the pairs differ, run that task up to 3 times with each pair before you believe it.
- The user's own work goes first: run in the background, and not while a build or a training needs the PC. Look at both agents' limits before each set.
- The real checkouts and the notes are on the same PC. After each set, search both agents' transcripts for their paths. A set that read the answer doesn't count.
- Save each set's `log.md`, final change and numbers in the notes repo after every set, in a new folder in `effort_test/`.
  This replaces steps 4 and 5 of that section: nothing from this test goes into `partner_log/` or `review_log.md`.

## 4. Score
- **Faults left at the end,** the number that decides. Count hidden checks that fail, and behaviour that changed though the task didn't ask for it.
- **Faults after the coder's first turn,** and how many of them the reviewer found. This shows what the review adds.
- Wrong findings, rounds, minutes, Claude's dollars, and points of Gemini's 5-hour window.
- Reproduce a fault that a reviewer reports before you count it. Then look for the same fault in every other result of that task.
- When every set fails the same check, first ask whether the task text asked for it.
- The user judges hardware behaviour, training results and anything visual.

## 5. Conclude
Show one table: pair against kind and difficulty, with the faults left and the cost. Say how sure it is, and write "no difference seen" where the numbers are close. After the user agrees, set
`EFFORTS`, and write in `shared/skills/gemini/partner.md` which pair to use for which work. This also answers the question in its "Conclusion" section, so follow that section's last paragraph.
