# Discovery prototype report

Branch: `work/selfdev-champ`. Starting commit for this round: `da25782e6`.
This is an experiment, not the shipped CLI path. The normal `naroth run` path is
unchanged unless it calls `native_planner.plan(..., test_failure_context=...)`.

## What the prototype does

`naroth/naroth_cli/discovery_prototype.py` runs the configured test command in a
disposable copy before planning. It parses the first unittest or pytest-style
failure, extracts the test id, traceback/failure frames, failing assertion, error
line, and either a bounded call example or a refusal reason. It calls the existing
`native_planner.plan` with an optional `test_failure_context`. The baseline
`runner.run_test_command` result is kept as `tests.baseline`; a successful plan is
validated and applied through the existing edit validation, then tests run again as
`tests.after` in the same `tests` schema shape.

Parser behavior added this round:

- **Pytest-style output**: recognizes `___ test ___` headers, `path.py:line: in func`
  frames, `E ...` error lines, and `FAILED path::test` short-summary entries. Relative
  pytest frame paths resolve against the repository root. A failing plain
  `assert f(...) == literal` inside the test method yields the test, file, line, and
  assertion.
- **Helper assertions**: when the failing test line is a 2-argument test-local helper
  call such as `check(actual, expected)`, the parser checks that the helper compares
  both parameters and raises/asserts on mismatch, maps the call's actual argument to
  the tested function and the expected argument to its literal value, and reports
  both values. Helper names are excluded from target-call candidates.
- **Non-literal expected values**: if the assertion does not expose a direct literal
  expected value, the context records `non_literal_assertion` and a clear
  `refusal_reason`. `run_discovery_task` returns `status="refused"` before planning,
  with `tests.baseline` preserved, `tests.after.status="not_run"`,
  `changed_files=[]`, and `diff=""`. It does not guess an oracle or edit.
- **Expected exception not raised**: `with self.assertRaises(...)` / `with raises(...)`
  failure context records `exception_expectation` with `raised=False` and refuses
  clearly, because the plain-prompt planner has no supported raise/exception edit
  strategy.
- **Unexpected exception raised**: a real exception traceback (`ERROR` or pytest
  failure with an `E SomeError` line) still yields source frames plus any literal
  assertion example from the test method. It is handled by the existing example-based
  repair when the example is bounded, and refuses clearly otherwise.

`parse_unittest_failure(output, work)` keeps its existing name and now accepts both
unittest and pytest-style output.

`native_planner.py` additions from the prior round are unchanged:

- `_find_target_from_failure`: deepest source frame wins; a test import path
  disambiguates one function name that exists in two modules; ambiguity is refused.
- `_failure_examples`: feeds a direct assertion example into the existing example store.
- `_try_empty_input_guard`: narrow two-statement traversal for
  `total = sum(param); return total / len(param)` with empty-sequence example.

The failure context is only consulted after an explicit named prompt fails to pick a
target. Named prompt precedence is unchanged.

## Local experiment repositories

Fixtures: `collaboration/discovery_prototype_fixtures/`. Prompt for all:
`One test fails. Fix the code.`

`pytest_total` and `all_good_pytest` use a fixture-local stdlib runner
(`run_tests.py`) that executes real test functions and prints pytest-style output.
`pytest` is not installed in this workspace, so these are pytest-shaped fixtures,
not runs of the real pytest tool.

### Original eight (unchanged fixtures)

| Repo | Defect | Result |
|---|---|---|
| `shop_total` | `line_total` adds instead of multiplies. | Passed, `example-repair`. |
| `page_order` | `page_items` slices `size + 1` instead of `size`. | Passed, `slice-boundary`. |
| `access_level` | `can_enter` uses `>` instead of `>=`. | Passed, `comparison-boundary`. |
| `sale_price` | `sale_price` default `20` should be `10`. | Passed, `argument-default`. |
| `scores_average` | two-statement `average_score` divides by `len([])` for an empty list. | Passed, `empty-input-guard`. |
| `helper_share` | helper `first_fee` returns `fees[1]`, called by three wrapper functions. | Passed, `example-repair`, changed `fees[1]` to `fees[0]`. |
| `indirect_total` | `discounted_prices` subtracts `1`; test asserts `sum(discounted_prices(...))`. | Refused clearly: assertion has no literal expected value / indirect aggregate oracle; no edit. Counts as a pass under the clear-refusal rule. |
| `duplicate_name` | `total_price` is wrong in `pricing/promo.py` and correct in `pricing/base.py`. | Passed, `example-repair` on `pricing/promo.py`; import path disambiguated the name. |

### New five shapes

| Repo | Shape | Result |
|---|---|---|
| `pytest_total` | Plain `assert line_total(3, 4) == 12`; pytest-style header, frame, `E` line, `FAILED` summary. | Passed, `example-repair`. Found `tests/test_cart_style.py:5`, assertion, and `line_total(3, 4) -> 12`; changed `quantity + price` to `quantity * price`. |
| `helper_assert` | Test calls `check(line_total(3, 4), 12)`; `check(actual, expected)` compares and raises on mismatch. | Passed, `example-repair`. Traced into `check`, recovered actual args `[3, 4]` and expected `12`, changed `quantity + price` to `quantity * price`. |
| `nonliteral_oracle` | Test computes `expected` from `prices` and `percent`, then asserts `discounted_total(prices, percent) == expected`. | Refused clearly: assertion has no direct literal expected value; computed/aggregate expected value is not guessed; no edit. |
| `exception_expected` | `with self.assertRaises(ValueError): require_positive(-1)`; code returns without raising. | Refused clearly: `test expects ValueError but the failing call returned without raising; plain-prompt planner has no supported raise/exception edit strategy`; no edit. |
| `unexpected_exception` | `second_item` returns `items[2]`; test asserts `second_item([10, 20]) == 20`, raising `IndexError` in the source frame. | Passed, `example-repair`. Recovered `second_item([10, 20]) -> 20`; changed `items[2]` to `items[1]`. |

## Scores

Acceptance rule: fixed end to end (`passed`) and clear refusal (`refused`) both count
as a pass; a wrong edit or an unaccepted failure counts as a fail.

- **Original eight: 8/8 handled (7 fixed end to end, 1 clear refusal, 0 fails).**
  End-to-end fixed count remains **7/8**.
- **New five: 5/5 handled (3 fixed, 2 clear refusals, 0 fails).**
- **Combined 13: 13/13 handled (10 fixed, 3 clear refusals, 0 fails).**

## No-defect repos

Both `all_good` and `all_good_pytest` use the same prompt. For both:
`status="no_defect"`, `exit_code=0`, `tests.baseline.status="passed"`,
`tests.after.status="not_run"`, `changed_files=[]`, `diff=""`, planner summary
`configured tests passed; no failing test to discover a target from`.
The prototype does not plan or edit when the baseline passes, including for
pytest-style output.

## Run

`PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py`

The JSON output includes `combined`, `original`, `new` counts and both no-defect
results.

## Checks run for this round

- `python3 -B -m py_compile naroth/naroth_cli/discovery_prototype.py collaboration/run_discovery_prototype.py`
- `PYTHONPATH=naroth python3 -B collaboration/run_discovery_prototype.py` (all 13
  scored fixtures plus both no-defect fixtures)
- Focused existing tests and `./bin/naroth self-test` (see final reply for exact
  results; no full `tests.test_naroth_cli` run was made).

## Copy sheet

The CLI worker copy sheet is in `collaboration/discovery-copy-sheet.md`. It grew
for this round with the pytest/helper/refusal requirements.
