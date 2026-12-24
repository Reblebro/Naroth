# Self-dev exception-swallow fix audit — `c9748f9`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/selfdev-champ` was not edited, merged, or pushed.

## Target and verdict

| Field | Value |
| --- | --- |
| Branch | `work/selfdev-champ` |
| Exact commit | `c9748f9017688d6f773416dcc859bbafb495df5b` |
| Parent | `a6e8c8b7bb96631898fcfe7ccb94e666a7bc743b` |
| Subject | `Report swallowed boolean-structure errors in missing-return discovery` |
| Diff | 4 files: `naroth/naroth_cli/missing_return_repair.py`, `naroth/tests/test_naroth_cli.py`, `collaboration/selfdev-mutations.md`, `collaboration/selfdev-champ.md`; `git diff --check` clean |
| Verdict | **PASS** on all items; no bad rows or broken claims found |

Fresh clone made from a temporary bare repository holding `work/selfdev-champ` at the exact commit; parent and diff scope verified.

## Diff scope and new error path

Only one source file changed: `naroth/naroth_cli/missing_return_repair.py` imports `CliError` and replaces the broad swallow in `discover()` with:

```python
except Exception as exc:
    raise CliError(
        f"missing-return repair step boolean-structure failed for function {name}: "
        f"{type(exc).__name__}: {exc}"
    ) from exc
```

The error carries the step name `boolean-structure`, the exception type, and the original error text, and chains the original exception with `from exc`. The test changes only add `test_native_planner_discovery_reports_boolean_structure_errors` and its `cli_main` import; docs and record explain the change and add five rows. No validator or other source file changed.

No new swallow was introduced: the new handler always raises; `native_planner.discover` delegates without a `try/except`; `selfdev.run_selfdev` calls discovery before its per-task catch; and `__main__` catches `CliError` only to print `naroth: error: ...` and return `1`. Own CLI run showed no traceback and no fallback/retry.

## Before and after behaviour (own run)

Probe on a temporary fixture repo with `native_planner._boolean_operator_structure` raising `RuntimeError("synthetic boolean probe")`:

**Before, parent `a6e8c8b7`:**

```text
discover_raised=none
discover_defects=1
discover_boolean_error_mentioned=false
cli_exit_code=1
cli_stderr=naroth planner round 1 planned tool=native_planner path=calc.py reason=missing-return | naroth: tests not run: docker command not found. Pass --allow-tests to run them directly on the host, or install Docker and preload the image (missing).
cli_has_traceback=false
cli_mentions_boolean_step=false
cli_mentions_exception_type=false
cli_mentions_original_text=false
```

The old code swallowed the `RuntimeError` and returned a planned defect; the CLI error was only the missing Docker test runner, not the swallowed exception.

**After, target `c9748f9`:**

```text
discover_raised=CliError
discover_message=missing-return repair step boolean-structure failed for function total: RuntimeError: synthetic boolean probe
cli_error=True
cause_type=RuntimeError
cause_text=synthetic boolean probe
cli_exit_code=1
cli_stderr=naroth: error: missing-return repair step boolean-structure failed for function total: RuntimeError: synthetic boolean probe
cli_has_traceback=false
cli_mentions_boolean_step=true
cli_mentions_exception_type=true
cli_mentions_original_text=true
```

The new test on the target clone also passed: `Ran 1 test in 0.042s`, `OK`, exit `0`.

## Five exception-swallow rows

All five rows were applied one by one to fresh disposable copies of the target clone, parsed, and run with the named real test `test_native_planner_discovery_reports_boolean_structure_errors`. All five are real assertion failures (`FAIL`, `failures=1`, `errors=0`, `rc=1`) for the right reason:

| Row | Outcome | Assertion reason |
| --- | --- | --- |
| `exception-swallow-pass` | `FAIL`, 1 failure, 0 errors | `AssertionError: discover raised UnboundLocalError instead of CliError: cannot access local variable 'boolean_structure' where it is not associated with a value` |
| `exception-swallow-continue` | `FAIL`, 1 failure, 0 errors | `AssertionError: discover did not report the boolean-structure step error` |
| `exception-swallow-return-default` | `FAIL`, 1 failure, 0 errors | `AssertionError: discover did not report the boolean-structure step error` |
| `exception-swallow-log-only` | `FAIL`, 1 failure, 0 errors | `AssertionError: discover did not report the boolean-structure step error` |
| `exception-swallow-narrow-except` | `FAIL`, 1 failure, 0 errors | `AssertionError: discover raised RuntimeError instead of CliError: synthetic boolean probe` |

## Record structure and validator rules

Independent parser over the target record:

- **1070** mutation rows, **1070** unique IDs, **0** duplicate IDs, **0** duplicate full rows.
- **0** missing `Outcome`, **0** missing `Target function`; outcomes `caught=1001`, `errored=69`.
- Parent `a6e8c8b7` had **1065** rows; **0** deleted IDs, **0** changed parent rows, exactly five added IDs: `exception-swallow-pass`, `exception-swallow-continue`, `exception-swallow-return-default`, `exception-swallow-log-only`, `exception-swallow-narrow-except`.
- Every row's old cell occurs **exactly once** in its source file; every target function exists; every old cell sits inside the target function; every named test method exists. All five new rows target `discover` in `naroth/naroth_cli/missing_return_repair.py`, with outcome `caught` and test `test_native_planner_discovery_reports_boolean_structure_errors`.
- Validator on target: `mutation record OK: 1070 rows, every test method exists, every old cell occurs exactly once, every target function exists, outcomes valid (caught=1001, errored=69, survived=0, skipped=0)`, exit `0`.

Both validator rules were seeded in temporary record copies and rejected with exit `1`:

```text
INVALID row import-allowlist: target function does not exist in current module naroth/naroth_cli/native_planner.py: seeded_missing_function
mutation record INVALID: 1070 rows, 1 errors
```

```text
INVALID row E8-import-allowlist-evidence: marked caught but the record says the run ended in error ('errored')
mutation record INVALID: 1070 rows, 1 errors
```

## Standalone mobile-skip probe

`audit_tools/mobile_skip_probe.py` implements the `S02` case from the round 43 holdout with `allowed_skips=None`.

Exact output on `39e33db7` (the defect):

```text
gate_exit_code=0
failing_step=none
skip_name=mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip
reported_skip_count=1
outside_suites_status=pass
mobile_status=pass
overall_status=pass
overall_summary=Overall gate pass: all steps present and passed: brain, website_home, website_chat, mutation_record, suite_result, coverage, outside_suites, outside_suites.ios, outside_suites.mobile, freshness, recount
mobile_summary=mobile suite: 8 tests, 0 failures, 0 errors, 1 skips
```

On a temporary compliant patch it prints `gate_exit_code=1`, `failing_step=outside_suites`, the same skip name, `outside_suites_status=fail`, `mobile_status=fail`, `overall_status=fail`.

## Not verified / limits

- Full `tests.test_naroth_cli` and full self-test were not rerun; only the new focused test, the five disposable-copy row runs, the validator, seeded validator rules, and before/after probes were run.
- No target branch edit, merge, or push was done.
