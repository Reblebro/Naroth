# Suite-doctor round 43 skip-rules audit — `9e74cf0`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited, merged, or pushed.

## Target and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `9e74cf0519bb99749b62303950cf6489fb851024` |
| Parent | `39e33db7004891ca6aa09632cdc01e6baf777b6a` (round 42) |
| Subject | `Close named mobile skip hole and document skip rules` |
| Diff | 3 files: `naroth/docs/suite-doctor-gate.md` (+8), `naroth/local_verification66.py` (+47/-5), `naroth/test_local_verification66.py` (+77); total +127/-5; `git diff --check HEAD^ HEAD` clean; both Python files compile |
| Verdict | **PASS** on all seven requested items |

## Item 1: 12-case round 43 holdout — PASS

Command:

```text
python3 -B audit_holdouts/suite_doctor_round43_skip_rules_holdout.py --checkout .audit-w6r43-clone
```

Target `9e74cf0`: **12/12 PASS**, exit `0`. Parent `39e33db`: **9/12**, exit `1`, failing only `S02`, `S04`, `S06`.

Parent failure detail:

```text
FAIL S02_mobile_named_skip_allowed_none_rejects: rc=0 outside=pass mobile=pass skips=1 failed=[] mobile_summary='mobile suite: 8 tests, 0 failures, 0 errors, 1 skips'
FAIL S04_mobile_name_without_count_rejects: rc=0 outside=pass mobile=pass skips=0 failed=[] mobile_summary='mobile suite: 8 tests, 0 failures, 0 errors, 0 skips'
FAIL S06_mobile_two_named_allowed_none_rejects: rc=0 outside=pass mobile=pass skips=2 failed=[] mobile_summary='mobile suite: 8 tests, 0 failures, 0 errors, 2 skips'
```

On target, all three now reject: `S02` rejects the named skip with `allowed_skips=None`; `S04` rejects a named skip line with status `OK` and stated `0` skips; `S06` rejects two named skips with `allowed_skips=None`. `S04` now fails with the skip problem:

```text
mobile suite skip 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip': skip count does not match named skip lines; no unnamed or count-only skips allowed; stated 0 skipped test(s), counted 1 named skip line(s); status line OK
```

## Item 2: mobile-skip probe on target — PASS

Command:

```text
python3 -B audit_tools/mobile_skip_probe.py --checkout .audit-w6r43-clone
```

Output on target:

```text
gate_exit_code=1
failing_step=outside_suites
skip_name=mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip
reported_skip_count=1
outside_suites_status=fail
mobile_status=fail
overall_status=fail
overall_summary=Overall gate fail: failed steps: outside_suites
mobile_summary=mobile suite check failed: mobile suite skip 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip': named skip is not allowed (allowed_skips=None allows nothing); stated 1 skipped test(s), counted 1 named skip line(s); status line OK (skipped=1)
mobile_problems=mobile suite skip 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip': named skip is not allowed (allowed_skips=None allows nothing); stated 1 skipped test(s), counted 1 named skip line(s); status line OK (skipped=1)
```

The gate exits nonzero, `failing_step=outside_suites` is the failed gate step that contains the mobile report, and the mobile problem names the exact skip and gives the claimed message. The exact claimed message is present in both `mobile['problems']` and `mobile['summary']`.

## Item 3: 13 reported skip-rule rows — PASS

The target test table in `test_skip_rules_accept_reject_table` has **13 rows**; the prewritten spec-table holdout has **12 cases**. Both cover the skip rules and all 13 target rows match the rules and their expected outcomes. The target focused test method passed (`... ok`), and an independent probe checked all 13 rows through the real gate `local_verification66.main()` (`SUMMARY: failures=0`, exit `0`).

Method for the independent 13-row check:

- Rows with `allowed_skips=None` ran the unmodified real gate `main()` on a clean fixture.
- Rows with configured mobile `allowed_skips` (`()`, a name, or another name) ran the same real gate `main()` with a temporary in-memory wrapper that passes the row's `allowed_skips` into the gate's `_run_or_read_suite` mobile call. The target gate has no environment or CLI hook for mobile allowed skips, so this injection is needed to exercise the real gate's parser and status path. No target file was changed.
- The probe's 13 rows match the target table's 13 rows.

