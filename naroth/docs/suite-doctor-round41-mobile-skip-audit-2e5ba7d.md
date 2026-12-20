# Suite-doctor round 41 mobile-skip holdout audit — `2e5ba7d`

Audit date: 2026-12-20. Audit branch: `work/accuracy-auditor`. Target branch `work/suite-doctor` was not edited, merged, or pushed. Review used detached worktrees at the target and parent.

## Target and verdict

| Field | Value |
| --- | --- |
| Branch | `work/suite-doctor` |
| Target commit | `2e5ba7d2e2d797060b028efebaef1a1268bf81d9` |
| Parent | `7cd1970cddf2bcc2b3ad1ec1ad5a364b40f4aef6` |
| Holdout | `audit_holdouts/suite_doctor_mobile_skip_holdout.py` |
| Verdict | **FAIL** — the gate still passes a mobile report with a listed skip line and `OK (skipped=1)` |

## Holdout numbers

- Target `2e5ba7d`: **checked=2 pass=0 fail=2**, exit `1`. `clean_control_passes` fails because the prewritten fixture uses coverage total 13697 while the target floor is 14196. `mobile_ok_skipped_1_must_fail` fails: `rc=1`, but `outside_suites=pass`, `mobile=pass`, `skips=1`, and `overall.steps_failed=['coverage']`; the mobile suite was not rejected.
- Parent `7cd1970`: **checked=2 pass=1 fail=1**, exit `1`. Clean control passes; `mobile_ok_skipped_1_must_fail` fails with `rc=0`, `outside_suites=pass`, `mobile=pass`, `skips=1`, overall pass.

## Targeted probe at the target coverage floor

To separate the stale 13697 coverage fixture from the mobile-skip behavior, the same mobile fixture was rerun against target `2e5ba7d` with coverage at 14196:

- Clean mobile report: `rc=0`, overall `pass`, outside `pass`, mobile `pass`, `skips=0`, failed `[]`.
- Mobile report with `test_acceptance_skip ... skipped 'conditional mobile skip'` and `OK (skipped=1)`: **`rc=0`, overall `pass`, outside `pass`, mobile `pass`, `skips=1`, failed `[]`**.

The target's new unaccounted-skip check rejects a skip count with no named skip line, but when `allowed_skips=None` it does not enforce zero mobile skips for an accounted skip line. A mobile skip count above zero is therefore still accepted, contrary to the holdout requirement.

## Checks run

- `audit_holdouts/suite_doctor_mobile_skip_holdout.py` on target and parent as listed above.
- One-off target probe at coverage total 14196 for clean and mobile-skip reports.

## Not verified

- No real mobile acceptance test run was performed; the holdout uses synthetic reports.
- No target-branch edit, merge, or push was done.
