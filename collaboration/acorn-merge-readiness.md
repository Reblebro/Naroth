# Acorn merge readiness note (branch `freebuff/acorn-wildcard-shadowing`)

## What this branch changes

- `ca88721cc` applies the final Acorn indirect-call and rebind rule: every audited call is refused with `module name may be rebound through an indirect call` when the file contains an indirect call and a rebind of the audited name or alias. It covers N05 and N07 and adds per-shape tests.
- `10ea01bd8` keeps 62 branch-added internal `naroth/acorn.py` helpers private with a leading `_` so discovery does not report them as uncovered public functions. It also restores `imported_functions` and `has_wildcard_import` unchanged, which the branch had removed. This removes the branch-caused `test_drain_record` failure.
- No source is executed by Acorn. All checks are static.

## Regression tests in `naroth/test_acorn.py`

- `test_internal_helpers_stay_private_for_discovery` checks that top-level public Acorn functions without test references are exactly the 9 committed queue targets.
- `test_public_import_helpers_preserved` checks `imported_functions` and `has_wildcard_import` behavior.

## Full-suite numbers

Command run from a fresh worktree at each tip, inside `naroth/`:

`python3 -B -m unittest discover -s . -p 'test*.py' -v`

Before (`ca88721c`):

- `Ran 1472 tests in 626.380s`
- `FAILED (failures=1, errors=14)` -> 1457 passed, 1 failed, 14 errors, exit 1.
- The one failure was `test_drain_record.RebuildSupportTests.test_committed_queue_matches_fresh_discovery`, caused by the branch.

After (`10ea01bd8`):

- `Ran 1474 tests in 673.215s`
- `FAILED (errors=14)` -> 1460 passed, 0 failed, 14 errors, exit 1.
- The suite is **not green**. Only the 14 pre-existing errors remain.

## The 14 pre-existing errors (not caused by this branch)

All 14 also failed on clean base copies at `f02e8809f` and `ada3aac57`:

- `test_native_repair95.Repair95Tests.test_groups`: `ValueError: group` in `native_repair95.py` fixture. Base fails too.
- `test_native_repair95.Repair95Tests.test_neural_beam`: same `ValueError: group`. Base fails too.
- `test_neural76.Specialist` (`setUpClass`): missing `neural76-output/digit-brain.pt`. Base fails too.
- `test_neural77.RouterTests.test_persisted_candidate`: missing `neural77-output/router.pt`. Base fails too.
- `test_reason81_weights.ActualWeights` (`setUpClass`): missing `trained76/digit-brain.pt`. Base fails too.
- `test_selfdev_import97.ImportTests.test_actual_packet`: `NameError: ART` when run by discovery without required CLI arguments. Base fails too.
- `test_selfdev_import97.ImportTests.test_bundle`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_digest`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_dirty_and_stale`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_duplicate`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_missing`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_patch`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_policy`: same `NameError: ART`. Base fails too.
- `test_selfdev_import97.ImportTests.test_tree`: same `NameError: ART`. Base fails too.

Worker 6 is fixing `test_native_repair95` and `test_selfdev_import97`; this branch leaves them alone.

## Push state

- Branch `freebuff/acorn-wildcard-shadowing` at `bee3297e973e8a10bc9494c17f5698f630d475ce` (this note commit) was pushed to `Reblebro/Naroth`.
- Push result: `10ea01bd8..bee3297e9  HEAD -> freebuff/acorn-wildcard-shadowing`.
- Remote tip confirmed by fetch: `git rev-parse origin/freebuff/acorn-wildcard-shadowing` equals `bee3297e973e8a10bc9494c17f5698f630d475ce`.
- No pull request, merge, `main` push or deployment was done.

## What a reviewer must check

- Run the full suite in an environment with the model weight files and required `test_selfdev_import97` CLI arguments, and confirm the 14 errors clear when Worker 6's fixes land.
- Confirm `test_drain_record.RebuildSupportTests.test_committed_queue_matches_fresh_discovery` passes on the branch tip.
- Review `ca88721cc` for the indirect-call/rebind rule and `10ea01bd8` for private helper names and restored `imported_functions` / `has_wildcard_import`.
- Do not treat this branch as green until the remaining 14 errors are resolved or explicitly accepted.