| Row | Expected | Observed on target |
| --- | --- | --- |
| 01 clean report, `allowed_skips=None` | accept | `rc=0 overall=pass mobile=pass allowed=None skips=0 names=[]` |
| 02 clean report, `allowed_skips=()` | accept | `rc=0 overall=pass mobile=pass allowed=[] skips=0 names=[]` |
| 03 one named skip matching allowed name | accept | `rc=0 overall=pass mobile=pass allowed=[NAMED] skips=1 names=[NAMED]` |
| 04 count-only skip, `allowed_skips=None` | reject | `rc=1 mobile=fail skips=1 names=[]`, skip problem present |
| 05 count-only skip with allowed list | reject | `rc=1 mobile=fail skips=1 names=[]`, skip problem present |
| 06 named skip, `allowed_skips=None` | reject | `rc=1 mobile=fail allowed=None`, disallowed skip problem present |
| 07 named skip, `allowed_skips=()` | reject | `rc=1 mobile=fail allowed=[]`, disallowed skip problem present |
| 08 named skip not on allowed list | reject | `rc=1 mobile=fail allowed=[OTHER]`, disallowed skip problem present |
| 09 named skip stated `2` but one named line | reject | `rc=1 mobile=fail skips=2 names=[NAMED]`, count mismatch problem present |
| 10 named skip stated `0` but one named line | reject | `rc=1 mobile=fail skips=0 names=[NAMED]`, count mismatch problem present |
| 11 allowed named skip, stated `2` vs one line | reject | `rc=1 mobile=fail skips=2 names=[NAMED]`, count mismatch problem present |
| 12 duplicate named skip lines vs one allowed name | reject | `rc=1 mobile=fail skips=2 names=[NAMED, NAMED]`, skip problem present |
| 13 allowed skip name absent from report | reject | `rc=1 mobile=fail skips=0 names=[]`, skip problem present |

Duplicate named lines row 12 exact problem:

```text
mobile suite skip 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip', 'mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip': skip count does not match allowed_skips length 1; stated 2 skipped test(s), counted 2 named skip line(s); status line OK (skipped=2)
```

Allowed-name-absent row 13 exact problem:

```text
mobile suite skip (no named skip): allowed skip name(s) are missing: mobile_acceptance/test_acceptance.py::AcceptanceTests.test_acceptance_skip; stated 0 skipped test(s), counted 0 named skip line(s); status line OK
```

## Item 4: count-only skips still fail — PASS

- Holdout `S03_mobile_count_without_name_rejects`, `S10_mobile_count1_no_name_allowed_rejects`, and `S11_naroth_count_without_name_rejects` all pass on target: each report states one skip with no named skip line and the gate rejects it.
- Independent real-gate mobile count-only rows 04 and 05 both reject with:
  `mobile suite skip (no named skip): skip count does not match named skip lines; no unnamed or count-only skips allowed; stated 1 skipped test(s), counted 0 named skip line(s); status line OK (skipped=1)`
- Independent real-gate Naroth count-only suite fixture rejects with `rc=1`, `suite_result=fail`, and:
  `Naroth suite skip (no named skip): skip count does not match named skip lines; no unnamed or count-only skips allowed; stated 1 skipped test(s), counted 0 named skip line(s); status line OK (skipped=1)`
- Existing mobile-skip holdout on target: `SUMMARY: checked=2 pass=2 fail=0`, exit `0`.

## Item 5: round 42 recount behavior still holds — PASS

Independent probe against the real gate on target:

- **1508-vs-1507 case**: displayed suite report `Ran 1508`, raw log `Ran 1507`; `rc=1`, `suite_result=fail`, `recount=fail`, `steps_failed=['suite_result', 'recount']`, exact message:
  `recount_mismatch: <fixture>/docs/suite-result.txt (raw log <fixture>/docs/step-logs/suite_result.log): total stated 1508, recounted 1507`
  Because the raised floor is `1509`, the suite also reports the below-floor and stored-count regression problems; the recount mismatch is still present and named.
