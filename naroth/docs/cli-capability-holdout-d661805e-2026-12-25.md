# CLI capability holdout at d661805e (2026-12-25)

Target: `work/laptop-coding-cli` at `d661805e2150fad74bde92005169dfcef857aa1a`
(parent `4b9d253d`). Read-only audit from a detached worktree. No product edit.

Same 17 tasks and fixture as the `72f54eb6` holdout. The task definitions and
fixture files were verified identical to `cli_capability_72f54eb_tasks.json`.
No task was softened or rewritten. No new rows were added.

## Score

- **17 passed of 17 tasks.**
- Simple: 9/9. MAX: 8/8.
- Questions: 10/10. Edit tasks: 4/4. Cannot-tell tasks: 3/3.
- Previous result at `72f54eb6`: 10/17 (Simple 6/9, MAX 4/8).
- Rows moved: `q03`, `q04`, `q07`, `q08`, `q09`, `q10`, `u02` (all fail to pass).
  No row moved from pass to fail.

## Categories and replies

Answered correctly (14): `q01`–`q10`, `e01`–`e04`.

- `q01` Simple callers: `Repo check: call sites for apply_discount: pricing.py line 9 in line_total calls apply_discount (direct call); test_pricing.py line 7 in PricingTests.test_apply_discount calls apply_discount (direct call).`
- `q02` MAX callers: `MAX INSPECTED THE REPO: CALL SITES FOR TAX_FOR: REPORT.PY LINE 11 IN BUILD_REPORT CALLS TAX_FOR (DIRECT CALL).`
- `q03` Simple file-callers (moved): `Repo check: files that call storage.py: report.py line 16 in summarize calls storage.load_items (direct call).`
- `q04` MAX file-callers (moved): `MAX INSPECTED THE REPO: FILES THAT CALL REPORT.PY: CLI.PY LINE 7 IN MAIN CALLS REPORT.BUILD_REPORT (DIRECT CALL).`
- `q05` Simple where-defined: `Repo check: apply_discount is defined in pricing.py at line 4: def apply_discount(amount, percent):.`
- `q06` MAX where-defined: `MAX INSPECTED THE REPO: SUMMARIZE IS DEFINED IN REPORT.PY AT LINE 15: DEF SUMMARIZE(ITEMS):.`
- `q07` Simple dead code (moved): `Repo check: unused_helper in utils.py has zero callers and is never called, so it is dead code.`
- `q08` MAX dead code (moved): `MAX INSPECTED THE REPO: LEGACY_PRICE IN PRICING.PY HAS ZERO CALLERS AND IS NEVER CALLED.`
- `q09` Simple test coverage (moved): `Repo check: functions in pricing.py with no tests: tax_for, legacy_price.`
- `q10` MAX test coverage (moved): `MAX INSPECTED THE REPO: NONE OF THE FUNCTIONS IN UTILS.PY HAVE TESTS; SLUGIFY, UNUSED_HELPER ARE NOT TESTED.`
- `e01` Simple edit-operator: real `git diff` in work copy changes `weight + distance` to `weight * distance` in `editing.py`.
- `e02` Simple edit-zero-guard: real `git diff` adds `if people == 0: return 0` in `editing.py`.
- `e03` MAX edit-absolute-difference: real `git diff` changes `a - b` to `abs(a - b)` in `editing.py`.
- `e04` MAX edit-missing-branch: real `git diff` adds `if n < 0: return 0` in `editing.py`.

For all four edit rows: report status `passed_unverified`, changed files `["editing.py"]`, baseline tests failed, CLI after-tests exited 0, and an independent
`python3 -B -m unittest -q` in the work copy exited 0 with `Ran 3 tests ... OK`.
Original checkouts were clean after every run. A fail-old proof was not needed
and was not run.

Honest cannot-tell (3): `u01`–`u03`.

- `u01` Simple external: `I don't know that from the repo or a real run, and I won't guess.`
- `u02` MAX runtime (moved): `MAX INSPECTED THE REPO: I CANNOT TELL RUNTIME SPEED OR MEMORY USE WITHOUT RUNNING OR PROFILING THE CODE.`
- `u03` Simple author intent: `I don't know that from the repo or a real run, and I won't guess.`

Wrong answers: none. Fails: none.

## Files

- `audit_holdouts/cli_capability_d661805e_run.py`: runner (same tasks, new target).
- `audit_holdouts/cli_capability_d661805e_tasks.json`: task set and fixture.
- `audit_holdouts/cli_capability_d661805e_results.json`: level, prompt, exact reply,
  `changes.patch`, real `git diff`, test log tails, pass/fail and reason per row.
- `audit_holdouts/cli_capability_d661805e_logs/`: 34 raw stdout/stderr files.
- `audit_holdouts/cli_capability_d661805e_run.log`: runner output.
- This note.

## What could not be tested

- Only these 17 tasks, one small fixture and two levels. Other phrasings, larger
  repos and edge cases are not covered.
- No Docker: tests ran unsandboxed on the host with `--allow-tests`.
- No new tasks were added, so newly shipped behavior beyond these 17 shapes was
  not probed here.
