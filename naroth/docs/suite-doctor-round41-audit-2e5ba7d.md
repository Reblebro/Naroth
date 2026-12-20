# Suite-doctor round 41 audit — `2e5ba7d`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited, merged, or pushed. Review used detached worktrees at the target and parent.

## Exact commit and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Exact commit | `2e5ba7d2e2d797060b028efebaef1a1268bf81d9` |
| Parent | `7cd1970cddf2bcc2b3ad1ec1ad5a364b40f4aef6` (round 40) |
| Subject | `Add report consistency, regression floors, and unaccounted-skip checks` |
| Diff | 3 files, +460 / -13 |
| Verdict | **PASS** — `suite_doctor_round41_holdout.py` passes 12/12 on target and 11/12 on parent |

Changed files: `naroth/local_verification66.py`, `naroth/test_local_verification66.py`, `naroth/test_native_checkpoint_round9.py`.

## Hidden holdout

`audit_holdouts/suite_doctor_round41_holdout.py`:

- Target `2e5ba7d`: **checks=12 pass=12 fail=0**, exit `0`.
- Parent `7cd1970`: **checks=12 pass=11 fail=1**, exit `1` (parent misses `R41_02a_coverage_row_statements_do_not_add_to_total`).

Harness alignment: the prewritten clean fixture used a fixed coverage total of 13697, while the target added `MINIMUM_COVERAGE_STATEMENTS = 14196`. The clean/attack coverage fixtures now derive the baseline total from `max(13697, MINIMUM_COVERAGE_STATEMENTS)` (14196 on target, 13697 on parent); no attack expectation was weakened. Before this alignment the target failed only the clean control because the fixture was below the new floor.

Covered checks: clean control; suite total/parts/Ran consistency (01a/01b/01c); coverage row statements vs TOTAL (02a); observation 02b; file missed statements under clean total (02c); Naroth suite, iOS, and mobile stored-count floors (03a/03b/03c); unaccounted body skip, OK-line skip, and unexpected iOS skip name (04a/04b/04c).

Observation: `OBS_R41_02b_coverage_statements_one_lower` now exits 1 with coverage status fail, so a one-lower accepted coverage count is also rejected by the new floor.

The mobile `OK (skipped=1)` holdout is a separate audit item and FAILS; see `suite-doctor-round41-mobile-skip-audit-2e5ba7d.md`.

## Checks run

- `git diff --check HEAD^ HEAD`: clean, exit `0`.
- `python3 -m py_compile` on the three changed Python files: OK, exit `0`.
- Focused new round-41 tests (`test_consistency_fails_when_suite_totals_do_not_add_up`, `test_consistency_fails_when_coverage_total_disagrees_with_suite`, `test_regression_fails_when_naroth_count_is_one_below_stored_floor`, `test_regression_fails_when_ios_count_is_one_below_stored_floor`, `test_unaccounted_fails_when_skip_count_has_no_named_skip`): **Ran 5 tests in 3.144s, OK**, exit `0`.
- Holdout at target and parent as listed above.

## Not rerun / could not verify

- The full local-verification test module and the repository's real verification gate were not run in this job; only the new focused tests and the synthetic holdouts were run.
- Real iOS/mobile test execution and report freshness on a real checkout were not tested; holdouts use synthetic reports.
- No target-branch edit, merge, or push was done.
