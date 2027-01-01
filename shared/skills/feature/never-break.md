# Never-break rules

Rules a repo must always keep, each held by a test that runs with its normal fast tests.

1. Read the code, its tests and a recording. Propose at most 7 properties that must hold for any input, such as: random
   bytes never crash the parser, a wait never exceeds its cap, encoding then decoding gives the same message.
2. For each, tell the user the rule in plain words, the line it rests on, and what goes wrong on the vehicle if it
   breaks. Wait for a yes per rule. Write no test before that.
3. Write each confirmed rule as a test: many random inputs from a fixed seed, printing the input that failed. Use the
   test framework the repo already has, no new library.
4. Prove that each test can fail: break the code on purpose, see it fail, and undo the break.
5. If a test fails on today's code, report the bug and the failing input. Don't weaken the rule to make it pass.
6. List each rule and its test under the repo's name in `<ws>/src/md_files/NEVER_BREAK.md`. Mark a rule that no test can
   hold "by hand".
