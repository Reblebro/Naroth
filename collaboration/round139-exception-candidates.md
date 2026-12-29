# Round 139: exception signal reaches candidate generation

## Changed files
- `naroth/naroth_cli/discovery_context.py`
- `naroth/naroth_cli/native_planner.py`
- `naroth/tests/cli_phase2_round117_tests.py`
- `collaboration/round138-failure-signal.md`
- `collaboration/round139-exception-candidates.md`

## What changed
- Removed the round 138 refusal for computed expectations that are now safely resolvable.
- Corrected `test_round117_refuses_computed_expected_value_without_editing` to the new `passed_unverified` outcome.
- Removed a dead `elif ...: pass` branch in `discovery_context.py`.
- Exception failures no longer refuse up front when the raised exception and target frame are captured; `actual_exception` reaches the planner.
- `_try_exception_type` can now run from the failure signal, so a wrong raised exception type becomes a candidate without exception wording in the task.

## Probe numbers
- Generalization probe before: 18 fixed, 12 abstain, 0 fail.
- Generalization probe after: 18 fixed, 12 abstain, 0 fail.

## Still refuses
- Computed expectations that cannot be resolved safely.
- Exception failures with no target frame in the traceback.
- Exception types that already match the repository expectation.
- Message mismatch and exception-where-value-was-expected edits are not yet candidate strategies.