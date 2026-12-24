# Self-dev off-by-one audit — `ae2d306`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited, merged, or pushed. Review used detached worktrees at the target and parent. The holdout was written before the target diff was opened.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `ae2d306d2d9bbabe49b519b722dfa3704d920dad` |
| Parent | `33c563746964909e009e5295e6c01b7f7bda4ea2` (dict-key-missing) |
| Subject | `Add off-by-one repair and refusal guards` |
| Diff | 7 files, +2051 / -1 (`naroth/naroth_cli/off_by_one.py` new, 1519 lines) |
| Verdict | **PASS** — independent holdout 15/15 on target, 0/15 on parent |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, new `naroth/naroth_cli/off_by_one.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_off_by_one_holdout.py`:

- Target `ae2d306`: **checked=15 pass=15 fail=0**, exit `0`.
- Parent `33c5637`: **checked=15 pass=0 fail=15**, exit `1` (parent returns earlier `comparison-boundary`/other refusals instead of `off-by-one`).

Covered positive boundary shapes (each checks planned `strategy=off-by-one`, exact AST edit, original unchanged, discovery evidence, and `selfdev.run_selfdev` `fixed_verified=1`, `original_unchanged=True`):

- Guard boundary (`<=` to `<` on `len`).
- Range stop (`range(len(values) - 1)` to `range(len(values))`).
- Slice end (`values[:end - 1]` to `values[:end]`).
- Counter comparison (`while count < limit - 1` to `count < limit`).
- Skip-first slice (`values[:-1]` to `values[1:]`).

Covered refusals (each expects `unsupported`, no plan, `off-by-one-refused`, original unchanged, and `honest_abstain` under both baselines): float comparison, equality comparison, already-correct boundary, alters-valid-behavior slice, and side-effect condition call.

Harness alignment: the holdout was authored before target inspection using raw index-offset fixtures as a guessed positive shape. Target `ae2d306` documents boundary-slip shapes (guard/range/slice/counter/skip-first); the holdout was aligned to those documented shapes while keeping strict refusal expectations. No strictness was removed.

## Checks run

- `git diff --check HEAD^ HEAD`: clean, exit `0`.
- `python3 -m py_compile` on changed Python files (including `off_by_one.py`): OK, exit `0`.
- Focused test `tests.test_naroth_cli.NarothCliTests.test_native_planner_off_by_one_repairs_and_refusal_guards` (from target `naroth`): **Ran 1 test in 9.478s, OK**, exit `0`.
- `python3 -B collaboration/validate_mutations.py`: **mutation record OK: 1053 rows**, exit `0`.
- Holdout at target and parent as listed above.

## Not rerun / could not verify

- Full `tests.test_naroth_cli` and the full 234-case selfdev corpus runner were not rerun; the focused test, mutation record validator, and independent holdout were run.
- Class methods, complex control flow, mutation execution of all 1053 rows, real large repositories, and Docker isolation were not tested.
- No target-branch edit, merge, or push was done.
