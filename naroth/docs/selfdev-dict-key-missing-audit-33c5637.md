# Self-dev dict-key-missing audit — `33c5637`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited, merged, or pushed. Review used detached worktrees at the target and parent. The holdout was written before the target diff was opened.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `33c563746964909e009e5295e6c01b7f7bda4ea2` |
| Parent | `74e4f9e16bd55f3168d1d4b7423216c888ebdee1` (missing-return) |
| Subject | `Add dict-key-missing repair and refusal guards` |
| Diff | 7 files, +2310 / -1 (`naroth/naroth_cli/dict_key_missing.py` new, 1737 lines) |
| Verdict | **PASS** — independent holdout 10/10 on target, 0/10 on parent |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, new `naroth/naroth_cli/dict_key_missing.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

## Hidden holdout

`audit_holdouts/selfdev_dict_key_missing_holdout.py`:

- Target `33c5637`: **checked=10 pass=10 fail=0**, exit `0`.
- Parent `74e4f9e`: **checked=10 pass=0 fail=10**, exit `1` (no `dict-key-missing` / `dict-key-missing-refused` response).

Covered positive shapes (each checks planned edit with exact AST/text preservation, discovery evidence when present, original unchanged, and `selfdev.run_selfdev` `fixed_verified=1`, `original_unchanged=True`):

- Membership-guard fallback: `fetch(mapping, key)` with read-before-guard and literal fallback `99` folds to `mapping.get(key, 99)`.
- Loop accumulator: `score(rows, field)` with `total += row[field]` becomes `total += row.get(field, 0)`.
- Default parameter: `get_value(d, key, default=None)` becomes `d.get(key, default)`.

Covered refusals (each checks `unsupported`, no plan, `refusal_kind=dict-key-missing-refused`, original unchanged, and `honest_abstain` under both passed and failed baselines):

- Missing default not shown in local code (`return d['a']` with only test-derived default).
- Nonliteral/user-supplied key.
- Explicit `key not in d: raise KeyError(key)` guard (must keep the raise, no `.get`).
- Two dict reads in one statement.

Harness alignment: the holdout was authored before target inspection using bare `d['a']` as a guessed positive shape. Target `33c5637` documents that the default must be known from local code; the holdout was aligned to the documented fallback/loop/default-parameter positive shapes and kept the strict refusal kinds and guards. No strictness was removed.

## Checks run

- `git diff --check HEAD^ HEAD`: clean, exit `0`.
- `python3 -m py_compile` on changed Python files (including `dict_key_missing.py`): OK, exit `0`.
- Focused test `tests.test_naroth_cli.NarothCliTests.test_native_planner_dict_key_missing_repair_and_refusal_guards` (from target `naroth`): **Ran 1 test in 4.387s, OK**, exit `0`.
- `python3 -B collaboration/validate_mutations.py`: **mutation record OK: 1041 rows**, exit `0`.
- Holdout at target and parent as listed above.

## Not rerun / could not verify

- Full `tests.test_naroth_cli` and the full 222-case selfdev corpus runner were not rerun; the focused test, mutation record validator, and independent holdout were run.
- Class-method lock/cache shape, mutation execution of all 1041 rows, real large repositories, and Docker isolation were not tested.
- No target-branch edit, merge, or push was done.
