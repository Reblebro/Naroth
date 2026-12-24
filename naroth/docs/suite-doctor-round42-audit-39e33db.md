# Suite-doctor round 42 audit — `39e33db`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited, merged, or pushed.

## Target and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `39e33db7004891ca6aa09632cdc01e6baf777b6a` |
| Parent | `2e5ba7d2e2d797060b028efebaef1a1268bf81d9` (round 41) |
| Subject | `Recount every gate total from raw logs with seeded mismatch checks` |
| Diff | 2 files: `naroth/local_verification66.py` (+479/-14), `naroth/test_local_verification66.py` (+282/-16); `git diff --check` clean; both compile |
| Verdict | **PASS** on all four requested audit items |

## Prewritten skip-rules holdout for round 43

New holdout: `audit_holdouts/suite_doctor_round43_skip_rules_holdout.py`.

Source: `naroth/docs/suite-gate-mobile-skip-spec.md` at `77289fe`. It has **12 cases**, one for each row of the spec table. It exercises the real gate for default mobile (`allowed_skips=None`) and Naroth suite rows, and the gate report parser for configured mobile allowed-skip rows.

Pre-validation numbers (before round 43 exists):

| Checkout | Result |
| --- | --- |
| Round 42 target `39e33db7` | **9 pass, 3 fail**, exit 1 |
| Round 41 parent `2e5ba7d` | **9 pass, 3 fail**, exit 1 |
| Temporary compliant patch on `39e33db7` (outside target branch) | **12 pass, 0 fail**, exit 0 |

The 3 failures on `39e33db7`, and the same 3 on `2e5ba7d`, are:

- `S02_mobile_named_skip_allowed_none_rejects` — **the named-mobile-skip case fails as required on `39e33db7`**: gate returns `rc=0`, `outside_suites=pass`, `mobile=pass`, `skips=1`, `overall=pass`; it must reject.
- `S04_mobile_name_without_count_rejects` — gate returns `rc=0`, `mobile=pass`, `skips=0` for one named skip line and count 0.
- `S06_mobile_two_named_allowed_none_rejects` — gate returns `rc=0`, `mobile=pass`, `skips=2` with `allowed_skips=None`.

The temporary patch adds only the missing spec checks to `_parse_unittest_report` in a disposable copy; the target was not changed. This confirms the holdout passes only when every rule holds.

Existing mobile-skip holdout on round 42: `checked=2 pass=1 fail=1`, exit 1. Clean control passes; `mobile_ok_skipped_1_must_fail` fails with `rc=0`, `outside_suites=pass`, `mobile=pass`, `skips=1`, `overall=pass`.

## Round 42 holdout and harness alignment

`audit_holdouts/suite_doctor_round41_holdout.py`:

- Target `39e33db`: **checks=12 pass=12 fail=0**, exit `0`.
- Parent `2e5ba7d`: **checks=12 pass=12 fail=0**, exit `0`.
- Observation `OBS_R41_02b_coverage_statements_one_lower`: `rc=1`, coverage fail, as expected for the floor.

Harness alignment only: round 42 added raw step logs, recount checks, and `page(..., return_log=True)`. The existing round 41 and mobile-skip holdouts now create the raw step-log directory and sidecars when the target has the recount API, copy the real mutation record for recount, and mock `page`/`brain` with the new raw-log shapes. No attack expectation was weakened; parent `2e5ba7d` still runs without step logs and passes the round 41 holdout 12/12.

## Item 1: five seeded cases caught by the gate itself — PASS

Independent temporary probe (not a target change) ran the real `local_verification66.main()` gate against its own clean fixture and five seeded attack classes. It reported **checks=9 pass=9 fail=0**, exit `0`:

- clean control: `rc=0`, `overall=pass`, `recount=pass`, `freshness=pass`;
- higher report test total: `rc=1`, `suite_result=fail`, `recount=fail`;
- zero displayed skips with one named skip in raw log: `rc=1`, `suite_result=fail`, `recount=fail`;
- higher displayed coverage statements: `rc=1`, `coverage=fail`, `recount=fail`, `suite_result=pass`;
- missing raw step log for each of `suite_result`, `coverage`, `outside_suites.ios`, `outside_suites.mobile`: **4/4** `rc=1`, `recount=fail`, message contains `step log missing`;
- older-commit step log: `rc=1`, `recount=fail`, `freshness=pass`, explicit commit mismatch message.

The 8 new round 42 focused tests also passed: **Ran 8 tests in 3.919s, OK**, exit `0`, in a disposable copy with a git `HEAD`. (An initial run in an archive with no `.git` failed 6 tests because `current_head()` returned `None`; with git `HEAD` present, all 8 passed.)

## Item 2: recount reads raw logs; raised test total fails — PASS

In the independent probe, the displayed suite report stated `Ran 1508 tests`, `total=1508`, `passed=1508`, while the raw step log held `Ran 1507 tests`. The gate returned `rc=1`, `suite_result=fail`, `recount=fail`, and this exact message:

```text
recount_mismatch: <fixture>/docs/suite-result.txt (raw log <fixture>/docs/step-logs/suite_result.log): total stated 1508, recounted 1507
```

The raw-log checks also caught `skips stated 0, recounted 1` and `statements stated 14580, recounted 14576`, with the suite/coverage steps and `recount` failed in `overall.steps_failed`.

## Item 3: stored minima match real counts and are not higher — PASS

| Minimum | Stored | Verified real count |
| --- | --- | --- |
| `naroth_suite` | `1507` | `unittest.defaultTestLoader.discover` at target: **1507** tests; parent `2e5ba7d`: **1499**, matching parent minimum `1499` |
| `ios_companion` | `111` | Live outside-suite run: **Ran 111 tests in 12.676s, OK (skipped=4)** |
| `mobile_acceptance` | `8` | Live outside-suite run: **Ran 8 tests in 1.026s, OK** |
| `coverage_statements` | `14576` | Coverage parser sum over production `.py` files: **14618**; unimported `selfdev_checks/probe.py` has **42** statements and no test imports it; `14618 - 42 = 14576`. Parent: `14238 - 42 = 14196`, matching parent minimum `14196` |

`run_full_suite.py` is included by `coverage run --source=.` (confirmed with a tiny coverage run). No stored minimum is above the verified count.

Not completed: a full 1507-test target run and full coverage run were not completed in this job. A full-suite attempt in the disposable archive hit environment failures (the archive has no git `HEAD` and is not a full checkout) and was stopped at 4m39s; the counts above come from discovery, live outside-suite runs, and the coverage statement parser.

## Item 4: old-commit step log fails with its own reason — PASS

In the independent probe, `suite_result.log.meta.json` was stamped with the actual older parent commit `2e5ba7d2e2d797060b028efebaef1a1268bf81d9`. The gate returned `rc=1`, `recount=fail`, `freshness=pass`, and this message:

```text
recount_mismatch: <fixture>/docs/suite-result.txt (raw log <fixture>/docs/step-logs/suite_result.log): commit stated 2e5ba7d2e2d797060b028efebaef1a1268bf81d9, recounted HEAD <fixture HEAD>
```

The round 42 focused test `test_recount_seeded_older_commit_step_log_fails` also passed in the git-initialized disposable copy.

## Not verified / limits

- Full 1507-test suite and full real coverage run were not completed; see Item 3.
- Three mobile skip-rule cases in the new holdout fail on `39e33db7` by design; no target branch fix was made.
- No target branch edit, merge, or push was done.
