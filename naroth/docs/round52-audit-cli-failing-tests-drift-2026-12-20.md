# Round 52 audit: laptop CLI failing-test reporting and test-count drift checker

- Target: `d0e6af4f24e1859c8374b06c2d3ddf32285f3867` on `work/laptop-coding-cli`
- Parent: `d0e6af4^` (diff: 3 files, +178/-25: `collaboration/laptop-coding-cli.md`, `naroth/naroth_cli/__main__.py`, `naroth/tests/test_naroth_cli.py`)
- Audit branch: `work/accuracy-auditor` only. Target worktree was detached and read-only, then removed. No target edit, merge, or push.
- Holdouts were written and compiled before the target worktree was opened.

## Holdout table

| Case | Result | Judged output |
|---|---|---|
| `H02a_failing_test_named_and_first_line_streams` | **FAIL** | stdout has only the summary line with the name; no first failure line on stdout. stderr and JSON are correct. |
| `H02b_two_failing_tests_two_modules_same_order` | **FAIL** | stdout names both tests but has no first failure lines; stderr and JSON have both names in the same order. |
| `H02c_setUpClass_error_has_no_test_name` | **FAIL** | class label `test_calc.BrokenSetupTests` is right on both streams and JSON; stdout lacks the class error line `RuntimeError: setUp class exploded`, which is only on stderr. |
| `H11a_doc_no_numeric_cli_test_totals` | PASS | Whole-doc scan (595 lines): 0 numeric CLI test totals, 18 pointer occurrences; Batch 34 and one-shot lines end with the pointer. |
| `H11b_drift_up_checker_red_both_numbers` | PASS | Injected 1 test: loader 355 -> 356; 2 checker tests fail; output names `356 != 355`. |
| `H11c_drift_down_checker_red_both_numbers` | PASS | Disabled 1 test: loader 355 -> 354; 2 checker tests fail; output names `354 != 355`. |
| `H11d_doc_wrong_pointer_caught` | **FAIL** | Changed one doc pointer to `(test count: see the README)`; both checker tests still returned `OK` (rc 0). |
| `H13a_constant_matches_loader_and_gaming` | PASS | `EXPECTED_CLI_TEST_COUNT = 355` matches loader 355; adding 1 test without changing the constant fails checker (`356 != 355`); bumping the constant to 356 makes checker pass (gameable by editing the constant in the same test file). |
| `H13b_constant_not_compared_outside_test` | PASS | Constant is referenced 8 times inside `naroth/tests/test_naroth_cli.py`; no references outside the test file in the copied tree. |
| `H03_usage_errors_exit_two_no_disk_change` | PASS | Empty prompt, unknown flag, `--level Bogus`: all rc 2, no disk change, stderr explanation. |
| `H06_stdin_task_secret_redacted_session` | PASS | stdin task rc 0; raw `ghp_A1...` absent from output, home and run files; both session files redacted. |
| `H09_json_shape_rc0_and_rc1_optional_failed_tests` | PASS | rc 0: one JSON object, 9 keys plus `failed_tests=[]`, exit_code 0, no extra stdout. rc 1: one JSON object, `failed_tests=['test_calc.CalcTests.test_always_fails']`, exit_code 1, no extra stdout. |
| `H12_allow_tests_off_no_tests_exit_matches` | PASS | Test marker absent; `tests_run=0`, `tests_passed=0`, `failed_tests=[]`; rc 4, JSON exit_code 4, status `tests_not_run`; stderr present. |

**Holdout score: 8/13 PASS, exit 1.**

## Exact outputs judged

### H02a single failing test

Plain stdout:

```text
One-shot result: tests_failed | changed: calc.py | tests: 2 run, 1 passed, 1 failed. task ran but tests failed: test_calc.CalcTests.test_always_fails
```

Plain stderr (key lines):

```text
naroth: failed test: test_calc.CalcTests.test_always_fails: AssertionError: 1 != 2
naroth: error: task ran but tests failed
```

JSON stdout (key field):

```json
"failed_tests": [
  "test_calc.CalcTests.test_always_fails"
]
```

JSON stderr repeats the same `naroth: failed test: ... AssertionError: 1 != 2` line.

### H02b two failing tests in two modules

Plain stdout:

```text
One-shot result: tests_failed | changed: calc.py | tests: 4 run, 2 passed, 2 failed. task ran but tests failed: test_calc.CalcTests.test_calc_fails, test_other.OtherTests.test_other_fails
```

Plain stderr (key lines):

