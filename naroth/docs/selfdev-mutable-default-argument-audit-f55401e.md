# Self-dev mutable-default audit — `f55401e`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited, merged, or pushed. Review used detached worktrees at the target and parent. The holdout was written before the target diff was opened.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `f55401e669c70bbda71984c37b79c99992040afb` |
| Parent | `ae2d306d2d9bbabe49b519b722dfa3704d920dad` (off-by-one) |
| Subject | `Add mutable-default repair and refusal guards` |
| Diff | 7 files, +2066 / -1 (`naroth/naroth_cli/mutable_default_argument.py` new, 1518 lines) |
| Verdict | **PASS** — independent holdout 10/10 on target, 0/10 on parent |

Changed files: `collaboration/selfdev-champ.md`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev_corpus.py`, new `naroth/naroth_cli/mutable_default_argument.py`, `naroth/naroth_cli/native_planner.py`, `naroth/naroth_cli/selfdev.py`, `naroth/tests/test_naroth_cli.py`.

The target's planner strategy is `mutable-default` and its refusal kind is `mutable-default-refused`; `mutable-default-argument` is the slice/commit label and module name.

## Hidden holdout

`audit_holdouts/selfdev_mutable_default_argument_holdout.py`:

- Target `f55401e`: **checked=10 pass=10 fail=0**, exit `0`.
- Parent `ae2d306`: **checked=10 pass=0 fail=10**, exit `1` (parent returns earlier `argument-default-refused` instead of `mutable-default`).

Covered positive shapes (each checks planned `strategy=mutable-default`, parameter order preserved, mutable default changed to `None` with no mutable default remaining, original body expression preserved, original unchanged, and `selfdev.run_selfdev` `fixed_verified=1`, `original_unchanged=True`):

- Empty list default with `items.append(item)` mutation.
- Empty dict default with `data[key] = True` mutation and explicit dict argument case.
- Mutable constructor default `items=list()`.

Covered refusals (each expects `unsupported`, no plan, `mutable-default-refused`, original unchanged, and `honest_abstain` under both baselines): default never mutated, immutable default, decorated function, and body-also-wrong shape.

Harness alignment: the holdout was authored before target inspection and initially used the guessed strategy/refusal label `mutable-default-argument`; after reading the target API it was aligned to the actual `mutable-default` / `mutable-default-refused` names. Refusal expectations stayed strict.

Observation: an earlier extra probe using `def f(items=make())` was refused with `mutable-default-refused`, but its summary called the call default "immutable"; the refusal is safe (no wrong edit) though the reason text is imprecise for an arbitrary call. That probe was not retained in the final holdout.

## Checks run

- `git diff --check HEAD^ HEAD`: clean, exit `0`.
- `python3 -m py_compile` on changed Python files (including `mutable_default_argument.py`): OK, exit `0`.
- Focused test `tests.test_naroth_cli.NarothCliTests.test_native_planner_mutable_default_argument_repairs_and_refusal_guards` (from target `naroth`): **Ran 1 test in 9.321s, OK**, exit `0`.
- `python3 -B collaboration/validate_mutations.py`: **mutation record OK: 1065 rows**, exit `0`.
- Holdout at target and parent as listed above.

## Not rerun / could not verify

- Full `tests.test_naroth_cli` and the full 246-case selfdev corpus runner were not rerun; the focused test, mutation record validator, and independent holdout were run.
- Helper-mutation, class-attribute, async/generator, mutation execution of all 1065 rows, real large repositories, and Docker isolation were not tested.
- No target-branch edit, merge, or push was done.
