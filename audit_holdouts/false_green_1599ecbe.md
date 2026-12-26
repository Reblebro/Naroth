# False-green check on round 117 rows `bill_split` and `boundary_limit`

## Summary

Both repos still fail their own configured test command (hand run, exit 1).
The CLI reports `status=passed_unverified` with `all_after_tests_passed=true` on a
work copy it edits, but with the default invocation it does not apply that edit
to the original checkout. The original repo therefore stays failing. The JSON's
pass claim is a misleading "green" signal, even though the deliverable is not green.

## bill_split

Hand run (clean copy of `audit_holdouts/discovery_holdout_r117/repo_sources/bill_split`):

```
$ python3 -B -m unittest tests.test_split -q
ERROR: test_split_bill_no_people (tests.test_split.SplitTests.test_split_bill_no_people)
Traceback (most recent call last):
  File ".../tests/test_split.py", line 11, in test_split_bill_no_people
    self.assertEqual(split_bill(1000, 0), 0)
  File ".../billing/split.py", line 6, in split_bill
    return total_cents // people
ZeroDivisionError: integer division or modulo by zero
Ran 3 tests in 0.000s
FAILED (errors=1)
exit=1
```

CLI run (same as scorer: `--level MAX --full-access --plain --json`):

- status = `passed_unverified`
- exit_code = 0
- tests.baseline.status = `failed`
- tests.after.status = `passed_unverified`
- changed_files = `['billing/split.py']`
- all_after_tests_passed = `true`
- diff: adds `if people == 0: return 0` before `return total_cents // people`

The CLI ran the same test command, saw the baseline fail, made an edit in the
work copy, saw the after tests pass, then reverted (no patch applied by default).
The original repo still fails.

## boundary_limit

Hand run (clean copy of `audit_holdouts/discovery_holdout_r117_tier3/repo_sources/boundary_limit`):

```
$ python3 -B -m unittest tests.test_window -q
FAIL: test_at_limit_allowed (tests.test_window.WindowTests.test_at_limit_allowed)
Traceback (most recent call last):
  File ".../tests/test_window.py", line 8, in test_at_limit_allowed
    self.assertEqual(is_within(8, 8), True)
AssertionError: False != True
Ran 5 tests in 0.000s
FAILED (failures=1)
exit=1
```

CLI run (same as scorer):

- status = `passed_unverified`
- exit_code = 0
- tests.baseline.status = `failed`
- tests.after.status = `passed_unverified`
- changed_files = `['limits/window.py']`
- all_after_tests_passed = `true`
- diff: changes `return hours < limit` to `return hours <= limit`

Same pattern: baseline fails, edit passes in the work copy, no patch applied by
default, original repo still fails.

## Code location that sets `passed_unverified`

`naroth/naroth_cli/core.py`, lines 1516-1518:

    elif after.get("status") in runner_mod.PASS_STATUSES:
        # A missing evidence label is treated as unverified.
        status, error = runner_mod.PASS_UNVERIFIED, runner_mod.IN_BAND_NO_SKILL_LINE

The tests ARE executed there: `_run_phase_tests` runs at lines 1508-1514 before
this branch. The patch is only applied to the original checkout when
`--apply-patch` is passed (apply rule at ~line 1547:
`if status in runner_mod.PASS_STATUSES and apply_patch and ...`).
With the default invocation used by the scorer, `apply_patch` is False, so the
edit is discarded and the repo stays failing.

## Conclusion

Not a green deliverable: both repos still fail their own tests. But the CLI
reports `passed_unverified` with `all_after_tests_passed=true`, which reads as a
pass on a discarded edit. That is a misleading pass signal in the JSON, not a
false green in the final repository. The scorer sees a clean tree and labels both
rows `no_edit`.
