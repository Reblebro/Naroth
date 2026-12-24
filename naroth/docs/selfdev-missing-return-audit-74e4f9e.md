# Self-dev missing-return audit — `74e4f9e`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited or pushed. Review used detached worktrees at the target and its parent. The independent holdout was written before the target diff was read.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `74e4f9e16bd55f3168d1d4b7423216c888ebdee1` |
| Parent | `3f8f53b61c4189dbf32eab6d8ecf3ef00bed0b4a` (string-prefix-suffix) |
| Subject | `Add extended missing-return repair and refusal guards` |
| Diff | 6 files, +1906 / -1 (`collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, new `naroth/naroth_cli/missing_return_repair.py`, `naroth/naroth_cli/native_planner.py`, `naroth/tests/test_naroth_cli.py`) |
| Verdict | **PASS** — extended missing-return repairs and refusal guards work on fresh fixtures, boolean-operator discovery is preserved, and the full CLI, corpus, focused tests, self-test, and mutation validator pass. |

`git diff --check HEAD^ HEAD` was clean. The target worktree was clean after checks.

## Independent holdout

`audit_holdouts/selfdev_missing_return_holdout.py` uses fresh examples and disposable Git toy repositories.

- Target `74e4f9e`: **checked=25 pass=25 fail=0**, exit `0`.
- Parent `3f8f53b`: **checked=20 pass=14 fail=6**, exit `1` (the five extended planned repairs fail, and the combined boolean-operator/missing-return discovery filter check fails).

Covered positive shapes (planned edit and self-dev `fixed_verified` for each):

- Fallthrough after an `if` block returns the missing value.
- One wrong branch return is fixed while the other return stays right.
- A `return` inside a loop is moved directly after the loop.
- Loop accumulation with a missing return appends the return after the loop.
- One simple `yield x + 1` is converted to `return x + 1`.

Covered refusals (11): one example, conflicting examples, two yields, `yield from`, unsafe yield call, two wrong branches, caller ignores result, exception behavior, decorated function, async function, and unclear intent. Each returned `unsupported`, `missing-return-refused`, no plan, and `selfdev._classify` returned `honest_abstain` under both passed and failed baselines; the source stayed unchanged.

Boolean discovery filter checks (4):

- A repo with fallthrough `sign` plus boolean `if guard` discovers `sign` as `missing-return` and `guard` as `boolean-operator`; the boolean plan fixes `if a or b:` to `if a and b:` without a missing-return misclassification.
- A repo with a boolean `assert guard` discovers and plans `boolean-operator` only; no `missing-return` defect is reported.

Harness notes: the prewritten expected sources were aligned to the target's `ast.unparse` single-quote output, the loop test was changed to the documented "return left inside a loop moved after the loop" shape plus a loop-fallthrough case, and the assert boolean test uses a bare passing call because `assert a or b` returns `None`. The refusal expectations stayed strict.

## Corpus and tests on target

- Full runner `python3 collaboration/selfdev_corpus.py --json`: **210 cases**, exit `0`; `direct_fixed=102`, `direct_planner_failed=108`, `direct_other=0`, `selfdev_attempted=210`, `selfdev_fixed_verified=104`, `selfdev_honest_abstain=106`, `selfdev_wrong_edits=0`, `selfdev_not_discovered=0`, `original_checkouts_clean=210`.
- All **14 `missing_return*` rows** matched expectations: the 2 older rows and 5 new repair rows were `fixed_verified` with strategy `missing-return`; the 7 new refusal rows were `honest_abstain` with `missing-return-refused`, no plan, and no wrong edit. All 14 original checkouts stayed clean.
- Focused tests (old missing-return, new missing-return, boolean repair, boolean assert): **Ran 4 tests in 10.888 s, OK**, exit `0`.
- Full `python3 -B -m unittest -q tests.test_naroth_cli`: **Ran 124 tests in 130.326 s, OK**, exit `0`.
- `./bin/naroth self-test`: **NAROTH SELF-TEST PASSED**, exit `0`.
- `python3 -B collaboration/validate_mutations.py`: `mutation record OK: 1029 rows, every test method exists, every old cell occurs exactly once`, exit `0`.

## Mutation rows and observations

- All **75 `MR-*` rows** are present with unique IDs (39 older + 36 new); the diff adds only the 36 new rows and does not edit earlier rows or snippets.
- The validator confirms all 1,029 rows have existing test methods and unique old cells.
- **Conservative over-refusal observed:** `_has_exception_test` scans the whole test file for `assertRaises`/`assertRaisesRegex` and refuses a missing-return edit whenever any test in that file uses those helpers, even when the helper is unrelated to the target function. This refuses a valid repair in a mixed test file; it does not make a wrong edit. The target documents `assertRaises` tests as an exception-behavior guard.

## Checks not rerun

- The 36 new `MR-*` mutants were not executed individually by this audit; the target's focused test was run, and static row/snippet/method validation passed. The 39 older MR rows were also not rerun.
- Extended missing-return repair was checked only on disposable toy fixtures, the focused tests, and the 210-case corpus; large real repositories, arbitrary helpers, nested definitions, multiple yields, and complex state were not tested.
- Real Docker/container sandbox execution and TTY/laptop timing were not tested.
- No target-branch edit, merge, or push was done.
