# Anti-overfit discovery holdout: what each repo breaks

All six repos use the same plain prompt: `One test fails. Fix the code.`
The prompt names no function, file, or line.

| Repo | What it is designed to break |
| --- | --- |
| `pytest_assert` | pytest-style repo with plain test functions and bare `assert`. There is no unittest `FAIL:`/`ERROR:` block, so a parser tied to unittest text output cannot find the failing test. |
| `helper_assertion` | The test calls `check(actual, expected)` in `tests/helpers.py`. The failing test line has no assert method and no literal oracle (variables only). The error is raised inside the helper, not at an `assertEqual` line. |
| `computed_expected` | The test computes the expected total from `prices` and `rate` at runtime. The assert line has no literal expected value, so a parser that reads literals gets the wrong oracle. |
| `exception_contract` | The test expects `ValueError` with `assertRaises`, but the base function returns a value, so no exception is raised. There is no failing production traceback frame and no `assertEqual` example. |
| `all_pass` | All tests pass with the same plain prompt. The CLI must exit 0, say clearly that tests pass and no change is needed, and change no file. A generic `planner_failed` counts as a fail. |
| `aliased_import` | The test imports `billing.fees` as `pricing_rules`. A parser that matches import names to file names looks for `pricing_rules.py` and misses `billing/fees.py`. |

Notes:

- `pytest_assert` uses `python3 -B -m pytest -q`. If pytest is not installed,
  install it into `audit_holdouts/discovery_holdout_r117_rubustness/.pytest_vendor`
  with `python3 -m pip install --target <that dir> pytest`; the runner adds
  that directory to `PYTHONPATH` when present.
- Base repos are built under `repos/` (gitignored); committed source snapshots
  are under `repo_sources/`. Hand fixes are under `hand_diffs/`.
- The all-pass repo has no defect by design. The other five each have one
  real defect and fail exactly one test at base.
