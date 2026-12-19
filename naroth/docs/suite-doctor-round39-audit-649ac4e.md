# Suite Doctor round 39 audit — `649ac4e`

## Verdict

**PASS for the stated round 39 scope.** The three round 37 holes are closed on the exact target commit: a self-consistent lower or zero test count fails against the stored expected count, skips shown only in `OK (skipped=N)` or in the report body fail, and a per-file missed statement under a clean `TOTAL` line fails. Reused round 37 attacks still behave as required.

Residual nonblocking gap from round 38 remains: the mobile outside-suite parser still accepts `OK (skipped=1)` because mobile has no zero-skip rule. This was not part of round 39's three required holes.

## Commit audited

- Target: `work/suite-doctor` commit `649ac4e228ade9ac878f90a7be515f02755c490e`
- Parent: `e8018eaa7ded6f246b1e977b7cfbc31e398e9763` (round 38)
- Diff: 2 files changed, +206/-27 (`local_verification66.py`, `test_local_verification66.py`)
- `git diff --check`: clean

## Implementation observed

- `MINIMUM_TEST_COUNTS` is now stored for `naroth_suite: 1489`, `ios_companion: 111`, `mobile_acceptance: 8`.
- `ALLOWED_NAROTH_SKIPS = ()`.
- Suite parsing reads `OK (skipped=N)`, report-body skip lines, and `Ran N tests`; it reports `min_tests`, `status_line_skips`, `report_body_skips`.
- Coverage parsing checks per-file rows by missed statements and percentage in addition to `TOTAL`; it reports `files_checked`.
- The test harness uses `BASE_SUITE_TESTS = MINIMUM_TEST_COUNTS['naroth_suite']`, adds a clean per-file coverage row, and has tests for 1475/0 consistent reports, OK-line-only skip, report-body skip, per-file missed under clean `TOTAL`, and stored minimum mutation.

## Checks run on target

- `python3 -B -m unittest -q test_local_verification66`: **18 tests OK in 34.575 s**
- `python3 -B -m unittest -q test_backlog_round8.LocalVerificationEntryTests`: **1 test OK in 11.212 s**
- Adaption of the round 37 attack script for round 39 (`1489` expected count, new zero-test case): **12/12 expected outcomes PASS**. Details:
  - Clean reports pass and name four excluded conditional iOS skips; rc 0, suite pass, coverage pass.
  - Skip only in summary line fails: rc 1, suite fail.
  - Skip only in `OK (skipped=1)` fails: rc 1, suite fail with OK-line skip count error.
  - Skip only in report body fails: rc 1, suite fail naming `test_mod.T`.
  - Missed statement with 100% headline fails: rc 1, coverage fail.
  - Detail missed statement (`calc.py 50 1 98%`) under clean `TOTAL 13697 0 100%` fails: rc 1, coverage fail naming `calc.py has 1 missed statement(s)`.
  - Self-consistent lower count (`Ran 1488 tests`, `total=1489` adjusted to 1488/1488) fails: rc 1, `suite has 1488 tests; expected at least 1489`.
  - Self-consistent zero count (`Ran 0 tests`, `total=0`, `passed=0`) fails: rc 1, tests 0, `suite has 0 tests; expected at least 1489`.
  - `Ran 1488` against summary total 1489 fails with Ran/summary mismatch.
  - Missing test count fails.
  - Configured missing suite and coverage reports fail.
  - Actual clean target tree through the real gate: rc 0, brain pass with 30 tests, mutation record pass, suite absent, coverage absent, docs-reports-absent true.
- Static method count across `naroth/test_*.py` and `naroth/tests/*.py`: 1,493 test methods, consistent with a stored minimum of 1,489 after excludes.
- Outside-suite probe rerun against round 39: 8/9 cases passed as expected (clean synthetic reports pass; missing iOS/mobile report overall `absent`, rc 0; extra iOS skip fails; below-minimum counts fail; mobile skip observed rc 0, mobile pass with 1 skip). The mobile skip case is the documented residual gap.

## Checks not rerun

- Full Naroth suite from the target tree was not rerun after round 39; only the focused harness and backlog tests above were run.
- Real iOS and mobile outside test suites were not rerun on round 39; the outside probe used synthetic reports. Round 38's independent probe ran the real suites (iOS 111 tests with 4 named skips, mobile 8 tests), and round 39 did not change those suite commands or parsers.
- No browser or macOS UI run.
