# Round 53 audit: laptop CLI stdout failure lines and doc pointer checker

- Target: `2e68a88f7373e8919c6f8311df81b0371e654be4` on `work/laptop-coding-cli`
- Parent diff: 2 files, +83/-9 (`naroth/naroth_cli/__main__.py`, `naroth/tests/test_naroth_cli.py`)
- Audit branch: `work/accuracy-auditor` only. Target worktree was detached and read-only, then removed. No target edit, merge, or push.
- Holdouts were written and compiled before the target worktree was opened.
- Holdout file: `audit_holdouts/laptop_cli_round53_holdout.py` (10 cases).

## Holdout table

| Case | Result | Judged output |
|---|---|---|
| `H02a_stdout_summary_plus_first_failure_line` | PASS | 2 stdout lines: plain summary, then `test_calc.CalcTests.test_always_fails: AssertionError: 1 != 2`. stderr and JSON have the same name and line. |
| `H02b_stdout_summary_plus_failure_lines_order` | PASS | 3 stdout lines: summary, two failure lines. Order `test_calc_fails`, `test_other_fails` matches stderr and `failed_tests`. Passing tests absent. |
| `H02c_stdout_setupclass_failure_line` | PASS | 2 stdout lines: summary, then `test_calc.BrokenSetupTests: RuntimeError: setUp class exploded`. No invented method name on stdout, stderr, or JSON. |
| `H02d_multiline_failure_message_stdout_lines` | PASS | Multi-line message yields 2 stdout lines only; failure line ends at `AssertionError: first line of failure`. Continuation lines do not break the summary. |
| `H02e_nonascii_assertion_message_stdout_lines` | PASS | 2 stdout lines; failure line has intact `AssertionError: 'café' != 'cafe'`; no replacement character. |
| `H11d_doc_wrong_pointer_caught` | PASS | First pointer changed to `(test count: see the README)`: checker rc 1, `line 485: test count pointer must name the loader; found: (test count: see the README)`. |
| `H11d_three_pointer_lines_each_red_with_line` | PASS | Lines 485, 579, 595 changed one at a time: each rc 1 and names its own line number plus found text; restored doc rc 0. |
| `H11e_honest_pointer_in_code_block_green` | PASS | Appended fenced `text` code block with `(test count: see the loader)`: checker rc 0, `Ran 3 tests ... OK`. |
| `H11f_honest_pointer_different_spacing_green` | **FAIL** | Double space after colon and spaces inside parentheses on line 485 both go red rc 1: the checker compares the whole match to the exact literal `(test count: see the loader)`. Extra space before the pointer stays green. |
| `H09_json_one_object_no_summary_leak_rc0_rc1` | PASS | rc 0: one JSON object, 10 keys, `failed_tests=[]`. rc 1: one JSON object, `failed_tests=['test_calc.CalcTests.test_always_fails']`. No `One-shot result`, `naroth: failed test:`, or `naroth: error:` text in either stdout. |

**Holdout score: 9/10 PASS, exit 1.**

## Exact outputs judged

### H02a single failing test

Plain stdout (2 lines):

```text
One-shot result: tests_failed | changed: calc.py | tests: 2 run, 1 passed, 1 failed. task ran but tests failed: test_calc.CalcTests.test_always_fails
test_calc.CalcTests.test_always_fails: AssertionError: 1 != 2
```

Plain stderr key line: `naroth: failed test: test_calc.CalcTests.test_always_fails: AssertionError: 1 != 2`.
JSON `failed_tests`: `["test_calc.CalcTests.test_always_fails"]`.

### H02b two failing tests in two modules

Plain stdout (3 lines):

```text
One-shot result: tests_failed | changed: calc.py | tests: 4 run, 2 passed, 2 failed. task ran but tests failed: test_calc.CalcTests.test_calc_fails, test_other.OtherTests.test_other_fails
test_calc.CalcTests.test_calc_fails: AssertionError: 10 != 20
test_other.OtherTests.test_other_fails: AssertionError: 'alpha' != 'beta'
```

Plain stderr key lines:

```text
naroth: failed test: test_calc.CalcTests.test_calc_fails: AssertionError: 10 != 20
naroth: failed test: test_other.OtherTests.test_other_fails: AssertionError: 'alpha' != 'beta'
```

JSON `failed_tests`: `["test_calc.CalcTests.test_calc_fails", "test_other.OtherTests.test_other_fails"]`. Order on stdout, stderr, and JSON is the same.

### H02c setUpClass class error

Plain stdout (2 lines):

```text
One-shot result: tests_failed | changed: calc.py | tests: 1 run, 0 passed, 1 failed. task ran but tests failed: test_calc.BrokenSetupTests
test_calc.BrokenSetupTests: RuntimeError: setUp class exploded
```

JSON `failed_tests`: `["test_calc.BrokenSetupTests"]`. `test_never_runs` is absent everywhere.

### H02d multi-line failure message

Plain stdout (2 lines):

```text
One-shot result: tests_failed | changed: calc.py | tests: 2 run, 1 passed, 1 failed. task ran but tests failed: test_calc.MultiTests.test_message_multiline
test_calc.MultiTests.test_message_multiline: AssertionError: first line of failure
```