```text
naroth: failed test: test_calc.CalcTests.test_calc_fails: AssertionError: 10 != 20
naroth: failed test: test_other.OtherTests.test_other_fails: AssertionError: 'alpha' != 'beta'
naroth: error: task ran but tests failed
```

JSON `failed_tests`: `["test_calc.CalcTests.test_calc_fails", "test_other.OtherTests.test_other_fails"]`. Order on stdout, stderr, and JSON is the same.

### H02c setUpClass class error

Plain stdout:

```text
One-shot result: tests_failed | changed: calc.py | tests: 1 run, 0 passed, 1 failed. task ran but tests failed: test_calc.BrokenSetupTests
```

Plain stderr (key line):

```text
naroth: failed test: test_calc.BrokenSetupTests: RuntimeError: setUp class exploded
```

JSON `failed_tests`: `["test_calc.BrokenSetupTests"]`. The class error names the class, not an invented method name; `test_never_runs` is absent.

### H11 checker drift

- Whole doc: 595 lines, 0 numeric CLI test totals, 18 occurrences of `(test count: see the loader)` (the 16 former numeric lines plus the 2 existing pointer lines).
- Checker IDs found by loader filter `loader` or `test_count`:
  `test_naroth_cli.NarothCliTests.test_doc_test_count_checker_rejects_loader_drift`,
  `test_naroth_cli.NarothCliTests.test_doc_test_count_line_matches_unittest_loader`.
- Baseline on unmodified copy: rc 0.
- Drift up (inject `test_holdout_injected_noop`): loader 355 -> 356; rc 1; `AssertionError: 356 != 355`; `Ran 2 tests ... FAILED (failures=2)`.
- Drift down (disable `test_real_cli_smoke_makes_edit_runs_test_records_diff_and_keeps_original`): loader 355 -> 354; rc 1; `AssertionError: 354 != 355`; `FAILED (failures=2)`.
- Wrong pointer: replaced first pointer with `(test count: see the README)`; both checker tests still `OK`, rc 0. The checker only requires some pointer text somewhere and no numeric totals; it does not validate every pointer occurrence.
- Constant: `EXPECTED_CLI_TEST_COUNT = 355` at `naroth/tests/test_naroth_cli.py` line 37. Adding a test without changing it fails two checker tests. Changing the constant to 356 with the added test makes checker rc 0. No reference to the constant exists outside the test file.

## Claim verdict

Commit reply words checked:

- "names each failing test and its first failure line on stderr": **true** for single fail, two-module fail, and setUpClass class error.
- "includes the names in the human summary and in the JSON failed_tests list, and keeps stdout to one JSON object": **true**; one JSON object, no extra stdout, names and order match.
- "All numeric CLI test totals in the doc now point to the loader": **true**; zero numeric totals remain and 18 pointer occurrences exist.
- "checker compares the loaded test count with one checked constant so a real drift fails": **true** for loader drift both directions; two checker tests fail and name both numbers. It does **not** catch a single doc line changed to a wrong pointer.
- "Both suites: 355 tests, 218.8s and 212.9s. Gate PASS": loader count 355 and 4 focused target tests pass (`Ran 4 tests in 3.270s`, `OK`); full suite timings and both-suite gate were not rerun.

The user holdout standard for H02 asks for the test name **and** first failure line on **both stdout and stderr**. stdout has only the summary names, so H02a/H02b/H02c fail that standard even though the commit reply says "on stderr".

## Readiness

Previous readiness: 943/1000. New readiness: **943/1000**.

Arithmetic: 943 + 1 - 1 + 0 = 943.

- **+1** restored prior held count-claim deduction: whole-doc numeric totals are gone (0 remaining, 18 pointers), and drift up and down both turn the checker red naming both numbers.
- **-1** new `H11d`: one doc pointer changed to `(test count: see the README)` is not caught; both checker tests stay green.
- **0** for `H02`: prior -1 stays held (not restored, not doubled); the name gap is fixed, but stdout still lacks the first failure line and the class error message.
- **0** for the one-shot target itself: holdouts 8/13, not clean, so no separate target point.

## Unverified / limits

- Both full CLI suites were not rerun; only 4 focused target tests were run (3 new/changed checker/failing-test tests plus the one-shot JSON shape test). Suite timings `218.8s` and `212.9s` and the full gate result were not checked.
- The wrong-pointer trial used `(test count: see the README)` only; other wrong-pointer text or multiple wrong lines were not tried.
- The constant gaming trial shows that editing `EXPECTED_CLI_TEST_COUNT` in the same test file makes the checker pass; this is a hand-set golden count, not an external guard.
- No interactive TTY, color, spinner, or animation path was tested.
- Redaction was retested only through the one-shot stdin path from H06.
