# Round 138: wider failure signal

## Changed files
- `naroth/naroth_cli/discovery_context.py`
- `naroth/tests/test_naroth_cli.py`
- `naroth/tests/cli_phase2_round117_tests.py`
- `collaboration/round138-failure-signal.md`

## What changed
- Computed expectations in failing assertions (bare variables, subscripts, module-level tables) are now resolved from the test module state when safe and deterministic.
- The exception path now captures the actual exception type and message plus the deepest target-module frame.
- New abstain reasons name the unresolved case instead of a generic refusal.

## Probe numbers
- Generalization probe before: 18 fixed, 12 abstain, 0 fail.
- Generalization probe after: 18 fixed, 12 abstain, 0 fail.

## Gate
- Command: `cd naroth && PYTHONPATH=. python3 -B -m regression_gate` (via `naroth-cli/regression_gate.py`)
- OVERALL: PASS
- Test count: 737
- Run seconds: 1480.457 (full CLI tests)

## New abstain reasons
- `could not find a target frame in the failing test traceback; refusing to guess an oracle`
- `failing assertion does not expose a direct literal expected value; computed expectation ... could not be resolved safely; refusing to guess an oracle`

## Still unproven
- Native planner candidate generation for exception-type and message mismatches is not exercised by the new tests.
