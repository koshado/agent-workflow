# Update after a new model

One session, started by the user with the makers' articles and "Follow UPDATE.md". The user wants a finished setup without supervising it.

**Limits**
- Stop after 3 hours of work, or earlier at a plan limit. Whatever is tested by then is merged; the rest is dropped, not handed over.
- Ask at most once: one message, up to 5 questions, each with your pick, and only for an important design choice or something that can't be
  undone. Ask none if there is none. Decide everything else yourself.
- One run per new model. Between runs, change the workflow only for a fault that real work showed.

**Settled, don't reopen:** short tasks use Claude alone, long or hard ones use Claude and Gemini. The flow in `feature` stays. No logs in
projects or team repos. No new tool, mode or agent unless it replaces one.

## Steps
1. **Start.** Pull `main`, run `shared/scripts/check_setup.py` and the gate. Get Gemini ready as its skill says. If it can't be, go on without it
   and say so.
2. **Read** the user's articles, then the official docs and changelogs of Claude Code and Antigravity since the last commit to this file. Check
   every model name, option and setting this repo uses: `partner.py`, `gemini.py`, `CLAUDE.md`, `agy/GEMINI.md`, both `settings.json`, the agents
   and skills. Use the results of `/doctor` (settings, hooks, permissions) and `/doctor prompt-audit` (rules, skills, agents) if the user ran them
   in this session, and run `/claude-api harness-audit` on `partner.py`, `gemini.py` and the guards. An audit only suggests: it knows neither the
   vehicles nor the review logs, so drop no rule that still catches real faults. The pages are under "Sources".
3. **Two reviews.** Write one brief and give it to one read-only Claude agent and to Gemini (`gemini.py run review`), without showing either the
   other's answer. They look for: what the new models make unnecessary, what breaks, what Claude and Gemini are told differently, what costs
   the most tokens, and what goes wrong on a phone session, a new PC or the second account. Use `review_log.md`, here and in the
   notes repo, as evidence. Gemini can read only this repo and its task folder and has no web access there, so put copies of the notes repo's log and of the docs pages
   you used in that folder.
   Each finding needs a file, a line and a case that goes wrong. At most 10 findings each. The brief names no wanted verdict, no bar for saying no
   and no settled points. Show the user every finding, also the rejected ones with the reason.
4. **Agree.** Check each finding yourself. Keep what you can prove, or what both found. Send the disputed ones once to both, then decide. In
   doubt, change nothing. Prefer deleting over adding, and take at most 8 changes.
5. **Ask**, if the limits above allow a question.
6. **Change** everything on one branch, in both the Claude and the Gemini files. Run the gate, the setup script in a throwaway home folder, and one small
   real task in partner mode. One review, one round of fixes, then merge and push.
7. **Report** on one phone screen: what changed, what was deleted, what you decided, what was not checked, and what to do on the PC. End with
   "Finished until the next model."

## Sources
- **Claude Code:** [best practices](https://code.claude.com/docs/en/best-practices), [rules files and `/doctor prompt-audit`](https://code.claude.com/docs/en/memory),
  [hooks](https://code.claude.com/docs/en/hooks), [headless runs](https://code.claude.com/docs/en/headless), [changelog](https://code.claude.com/docs/en/changelog).
  Articles: [Unhobbling agent harnesses](https://claude.dev/blog/unhobbling-agent-harnesses/) and
  [Rethinking Claude Code best practices](https://claude.dev/blog/rethinking-claude-code-best-practices/). Cloud sessions may need `claude.dev` allowed.
- **Antigravity:** [headless runs](https://antigravity.google/docs/cli/headless), [best practices](https://antigravity.google/docs/cli/best-practices),
  [prompting](https://antigravity.google/docs/learn/prompting), [unattended runs](https://antigravity.google/docs/learn/permissions-and-unattended-runs),
  [hooks](https://antigravity.google/docs/hooks), [sign-in](https://antigravity.google/docs/install), [models](https://antigravity.google/docs/models),
  [changelog](https://antigravity.google/docs/changelog).
