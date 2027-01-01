# Task

The user wants two capable, independent agents, Claude and Gemini, and no agent leading the other: "Both should be master agents with their own sub agents." "I essentially want 2 capable independent agents." "Remember we iterate and work fast." They approved a neutral script, shared/scripts/partner.py, that passes the turns between both, with the rules for both in shared/skills/gemini/partner.md. It has to survive a crash, a timeout or a usage limit without losing finished turns, and treat both the same.

## 1. Claude, coder

The change exists already: `git diff b31cf70f4159d803577e1165aaa670c4b4715449..b74426fb38646cb5dc069baaad04851620d132a1`.

## 1. Gemini, reviewer

VERDICT: CHANGES_REQUIRED
SUMMARY: 1 BLOCKER, 2 MAJOR, 3 MINOR, 0 PRE_EXISTING. All 6 new tests in `test_partner.py` error out when global git config enables commit signing, `merge()` can falsely report success without pushing the partner log (especially with `--existing`), and `turn()` cannot recover when a saved conversation ID expires or fails after a pause.
CRITERIA:
- Neutral script passing turns between Claude and Gemini with rules in `partner.md`: PASS — [partner.py](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/partner.py#L1-L210) and [partner.md](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/skills/gemini/partner.md#L1-L40) run both agents as independent peers in separate clones and keep the CLI and verdict contracts aligned.
- Survives a crash, timeout, or usage limit without losing finished turns: FAIL — finished turns are atomically saved in `state.json`, but a dead or expired conversation ID in `talks` permanently blocks `partner.py go` (MAJOR below), and `merge()` does not verify that `partner_log` reached `origin/<base>` (MAJOR below).
- Treats both agents the same: PASS — both run in `--mode`/`--permission-mode auto` in their own clone with identical prompts, round limits, and turn handling.
- Tests pass: FAIL — running `python3 -m unittest discover -s shared/scripts -p "test_*.py" -v` passed all 36 tests in the other test files and errored on all 6 tests in [test_partner.py](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/test_partner.py#L1-L117) (BLOCKER below).
FINDINGS:
- [BLOCKER] [CONFIRMED] [shared/scripts/test_partner.py:32,34,61-63](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/test_partner.py#L32-L63) — `test_partner.py` commits without disabling `commit.gpgsign`, unlike every other test file in `shared/scripts/` (`test_gate.py:60`, `test_gemini.py:85`, `test_rewrite.py:20`). Scenario: run `python3 -m unittest discover -s shared/scripts -p "test_*.py" -v` in an environment where global git config has `commit.gpgsign=true` and the signing helper is unavailable (reproduced here: `fatal: cannot exec '/tmp/code-sign': No such file or directory`) → all 6 tests in `PartnerTests` fail with `ERROR` in `setUp` (and would also fail in `FAKE`'s `git commit` inside the fresh clones). Fix: set `commit.gpgsign=false` in `setUp` and pass `-c commit.gpgsign=false` in `FAKE`'s `git(...)` helper.
- [MAJOR] [CONFIRMED] [shared/scripts/partner.py:148-157](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/partner.py#L148-L157) — `Set.merge()` captures `commit = git(clone, "rev-parse", "HEAD")` before the finish turn and only checks `merge-base --is-ancestor commit FETCH_HEAD`, never checking that `partner_log/<date>-<name>.md` reached `origin/<base>`. Scenario: run with `--existing <from>..<to>` where the reviewer agrees on round 1 (so `commit` is already on `origin/<base>`), and the coder fails to commit or push `partner_log/...` (or in a normal run pushes the feature merge without committing/pushing `partner_log/...`) → `merge-base --is-ancestor` exits 0 and `partner.py` exits 0 claiming `Merged into <base>. ... Log: partner_log/...` even though the log was never pushed. Fix: after fetching `origin <base>`, also verify `git cat-file -e FETCH_HEAD:<log>` (and cover `--existing` with `merge=False` in `test_partner.py`).
- [MAJOR] [CONFIRMED] [shared/scripts/partner.py:85-91](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/partner.py#L85-L91) — `Set.turn()` passes the saved `s["talks"].get(name)` on both attempts and on every future `partner.py go <work>`, with no fallback to a fresh conversation. Scenario: a set stops on a usage limit or container restart after round 1 with `s["talks"][name]` saved, and the user resumes later with `partner.py go <work>` when the old `--resume` / `--conversation` ID is expired, missing, or over context → both attempts fail with the same dead ID, and `go` stays permanently stuck until the user manually edits `state.json`, even though `prompt` already instructs the agent to read `partner.md` and `log.md`. Fix: when `attempt == 1` fails while resuming an existing conversation, drop the saved conversation ID for `attempt == 2` so the agent restarts cleanly from `log.md`, and add a test for this fallback.
- [MINOR] [CONFIRMED] [shared/scripts/partner.py:45-46](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/partner.py#L45-L46) — `except subprocess.TimeoutExpired:` in `ask()` is dead code because `gemini.call()` ([shared/scripts/gemini.py:42-43](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/gemini.py#L42-L43)) already catches `subprocess.TimeoutExpired` and raises `Failed`. Fix: remove the unreachable handler.
- [MINOR] [CONFIRMED] [shared/scripts/partner.py:52,93](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/partner.py#L52-L93) — `answer.get("total_cost_usd", 0)` returns `None` when the JSON contains `"total_cost_usd": null`, crashing `s["claude_usd"] += cost` with `TypeError` after the turn already finished. Fix: use `answer.get("total_cost_usd") or 0`.
- [MINOR] [CONFIRMED] [shared/scripts/partner.py:39,164](file:///tmp/claude-0/s/192773746852/scratchpad/live/own-script/gemini/shared/scripts/partner.py#L39-L164) — `start()` checks `if not agy() or not signed_in():`, but `go()` does not, so running `partner.py go <work>` when `agy` is missing passes `None` to `call()` and crashes with `TypeError` instead of `Failed`. Fix: check `agy()` before invoking Gemini in `ask()` or `Set.go()`.

I do not agree yet

## 2. Claude, coder

All six findings hold and are fixed. I also fixed one more crash case that the review missed. Everything is in one commit, `ec8a5dc`, on the new branch `feat/partner-resume`, not pushed.

**Findings**
1. **BLOCKER, commit signing: fixed.** With a signing program that doesn't exist, all 6 old tests errored here too. The tests now ignore the global git config (`test_partner.py:61`). This also covers the clones the script makes, so the fake agent needs no extra flag.
2. **MAJOR, false "Merged": fixed.** The script now also checks that the log file is on the base (`partner.py:158`). The new test uses `--existing` with a coder that pushes nothing; the old code reported success.
3. **MAJOR, dead conversation: fixed.** The second try now starts a fresh conversation (`partner.py:85`). If both tries fail, as with a usage limit, the saved conversation is kept, so the next `go` tries it first. Tested for both agents.
4. **MINOR, unreachable timeout handler: removed.** `gemini.call()` already turns a timeout into `Failed`.
5. **MINOR, cost is `null`: fixed** (`partner.py:53`). The fake agents now always return `null`.
6. **MINOR, missing `agy` on `go`: fixed for both agents** (`partner.py:36`). A missing `claude` had the same gap.

**Found while fixing:** if the coder committed in its first turn and then crashed on both tries, `go` could reject the finished work with "committed nothing". It compared with the commit at the start of that `go`. It now checks for commits that aren't on the base (`partner.py:111`).

**What counts as done:** a stopped set continues after a dead conversation or a crash after the commit, a missing program gives a reason, and success is reported only when both the work and the log are on the base.

**Checked**
- `python3 -m unittest discover -s shared/scripts -p "test_partner.py"`: 10 tests pass, also with the broken signing program. They passed on the first run after the fix.
- I ran the new tests against the old script with only the `null` cost fixed, because that crash hid the rest. All 4 new tests failed. The missing-program test failed only for `agy`, because its `claude` half can't fail on code that never looked the program up.
- `python3 shared/scripts/gate.py .`: all 6 checks that can run here pass.

**Not checked**
- The `evals` tests, because `bwrap` is missing here. This change doesn't touch them.
- A real expired conversation with either program. The tests use fake agents that exit with an error.

**For you:** I changed the setup and the fake agent in `test_partner.py`, but no existing assertion. Those tests are part of the change under review.
