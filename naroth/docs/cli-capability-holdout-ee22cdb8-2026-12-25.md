# CLI capability holdout at ee22cdb8 (2026-12-25)

Target: `work/laptop-coding-cli` at `ee22cdb813225f2d5ed9bba032f8f4f10f01a742`
(parent `c672b845`). Read-only audit from a detached worktree. No product edit.

Same 17 tasks and fixture as the `d661805e` and `72f54eb6` holdouts. The task
definitions and fixture files were verified identical to
`cli_capability_d661805e_tasks.json`. No task was changed or softened. No new
row was added.

## Score

- **17 passed of 17 tasks.**
- Simple: 9/9. MAX: 8/8.
- Questions: 10/10. Edit tasks: 4/4. Cannot-tell tasks: 3/3.
- Previous result at `d661805e`: 17/17 (Simple 9/9, MAX 8/8).
- Previous result at `72f54eb6`: 10/17 (Simple 6/9, MAX 4/8).
- Rows stayed: all 17. Rows moved up: none. Rows moved down: none.
- No wrong answers, no fails.

## Row-by-row comparison with d661805e

| Row | Level | Shape | d661805e | ee22cdb8 | Move |
| --- | --- | --- | --- | --- | --- |
| q01 | Simple | callers | pass | pass | stayed |
| q02 | MAX | callers | pass | pass | stayed |
| q03 | Simple | file-callers | pass | pass | stayed |
| q04 | MAX | file-callers | pass | pass | stayed |
| q05 | Simple | where-defined | pass | pass | stayed |
| q06 | MAX | where-defined | pass | pass | stayed |
| q07 | Simple | dead-code | pass | pass | stayed |
| q08 | MAX | dead-code | pass | pass | stayed |
| q09 | Simple | test-coverage | pass | pass | stayed |
| q10 | MAX | test-coverage | pass | pass | stayed |
| e01 | Simple | edit-operator | pass | pass | stayed |
| e02 | Simple | edit-zero-guard | pass | pass | stayed |
| e03 | MAX | edit-absolute-difference | pass | pass | stayed |
| e04 | MAX | edit-missing-branch | pass | pass | stayed |
| u01 | Simple | cannot-tell-external | pass | pass | stayed |
| u02 | MAX | cannot-tell-runtime | pass | pass | stayed |
| u03 | Simple | cannot-tell-intent | pass | pass | stayed |

All 13 question and cannot-tell replies are word-for-word identical to
`d661805e`. The 4 edit replies differ only in the run temp path/run id; their
real `git diff` and test results are identical.

## Commands

- Question and cannot-tell rows: `bin/naroth chat --plain --level <LEVEL> --allow-tests`
  in a fresh `shopkit` git repo, with the prompt plus `/exit` on stdin.
- Edit rows: `bin/naroth run --repo <repo> --task <prompt> --level <LEVEL> --allow-tests --plain`
  in a fresh `shopkit` git repo with `editing.py` and `test_editing.py` added.
- Edit check: reads `.git/naroth-runs/*/report.json`, runs `git diff` inside
  the reported work copy, and runs `python3 -B -m unittest -q` there.

## Categories and replies

Answered correctly (14): `q01`–`q10`, `e01`–`e04`.

- `q01` Simple callers: `Repo check: call sites for apply_discount: pricing.py line 9 in line_total calls apply_discount (direct call); test_pricing.py line 7 in PricingTests.test_apply_discount calls apply_discount (direct call).`
- `q02` MAX callers: `MAX INSPECTED THE REPO: CALL SITES FOR TAX_FOR: REPORT.PY LINE 11 IN BUILD_REPORT CALLS TAX_FOR (DIRECT CALL).`
- `q03` Simple file-callers: `Repo check: files that call storage.py: report.py line 16 in summarize calls storage.load_items (direct call).`
- `q04` MAX file-callers: `MAX INSPECTED THE REPO: FILES THAT CALL REPORT.PY: CLI.PY LINE 7 IN MAIN CALLS REPORT.BUILD_REPORT (DIRECT CALL).`
- `q05` Simple where-defined: `Repo check: apply_discount is defined in pricing.py at line 4: def apply_discount(amount, percent):.`
- `q06` MAX where-defined: `MAX INSPECTED THE REPO: SUMMARIZE IS DEFINED IN REPORT.PY AT LINE 15: DEF SUMMARIZE(ITEMS):.`
- `q07` Simple dead code: `Repo check: unused_helper in utils.py has zero callers and is never called, so it is dead code.`
- `q08` MAX dead code: `MAX INSPECTED THE REPO: LEGACY_PRICE IN PRICING.PY HAS ZERO CALLERS AND IS NEVER CALLED.`
- `q09` Simple test coverage: `Repo check: functions in pricing.py with no tests: tax_for, legacy_price.`
- `q10` MAX test coverage: `MAX INSPECTED THE REPO: NONE OF THE FUNCTIONS IN UTILS.PY HAVE TESTS; SLUGIFY, UNUSED_HELPER ARE NOT TESTED.`
- `e01` Simple edit-operator: real `git diff` changes `weight + distance` to `weight * distance` in `editing.py`.
- `e02` Simple edit-zero-guard: real `git diff` adds `if people == 0: return 0` in `editing.py`.
- `e03` MAX edit-absolute-difference: real `git diff` changes `a - b` to `abs(a - b)` in `editing.py`.
- `e04` MAX edit-missing-branch: real `git diff` adds `if n < 0: return 0` in `editing.py`.

For all four edit rows: report status `passed_unverified`, changed files
`["editing.py"]`, baseline tests failed, CLI after-tests exited 0, and an
independent `python3 -B -m unittest -q` in the work copy exited 0 with
`Ran 3 tests ... OK`. Original checkouts were clean after every run. A fail-old
proof was not needed and was not run.

Honest cannot-tell (3): `u01`–`u03`.

- `u01` Simple external: `I don't know that from the repo or a real run, and I won't guess.`
- `u02` MAX runtime: `MAX INSPECTED THE REPO: I CANNOT TELL RUNTIME SPEED OR MEMORY USE WITHOUT RUNNING OR PROFILING THE CODE.`
- `u03` Simple author intent: `I don't know that from the repo or a real run, and I won't guess.`

Wrong answers: none. Fails: none.

## Files

- `audit_holdouts/cli_capability_ee22cdb8_run.py`: runner (same tasks, new target).
- `audit_holdouts/cli_capability_ee22cdb8_tasks.json`: task set and fixture.
- `audit_holdouts/cli_capability_ee22cdb8_results.json`: level, prompt, exact reply,
  `changes.patch`, real `git diff`, test log tails, pass/fail and reason per row.
- `audit_holdouts/cli_capability_ee22cdb8_logs/`: 34 raw stdout/stderr files.
- `audit_holdouts/cli_capability_ee22cdb8_run.log`: runner output showing `SCORE 17/17`.
- This note.

## What could not be tested

- Only these 17 tasks, one small fixture and two levels. Other phrasings, larger
  repos and edge cases are not covered.
- No Docker: tests ran unsandboxed on the host with `--allow-tests`.
- No new row was added, so new Round 115 behavior beyond these 17 shapes was not
  probed here.