The second and third message lines do not appear on stdout. stderr has the same first line. JSON `failed_tests`: `["test_calc.MultiTests.test_message_multiline"]`.

### H02e non-ASCII assertion message

Plain stdout (2 lines):

```text
One-shot result: tests_failed | changed: calc.py | tests: 2 run, 1 passed, 1 failed. task ran but tests failed: test_calc.UnicodeTests.test_unicode_fails
test_calc.UnicodeTests.test_unicode_fails: AssertionError: 'café' != 'cafe'
```

stderr has the same line with intact `café`. JSON `failed_tests`: `["test_calc.UnicodeTests.test_unicode_fails"]`.

### H11d wrong pointer and reverse checks

Checker test IDs: `test_naroth_cli.NarothCliTests.test_doc_test_count_checker_rejects_loader_drift`, `test_doc_test_count_checker_rejects_wrong_loader_pointer`, `test_doc_test_count_line_matches_unittest_loader`.

- First pointer changed to `(test count: see the README)`: rc 1; `AssertionError: 'line 485: test count pointer must name the loader; found: (test count: see the README)' is not None`; `Ran 3 tests ... FAILED (failures=3)`.
- Pointer lines 485, 579, 595 changed one at a time to the wrong target:
  - line 485: rc 1, output names line 485, `FAILED (failures=3)`.
  - line 579: rc 1, output names line 579, `FAILED (failures=2)`.
  - line 595: rc 1, output names line 595, `FAILED (failures=2)`.
- Restored doc baseline rc 0.
- Honest pointer in appended fenced `text` code block: rc 0, `Ran 3 tests in 0.016s OK`.
- Different spacing on line 485:
  - `(test count:  see the loader)` (double space after colon): rc 1; `AssertionError: 'line 485: test count pointer must name the loader; found: (test count:  see the loader)' is not None`.
  - `( test count: see the loader )` (spaces inside parentheses): rc 1; `AssertionError: 'line 485: test count pointer must name the loader; found: ( test count: see the loader )' is not None`.
  - Extra probe, double space before the pointer: rc 0.
- Doc: 595 lines, 18 pointer lines. `EXPECTED_CLI_TEST_COUNT = 357` at `naroth/tests/test_naroth_cli.py` line 37.

### H09 JSON shape

- rc 0: stdout is one JSON object with keys `level, repo, status, changed_files, tests_run, tests_passed, tests_failed, failed_tests, exit_code, message`; `failed_tests=[]`; no summary text; no extra stdout.
- rc 1: stdout is one JSON object with `failed_tests=['test_calc.CalcTests.test_always_fails']`, `tests_run=2`, `tests_failed=1`, `exit_code=1`; no summary text; no extra stdout.
- The new plain failure lines print only when `exit_code == 1` and not in `--json` mode; JSON still parses as one object and stderr keeps the failure lines.

## Claim verdict

Commit reply words checked:

- "exit 1 now puts each failing test's first failure line on stdout after the summary names, same order as stderr and `failed_tests`": **true** for single fail, two-module fail, setUpClass error, multi-line message, and non-ASCII message. stdout has exactly the summary plus one line per failure, in the same order as stderr and JSON.
- "`--json` unchanged": **true** for shape; one JSON object at rc 0 and rc 1, failure list and counts correct, no new summary lines leak into stdout.
- "doc checker scans every line and fails on a wrong pointer with line number and found text, e.g. `line 485: test count pointer must name the loader; found: (test count: see the README)`": **true** for three different pointer lines; exact example output matches. Reverse check: code-block pointer stays green, but spacing inside the pointer is rejected because the match must equal the exact literal.
- "Suites: 357 tests, 227.0s and 212.4s. Gate PASS": loader constant is 357 and 4 focused target tests pass (`Ran 4 tests in 1.014s`, `OK`); full suites and gate were not rerun.

The user standard for the reverse check asks that an honest pointer with different spacing must not go red by accident. Two spacing variants go red, so `H11f` fails.

## Readiness

Previous readiness: 943/1000. New readiness: **944/1000**.

Arithmetic: 943 + 1 + 1 - 1 + 0 = 944.

- **+1** restored prior `H02` gap: stdout now carries the first failure line for all failure kinds, one line per failure, same order as stderr and JSON, including multi-line and non-ASCII messages.
- **+1** restored prior `H11d` wrong-pointer gap: wrong pointer on three different lines is caught with its own line number and found text; code-block pointer stays green.
- **-1** new `H11f`: two honest spacing variants of the pointer go red because the checker requires the exact literal; extra space before the pointer stays green.
- **0** for the target itself: holdouts 9/10, not clean, so no separate target point.

## Unverified / limits

- Both full CLI suites were not rerun; only 4 focused target tests were run (`Ran 4 tests in 1.014s OK`). Suite timings `227.0s` and `212.4s` and the full gate result were not checked.
- Spacing reverse check covered only the variants listed; other harmless variations (for example capitalization) were not tried.
- No interactive TTY, color, spinner, or animation path was tested.
- Earlier-round holdouts outside the requested retests (H03, H06, H12, H13, H11a-c) were not rerun.
