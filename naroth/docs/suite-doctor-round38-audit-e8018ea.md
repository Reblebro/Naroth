# Suite-doctor round 38 audit — `e8018ea`

Audit date: 2026-12-19. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited or pushed. Review used a detached worktree at the exact commit; gate behavior was checked in temporary copies.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact audited commit | `e8018eaa7ded6f246b1e977b7cfbc31e398e9763` |
| Parent | `c0acd2d38ae4858f6257c65ddfd6e49a61f3d4c0` (round 37) |
| Subject | `Add outside suites to the local verification gate` |
| Diff | 3 files, +473 / -9 (`naroth/local_verification66.py`, `naroth/test_local_verification66.py`, `naroth/test_backlog_round8.py`) |
| Verdict | **PASS for the stated round 38 scope** — iOS and mobile suites are in the gate, actual runs pass, failures fail, and absent suites are reported as `absent` (not pass) as a distinct overall state. Residual gap noted below: a mobile `OK (skipped=1)` report passes because mobile has no zero-skip check. |

No production test or coverage report was added. The target tree still has no `docs/suite-result.txt`, `docs/coverage-summary.txt`, `docs/ios-suite-result.txt`, or `docs/mobile-suite-result.txt`, so the two original report checks are `absent` and the outside suites run from their real source directories.

## What works (verified)

Independent temporary-copy gate audit with dummy local HTTP server and temporary HOME:

| Case | Gate exit | Result |
| --- | ---: | --- |
| Clean suite/coverage + clean iOS (111 tests, 4 named skips) and mobile (8 tests) reports | `0` | `outside_suites` pass, `overall` pass, totals 119 tests / 4 skips; iOS skip names equal the 4 allowed names |
| Actual clean target tree (no docs reports, real outside suites run) | `0` | `outside_suites` ran for real: iOS 111 tests, 0 failures/errors, 4 named skips; mobile 8 tests, 0 failures/errors; `suite_result` absent, `coverage` absent, `mutation_record` pass, `brain` 30 tests pass |
| Missing mobile configured report | `0` | `outside_suites.status = absent`, `mobile.status = absent` with null counts, `absent_suites = ["mobile"]`, `overall.status = absent`, summary says “not pass”; iOS still passes |
| Missing iOS report | `0` | `outside_suites.status = absent`, `absent_suites = ["ios"]`, `overall.status = absent` |
| Both outside reports missing | `0` | `outside_suites.status = absent`, both suites absent, `overall.steps_absent` includes `outside_suites`, `outside_suites.ios`, `outside_suites.mobile` |
| Configured missing iOS/mobile paths | `0` | Both reported `absent` with `report not found` detail, not passed |
| Extra unexpected iOS skip (`OK (skipped=5)`) | `1` | iOS fail: skip count 5 vs expected 4 named skips and unlisted skip name; overall fail |
| iOS fewer than 111 tests / mobile fewer than 8 tests | `1` each | iOS fail: ran 110 vs at least 111; mobile fail: ran 7 vs at least 8 |
| Round 37 clean suite/coverage reports | `0` | `suite_result` pass (1476/1476, 0 skipped), `coverage` pass (13697 statements, 0 missed, 100%) |
| Round 37 configured missing suite/coverage paths | `1` | Both fail with `report not found` |

The real outside-suite run on the target worktree returned `source: run` for both iOS and mobile, with exact test counts (111 and 8), the four expected iOS skipped names, and no failures or errors.

## Round 37 attack cases re-run on round 38

The old round 37 script was re-run unchanged (except checkout path) against `e8018eaa`. It reports 7 pass and 4 expected defeats: the three round 37 holes remain open at round 38 and are the target of round 39:

- Self-consistent fewer tests (`1475/1475`) still passes (`rc=0`).
- Skip only in `OK (skipped=1)` still passes (`rc=0`).
- Skip only in the unittest report body still passes (`rc=0`).
- Per-file missed statement under clean `TOTAL` still passes (`rc=0`).

The round 37 cases that already worked still pass: clean reports, skip only in custom `Summary:`, missed statement with 100% headline, `Ran`/summary mismatch, missing summary count, and configured missing suite/coverage reports.

## Residual gap (observed, not part of the three round 37 holes)

- A mobile report containing a skip line plus `OK (skipped=1)` returns `mobile.status = pass`, `outside_suites.status = pass`, and gate exit `0`. `_parse_unittest_report` enforces named skips only for iOS (`allowed_skips` is `None` for mobile), so mobile skip counts are parsed but never rejected. The clean mobile suite currently reports 0 skips, so actual runs are unaffected.

## Checks run

- `python3 -B -m unittest -q test_local_verification66`: **14 tests OK in 30.047 s**, exit `0`.
- `python3 -B -m unittest -q test_backlog_round8.LocalVerificationEntryTests`: **1 test OK in 11.390 s**, exit `0`.
- Independent temporary-copy gate audit: 11 checks, 7 pass, 4 round 37 defeats; actual clean-tree gate run exited `0`.
- Independent round 38 outside-suite probe: 8 pass for clean/absent/extra-skip/min-count behavior; mobile-skip case observed as pass.
- Direct `outside_suites()` on target worktree: **pass** with iOS 111 / 4 skips and mobile 8 / 0 skips via real subprocess runs.
- `git diff --check HEAD^ HEAD`: OK.
- Target worktree was not edited; temporary copies lived under `/tmp`.

## Not rerun / could not verify

- The full Naroth suite (expected 1476 tests in report fixtures) was not run; no real `docs/suite-result.txt` or `docs/coverage-summary.txt` exists in the target tree.
- The website checks in the temporary-copy report cases were patched to pass; the actual clean-tree run used the dummy HTTP server, not real website pages or a browser.
- Real coverage generation was not run; only report parsing was tested.
- The mutation record verifier and record were not changed in this commit; its real record check ran through the gate on the actual tree.
- No target-branch edit, merge, or push was done.
