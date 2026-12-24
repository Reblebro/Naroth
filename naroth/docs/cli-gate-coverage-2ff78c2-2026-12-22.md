# CLI gate coverage audit at 2ff78c2 (2026-12-22)

Target: `work/laptop-coding-cli` at
`2ff78c24f5c60ec93f59aaf503a092e88adeb0ef` (`2ff78c2`), parent
`bbdba0f37916bd7b5ebacc5941d2e55849d4ff64`.

A clean detached worktree at `.audit-worktrees/r73c` returned the exact
target hash and parent from `git rev-parse HEAD` and `git rev-parse HEAD^`.
The worktree was clean before and after the runs and was removed after the
audit. This job only read and ran tests; no code or test file was changed.
All work stayed on `work/accuracy-auditor`.

## Test modules under `naroth/tests/`

`unittest discover -s tests` collects 17 modules and 591 tests:

| Module | Tests | Gate runs it? |
|---|---:|---|
| `tests.test_activity_monitor` | 6 | skipped |
| `tests.test_calculation_audit37` | 12 | skipped |
| `tests.test_calculation_exercise33` | 10 | skipped |
| `tests.test_calculation_practice34` | 5 | skipped |
| `tests.test_calculation_regroup35` | 8 | skipped |
| `tests.test_code_reading38` | 8 | skipped |
| `tests.test_collaboration46` | 15 | skipped |
| `tests.test_conditional_flow40` | 16 | skipped |
| `tests.test_crash_frames45` | 13 | skipped |
| `tests.test_first_session42` | 7 | skipped |
| `tests.test_flow_brief41` | 10 | skipped |
| `tests.test_function_flow39` | 10 | skipped |
| `tests.test_pengu47` | 10 | skipped |
| `tests.test_reading_trace38` | 8 | skipped |
| `tests.test_second_session43` | 7 | skipped |
| `tests.test_source_validity36` | 8 | skipped |
| `tests.test_naroth_cli` | 438 | yes |
| **Total** | **591** | **438 run, 153 skipped** |

The gate skips 16 modules and 153 tests. Its command is only
`python3 -B -m unittest -q tests.test_naroth_cli` from `naroth/`:

- `naroth-cli/regression_gate.py:800-806` runs only that module under the
  label `full-cli-tests` (`regression_gate.py:1101`).
- `.github/workflows/naroth-cli.yml:27` runs only that module too.
- `README.md:30` says the relocated suite under `naroth/tests/` runs from
  `naroth/` with `python3 -m unittest discover -s tests -v`.

## Results

All runs used `PYTHONDONTWRITEBYTECODE=1` and `python3 -B` from the clean
detached worktree.

### 1. The 153 tests the gate skips

Command: explicit list of the 16 skipped modules with
`python3 -B -m unittest -q ...` from `naroth/`.

Exact summary line and result:

```
----------------------------------------------------------------------
Ran 153 tests in 2.225s

OK
```

Exit code: `0`. There were no `FAIL` or `ERROR` lines. There are no
failure or error test IDs to classify.

### 2. The whole 591-test collection

Command: `python3 -B -m unittest discover -s tests -q` from `naroth/`.

Exact summary line and result:

```
----------------------------------------------------------------------
Ran 591 tests in 332.399s

OK
```

Exit code: `0`. There were no `FAIL` or `ERROR` lines.

### 3. The 438-test gate command

The last audit at this same commit observed:

```
Ran 438 tests in 336.728s

OK
```

Exit code: `0`. This was not re-run separately in this job; the 591-test
run above includes this module.

## Failure classification

None. The 153 skipped tests all passed, and the whole 591-test collection
all passed. No real product defect, broken test, Docker requirement, or
network requirement appeared in these runs.

## Gate verdict

The 438-test gate is truthful for the one module it runs, but it is not
honest as a full-suite signal. It runs 438 of 591 tests (74.1%) and skips
153 tests (25.9%) in 16 modules under the same `naroth/tests/` directory.
Its `full-cli-tests` label overstates coverage. Today the skipped tests
also pass, so the overall suite is green and there is no hidden failure
right now; however, the gate would not catch a regression in any of the
16 skipped modules.

A correct gate should run the full relocated suite from `naroth/`:

```
python3 -B -m unittest discover -s tests -q
```

It should require `OK` and all 591 tests, or explicitly list all 17
modules. The same command should replace the single-module command in
`.github/workflows/naroth-cli.yml`. If maintainers want a CLI-only gate,
they should rename it and keep a separate required job for the other 153
tests; they should not call the 438-test module run the full suite.

## What could not be verified

- I did not run `self-test` or the complete `regression_gate.py`; this
  audit checked the test-suite coverage question only.
- The test runs used the normal workspace environment, not a container
  with isolated network or a separate Python environment.
- `tests.test_naroth_cli` was not re-run separately in this job; the
  438-test line above is from the prior audit at the same exact commit.
