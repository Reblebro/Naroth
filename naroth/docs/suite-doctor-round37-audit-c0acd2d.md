# Suite-doctor round 37 audit — `c0acd2d`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; gate behavior was checked in temporary copies.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `c0acd2d38ae4858f6257c65ddfd6e49a61f3d4c0` |
| Parent | `c82131ee1122dcda5575771f192996a0ea3cee21` (round 36) |
| Subject | `Fail local verification gate on skipped suite tests and missed coverage` |
| Diff | 2 files, +241 / -3 (`naroth/local_verification66.py`, `naroth/test_local_verification66.py`) |
| Verdict | **FAIL** — the required failure cases mostly work, but a self-consistent run with fewer tests than expected (including 0 tests) passes, and several skip and coverage shapes also pass |

No production test or coverage report was added or changed. The gate now adds `suite_result()` and `coverage_gate()` to the report and makes `main()` return 1 when either status is `fail` (or `mutation_record` fails, as in round 36). The clean target tree has neither `docs/suite-result.txt` nor `docs/coverage-summary.txt`, so both checks report `absent` there.

## What works (verified)

Independent temporary-copy gate audit with a dummy local HTTP server and temporary HOME:

| Case | Gate exit | Result |
| --- | ---: | --- |
| Actual clean target tree (no suite/coverage reports) | `0` | `brain` pass with 30 tests, website pass, `mutation_record` pass, `suite_result` absent, `coverage` absent; all 4 iOS names are in `excluded_ios_skips` |
| Clean suite and coverage reports | `0` | `suite_result` pass (1476/1476, 0 skipped), `coverage` pass (13697 statements, 0 missed, 100%), saved JSON matches printed JSON |
| Skip only in custom `Summary:` line (`passed=1475 skipped=1`, plain `OK`) | `1` | `suite_result` fail: `1 skipped test(s); expected 0` and `passed count 1475 does not equal expected total 1476` |
| Missed statement with 100% headline (`TOTAL 13697 1 100%`) | `1` | `coverage` fail: `coverage has 1 missed statement(s); threshold allows 0` |
| `Ran 1475 tests` with `Summary: total=1476` | `1` | `suite_result` fail: `Ran line reports 1475 tests but summary total is 1476` |
| Summary missing one count (`total=1476 passed=1475`) | `1` | `suite_result` fail: `1 test(s) missing from summary counts` |
| Configured suite/coverage report path missing | `1` | both checks fail with `suite report not found` / `coverage report not found` |

The excluded iOS names are the four actual test methods in `ios-companion/tests/` (`test_previous_v05_updater_can_validate_patch`, `test_v04_updater_accepts_v052_manifest`, `test_comparison_reuses_verified_baseline`, `test_previous_published_updater_can_validate_new_release`). The clean-report summary says `pre-existing conditional iOS skips excluded by name (see excluded_ios_skips)`, and the four full names appear in both printed and saved JSON.

## Failing items / defeats

1. **Fewer tests than expected passes.** A report with `Ran 1475 tests in ...`, `OK`, and `Summary: total=1475 passed=1475 failed=0 errors=0 skipped=0` exits `0` with `suite_result.status = pass` and `tests = 1475`. A `Ran 0 tests` report with `total=0 passed=0 ... skipped=0` returns `status: pass` for `suite_result` (summary `Naroth suite: 0 tests ...`). The gate checks internal consistency (`ran == total`, `passed == total`, counts sum), but it has no expected Naroth test-count baseline.
2. **Skip only in the `OK` result line or report body passes.** Replacing `OK` with `OK (skipped=1)` while leaving `Summary: ... passed=1476 ... skipped=0` exits `0` with `suite_result.status = pass`. A report with a unittest body line `test_one (test_mod.T) ... skipped 'conditional'` and a clean `OK`/`Summary:` pair also exits `0`. The parser only checks the `Summary:` skipped counter and checks that the status line starts with `OK`; it does not parse `OK (skipped=N)` or individual skip lines.
3. **Per-file missed statement under a clean TOTAL line passes.** A coverage report with `calc.py 50 1 98%` and `TOTAL 13697 0 100%` exits `0` with `coverage.status = pass` (0 missed, 100%). The parser reads only the `TOTAL` line, so a missed statement outside that line is ignored when TOTAL claims a clean result.

The first item is the direct requested defeat for "a run that reports fewer tests than expected". Item 2 covers skip information outside the custom summary line, and item 3 covers a missed statement hidden below a clean headline.

## Checks run

- `python3 -B -m unittest -q test_local_verification66`: **8 tests OK in 7.484 s**, exit `0`.
- `python3 -B -m unittest -q test_backlog_round8.LocalVerificationEntryTests`: **1 test OK in 0.182 s**, exit `0` (the real verifier ran while the test kept fake unittest/HTTP behavior).
- Independent temporary-copy gate audit: 11 checks, 7 pass, 4 defeat/fail, exit `1`; actual clean-tree gate run under a temp HOME with dummy HTTP server exited `0`.
- Direct `suite_result()` check on a 0-test report: `status: pass`, `tests: 0`.
- `git diff --check HEAD^ HEAD`: OK.
- Target worktree was not edited; temporary copies lived under `/tmp`.

## Not rerun / could not verify

- The full Naroth suite (expected 1476 tests in the report fixture) was not run; no real `docs/suite-result.txt` or `docs/coverage-summary.txt` report exists in the target tree to generate or verify.
- The gate's `brain` step was run for real (30 tests) in the clean-tree run; the temporary-copy report cases patched `brain` and `page` to pass so the suite/coverage outcome was isolated.
- Real website pages at port 8766 were replaced by a dummy server serving the expected markers; no browser, real coverage tool, or deployment was tested.
- The mutation record verifier and its record were not changed in this commit; its real record check ran through the gate.
- No target-branch edit, merge, or push was done.