- **1509-vs-1508 control** (at the raised floor): `rc=1`, `suite_result=fail`, `recount=fail`, exact `total stated 1509, recounted 1508`.
- **Raw skip recount**: displayed clean report with 0 skips, raw log with one named skip and `OK (skipped=1)`; `rc=1`, `recount=fail`, exact `skips stated 0, recounted 1`.
- **Raw coverage recount**: displayed coverage `TOTAL 14599`, raw log `TOTAL 14595`; `rc=1`, `coverage=fail`, `suite_result=pass`, `recount=fail`, exact `statements stated 14599, recounted 14595`.
- **Old-commit step log**: `suite_result.log.meta.json` stamped with parent `39e33db7004891ca6aa09632cdc01e6baf777b6a`; `rc=1`, `recount=fail`, `freshness=pass`, `freshness` not in `steps_failed`, exact message:
  `recount_mismatch: <fixture>/docs/suite-result.txt (raw log <fixture>/docs/step-logs/suite_result.log): commit stated 39e33db7004891ca6aa09632cdc01e6baf777b6a, recounted HEAD <fixture HEAD>`

Focused target tests run in the clone with git `HEAD` present: the two new skip tests and five round 42 recount tests all passed: **Ran 7 tests in 3.087s, OK**, exit `0`.

## Item 6: raised minima — PASS (counts verified; no full suite run completed)

Target constants: `MINIMUM_TEST_COUNTS['naroth_suite'] = 1509` and `MINIMUM_COVERAGE_STATEMENTS = 14595`. Parent constants were `1507` and `14576`.

| Minimum | Stored | How checked and verified truth |
| --- | --- | --- |
| `naroth_suite` | `1509` | `unittest.defaultTestLoader.discover(str(naroth), pattern='test_*.py', top_level_dir=str(naroth))` on the target clone loaded **1509** tests (2.1s). Target test file has 38 test methods vs parent 36 (+2 new tests). The stored minimum equals the loaded test count and is not higher. |
| `coverage_statements` | `14595` | With temporary `coverage 7.18.0` outside the repo (`/tmp/cov718`), `coverage.parser.PythonParser` over every `*.py` file under `naroth` whose basename does not start with `test_` gave **14637** statements on target. `selfdev_checks/probe.py` has **42** statements and no test imports it, so the measured production source is `14637 - 42 = 14595`. Parent by the same parser: `14618 - 42 = 14576`, matching parent minimum `14576`; target's only production-code diff adds 19 statements in `local_verification66.py`. The stored minimum equals the measured count and is not higher. |

Also verified on target: live `mobile_acceptance` run `Ran 8 tests in 1.720s, OK`; live `ios-companion` run `Ran 111 tests in 9.620s, OK (skipped=4)`, matching the unchanged minima `8` and `111`. `run_full_suite.py` is included in the statement parser total.

Limits: no stored `suite-result.txt` or `coverage-summary.txt` logs exist in the target tree. A full-suite attempt was started on the target clone with `python3 -B run_full_suite.py` and stopped after about 6 minutes without a final `Ran`/`OK` summary; **no full 1509-test run and no full coverage run were completed**. The verified counts above come from the unittest loader, live outside-suite runs, and the coverage statement parser.

## Item 7: round 41 holdout — PASS

Command:

```text
python3 -B audit_holdouts/suite_doctor_round41_holdout.py --checkout .audit-w6r43-clone
```

Target result: `SUMMARY: checks=12 pass=12 fail=0`, exit `0`. The one observation `OBS_R41_02b_coverage_statements_one_lower` remains `rc=1 cov=fail` as expected for the floor. The old mobile-skip holdout also passed `checked=2 pass=2 fail=0`.

## Readiness

**920/1000 (+1 from 919/1000).** All seven items pass; no target defect or false claim was found. No target branch edit, merge, or push was done.
